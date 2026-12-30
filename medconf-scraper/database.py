# database.py
"""Database layer - all Supabase read/write operations.

THE ONE GATE (Brief F3 "One gate for every write"; board MISSION_BOARD_DATA_ACCURACY.md design 3; API in
docs/brief_f_db_api.md): this module is the only code that writes `conferences`, `pricing_tiers` and `course_sessions`
(including the two tier RPCs and the description publish). test_single_writer.py fails on any other module that does.

THE SWITCH: `data_contract.contract_on(source_id)` (env DATA_CONTRACT_SOURCES). OFF for the row's source = every function
behaves exactly as it did before the contract existed (extra arguments are ignored). ON = a missing `ctx` raises
ContractRequired (fail closed); otherwise the write is judged by data_contract.check_conference / check_tiers /
check_sessions, every removed / replaced / refused value is copied into `data_quarantine` BEFORE the write (a missing holding
table raises quarantine.QuarantineUnavailable and nothing is written), the verdict is what gets stored, per-field evidence is
merged into conferences.field_evidence, and each rejection is logged with its reason code and counted per source
(`contract_stats()`).

Beyond docs/brief_f_db_api.md (all optional / additive, Level 1): patch_conference, patch_course_session,
delete_pricing_tiers_where, tool_context, contract_stats, reset_contract_stats, reset_source_facts_cache, and the keyword-only
`client` / `guard_protected` of publish_description (the description writer injects its own client; restore keeps its guard).

Fix wave 3 (docs/brief_f_db_api.md "Fix wave 3"): replace_course_sessions / replace_pricing_tiers (the contract-on scraper's
session + tier write: judge BEFORE any delete, keep stored tiers our read could not evidence, identical sets write nothing),
copy-then-delete removes only the copied ids, a failed tier RPC keeps its copies unless the tiers are provably untouched,
remediator_patch records only the requested field, tool_context carries the source's FIELD_POLICY, mark_detail_read(fresh=),
QUARANTINE_RUN_ID / quarantine retention by run.

OR-TA (owner rule 2026-12-10, "NEW values vs STORED values" on every field): update_conference's null guard (an extractor
None / "" over a stored value lands only when a data_contract.SPECIFIC_RULE_CODES rule nulls that field in the same write;
otherwise the stored value stays, flagged); kept-unconfirmed flags persisted in public.contract_flags
(record_contract_flag / clear_contract_flag, fail soft); the remediator's replace-tiers RPC obeys the stored-tier rule of
replace_pricing_tiers (_remediator_may_replace).
"""

import re
import logging
import os
from supabase import create_client
import money
import centre_charge
import location
import description_boilerplate
import data_contract
import fee_rules
import quarantine
from config import SUPABASE_URL, SUPABASE_KEY
from datetime import datetime, date, timedelta, timezone
from typing import Optional, List, Dict, Any, Set, Tuple, Iterable

logger = logging.getLogger(__name__)

# Initialize Supabase client
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


def get_active_sources() -> List[Dict[str, Any]]:
    """Fetch all active sources from the scraper registry."""
    response = supabase.table("scraper_sources").select("*").eq("active", True).execute()
    return response.data


def update_source_status(source_id: int, status: str) -> None:
    """Update a source's last_scraped_at and last_status after a run."""
    supabase.table("scraper_sources").update({
        "last_scraped_at": datetime.utcnow().isoformat(),
        "last_status": status
    }).eq("id", source_id).execute()


def get_last_success_at(source_id: int):
    """Timestamp (aware UTC datetime) of the source's most recent successful run, or None."""
    from datetime import datetime, timezone
    rows = (
        supabase.table("scraper_logs")
        .select("run_started_at")
        .eq("source_id", source_id)
        .eq("status", "success")
        .order("run_started_at", desc=True)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows or not rows[0].get("run_started_at"):
        return None
    ts = datetime.fromisoformat(rows[0]["run_started_at"].replace("Z", "+00:00"))
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def get_recent_log_statuses(source_id: int, limit: int = 2) -> List[str]:
    """Statuses of a source's most recent scraper_logs rows, newest first."""
    rows = (
        supabase.table("scraper_logs")
        .select("status")
        .eq("source_id", source_id)
        .order("run_started_at", desc=True)
        .limit(limit)
        .execute()
        .data
        or []
    )
    return [r["status"] for r in rows]


def get_conference_by_source_url(source_url: str) -> Optional[Dict[str, Any]]:
    """Check if a conference with this source URL already exists."""
    # pricing_tiers(id) is embedded so callers can tell "no fees stored"
    # without a second query (scraper self-heal for opt-in sources).
    response = (supabase.table("conferences").select("*, pricing_tiers(id)")
                .eq("source_url", source_url).execute())
    return response.data[0] if response.data else None


# ---- location normalisation (UX Brief A section 4): every write passes through location.normalise ----
_COUNTRY_COLUMN: Dict[str, bool] = {}
_LOCATION_KEYS = ("city", "region", "country", "venue_name", "event_format", "conference_name")
_REASON_PREFIX = {"city": "city_", "venue_name": "venue_", "region": "region_", "country": "country_",
                  "event_format": "format_"}


def _country_column_exists(table: str) -> bool:
    """True when `<table>.country` exists (migration 20261204000002 applied). Probed once per
    process; until the migration lands the scraper simply does not write `country`."""
    if table in _COUNTRY_COLUMN:
        return _COUNTRY_COLUMN[table]
    try:
        supabase.table(table).select("country").limit(1).execute()
        _COUNTRY_COLUMN[table] = True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        # only the undefined-column error means "the migration has not landed"; any other error mentioning
        # the word "country" (a timeout, an RLS message) must not switch the column off for the process
        if any(m in text for m in ("42703", "PGRST204", "does not exist")):
            _COUNTRY_COLUMN[table] = False
            logger.warning(f"{table}.country column not found ({type(e).__name__}); country will not be written this run")
        else:
            logger.warning(f"country column probe on {table} failed ({type(e).__name__}); skipping country this call")
            return False
    return _COUNTRY_COLUMN[table]


_VENUE_ADDRESS_COLUMN: Dict[str, bool] = {}


def _venue_address_column_exists() -> bool:
    """VP2: True when conferences.venue_address exists (migration 20261212000000). Probed once per process; until the
    migration lands a venue_address value is simply not written (and the contract then sees no address column, so a venue
    that would lose its street words to it is kept whole). Any error other than an undefined column -> not now, re-probed."""
    if "conferences" in _VENUE_ADDRESS_COLUMN:
        return _VENUE_ADDRESS_COLUMN["conferences"]
    try:
        supabase.table("conferences").select("venue_address").limit(1).execute()
        _VENUE_ADDRESS_COLUMN["conferences"] = True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        if any(m in text for m in ("42703", "PGRST204", "does not exist")):
            _VENUE_ADDRESS_COLUMN["conferences"] = False
            logger.warning(f"conferences.venue_address column not found ({type(e).__name__}); venue_address not written this run")
        else:
            logger.warning(f"venue_address column probe failed ({type(e).__name__}); venue_address skipped this call")
            return False
    return _VENUE_ADDRESS_COLUMN["conferences"]


def _drop_venue_address_if_missing(data: Dict[str, Any]) -> None:
    """VP2: take venue_address out of a conferences write while the column does not exist (before the normaliser / contract)."""
    if "venue_address" in data and not _venue_address_column_exists():
        data.pop("venue_address")


def _normalise_location(row: Dict[str, Any], table: str, label: str, base: Optional[Dict[str, Any]] = None,
                        title_key: str = "conference_name") -> Dict[str, Any]:
    """Return the location columns to write for `row` (a dict shaped like the table's row).

    `base` is the stored row for an update (the normaliser sees merged values). Only columns that are
    present in `row` or whose normalised value differs from `base` are returned. Every changed column
    is logged at INFO with its reason codes."""
    include_country = _country_column_exists(table)
    merged = {**(base or {}), **row}
    patch, res = location.normalise_row(merged, include_country=include_country, title_key=title_key)
    out: Dict[str, Any] = {}
    for col in ("city", "region", "country", "venue_name", "event_format"):
        if col == "country" and not include_country:
            continue
        new = getattr(res, col)
        if col in row or col in patch:
            out[col] = new
        before = (merged.get(col) or None)
        if before != (new or None):
            why = [r for r in res.reasons if r.startswith(_REASON_PREFIX[col])] or ["normalised"]
            logger.info(f"location {table} {label}: {col} {before!r} -> {new!r} [{', '.join(why)}]")
    return out


# ======================================================================================================================
# THE CONTRACT GATE (Brief F3). Everything below `_normalise_location` that writes goes through these helpers.
# ======================================================================================================================
class ContractRequired(RuntimeError):
    """The data contract is ON for this row's source and the caller passed no ContractContext (fail closed)."""


_RUN_ID: Optional[str] = None
_LAST_WRITER = "scraper"
_STATS: Dict[Any, Dict[str, int]] = {}
_SOURCE_FACTS: Dict[Any, Dict[str, Any]] = {}


def set_run_id(run_id: str) -> None:
    """The quarantine run id of every copy made from now on (default `<writer>-<YYYYMMDD>`)."""
    global _RUN_ID
    _RUN_ID = str(run_id) if run_id else None


def current_run_id() -> str:
    """set_run_id() > env QUARANTINE_RUN_ID (e.g. 'trial-20261210': quarantine.retention_days keeps a trial-* run's copies
    90 days) > `<writer>-<YYYYMMDD>`."""
    return (_RUN_ID or (os.environ.get("QUARANTINE_RUN_ID") or "").strip()
            or f"{_LAST_WRITER}-{date.today().strftime('%Y%m%d')}")


def _run_id_for(ctx) -> str:
    global _LAST_WRITER
    w = getattr(ctx, "writer", None)
    if w:
        _LAST_WRITER = w
    return current_run_id()


def contract_stats() -> Dict[Any, Dict[str, int]]:
    """{source_id: {reason_code: n}} of every rejection this process counted."""
    return {sid: dict(codes) for sid, codes in _STATS.items()}


def reset_contract_stats() -> None:
    _STATS.clear()


def reset_source_facts_cache() -> None:
    _SOURCE_FACTS.clear()


def _count(source_id: Any, code: str) -> None:
    bucket = _STATS.setdefault(source_id, {})
    bucket[code] = bucket.get(code, 0) + 1


def _log_rejection(ctx, source_id: Any, label: str, table: str, field: Optional[str], code: str, detail: str = "") -> None:
    _count(source_id, code)
    logger.info(f"contract {getattr(ctx, 'writer', '?')} src={source_id} {label} {table}"
                f"{'.' + field if field else ''}: {code}" + (f" ({detail})" if detail else ""))


def _contract_env_active() -> bool:
    """True when DATA_CONTRACT_SOURCES is set at all. Unset = the contract is off for every source, so the OFF paths
    never pay for a lookup of the row's source."""
    return bool((os.environ.get(data_contract.ENV_SWITCH) or "").strip())


def _read_conference(conference_id: int, columns: str = "*") -> Optional[Dict[str, Any]]:
    rows = supabase.table("conferences").select(columns).eq("id", conference_id).limit(1).execute().data or []
    return dict(rows[0]) if rows else None


def _source_id_of(conference_id: int, *hints) -> Any:
    """Source of a stored conference: from the first hint dict that carries source_id, else one tiny read."""
    for h in hints:
        if isinstance(h, dict) and h.get("source_id") is not None:
            return h["source_id"]
    row = _read_conference(conference_id, "id,source_id")
    return row.get("source_id") if row else None


def _contract_on_for(conference_id: Optional[int], *hints, ctx=None) -> tuple:
    """(on, source_id): is the contract ON for this row's source. No lookup at all while the env switch is unset."""
    if not _contract_env_active():
        return False, None
    sid = None
    for h in hints:
        if isinstance(h, dict) and h.get("source_id") is not None:
            sid = h["source_id"]
            break
    if sid is None and ctx is not None and getattr(ctx, "source_id", None) is not None:
        sid = ctx.source_id
    if sid is None and conference_id is not None:
        sid = _source_id_of(conference_id)
    return bool(data_contract.contract_on(sid)), sid


def _need_ctx(ctx, what: str, source_id: Any):
    if ctx is None:
        raise ContractRequired(f"{what}: the data contract is ON for source {source_id} and no ContractContext was passed")
    if not isinstance(ctx, data_contract.ContractContext):
        raise ContractRequired(f"{what}: ctx must be a data_contract.ContractContext, got {type(ctx).__name__}")
    return ctx


_FIELD_POLICIES: Dict[Any, Dict[str, str]] = {}


def source_field_policy(source_id: Any) -> Dict[str, str]:
    """The FIELD_POLICY of the source's registered extractor ({} when it has none). Cached per process. An import failure
    propagates: a tool must not write a policy-bound source (Resus pricing) without its policy."""
    try:
        key = int(source_id)
    except (TypeError, ValueError):
        return {}
    if key not in _FIELD_POLICIES:
        from extractors import EXTRACTOR_REGISTRY      # lazy: the extractor package is heavy and imports this module
        cls = EXTRACTOR_REGISTRY.get(key)
        _FIELD_POLICIES[key] = dict(getattr(cls, "FIELD_POLICY", None) or {}) if cls is not None else {}
    return dict(_FIELD_POLICIES[key])


def tool_context(name: str, source_id: Any = None, **kw) -> "data_contract.ContractContext":
    """A ContractContext for a repair / audit script (writer 'tool:<name>'): no page corpus, so a value that needs evidence
    cannot be written by it; NULLing never needs any. Carries the source's FIELD_POLICY (LOW c) unless the caller passes
    one: a tool is bound by Resus's "no candidate fee" exactly as the scraper is."""
    if "field_policy" not in kw and source_id is not None:
        kw["field_policy"] = source_field_policy(source_id)
    return data_contract.ContractContext(source_id=source_id, writer=f"tool:{name}", **kw)


# The abstract columns have ONE writer since Dec 2026: abstract_nightly.py, through write_abstract_fields() below. Whatever a
# source's own reader or the remediator says about abstracts is dropped here. Exempt: community entries (what the contributor
# typed) and owner tools (ctx writer 'tool:...').
ABSTRACT_FIELDS = ("abstract_open", "abstract_deadline", "abstract_deadline_note", "abstract_opens", "abstract_opens_text")
_ABSTRACT_COLUMNS = ABSTRACT_FIELDS + ("abstract_evidence_url", "abstract_evidence_identity")
COMMUNITY_SOURCE = 1000


def _abstracts_reserved(ctx, *hints, conference_id: Optional[int] = None) -> bool:
    """True when this writer may not touch the abstract columns of this row."""
    if str(getattr(ctx, "writer", "") or "").startswith("tool:"):
        return False
    sid = next((h["source_id"] for h in hints if isinstance(h, dict) and h.get("source_id") is not None), getattr(ctx, "source_id", None))
    if sid is None and conference_id is not None:
        sid = _source_id_of(conference_id)
    return str(sid) != str(COMMUNITY_SOURCE)


def _drop_abstracts(data: Dict[str, Any], ctx, *hints, conference_id: Optional[int] = None) -> None:
    if any(k in data for k in _ABSTRACT_COLUMNS) and _abstracts_reserved(ctx, data, *hints, conference_id=conference_id):
        for k in _ABSTRACT_COLUMNS:
            data.pop(k, None)


def write_abstract_fields(conference_id: int, new: Dict[str, Any], expected: Dict[str, Any], *, line: str = "", url: str = "",
                          opens_line: str = "", opens_url: str = "") -> bool:
    """THE writer of an event's abstract status / dates / note (abstract_nightly.py): the columns `new` names. `expected`: them as read;
    the row is written only while they still hold. Every stored value that is replaced or emptied is copied to data_quarantine
    first (no copy -> no write). True only if the write landed."""
    fields = [k for k in ABSTRACT_FIELDS if k in new]
    new = {k: new[k] or None for k in fields}
    if "abstract_open" in new:
        new["abstract_open"] = bool(new["abstract_open"])
    ex = _read_conference(conference_id)
    if ex is None or ex.get("archived"):
        return False
    old = {k: ex.get(k) for k in fields}
    if any((old[k] or None) != (expected.get(k) or None) for k in fields):
        return False                                   # somebody changed it since it was read
    changed = [k for k in fields if (old[k] or None) != (new[k] or None)]
    if not changed:
        return False
    sid = ex.get("source_id")
    ctx = data_contract.ContractContext(source_id=sid, writer="abstract_reader")
    quarantine.require(supabase)
    copies = [_qrow(ctx, sid, "conferences", "replaced" if new[k] not in (None, "") else "nulled", row_id=conference_id,
                    conference_id=conference_id, field=k, old=old[k], new={"proposed": new[k], "written": new[k]})
              for k in changed if old[k] not in (None, "")]
    quarantine.record(supabase, copies)
    evidence = dict(ex.get("field_evidence") or {})
    row = {**new, "field_evidence": evidence, "updated_at": datetime.utcnow().isoformat()}
    for k, ln, u in (("abstract_deadline", line, url), ("abstract_opens", opens_line, opens_url)):
        if k in new:
            evidence.pop(k, None)
            if new[k]:
                evidence[k] = {"text": (ln or "")[:300], "url": u, "identity": "strong", "method": "abstract_reader", "at": london_today()}
    if "abstract_deadline" in new:
        row.update(abstract_evidence_url=url or None, abstract_evidence_identity=None)
    row.pop("description", None)
    return bool(_apply_cas(supabase.table("conferences").update(row).eq("id", conference_id), old).execute().data)


def _apply_cas(q, expected: Optional[Dict[str, Any]]):
    """Condition a query on the values that were read (None -> IS NULL; a bool is sent as PostgREST text)."""
    for col, v in (expected or {}).items():
        if v is None:
            q = q.is_(col, "null")
        else:
            q = q.eq(col, str(v).lower() if isinstance(v, bool) else v)
    return q


def _qrow(ctx, source_id, table, reason, *, row_id=None, conference_id=None, field=None, old=None, new=None) -> Dict[str, Any]:
    return quarantine.make_row(run_id=_run_id_for(ctx), source_id=source_id, table_name=table, reason_code=reason,
                               writer=getattr(ctx, "writer", None), row_id=row_id, conference_id=conference_id,
                               field=field, old_value=old, new_value=new)


_NO_COPY_COLUMNS = frozenset(data_contract._BOOKKEEPING) | {"description", "id", "created_at", "field_evidence"}


def _conference_quarantine_rows(ctx, source_id, conference_id, existing, verdict,
                                only_fields: Optional[Set[str]] = None) -> List[Dict[str, Any]]:
    """One copy per contract rejection of a conference verdict: the stored value (old), what the writer tried (proposed)
    and what the contract stored (written; the stored value itself when the field was dropped from the patch).
    `only_fields` (remediator_patch, H3): copy only the rejections / replacements of these fields - the rest of the
    verdict is never written by that call, so it removed nothing."""
    old_row = existing or {}
    out = []
    for r in verdict.rejections:
        if only_fields is not None and r.field not in only_fields:
            continue
        old = old_row.get(r.field)
        written = verdict.row[r.field] if r.field in verdict.row else old
        out.append(_qrow(ctx, source_id, "conferences", r.reason_code, row_id=conference_id, conference_id=conference_id,
                         field=r.field, old=old, new={"proposed": r.new_value, "written": written}))
    if verdict.reject_row and verdict.reject_reason:
        out.append(_qrow(ctx, source_id, "conferences", verdict.reject_reason, row_id=conference_id,
                         conference_id=conference_id, field=None, old=None,
                         new={"proposed_row": {k: v for k, v in (verdict.row or {}).items()}}))
    elif existing is not None:
        # "Nothing is lost": a stored value the write REPLACES or NULLS (not a contract refusal) is copied too. Bookkeeping
        # columns and the description (never written here) are exempt.
        seen = {r.field for r in verdict.rejections}
        for f, new in verdict.row.items():
            old = old_row.get(f)
            if f in seen or f in _NO_COPY_COLUMNS or old in (None, "") or old == new:
                continue
            if only_fields is not None and f not in only_fields:
                continue
            out.append(_qrow(ctx, source_id, "conferences", "nulled" if new in (None, "") else "replaced", row_id=conference_id,
                             conference_id=conference_id, field=f, old=old, new={"proposed": new, "written": new}))
    return out


def _merge_field_evidence(existing: Optional[Dict[str, Any]], verdict) -> Optional[Dict[str, Any]]:
    """The field_evidence JSON to store, or None when it does not change. Evidence of this write is merged in; the entry
    of an evidence field whose value was nulled or changed WITHOUT new evidence is dropped (it would describe a value that
    is no longer stored)."""
    cur = dict((existing or {}).get("field_evidence") or {})
    new = dict(cur)
    for f in data_contract.EVIDENCE_FIELDS:
        if f in verdict.row and f not in verdict.evidence:
            if verdict.row[f] in (None, "") or verdict.row[f] != (existing or {}).get(f):
                new.pop(f, None)
    new.update(verdict.evidence)
    return new if new != cur else None


def _note_conference_rejections(ctx, source_id, label, verdict, only_fields: Optional[Set[str]] = None) -> None:
    for r in verdict.rejections:
        if only_fields is not None and r.field not in only_fields:
            continue
        _log_rejection(ctx, source_id, label, "conferences", r.field, r.reason_code, r.detail)
    if verdict.reject_row:
        _log_rejection(ctx, source_id, label, "conferences", None, verdict.reject_reason or "reject_row")


def _judge_conference(patch: Dict[str, Any], existing: Optional[Dict[str, Any]], ctx, source_id, label: str,
                      conference_id: Optional[int], only_fields: Optional[Set[str]] = None,
                      defer: Optional[List[Dict[str, Any]]] = None):
    """check_conference + log/count + quarantine of every rejection, BEFORE any write. Returns (verdict, quarantine ids).
    `only_fields`: log / copy only those fields (remediator_patch writes nothing else).
    `defer` (RD4 brake session): the copies of STORED values this write changes are appended there instead of being recorded
    now - they are recorded right before the staged write lands, or become the held entries; every other copy (a refused
    proposal, a stored value that stays) is recorded now as before."""
    verdict = data_contract.check_conference(patch, existing, ctx)
    if _abstracts_reserved(ctx, existing, patch):       # judged by abstract_nightly.py, not by tonight's page corpus
        for k in _ABSTRACT_COLUMNS:
            verdict.row.pop(k, None)
            verdict.evidence.pop(k, None)
        verdict.rejections[:] = [r for r in verdict.rejections if r.field not in _ABSTRACT_COLUMNS]
        verdict.flags[:] = [r for r in verdict.flags if r.field not in _ABSTRACT_COLUMNS]
    _note_conference_rejections(ctx, source_id, label, verdict, only_fields)
    rows = _conference_quarantine_rows(ctx, source_id, conference_id, existing, verdict, only_fields)
    if defer is not None:
        change, rows = _change_copy_split(rows)
        defer.extend(change)
    ids = quarantine.record(supabase, rows)
    return verdict, ids


_DESC_QUALITY_COLUMN: Dict[str, bool] = {}
NO_DESCRIPTION_YET = "empty"    # description_quality of a row the scraper just inserted: nothing is published until the writer makes a text


def _description_quality_column_exists() -> bool:
    """True when conferences.description_quality exists (migration 20261205000006 applied); probed once
    per process. Until then the scraper simply does not write the code."""
    if "conferences" in _DESC_QUALITY_COLUMN:
        return _DESC_QUALITY_COLUMN["conferences"]
    try:
        supabase.table("conferences").select("description_quality").limit(1).execute()
        _DESC_QUALITY_COLUMN["conferences"] = True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        if any(m in text for m in ("42703", "PGRST204", "does not exist")):
            _DESC_QUALITY_COLUMN["conferences"] = False
            logger.warning("conferences.description_quality column not found; the code will not be written this run")
        else:
            logger.warning(f"description_quality probe failed ({type(e).__name__}); skipping the code this call")
            return False
    return _DESC_QUALITY_COLUMN["conferences"]


_ORGANISER_COLUMN: Dict[str, bool] = {}


def _organiser_column_exists() -> bool:
    """True when conferences.organiser_name exists (migration 20261208000000 applied); probed once per process."""
    if "conferences" in _ORGANISER_COLUMN:
        return _ORGANISER_COLUMN["conferences"]
    try:
        supabase.table("conferences").select("organiser_name").limit(1).execute()
        _ORGANISER_COLUMN["conferences"] = True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        if any(m in text for m in ("42703", "PGRST204", "does not exist")):
            _ORGANISER_COLUMN["conferences"] = False
            logger.warning("conferences.organiser_name column not found; the organiser will not be written this run")
        else:
            logger.warning(f"organiser_name probe failed ({type(e).__name__}); skipping the organiser this call")
            return False
    return _ORGANISER_COLUMN["conferences"]


def _guard_organiser_name(data: Dict[str, Any]) -> None:
    """`organiser_name` is a plain new column an extractor may emit (BSGE 2705 -> RCOG). It is written only when it has
    a value (a read that names no organiser never changes the row, contract on or off) and only once the column exists
    (until the data-accuracy migration lands a source that emits it must not break its own insert). Mutates `data`."""
    if "organiser_name" not in data:
        return
    v = data["organiser_name"]
    if not (isinstance(v, str) and v.strip()) or not _organiser_column_exists():
        data.pop("organiser_name", None)
    else:
        data["organiser_name"] = v.strip()


_SOCIETY_BY_SOURCE: Dict[Any, Optional[str]] = {}


def _society_for(source_id: Any) -> Optional[str]:
    """The source's society code (its own organiser for the other_event check); cached, None on any failure."""
    if source_id is None:
        return None
    if source_id not in _SOCIETY_BY_SOURCE:
        try:
            rows = supabase.table("scraper_sources").select("society").eq("id", source_id).limit(1).execute().data
            _SOCIETY_BY_SOURCE[source_id] = (rows[0].get("society") if rows else None)
        except Exception:  # noqa: BLE001
            return None
    return _SOCIETY_BY_SOURCE[source_id]


def _source_text_of(desc: Any, label: str) -> Optional[str]:
    """The extractor's description as SOURCE TEXT, or None.

    Only the description writer (description_backup.write_with_backup) publishes conferences.description (owner update 3,
    2026-12-06; test_description_single_writer.py): insert_conference / update_conference pop the description key out of the
    payload, so the scraper never sends it to the conferences table. What the extractor found is input to the writer, stored
    with description_store.save_source_text. Site-wide marketing / chrome text (description_boilerplate) is not an event intro
    and is not kept as input either."""
    if not isinstance(desc, str) or not desc.strip():
        return None
    if description_boilerplate.is_boilerplate(desc):
        logger.info(f"description {label}: boilerplate not kept as source text ({desc[:80]!r})")
        return None
    return desc


def _store_source_text(conference_id: int, text: Optional[str]) -> None:
    """Save the extractor's text as the event's source text. Never raises: the scrape must not fail over it."""
    if not text:
        return
    try:
        import description_store
        description_store.save_source_text(supabase, conference_id, text, "extractor")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"source text not stored for id={conference_id} ({type(e).__name__}: {e})")


def insert_conference(data: Dict[str, Any], ctx=None) -> Optional[int]:
    """Insert a new conference record. Returns the new ID.

    The row is inserted WITHOUT a description (coded 'empty', so the writer / nightly fill picks it up); the extracted text is
    saved as source text for the writer once the id exists. `data` loses its description key (it describes the stored row).

    Contract ON for data['source_id']: `ctx` is required (ContractRequired otherwise); the row is judged by
    data_contract.check_conference; the verdict row is what is stored; rejected values are copied to data_quarantine first.
    Returns None when the contract rejects the whole row (logged + counted). OFF: `ctx` is ignored, behaviour as before."""
    label = f"new {str(data.get('conference_name', ''))[:40]!r}"
    _drop_abstracts(data, ctx)
    on, source_id = _contract_on_for(None, data, ctx=ctx)
    data.pop("_desc_blanked", None)
    _guard_organiser_name(data)
    source_text = _source_text_of(data.pop("description", None), label)     # never sent to the table
    _drop_venue_address_if_missing(data)
    try:
        data.update(_normalise_location(data, "conferences", label))
    except Exception as e:  # noqa: BLE001 - never lose a scrape over the normaliser
        logger.warning(f"location normaliser failed on insert ({type(e).__name__}); row written as extracted")
    if _description_quality_column_exists():
        data["description_quality"] = NO_DESCRIPTION_YET
    if not on:
        response = supabase.table("conferences").insert(data).execute()
        conference_id = response.data[0]["id"]
        _brake_note_insert(conference_id)
        _store_source_text(conference_id, source_text)
        return conference_id
    # ---- contract ON
    ctx = _need_ctx(ctx, f"insert_conference {label}", source_id)
    quarantine.require(supabase)
    verdict, q_ids = _judge_conference(data, None, ctx, source_id, label, None)
    if verdict.reject_row:
        return None
    row = dict(verdict.row)
    _place_companions_follow(row, data, None, label)
    _country_follows_city(row, None, ctx, source_id, None, label)
    if verdict.evidence:
        row["field_evidence"] = _merge_field_evidence(None, verdict) or dict(verdict.evidence)
    response = supabase.table("conferences").insert(row).execute()
    conference_id = response.data[0]["id"]
    _brake_note_insert(conference_id)
    quarantine.attach(supabase, q_ids, conference_id=conference_id, row_id=conference_id)
    _store_source_text(conference_id, source_text)
    return conference_id


# OR-FW3: the place / format columns a cleaner (the location normaliser) may empty. Its None over a STORED value is a refusal
# of the NEW value (ESMO #1683: a Kontent dict proposed as venue -> venue_dict_string -> None), never proof the stored one
# is wrong: the stored value stays; a stored value only goes under a data_contract.SPECIFIC_RULE_CODES rule.
_CLEANED_KEYS = ("venue_name", "city", "event_format")


def _normaliser_refusals(data: Dict[str, Any], raw: Dict[str, Any], existing: Dict[str, Any], ctx, source_id: Any,
                         conference_id: int, label: str) -> List[tuple]:
    """OR-FW3 (update path, contract ON): every _CLEANED_KEYS column the normaliser emptied while a value is stored is taken
    out of `data` (the stored value stays and the contract judges IT - its own specific rules may still null it, under their
    code). A refused PROPOSAL (a non-empty value the writer sent) is logged / counted NORMALISER_REFUSED and copied to
    data_quarantine (old = the stored value, proposed = the refused one, written = the stored one). When a key goes, the
    companions (region / country) are normalised again from what stays. Returns the (field, stored, detail) flags."""
    gone = [k for k in _CLEANED_KEYS
            if k in data and data[k] in (None, "") and existing.get(k) not in (None, "")]
    if not gone:
        return []
    flags, copies = [], []
    for k in gone:
        data.pop(k)
        proposed = raw.get(k)
        if proposed not in (None, ""):
            detail = f"the location normaliser refused the proposed {k} {str(proposed)[:80]!r}; stored value kept"
            _log_rejection(ctx, source_id, label, "conferences", k, data_contract.NORMALISER_REFUSED, detail)
            copies.append(_qrow(ctx, source_id, "conferences", data_contract.NORMALISER_REFUSED, row_id=conference_id,
                                conference_id=conference_id, field=k, old=existing.get(k),
                                new={"proposed": proposed, "written": existing.get(k)}))
        else:
            detail = f"the location normaliser would empty the stored {k}; no specific rule - kept"
        flags.append((k, existing.get(k), detail))
    quarantine.record(supabase, copies)                     # the copy BEFORE any write (fail closed)
    try:
        again = _normalise_location({c: v for c, v in data.items() if c in _LOCATION_KEYS}, "conferences", label,
                                    base=existing)
        data.update({c: v for c, v in again.items() if c in ("region", "country")})
    except Exception as e:  # noqa: BLE001
        logger.warning(f"location normaliser failed on the second pass {label} ({type(e).__name__}: {e})")
    return flags


def _place_companions_follow(row: Dict[str, Any], proposed: Dict[str, Any], existing: Optional[Dict[str, Any]],
                             label: str) -> None:
    """OR-TA / OR-FW1 (N2): region / country follow the place that is actually STORED. The normaliser derived them from the
    proposed venue / city before the contract ran; when the contract then refused or removed that place (a city derived from
    sessions without evidence, a multi-city parent, a footer address), they are re-derived from the final row - a region never
    lands without its city."""
    base = existing or {}
    landed = lambda k: row[k] if k in row else base.get(k)                  # noqa: E731
    moved = any(k in proposed and proposed[k] not in (None, "") and landed(k) != proposed[k] for k in ("city", "venue_name"))
    gone = any(k in row and row[k] in (None, "") and base.get(k) not in (None, "") for k in ("city", "venue_name"))
    if not (moved or gone):
        return
    try:
        merged = {**base, **row}
        # RD2 rule E (ISUOG #2531): `country` is part of the probe, so the result ALWAYS replaces the country the first pass
        # derived from the refused place (Leuven -> Belgium beside the stored London); the stored country is the prior
        probe = {"city": merged.get("city"), "venue_name": merged.get("venue_name"), "region": None}
        if "country" in base or "country" in row:
            probe["country"] = base.get("country")
        loc = _normalise_location(probe, "conferences", label, base=base)
        row.update({c: loc[c] for c in ("region", "country") if c in loc})
    except Exception as e:  # noqa: BLE001
        logger.warning(f"location normaliser failed after the contract on {label} ({type(e).__name__}: {e})")


def _country_follows_city(row: Dict[str, Any], existing: Optional[Dict[str, Any]], ctx, source_id: Any,
                          conference_id: Optional[int], label: str) -> List[tuple]:
    """RD2 rule E (owner 2026-12-11): the normaliser never stores a country that contradicts the city that lands (ISUOG #2531:
    city London, region London, country Belgium). A contradicting NEW country is refused - the stored country stays when it
    agrees with the city (else it stays unchanged, flagged; with nothing stored the city's own country is written), the
    refused proposal is copied (LOCATION_COUNTRY_CONFLICT).
    A stored contradiction that this write does not touch is only flagged. Returns the (field, stored, detail) flags."""
    base = existing or {}
    city = row["city"] if "city" in row else base.get("city")
    if "country" not in row and "country" not in base:
        return []
    country = row["country"] if "country" in row else base.get("country")
    try:
        want = location.country_contradicts_city(city, country)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"country/city check failed on {label} ({type(e).__name__}: {e})")
        return []
    if not want:
        return []
    stored = base.get("country")
    detail = f"country {str(country)[:40]!r} contradicts the city {str(city)[:40]!r} ({want})"
    if "country" in row and row["country"] != stored:
        if stored in (None, ""):
            row["country"] = want                   # nothing stored: the city's own country (the normaliser's "city wins")
        else:
            row.pop("country")
        _log_rejection(ctx, source_id, label, "conferences", "country", data_contract.LOCATION_COUNTRY_CONFLICT, detail)
        if existing is not None:
            quarantine.record(supabase, [_qrow(ctx, source_id, "conferences", data_contract.LOCATION_COUNTRY_CONFLICT,
                                               row_id=conference_id, conference_id=conference_id, field="country",
                                               old=stored, new={"proposed": country, "written": row.get("country", stored)})])
        if stored not in (None, "") and location.country_contradicts_city(city, stored):
            return [("country", stored, f"{data_contract.LOCATION_COUNTRY_CONFLICT}: stored {stored!r} contradicts the city "
                                        f"{str(city)[:40]!r} ({want}); kept unchanged")]
        return []
    if stored not in (None, ""):
        return [("country", stored, f"{data_contract.LOCATION_COUNTRY_CONFLICT}: {detail}; kept unchanged")]
    return []


def _normaliser_change_copies(ctx, source_id: Any, conference_id: int, existing: Dict[str, Any], row: Dict[str, Any],
                              already: Iterable[str] = ()) -> List[Dict[str, Any]]:
    """RD2 rule E: one holding-table copy (LOCATION_NORMALISED) per STORED region / country this write replaces or empties -
    they are bookkeeping columns for the contract, so without this the change had no recorded reason. `already`: fields
    another copy of this write covers."""
    out = []
    for c in ("region", "country"):
        if c not in row or c in already:
            continue
        old, new = existing.get(c), row[c]
        if old in (None, "") or (new or None) == (old or None):
            continue
        out.append(_qrow(ctx, source_id, "conferences", data_contract.LOCATION_NORMALISED, row_id=conference_id,
                         conference_id=conference_id, field=c, old=old,
                         new={"proposed": new, "written": new, "rule": "location normaliser (city / venue / postcode)"}))
    return out


def _specialty_unchanged(stored: Any, new: Any) -> bool:
    return stored in (None, "") or not str(stored).strip() or (new is not None and str(new).strip() == str(stored).strip())


def _specialty_fill_only_off(conference_id: int, data: Dict[str, Any], existing: Optional[Dict[str, Any]] = None,
                             expected: Optional[Dict[str, Any]] = None, what: str = "update") -> None:
    """RD2 rule A on the contract-OFF paths (the contract's own rule, data_contract._specialty_fill_only, covers every ON
    write with a holding-table copy): a change of a stored non-empty specialty is dropped from `data` (logged). The stored
    value comes from `expected` / `existing`, else one read; an unreadable row drops the change (fail closed). Owner restores
    (restore_conference_values) never come here."""
    if "specialty" not in data:
        return
    if expected and "specialty" in expected:
        stored = expected.get("specialty")
    elif existing is not None and "specialty" in existing:
        stored = existing.get("specialty")
    else:
        try:
            stored = (_read_conference(conference_id, "id,specialty") or {}).get("specialty")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{what} id={conference_id}: specialty not readable ({type(e).__name__}); change dropped")
            data.pop("specialty", None)
            return
    if not _specialty_unchanged(stored, data.get("specialty")):
        logger.info(f"{what} id={conference_id}: {data_contract.SPECIALTY_FILL_ONLY}: stored {str(stored)[:40]!r} kept, "
                    f"{str(data.get('specialty'))[:40]!r} refused")
        data.pop("specialty", None)


def _owner_change_refused(conference_id: int, data: Dict[str, Any], existing: Optional[Dict[str, Any]], what: str) -> bool:
    """OR-FW10 safety net (owner rule 2026-12-11): a stored row belongs to its stored source_id. A change set that names a
    DIFFERENT source_id for an existing row writes nothing for that row (WARNING; returns True) whatever the caller - a
    scrape of source 126 once rewrote two ERS (60) rows. The same source_id is dropped from the change set (not a change);
    a row with no owner yet (source_id NULL) may still be given one. Runs before the contract switch is read."""
    if "source_id" not in data:
        return False
    new = data.get("source_id")
    stored = _source_id_of(conference_id, existing)
    if stored is None:
        return False
    if new is not None and str(new) == str(stored):
        data.pop("source_id", None)
        return False
    logger.warning(f"{what} id={conference_id}: row belongs to source {stored}; a write naming source {new} "
                   f"is refused (nothing written for this row)")
    return True


def update_conference(conference_id: int, data: Dict[str, Any], ctx=None, existing: Optional[Dict[str, Any]] = None,
                      confirmed: Optional[Iterable[str]] = None) -> None:
    """Update an existing conference record with changed fields.

    A `description` in the change set is never written to the table: it is saved as source text (see _source_text_of); a
    change set that held nothing else writes nothing.

    Location columns: when the change set touches the place, the stored place columns are read once
    and the merged row goes through location.normalise (Level-2 rule: the normaliser sees stored + new
    values; it writes a location column only when the key is in `data` or its value changes).

    Contract ON for the row's source: `ctx` is required; the stored row (`existing`, else read) is merged with the change
    set and judged by data_contract.check_conference; every rejected / replaced value is copied to data_quarantine first;
    the verdict row (with the recomputed classification) and the merged field_evidence are written. A refused row writes
    nothing. OFF: `ctx` / `existing` are ignored, behaviour as before.
    `confirmed` (OR-FW1 N1, contract ON only): columns tonight's read returned with their stored value (not in `data`, which
    holds changes only) - their kept-unconfirmed flags are cleared unless this write flags them again."""
    if _owner_change_refused(conference_id, data, existing, "update_conference"):
        return
    _drop_abstracts(data, ctx, existing, conference_id=conference_id)
    on, source_id = _contract_on_for(conference_id, existing, data, ctx=ctx)
    data.pop("_desc_blanked", None)
    _drop_venue_address_if_missing(data)
    had_changes = bool(data)
    _guard_organiser_name(data)
    if had_changes and not data:
        return                          # the change set held only an empty / not-yet-storable organiser_name
    if "description" in data:                                                # never sent to the table
        _store_source_text(conference_id, _source_text_of(data.pop("description"), f"id={conference_id}"))
        if not data:
            return                      # nothing but the description changed: no row write, no updated_at bump
    if on:
        _update_conference_contract(conference_id, data, ctx, existing, source_id, confirmed)
        return
    had = "specialty" in data
    _specialty_fill_only_off(conference_id, data, existing, what="update_conference")
    if had and not data:
        return
    if any(k in data for k in _LOCATION_KEYS):
        try:
            cols = "city,region,venue_name,event_format,conference_name"
            if _country_column_exists("conferences"):
                cols += ",country"
            rows = supabase.table("conferences").select(cols).eq("id", conference_id).limit(1).execute().data
            if rows:
                data.update(_normalise_location(data, "conferences", f"id={conference_id}", base=rows[0]))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"location normaliser failed on update id={conference_id} ({type(e).__name__}: {e}); written as extracted")
    data["updated_at"] = datetime.utcnow().isoformat()
    bs = _brake_session_for(conference_id, ctx)
    if bs is not None:
        ex = existing if existing is not None else (_read_conference(conference_id) or {})
        if _brake_stage_conference(bs, conference_id, source_id if source_id is not None else ex.get("source_id"), data, ex, []):
            return                                      # RD4: staged; brake_end() writes or holds it
    supabase.table("conferences").update(data).eq("id", conference_id).execute()


_TIME_COLUMNS = ("start_time", "end_time")


def _norm_time(v: Any) -> Optional[str]:
    """'09:00', '09:00:00', '9:00' -> '09:00' (seconds dropped only when zero); anything else as text."""
    if v in (None, ""):
        return None
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*", str(v))
    if not m:
        return str(v)
    hh, mm, ss = int(m.group(1)), m.group(2), m.group(3)
    return f"{hh:02d}:{mm}" + (f":{ss}" if ss and ss != "00" else "")


def _update_conference_contract(conference_id: int, data: Dict[str, Any], ctx, existing: Optional[Dict[str, Any]],
                                source_id: Any, confirmed: Optional[Iterable[str]] = None) -> None:
    label = f"id={conference_id}"
    data.pop("description", None)            # never reaches the table (update_conference already took it out as source text)
    ctx = _need_ctx(ctx, f"update_conference {label}", source_id)
    quarantine.require(supabase)
    existing = existing if existing is not None else _read_conference(conference_id)
    if existing is None:
        logger.warning(f"update_conference {label}: row not found; nothing written")
        return
    for k in _TIME_COLUMNS:
        # FW5 (LOW a): "09:00" read tonight is the stored "09:00:00" - no write, no nightly `replaced` copy
        if k in data and data[k] not in (None, "") and _norm_time(data[k]) == _norm_time(existing.get(k)):
            data.pop(k)
    # OR-TA null guard (owner rule 2026-12-10): an extractor None / "" over a stored value is not proof the value is gone. The
    # key is taken out BEFORE the normaliser and the contract, so both judge the stored value; it is nulled only when a
    # specific rule (data_contract.SPECIFIC_RULE_CODES: multi-city course parent, local-centres carry-in, online with a venue,
    # footer address ...) nulls it in this write - and the quarantine copy then names that rule, not the generic 'nulled'.
    # Otherwise the stored value stays, flagged stored_value_kept_unconfirmed ("extractor returned no value").
    pending = {k: existing.get(k) for k, v in data.items()
               if v in (None, "") and existing.get(k) not in (None, "") and k not in data_contract._BOOKKEEPING
               and k not in data_contract.NULL_GUARD_EXEMPT}
    for k in pending:
        data.pop(k)
    raw = dict(data)
    if any(k in data for k in _LOCATION_KEYS):
        try:
            data.update(_normalise_location(data, "conferences", label, base=existing))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"location normaliser failed on update {label} ({type(e).__name__}: {e}); judged as extracted")
    extra = _normaliser_refusals(data, raw, existing, ctx, source_id, conference_id, label)
    bs = _brake_session_for(conference_id, ctx)
    deferred: Optional[List[Dict[str, Any]]] = [] if bs is not None else None
    verdict, _ids = _judge_conference(data, existing, ctx, source_id, label, conference_id, defer=deferred)
    if verdict.reject_row:
        return
    row = dict(verdict.row)
    for k, stored in pending.items():
        if k in row and row[k] in (None, "") and any(r.field == k and r.reason_code in data_contract.SPECIFIC_RULE_CODES
                                                     for r in verdict.rejections):
            continue                                   # a specific rule removed it (its code is on the quarantine copy)
        if k == "event_format" and row.get(k) in data_contract.EVENT_FORMATS and row.get(k) != stored:
            continue                                   # RD2 rule F: the contract itself SET the format ('hybrid'), not a None
        row.pop(k, None)
        extra.append((k, stored, "extractor returned no value"))
    _place_companions_follow(row, data, existing, label)
    extra += _country_follows_city(row, existing, ctx, source_id, conference_id, label)
    ncopies = _normaliser_change_copies(ctx, source_id, conference_id, existing, row,
                                        already={r.field for r in verdict.rejections})
    if deferred is not None:
        deferred.extend(ncopies)
    else:
        quarantine.record(supabase, ncopies)
    _conference_flags_after_judge(ctx, source_id, conference_id, existing, verdict, extra, confirmed=confirmed)
    fe = _merge_field_evidence(existing, verdict)
    if fe is not None:
        row["field_evidence"] = fe
    if not row:
        quarantine.record(supabase, deferred or [])
        return
    row["updated_at"] = datetime.utcnow().isoformat()
    if bs is not None and _brake_stage_conference(bs, conference_id, source_id, row, existing, deferred or []):
        return                                          # RD4: staged; brake_end() writes or holds it
    quarantine.record(supabase, deferred or [])         # the copies BEFORE the write (fail closed)
    supabase.table("conferences").update(row).eq("id", conference_id).execute()


PROVENANCE_IDENTITIES = ("own_page", "strong")


def tiers_have_provenance(tiers: List[Dict[str, Any]]) -> bool:
    """True when EVERY tier carries an evidence_url and an evidence_identity in
    PROVENANCE_IDENTITIES (the write boundary rule; mirrors the RPCs' provenance_rejected)."""
    return all(
        t.get("evidence_url") and t.get("evidence_identity") in PROVENANCE_IDENTITIES
        for t in tiers
    )


_CENTRE_CHARGE_TEXT_KEYS = ("tier_label", "notes", "evidence", "evidence_text", "evidence_snippet", "description")


def _is_centre_charge_tier(tier: Dict[str, Any]) -> bool:
    """True when any text of the tier (label / notes / evidence) is an RCUK-style per-candidate
    charge to centres or says course fees are set locally (centre_charge.is_centre_charge_text)."""
    return any(isinstance(tier.get(k), str) and centre_charge.is_centre_charge_text(tier[k])
               for k in _CENTRE_CHARGE_TEXT_KEYS)


def insert_pricing_tiers(conference_id: int, tiers: List[Dict[str, Any]], ctx=None,
                         conf: Optional[Dict[str, Any]] = None) -> None:
    """Insert pricing tier rows for a conference.

    Each tier may carry a `session_id` (UUID string) to scope it to one
    course_sessions row. Pass it through if present; conference-flat tiers
    leave it null.

    PROVENANCE: every tier must carry `evidence_url` + `evidence_identity`
    (own_page | strong). A batch with any tier lacking them is dropped whole
    (logged `provenance_rejected`, no write). Rows are stamped written_by='scraper'.

    CENTRE CHARGE: a tier whose label/notes/evidence text is a charge to training centres
    (not a candidate fee) is dropped here, whatever path produced it (logged: id + count).

    Contract ON for the conference's source (`conf` = the stored row, else read): `ctx` is required; data_contract.check_tiers
    judges the batch per tier (ticket price only, evidence next to its label, grid alignment ...), each refused tier is copied to
    data_quarantine first, and the kept tiers are stored with their `evidence_text`. OFF: `ctx` / `conf` are ignored."""
    on, source_id = _contract_on_for(conference_id, conf, ctx=ctx)
    if on:
        _insert_pricing_tiers_contract(conference_id, tiers, ctx, conf, source_id)
        return
    if tiers:
        kept = [t for t in tiers if not _is_centre_charge_tier(t)]
        if len(kept) != len(tiers):
            logger.warning(f"insert_pricing_tiers: conference {conference_id}: dropped "
                           f"{len(tiers) - len(kept)} centre-charge tier(s)")
        tiers = kept
    if tiers and not tiers_have_provenance(tiers):
        bad = [t.get("tier_label") for t in tiers
               if not (t.get("evidence_url") and t.get("evidence_identity") in PROVENANCE_IDENTITIES)]
        logger.warning(f"provenance_rejected insert_pricing_tiers: conference {conference_id} "
                       f"batch of {len(tiers)} tier(s) dropped; no evidence_url/identity on {bad[:5]!r}")
        return
    rows = []
    for t in tiers:
        cur = money.normalize_currency(t.get("currency"))
        if cur is None:
            # Never default to GBP: a tier whose currency is unknown is worse than no tier.
            logger.warning(f"insert_pricing_tiers: conference {conference_id} tier "
                           f"{t.get('tier_label')!r} has no valid currency ({t.get('currency')!r}) - refused")
            continue
        row = {
            "conference_id": conference_id,
            "tier_label": t["tier_label"],
            "price_gbp": t["price_gbp"],
            "currency": cur,
            "is_early_bird": t.get("is_early_bird", False),
            "early_bird_deadline": t.get("early_bird_deadline"),
            "evidence_url": t["evidence_url"],
            "evidence_identity": t["evidence_identity"],
            "written_by": "scraper",
        }
        if t.get("session_id"):
            row["session_id"] = t["session_id"]
        rows.append(row)

    if rows:
        supabase.table("pricing_tiers").insert(rows).execute()


def delete_course_sessions(course_id: int, ctx=None, reason: str = "replaced") -> None:
    """Remove all course_sessions rows for a course before re-inserting.

    Contract ON for the course's source: `ctx` is required and every stored session is copied to data_quarantine
    (reason `reason`) before the delete. OFF: `ctx` / `reason` are ignored."""
    on, source_id = _contract_on_for(course_id, ctx=ctx)
    if on:
        ctx = _need_ctx(ctx, f"delete_course_sessions course={course_id}", source_id)
        ids = _quarantine_stored_sessions(ctx, source_id, course_id, reason)
        if ids:                                   # S-M5: only what was copied; a session added since is never deleted uncopied
            supabase.table("course_sessions").delete().eq("course_id", course_id).in_("id", ids).execute()
        return
    supabase.table("course_sessions").delete().eq("course_id", course_id).execute()


def _quarantine_stored_sessions(ctx, source_id, course_id: int, reason: str) -> List[Any]:
    """Copy the course's stored sessions AND the tiers that hang on them (pricing_tiers.session_id is ON DELETE CASCADE:
    deleting a session silently deletes its tiers) into data_quarantine. Returns the copied session ids."""
    quarantine.require(supabase)
    stored = supabase.table("course_sessions").select("*").eq("course_id", course_id).execute().data or []
    ids = [r.get("id") for r in stored if r.get("id") is not None]
    tiers = (supabase.table("pricing_tiers").select("*").eq("conference_id", course_id).in_("session_id", ids)
             .execute().data or []) if ids else []
    # data_quarantine.row_id is text: the session's UUID goes in it (and stays inside old_value as well)
    quarantine.record(supabase, [_qrow(ctx, source_id, "course_sessions", reason, row_id=r.get("id"),
                                       conference_id=course_id, old=r) for r in stored]
                      + [_qrow(ctx, source_id, "pricing_tiers", "session_replaced", row_id=t.get("id"),
                               conference_id=course_id, old=t) for t in tiers])
    return ids


def insert_course_sessions(course_id: int, sessions: List[Dict[str, Any]], ctx=None,
                           conf: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """
    Insert course_sessions rows for a course. Returns the inserted rows so
    the caller can map per-session pricing back to the new UUIDs.

    Strips extractor-private keys (those starting with '_') before insert.

    Contract ON for the course's source (`conf` = the stored course row, else read): `ctx` is required;
    data_contract.check_sessions judges each session (ISO dates, window, finished, local-centre courses ...), each refused
    session is copied to data_quarantine first and only the kept ones are stored. OFF: `ctx` / `conf` are ignored.
    """
    if not sessions:
        return []
    on, source_id = _contract_on_for(course_id, conf, ctx=ctx)
    if on:
        sessions = _sessions_contract(course_id, sessions, ctx, conf, source_id)
        if not sessions:
            return []
    rows = _session_rows(course_id, sessions)
    response = supabase.table("course_sessions").insert(rows).execute()
    return response.data or []


def _session_rows(course_id: int, sessions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The course_sessions insert rows of `sessions` (location normalised, session gaps filled), input order."""
    rows = []
    for s in sessions:
        loc = {"city": s.get("city"), "region": s.get("region"), "venue_name": s.get("venue_name")}
        try:
            loc.update(_normalise_location(loc, "course_sessions", f"course={course_id}", title_key="_none"))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"location normaliser failed on session ({type(e).__name__}: {e}); written as extracted")
        loc.pop("event_format", None)
        loc.update(_fill_session_gaps(loc, f"course={course_id}"))
        rows.append({
            **({"country": loc["country"]} if "country" in loc else {}),
            "course_id": course_id,
            "start_date": s["start_date"],
            "end_date": s.get("end_date"),
            "start_time": s.get("start_time"),
            "duration_text": s.get("duration_text"),
            "availability_status": s.get("availability_status", "unknown"),
            "spots_left": s.get("spots_left"),
            "booking_url": s.get("booking_url"),
            "venue_name": loc.get("venue_name"),
            "city": loc.get("city"),
            "region": loc.get("region"),
            "notes": s.get("notes"),
        })
    return rows


def _fill_session_gaps(loc: Dict[str, Any], what: str) -> Dict[str, Any]:
    """Fill-only town/region/country gaps of one session place (homonym evidence + curated NHS trusts,
    `location.fill_session_gaps`), so the nightly re-insert keeps what tools/repair_session_locations.py fills.
    A stored value is never overwritten; any failure leaves the place as extracted."""
    try:
        patch, _why = location.fill_session_gaps(loc)
        # country only where the caller's place carries the column (the table may predate it)
        return {c: v for c, v in patch.items()
                if (c in ("city", "region") or (c == "country" and "country" in loc)) and v and not loc.get(c)}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"session gap filler failed on {what} ({type(e).__name__}: {e}); written as extracted")
        return {}


def session_places(sessions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Canonical {city, region} of each session as insert_course_sessions would store it
    (same location normaliser, no logging), so the parent's location summary matches the stored rows."""
    out: List[Dict[str, Any]] = []
    for s in sessions:
        loc = {"city": s.get("city"), "region": s.get("region"), "venue_name": s.get("venue_name")}
        try:
            _, res = location.normalise_row(loc, include_country=False, title_key="_none")
            place = {"city": res.city or None, "region": res.region or None, "venue_name": loc["venue_name"]}
            place.update(_fill_session_gaps(place, "session place"))
            out.append({"city": place["city"], "region": place["region"]})
        except Exception:  # noqa: BLE001 - fall back to the extracted values
            out.append({"city": loc["city"], "region": loc["region"]})
    return out


# course_centres (service-only table, RDISP D2b): ONLY these three columns are ever written -
# never a centre name, organiser, email or phone number.
CENTRE_COLUMNS = ("town", "region", "country")


def get_course_centres(course_id: int) -> List[Dict[str, Any]]:
    """Stored course_centres (town/region/country) of a course; [] on any read error."""
    try:
        r = (supabase.table("course_centres").select(",".join(CENTRE_COLUMNS))
             .eq("course_id", course_id).execute())
        return list(r.data or [])
    except Exception as e:  # noqa: BLE001
        logger.warning(f"course_centres read failed for course {course_id}: {e}")
        return []


def replace_course_centres(course_id: int, centres: List[Dict[str, Any]]) -> int:
    """Replace a course's centres (delete + insert) from a COMPLETE walk. Rows keep only
    CENTRE_COLUMNS; an empty list never wipes. Returns the number of rows inserted."""
    rows = []
    for c in centres or []:
        town = c.get("town").strip() if isinstance(c.get("town"), str) else None
        if not town:
            continue
        row = {"course_id": course_id, "town": town,
               "region": c.get("region") or None, "country": c.get("country") or None}
        assert set(row) == {"course_id", *CENTRE_COLUMNS}, "course_centres row has unexpected keys"
        rows.append(row)
    if not rows:
        return 0
    supabase.table("course_centres").delete().eq("course_id", course_id).execute()
    supabase.table("course_centres").insert(rows).execute()
    return len(rows)


def delete_pricing_tiers(conference_id: int, ctx=None, reason: str = "replaced") -> None:
    """Remove all pricing tiers for a conference before re-inserting updated ones.

    Contract ON for the conference's source: `ctx` is required and every stored tier is copied to data_quarantine (reason
    `reason`, old_value = the tier row) before the delete. OFF: `ctx` / `reason` are ignored."""
    on, source_id = _contract_on_for(conference_id, ctx=ctx)
    if on:
        ctx = _need_ctx(ctx, f"delete_pricing_tiers conference={conference_id}", source_id)
        _copies, tier_ids = _quarantine_stored_tiers(ctx, source_id, conference_id, reason)
        if tier_ids:                              # S-M5: only the copied tiers; one inserted since is never deleted uncopied
            supabase.table("pricing_tiers").delete().eq("conference_id", conference_id).in_("id", tier_ids).execute()
        return
    supabase.table("pricing_tiers").delete().eq("conference_id", conference_id).execute()


def _quarantine_stored_tiers(ctx, source_id, conference_id: int, reason: str, ids: Optional[List[Any]] = None):
    """Copy the stored tiers of a conference (all, or those with `ids`) into data_quarantine. Returns (copy ids, the ids of
    the tiers that were copied)."""
    quarantine.require(supabase)
    q = supabase.table("pricing_tiers").select("*").eq("conference_id", conference_id)
    if ids is not None:
        q = q.in_("id", list(ids))
    stored = q.execute().data or []
    copies = quarantine.record(supabase, [_qrow(ctx, source_id, "pricing_tiers", reason, row_id=t.get("id"),
                                                conference_id=conference_id, old=t) for t in stored])
    return copies, [t.get("id") for t in stored if t.get("id") is not None]


def delete_pricing_tiers_where(conference_id: int, tier_ids: List[Any], ctx=None, reason: str = "repair",
                               expected_labels: Optional[Dict[Any, str]] = None) -> int:
    """Delete exactly these tier rows of a conference (repair tools). `expected_labels` {tier_id: label} makes each delete a
    compare-and-swap on the label that was read (a tier edited since is left alone). Returns the number deleted.
    Contract ON: `ctx` is required and the tiers are copied to data_quarantine first. OFF: no copy, `ctx` ignored."""
    ids = list(tier_ids or [])
    if not ids:
        return 0
    on, source_id = _contract_on_for(conference_id, ctx=ctx)
    if on:
        ctx = _need_ctx(ctx, f"delete_pricing_tiers_where conference={conference_id}", source_id)
        _copies, copied = _quarantine_stored_tiers(ctx, source_id, conference_id, reason, ids)
        ids = [i for i in ids if i in set(copied)]      # S-M5: a tier that was not copied is not deleted
        if not ids:
            return 0
    if expected_labels is not None:
        n = 0
        for tid in ids:
            q = supabase.table("pricing_tiers").delete().eq("id", tid).eq("conference_id", conference_id)
            if tid in expected_labels:
                q = q.eq("tier_label", expected_labels[tid])
            n += len(q.execute().data or [])
        return n
    res = supabase.table("pricing_tiers").delete().eq("conference_id", conference_id).in_("id", ids).execute()
    return len(res.data or [])


TIER_RELABELLED = "tier_relabelled"


def relabel_pricing_tier(conference_id: int, tier_id: Any, new_label: str, *, expected_label: str, ctx=None,
                         reason: str = TIER_RELABELLED) -> bool:
    """Wave OA (owner 2026-12-12: "never delete a genuine price because its label was bad"): give ONE stored tier a short
    ticket label, amount / currency / evidence unchanged. Compare-and-swap on the label that was read. Contract ON only (a
    relabel without its holding-table copy is refused): the stored tier is copied to data_quarantine first (reason
    `tier_relabelled`, restorable). The new label must be a ticket category under fee_rules.label_verdict, else nothing is
    written.

    FX2 B2 (owner rule R8: the mass-change brake covers one-off runs): a relabel runs ONLY inside an open brake session for
    the row - brake_begin(source_id, writer='tool:...', include_tools=True) - and is staged there as a tier-set change of the
    event (counted, field pricing_tiers): it lands at brake_end() (holding copy first, then the update compare-and-swapped on
    the label read), or the source's whole set of relabels is HELD when it exceeds the limit (approved with
    tools/held_changes.py; the approval swaps the whole tier set under a compare-and-swap on the set). With no session open
    nothing is written (False, logged). True = staged (written or held at brake_end); False = refused / label changed."""
    new_label = (new_label or "").strip()
    if not new_label or new_label == expected_label:
        return False
    try:
        import fee_rules
        ok, _code, why = fee_rules.label_verdict(new_label)
    except Exception as e:  # noqa: BLE001
        ok, why = False, f"label check failed ({type(e).__name__})"
    if not ok:
        logger.warning(f"relabel_pricing_tier {tier_id}: {new_label!r} refused ({why})")
        return False
    on, source_id = _contract_on_for(conference_id, ctx=ctx)
    if not on:
        logger.warning(f"relabel_pricing_tier {tier_id}: contract off for conference {conference_id} - refused (no holding copy)")
        return False
    ctx = _need_ctx(ctx, f"relabel_pricing_tier conference={conference_id}", source_id)
    bs = _brake_session_for(conference_id, ctx)
    if bs is None:
        logger.warning(f"relabel_pricing_tier {tier_id}: no brake session open for conference {conference_id} - refused "
                       f"(run it inside brake_begin(source, writer='tool:...', include_tools=True))")
        return False
    pool = bs.ops
    staged = [op for op in pool if getattr(op, "kind", None) == "set" and op.field == TIERS_FIELD
              and op.conference_id == conference_id]
    prev = staged[-1] if staged else None
    if bs.units.get(conference_id) is not None or (prev is not None and not prev.data.get("relabel")):
        logger.warning(f"relabel_pricing_tier {tier_id}: another tier / session write of conference {conference_id} is "
                       f"staged in this session - refused")
        return False
    stored = supabase.table("pricing_tiers").select("*").eq("conference_id", conference_id).execute().data or []
    target = next((t for t in stored if t.get("id") == tier_id), None)
    if target is None or target.get("tier_label") != expected_label:
        return False                                  # compare-and-swap on the label read (again at brake_end)
    relabels = [x for x in (prev.data["relabel"] if prev is not None else []) if x["tier_id"] != tier_id]
    relabels.append({"tier_id": tier_id, "expected_label": expected_label, "new_label": new_label})
    labels = {x["tier_id"]: x["new_label"] for x in relabels}
    rows = [dict(_stored_row_for_insert(t, conference_id), tier_label=labels.get(t.get("id"), t.get("tier_label")))
            for t in stored]
    copy = _qrow(ctx, source_id, "pricing_tiers", reason, row_id=tier_id, conference_id=conference_id, old=target)
    if prev is None:
        _brake_stage_tiers(bs, conference_id, source_id, ctx, counted=True, old=stored, rows=rows, reason=reason,
                           copies=[copy])
        prev = pool[-1]
    else:
        prev.data["copies"] = [c for c in prev.data.get("copies") or [] if str(c.get("row_id")) != str(tier_id)] + [copy]
    prev.new, prev.key = list(rows), _tier_set_key(rows)
    prev.data["rows"], prev.data["relabel"] = list(rows), relabels
    return True


def _tier_rows_contract(conference_id: int, kept: List[Dict[str, Any]], written_by: str) -> List[Dict[str, Any]]:
    """pricing_tiers insert rows of the contract-kept tiers (evidence_text included)."""
    rows = []
    for t in kept:
        row = {
            "conference_id": conference_id,
            "tier_label": t["tier_label"],
            "price_gbp": t["price_gbp"],
            "currency": t["currency"],
            "is_early_bird": t.get("is_early_bird", False),
            "early_bird_deadline": t.get("early_bird_deadline"),
            "evidence_url": t["evidence_url"],
            "evidence_identity": t["evidence_identity"],
            "evidence_text": t.get("evidence_text"),
            "written_by": written_by,
        }
        if t.get("session_id"):
            row["session_id"] = t["session_id"]
        rows.append(row)
    return rows


def _check_tiers_boundary(tiers: List[Dict[str, Any]], conf: Dict[str, Any], ctx):
    """check_tiers + the write-boundary rules (provenance, centre charge). Pure: (kept, rejected, field_rejections)."""
    verdict = data_contract.check_tiers(tiers, conf, ctx)
    kept: List[Dict[str, Any]] = []
    rejected = list(verdict.rejected)
    for t in verdict.kept:
        if _is_centre_charge_tier(t):
            rejected.append((t, "fee_centre_charge", "charge to training centres"))
        elif not (t.get("evidence_url") and t.get("evidence_identity") in PROVENANCE_IDENTITIES):
            rejected.append((t, data_contract.FEE_NO_PROVENANCE, "no evidence_url / own_page|strong identity"))
        else:
            kept.append(t)
    return kept, rejected, list(verdict.field_rejections)


def _refusal_copies(conference_id: int, rejected, field_rejections, ctx, source_id) -> List[Dict[str, Any]]:
    """Log / count every refused proposal and build its data_quarantine copy (old_value NULL: nothing stored was removed)."""
    copies = []
    for t, code, detail in rejected:
        _log_rejection(ctx, source_id, f"conference={conference_id} tier={str(t.get('tier_label'))[:40]!r}",
                       "pricing_tiers", None, code, detail)
        copies.append(_qrow(ctx, source_id, "pricing_tiers", code, conference_id=conference_id, new=t))
    for label, fld, code, detail in field_rejections:
        _log_rejection(ctx, source_id, f"conference={conference_id} tier={str(label)[:40]!r}", "pricing_tiers", fld, code, detail)
        copies.append(_qrow(ctx, source_id, "pricing_tiers", code, conference_id=conference_id, field=fld,
                            new={"tier_label": label, "detail": detail}))
    return copies


def _judge_tiers(conference_id: int, tiers: List[Dict[str, Any]], conf: Dict[str, Any], ctx, source_id) -> List[Dict[str, Any]]:
    """check_tiers + the write-boundary rules (provenance, centre charge) + log / count / quarantine of every refusal.
    Returns the tiers to store. Raises QuarantineUnavailable (nothing stored) when the copies cannot be made."""
    kept, rejected, field_rejections = _check_tiers_boundary(tiers, conf, ctx)
    quarantine.record(supabase, _refusal_copies(conference_id, rejected, field_rejections, ctx, source_id))
    return kept


def _insert_pricing_tiers_contract(conference_id: int, tiers: List[Dict[str, Any]], ctx, conf, source_id) -> None:
    ctx = _need_ctx(ctx, f"insert_pricing_tiers conference={conference_id}", source_id)
    quarantine.require(supabase)
    if not tiers:
        return
    conf = conf if conf is not None else (_read_conference(conference_id) or {})
    kept = _judge_tiers(conference_id, tiers, conf, ctx, source_id)
    rows = _tier_rows_contract(conference_id, kept, "remediator" if ctx.writer == "remediator" else "scraper")
    bs = _brake_session_for(conference_id, ctx)
    if rows and bs is not None:
        stored = supabase.table("pricing_tiers").select("*").eq("conference_id", conference_id).execute().data or []
        _brake_stage_tiers(bs, conference_id, source_id, ctx, counted=True, old=stored, rows=rows,
                           reason=HELD_FILL if not stored else HELD_REPLACE, keep_old=True)
    elif rows:
        supabase.table("pricing_tiers").insert(rows).execute()


# ---------------------------------------------------------------------------------------------------------------------
# Fix wave 3 (C2b / H2 / M1 / S-M5): the contract-on scraper's session + tier write. Judge first, delete after, and only
# what was copied; a set identical to the stored one writes nothing (no nightly quarantine noise).
# ---------------------------------------------------------------------------------------------------------------------
_TIER_CORE = ("tier_label", "price_gbp", "currency", "is_early_bird", "early_bird_deadline", "session_id")
_TIER_EVIDENCE = ("evidence_url", "evidence_identity", "evidence_text")
REPLACED_BY_CONTRACT = "replaced_by_contract"
STORED_TIER_UNEVIDENCED = "stored_tier_unevidenced"     # FW5 (H-3); FW8: no longer written (legacy copies stay restorable)


def _norm_value(v: Any) -> Any:
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    try:
        return round(float(v), 2) if isinstance(v, str) and v.replace(".", "", 1).isdigit() else str(v)
    except ValueError:
        return str(v)


def _tier_core(t: Dict[str, Any]) -> tuple:
    out = []
    for k in _TIER_CORE:
        v = t.get(k)
        if k == "tier_label":
            v = " ".join(str(v or "").split()).lower()
        elif k == "is_early_bird":
            v = bool(v)
        elif k == "currency":
            v = money.normalize_currency(v) or v
        elif k in ("early_bird_deadline", "session_id"):
            v = None if v in (None, "") else str(v)[:36]
        else:
            v = _norm_value(v)
        out.append(v)
    return tuple(out)


def _tier_evidence(t: Dict[str, Any]) -> tuple:
    return tuple(t.get(k) or None for k in _TIER_EVIDENCE)


def _stored_row_for_insert(t: Dict[str, Any], conference_id: int) -> Dict[str, Any]:
    row = {k: v for k, v in t.items() if k not in _ROW_BOOKKEEPING_COLUMNS and k not in ("written_at",)}
    row["conference_id"] = conference_id
    return row


def _session_core(r: Dict[str, Any], keys) -> tuple:
    return tuple(None if r.get(k) in (None, "") else str(r.get(k)) for k in keys)


def replace_course_sessions(course_id: int, sessions: List[Dict[str, Any]], ctx=None,
                            conf: Optional[Dict[str, Any]] = None):
    """Contract-on: store the course's sessions as `sessions` says. Returns (aligned, carried):
    `aligned[i]` = the stored row (with its id) of sessions[i], None when the contract refused it;
    `carried` = the stored tiers that hung on a REPLACED session whose twin (same start / end date, city, venue) is in the
    new set, with session_id moved to the twin (pricing_tiers.session_id cascades on delete, so replace_pricing_tiers must
    see them as stored tiers: our read missing a fee must not delete it).
    Identical set (every stored column equal): nothing is written or copied and the stored ids are returned.
    Otherwise every stored session and its tiers are copied to data_quarantine first, then exactly those session ids are
    deleted (S-M5) and the kept sessions inserted. OFF: the old delete + insert (`carried` = [])."""
    sessions = list(sessions or [])
    on, source_id = _contract_on_for(course_id, conf, ctx=ctx)
    if not on:
        delete_course_sessions(course_id)
        rows = insert_course_sessions(course_id, sessions)
        return list(rows) + [None] * (len(sessions) - len(rows)), []
    ctx = _need_ctx(ctx, f"replace_course_sessions course={course_id}", source_id)
    quarantine.require(supabase)
    conf = conf if conf is not None else (_read_conference(course_id) or {})
    tagged = [dict(x, _fw3_pos=i) for i, x in enumerate(sessions)]
    kept = _sessions_contract(course_id, tagged, ctx, conf, source_id)
    positions = [k.pop("_fw3_pos") for k in kept]
    new_rows = _session_rows(course_id, kept)
    stored = supabase.table("course_sessions").select("*").eq("course_id", course_id).execute().data or []
    aligned: List[Optional[Dict[str, Any]]] = [None] * len(sessions)
    keys = sorted({k for r in new_rows for k in r} - {"course_id"})
    if stored and len(stored) == len(new_rows):
        pool = list(stored)
        matched = []
        for r in new_rows:
            hit = next((x for x in pool if _session_core(x, keys) == _session_core(r, keys)), None)
            if hit is None:
                break
            pool.remove(hit)
            matched.append(hit)
        if len(matched) == len(new_rows):
            for pos, row in zip(positions, matched):
                aligned[pos] = row
            return aligned, []
    bs = _brake_session_for(course_id, ctx)
    if bs is not None and not _sessions_date_driven(stored, new_rows, keys):
        # RD4: the session set changes - staged with client-made ids (the course's tiers are wired to them now and written,
        # or held, together with the sessions by brake_end)
        import uuid
        for r in new_rows:
            r["id"] = str(uuid.uuid4())
        stored_ids = [r.get("id") for r in stored if r.get("id") is not None]
        cascaded = (supabase.table("pricing_tiers").select("*").eq("conference_id", course_id).in_("session_id", stored_ids)
                    .execute().data or []) if stored_ids else []
        for pos, row in zip(positions, new_rows):
            aligned[pos] = dict(row)
        op = _SetOp(course_id, source_id, SESSIONS_FIELD, counted=True, old=stored, new=new_rows, reason="replaced",
                    key=_session_set_key(new_rows, keys), old_key=_session_set_key(stored, keys),
                    data={"kind": "sessions", "rows": new_rows, "keys": keys}, ctx=ctx, writer=getattr(ctx, "writer", None))
        op.stored_ids = {str(i) for i in stored_ids}
        _brake_stage_set(bs, op)
        return aligned, _carry_session_tiers(stored, new_rows, cascaded, keys)
    ids = _quarantine_stored_sessions(ctx, source_id, course_id, "replaced")
    cascaded = (supabase.table("pricing_tiers").select("*").eq("conference_id", course_id).in_("session_id", ids)
                .execute().data or []) if ids else []
    if ids:
        supabase.table("course_sessions").delete().eq("course_id", course_id).in_("id", ids).execute()
    inserted = (supabase.table("course_sessions").insert(new_rows).execute().data or []) if new_rows else []
    for pos, row in zip(positions, inserted):
        aligned[pos] = row
    return aligned, _carry_session_tiers(stored, inserted, cascaded, keys)


def _sessions_date_driven(stored: List[Dict[str, Any]], new_rows: List[Dict[str, Any]], keys) -> bool:
    """RD4: the new session set is the stored one minus sessions that have finished (SESSION_FINISHED) - calendar
    bookkeeping, not a change the brake counts."""
    today = date.today().isoformat()
    finished = [r for r in stored if str(r.get("end_date") or r.get("start_date") or "9999")[:10] < today]
    if not finished:
        return False
    rest = [r for r in stored if r not in finished]
    return _session_set_key(rest, keys) == _session_set_key(new_rows, keys)


def _carry_session_tiers(stored: List[Dict[str, Any]], inserted: List[Dict[str, Any]], cascaded: List[Dict[str, Any]],
                         keys) -> List[Dict[str, Any]]:
    """The stored tiers of replaced sessions moved onto their twin in the new set (session_id = the twin's id)."""
    # FW5 (LOW f): one-to-one. An identical session (every column) first; then twins sharing date / city / venue - never
    # every twin's fees onto the first. FW6 (LOW 3): twins are paired by their time of day - same start / end time first,
    # then in (start_date, start_time, end_time, stored order) on both sides - never by session id (a UUID's order is random:
    # an AM fee could move to the PM twin).
    twin_keys = ("start_date", "end_date", "city", "venue_name")
    time_keys = twin_keys + ("start_time", "end_time")

    def _tod(v) -> str:                               # "09:00:00" == "09:00" (PostgREST returns seconds)
        t = "" if v in (None, "") else str(v)
        return t[:5] if re.match(r"^\d\d:\d\d(?::\d\d)?$", t) else t

    def _when(item):
        n, r = item
        return (str(r.get("start_date") or ""), _tod(r.get("start_time")), _tod(r.get("end_time")), n)

    def _core(r, match_keys):
        return tuple(_tod(r.get(k)) if k in ("start_time", "end_time") else _session_core(r, (k,))[0] for k in match_keys)
    free = [r for _n, r in sorted(enumerate(x for x in inserted if x.get("id") is not None), key=_when)]
    moved = {}
    pending = []
    for _n, old in sorted(enumerate(stored), key=_when):
        hit = next((r for r in free if _session_core(r, keys) == _session_core(old, keys)), None)
        if hit is None:
            pending.append(old)
            continue
        free.remove(hit)
        moved[str(old.get("id"))] = hit.get("id")
    for match_keys in (time_keys, twin_keys):
        for old in list(pending):
            hit = next((r for r in free if _core(r, match_keys) == _core(old, match_keys)), None)
            if hit is not None:
                free.remove(hit)
                pending.remove(old)
                moved[str(old.get("id"))] = hit.get("id")
    return [dict(t, session_id=moved[str(t.get("session_id"))]) for t in cascaded
            if str(t.get("session_id")) in moved]


def _page_key(u) -> Optional[str]:
    """FW7 (NEW-H1): the page a URL names, for "was this page read tonight": host (lower-case, without www.) + path (no
    trailing slash, lower-case) + query; the scheme and the #fragment are ignored (a fragment is the same fetched document;
    a different query may be a different page - "?tab=fees" is not the event page). Level 2 (recorded in FW7)."""
    from urllib.parse import urlsplit
    try:
        p = urlsplit(str(u or "").strip())
    except ValueError:
        return None
    host = (p.hostname or "").lower().removeprefix("www.")
    if not host:
        return None
    return f"{host}{p.path.rstrip('/').lower()}" + (f"?{p.query}" if p.query else "")


def _pages_read_tonight(ctx) -> set:
    """FW7: keys of the pages tonight's read actually holds - every own_page / strong corpus text with text (the event's own
    page under the URL it was recorded at, incl. the landed URL; STRONG sub-pages; discovery sub-pages). A captured page the
    identity gate dropped (weak / another edition) is not in the corpus and counts as NOT read."""
    return {k for k in (_page_key(e.url) for e in (ctx.corpus or [])
                        if e.identity in PROVENANCE_IDENTITIES and (e.text or "").strip()) if k}


def _evidence_page_read(t: Dict[str, Any], conf: Dict[str, Any], ctx, partial_read: bool) -> bool:
    """FW7 (NEW-H1), FW8: was the page stored tier `t` came from read tonight? (one of the conditions of a COMPLETE read,
    see replace_pricing_tiers):
      * evidence_url set: its page key is among tonight's read pages, or it is the event's own page (the row's source_url)
        and tonight's own page was read under whatever URL it landed on;
      * no evidence_url (legacy): tonight's read holds the event's own page AND the extractor's fee walk was complete
        (`partial_read` False: no `_walk_incomplete`, no failed discovery fee fetch).
      * FW8: evidence_url = the row's booking_url as own_page, not read tonight - the pre-FW8 stamp (llm_agent
        `_stamp_own_page_tiers` wrote the booking URL on every extractor tier, wherever it was read) records no real page,
        so it is judged as legacy; otherwise those prices could never be replaced by a complete read.
    Level 2 (recorded in FW7 / FW8)."""
    ev = t.get("evidence_url")
    if not ev:
        return bool(ctx.page_read) and not partial_read
    k = _page_key(ev)
    if not k:
        return False
    if k in _pages_read_tonight(ctx):
        return True
    if bool(ctx.page_read) and k == _page_key((conf or {}).get("source_url")):
        return True
    return (t.get("evidence_identity") == "own_page" and k == _page_key((conf or {}).get("booking_url"))
            and bool(ctx.page_read) and not partial_read)


# FW8 (owner rule 2026-12-09): stored tiers are never removed because a run could not confirm them; they are flagged with
# this code (counted in contract_stats, logged, listed by tools/contract_preflight.py) and re-read next run
STORED_TIERS_KEPT_UNCONFIRMED = "stored_tiers_kept_unconfirmed"
# FW8: a proposal refused with one of these codes means the check was UNSURE (our read did not find / place the amount, or
# the extractor did not say which page it came from) - never proof that the stored price is wrong. Level 2: FEE_NO_PROVENANCE
# counts as unsure too (a tier without its page is a reader gap, not a withdrawn price).
_UNSURE_REFUSAL_CODES = frozenset(data_contract.EVIDENCE_MISS_CODES | {data_contract.FEE_NO_PROVENANCE})
# Pricing fix (Dec 2026): a pricing-map read is written whole or not at all - an unsure refusal or a refused grid in it
# keeps the stored prices (none, for a new event)
_MAP_SET_REFUSAL_CODES = _UNSURE_REFUSAL_CODES | frozenset({fee_rules.GRID_LABEL_CONFLICT, fee_rules.GRID_ROW_COUNT_MISMATCH,
                                                           fee_rules.GRID_LABEL_NOT_OWN_ROW})


# FW10 (owner rule 2026-12-09, "no genuine ticket price lost"): the safety net of a COMPLETE read. A stored tier whose amount is
# absent from tonight's kept set but still printed next to its label on tonight's own_page / STRONG pages means the read
# missed a price it should have kept -> the read is not complete (condition below, stored set unchanged, flagged).
STORED_PRICE_STILL_ON_PAGE = "stored_price_still_on_page"
# FW10 Level 2: a proposal refused tonight with one of these codes is proof the AMOUNT is not a ticket (hotel, sponsor, social,
# admin, ...). Not included (reader gaps, never proof): the unsure codes, fee_label_not_ticket and the grid-shape codes.
_JUNK_REFUSAL_CODES = frozenset({
    fee_rules.FEE_HOTEL, fee_rules.FEE_SOCIAL, fee_rules.FEE_REFUND_ADMIN, fee_rules.FEE_DEPOSIT, fee_rules.FEE_SPONSOR,
    fee_rules.FEE_MEMBERSHIP, fee_rules.FEE_EXAM, fee_rules.FEE_CENTRE_CHARGE, fee_rules.FEE_TRAVEL_GRANT,
    fee_rules.FEE_PER_DAY_EXTRA, fee_rules.FEE_SIDE_CHARGE, fee_rules.FEE_OTHER_EDITION,
})
_LABEL_STOPWORDS = frozenset({"the", "and", "for", "per", "with", "from", "rate", "rates", "fee", "fees", "price", "prices",
                              "cost", "costs", "ticket", "tickets", "registration", "all", "only", "incl", "including"})


def _amount_key(t: Dict[str, Any]) -> Optional[tuple]:
    """FW10 Level 2: 'same amount' = (price rounded to 2 dp, money.normalize_currency(currency)); None when unreadable."""
    try:
        price = round(float(t.get("price_gbp")), 2)
    except (TypeError, ValueError):
        return None
    cur = money.normalize_currency(t.get("currency")) or str(t.get("currency") or "").strip().upper() or None
    return price, cur


def _label_words(label: Any) -> Set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", str(label or "").lower()) if len(w) >= 3 and w not in _LABEL_STOPWORDS}


def _refused_as_junk(t: Dict[str, Any], rejected) -> bool:
    """FW10 Level 2: tonight refused a proposal with the SAME amount under a junk code (_JUNK_REFUSAL_CODES) whose label
    shares a significant word with the stored label (or either label has none) - the stored tier is that junk item."""
    key = _amount_key(t)
    if key is None:
        return False
    words = _label_words(t.get("tier_label"))
    for p, code, _d in rejected or []:
        if code not in _JUNK_REFUSAL_CODES or _amount_key(p) != key:
            continue
        pw = _label_words(p.get("tier_label"))
        if not words or not pw or words & pw:
            return True
    return False


def _amount_line_label(text: str, pos: int) -> str:
    """FW10b: the page line the amount at `pos` was found on, up to the amount; when that holds no label (a table cell /
    HTML row rendered as 'label\n£85'), the previous non-empty line - the row's label - is taken with it."""
    ls = text.rfind("\n", 0, pos) + 1
    before = text[ls:pos]
    if len(re.findall(r"[A-Za-z]", before)) >= 3 or ls == 0:
        return before
    prev_end = ls - 1
    while prev_end > 0:
        pls = text.rfind("\n", 0, prev_end) + 1
        prev = text[pls:prev_end]
        if prev.strip():
            return prev + " " + before
        prev_end = pls - 1
    return before


def _junk_line(ev, social: bool, amount: Optional[float] = None) -> Optional[Tuple[str, str]]:
    """FW10b: the deny verdict (code, words) of the page line an amount was found on when it names a junk class, else None."""
    if ev is None or getattr(ev, "kind", None) == "structured" or getattr(ev, "source_text", None) is None:
        return None
    d = fee_rules.deny_reason(_amount_line_label(ev.source_text, ev.pos), social_event=social, amount=amount)
    return d if d and d[0] in _JUNK_REFUSAL_CODES else None


# OR-FW7 (M1, Level 2): a line that quotes an amount as a saving, a discount, a bursary or an order threshold ("Society
# members save £200 on the registration fee", "an additional €100 discount", "bursaries of £200", "orders over £200") does
# not print a ticket price; used by the label-free fallback of the stored-price net only ("Discounted rate" rows are
# ticket rows and stay judged by their label: 'discounted' is not matched).
_NOTE_LINE_RX = re.compile(r"\b(?:discount|save|saves|saving|savings|bursar(?:y|ies)|orders?\s+(?:over|above|of\s+more\s+than)|"
                           r"off|reduc\w*|surcharges?|supplements?|VAT|last\s+year|previous(?:ly)?|was)\b", re.I)
# OR-FW8 (N2, Level 2): + "£200 off the registration fee", "reduced by", "late registration surcharge", "includes £200 VAT",
# "last year's registration fee was £200" - a line that quotes an amount as a reduction, an add-on, a tax or an old price. The
# words may follow the amount ("£200 off ..."), so the whole page line is read (_NOTE_LINE_RX is tested on the label before
# the amount AND on the line from the amount on); a ticket grid line ("EADV Member · MID Rate 450€") names none of them.


def _note_line(ev) -> bool:
    if ev is None or getattr(ev, "kind", None) == "structured" or getattr(ev, "source_text", None) is None:
        return False
    text, pos = ev.source_text, ev.pos
    le = text.find("\n", pos)
    after = text[pos:le if le >= 0 else len(text)]
    return bool(_NOTE_LINE_RX.search(_amount_line_label(text, pos) + " " + after))


_BLANK_LINE_RX = re.compile(r"\n[ \t\xa0]*(?=\n)")


def _blank_lines_closed(ctx):
    """OR-FW5: tonight's corpus with blank lines dropped - a table rendered one cell per line with empty lines between the
    cells ("EADV Member / / 300€ / / 450€ / / 500€", discovery's html_to_lines) then reads like its table row: the row label
    sits within the three lines evidence.find looks up."""
    import dataclasses
    return dataclasses.replace(ctx, corpus=[dataclasses.replace(e, text=_BLANK_LINE_RX.sub("", e.text or ""))
                                            for e in ctx.corpus])


def _stored_tier_still_on_page(t: Dict[str, Any], conf: Dict[str, Any], ctx, closed=None, net: bool = True) -> bool:
    """FW10: data_contract.check_tiers keeps the stored tier on tonight's corpus = its amount sits next to its label in a fee
    section of tonight's own_page / STRONG texts. FW10b: and the page line that amount was found on is itself a ticket line -
    a line naming a junk class (fee_rules.deny_reason in _JUNK_REFUSAL_CODES: dinner / social, hotel, sponsor, refund /
    admin, travel grant, side charge, centre charge ...) is an old mislabel of a non-ticket charge (BTOG 'per day Conference'
    £85 = 'Conference Dinner (all) £85') and does not shield the replacement. OR-FW5 (owner rule 2026-12-10: the net keeps a
    set whose AMOUNT is still on a non-junk page line): otherwise the stored amount in its currency still printed on a ticket
    line of tonight's own_page / STRONG texts - fee section or fee word, not a denied / junk line - on the corpus with blank
    lines closed (`closed`, _blank_lines_closed) counts too, whatever its label (EADV #2953: 'EADV Member · MID Rate' €450 in
    a cell-per-line grid; #4335: €400 / €700 stored under a grid's heading line). OR-FW7: that label-free fallback runs
    only when `net` is True (tonight's kept set is NOT LARGER than the stored set; M1: a larger read of new amounts is a
    price change - OR-FW7 Level 3 note: the reviewer asked for "smaller only", but the OR-FW7 pre-flight showed EADV #4335
    reading 3 = 3 tiers tonight (three nurse rates) and that rule then replaced its genuine €400 / €700 grid prices, so the
    equal case stays guarded; a "save £200" / "orders over £200" / bursary line no longer shields, _note_line) and never for a
    £0 tier (H1: a stored £0 stays only through its own label rule - a "Press | Free of charge" line must not keep a false
    'Free' beside a complete read of paid rates). A tier that cannot be judged counts as still shown (fail closed: keep)."""
    probe = {k: v for k, v in t.items()
             if k not in _ROW_BOOKKEEPING_COLUMNS and k not in ("evidence_text", "written_by", "written_at", "conference_id")}
    try:
        label = re.sub(r"\s+", " ", str(probe.get("tier_label") or "")).strip()
        cur = money.normalize_currency(probe.get("currency"))
        social = fee_rules._is_social(conf)
        years = fee_rules.event_years_of(conf)
        price = float(probe.get("price_gbp"))
        if data_contract.check_tiers([probe], conf, ctx).kept:
            ev, _why = data_contract._ticket_evidence(probe, label, price, cur, ctx, years, social)
            d = _junk_line(ev, social, price)
            if d is None:
                return True
            logger.info(f"stored tier {label[:40]!r} {probe.get('price_gbp')}: the page line is a {d[0]} line "
                        f"({d[1]!r}) - not a ticket still on the page")
        if not net or price == 0:
            return False
        ev, _why = data_contract._ticket_evidence(probe, "", price, cur, closed if closed is not None else _blank_lines_closed(ctx),
                                                  years, social,
                                                  accept=lambda e: _junk_line(e, social, price) is None and not _note_line(e))
        if ev is not None:
            logger.info(f"stored tier {label[:40]!r} {probe.get('price_gbp')}: the amount is still on a ticket line of "
                        f"{str(ev.url)[:80]} ({ev.snippet[:80]!r})")
            return True
        return False
    except Exception:  # noqa: BLE001 - uncertainty keeps the stored price (owner rule)
        logger.warning(f"stored tier {str(t.get('tier_label'))[:40]!r} could not be judged; kept", exc_info=True)
        return True


def _stored_prices_still_on_page(old: List[Dict[str, Any]], kept: List[Dict[str, Any]], rejected, conf: Dict[str, Any],
                                 ctx) -> List[Dict[str, Any]]:
    """FW10: the stored / carried tiers a complete-looking read would drop although tonight's pages still show them: amount
    (_amount_key) absent from the kept set, no static rule fails (tier_static_reason / centre charge), not the twin of a
    proposal refused tonight as junk (_refused_as_junk), and still shown on tonight's pages (_stored_tier_still_on_page)."""
    kept_amounts = {k for k in map(_amount_key, kept) if k is not None}
    net = len(kept) <= len(old)                              # OR-FW7 (M1): never for a LARGER read (see the note above)
    out = []
    closed = None
    paid_kept = any(data_contract._is_zero(k) is False for k in kept)
    for x in old:
        if _amount_key(x) in kept_amounts:
            continue                                         # the amount is kept tonight (possibly under a new label)
        if paid_kept and data_contract._is_zero(x) and data_contract._evidence.is_generic_free_label(x.get("tier_label")):
            continue          # OR-FW8 (N1, Level 2): a stored generic Free beside tonight's paid tiers is the false 'Free' - never carried
        if data_contract.tier_static_reason(x, conf, ctx) is not None or _is_centre_charge_tier(x):
            continue                                         # static junk: a complete read may drop it
        if _refused_as_junk(x, rejected):
            continue
        if closed is None:
            closed = _blank_lines_closed(ctx)
        if _stored_tier_still_on_page(x, conf, ctx, closed, net):
            out.append(x)
    return out


MAP_AI_FEWER = "map_ai_fewer"


def _stored_tiers_unconfirmed(old: List[Dict[str, Any]], kept: List[Dict[str, Any]], rejected, conf: Dict[str, Any], ctx,
                              purge_only: bool, partial_read: bool,
                              map_owned: bool = False, map_none: bool = False,
                              map_ai: bool = False) -> Tuple[List[str], Dict[str, Any]]:
    """FW8: the conditions under which tonight's read may NOT replace the stored tiers `old` (stored + carried).
    ([], {}) = a COMPLETE, successful read: the event's own page read and not degraded, the page identifies the event, the
    fee walk complete (`partial_read` False), every stored tier's page read tonight (_evidence_page_read), >= 1 tier kept and
    no proposal refused as unsure (_UNSURE_REFUSAL_CODES), and (FW10, checked only when every other condition holds) no stored
    tier dropped while tonight's pages still show it (_stored_prices_still_on_page). Condition codes (stable, parsed by the
    pre-flight report): purge_only, empty_kept_set, evidence_miss_refusal, partial_read, page_not_read, event_not_identified,
    evidence_page_not_read, stored_price_still_on_page (+ `stored_price_still_on_page_labels`, the tier labels)."""
    why: List[str] = []
    n: Dict[str, Any] = {}
    # Pricing fix (Dec 2026), `map_owned`: a COMPLETE read of the place the source's pricing map names is the authority on
    # that event's prices. Stored prices it no longer reads are replaced even when they came from a page it does not read
    # (remediator sub-pages) or are still printed somewhere on tonight's pages (FW10: cancellation fees and other
    # non-ticket amounts stay printed). Only `map_none` (the map says the event's own site publishes no prices, no tiers
    # proposed) may empty the stored set. Page read, event identified, partial read and unsure refusals still keep it.
    if purge_only:
        why.append("purge_only")
    elif not kept and not (map_owned and map_none):
        why.append("empty_kept_set")
    miss = [code for _t, code, _d in rejected if code in _UNSURE_REFUSAL_CODES]
    if miss:
        why.append("evidence_miss_refusal")
        n["evidence_miss_refusal"] = len(miss)
    grid = [code for _t, code, _d in rejected if code in _MAP_SET_REFUSAL_CODES and code not in _UNSURE_REFUSAL_CODES]
    if map_owned and grid:
        why.append("map_grid_refused")
        n["map_grid_refused"] = len(grid)
    if map_owned and map_ai and len(kept) < len(old):
        # Rai 16 Dec 2026 (guard): the AI reader can list only some of a page's prices (a headline "From £60", only the
        # member rate). A set it read with FEWER prices than are stored never replaces the stored set
        why.append(MAP_AI_FEWER)
        n[MAP_AI_FEWER] = f"{len(kept)}<{len(old)}"
    if partial_read:
        why.append("partial_read")
    if not ctx.page_read:
        why.append("page_not_read")
    elif not ctx.identifies_event(conf.get("conference_name")):
        why.append("event_not_identified")
    unread = 0 if map_owned else sum(1 for x in old if not _evidence_page_read(x, conf, ctx, partial_read))
    if unread:
        why.append("evidence_page_not_read")
        n["evidence_page_not_read"] = unread
    if not why and not map_owned:
        shown = _stored_prices_still_on_page(old, kept, rejected, conf, ctx)
        if shown:
            why.append(STORED_PRICE_STILL_ON_PAGE)
            n[STORED_PRICE_STILL_ON_PAGE] = len(shown)
            labels = " | ".join(f"{' '.join(str(x.get('tier_label') or '').split())[:60]} {x.get('price_gbp')} "
                                f"{x.get('currency') or ''}".strip() for x in shown[:10])
            n[STORED_PRICE_STILL_ON_PAGE + "_labels"] = re.sub(r"[;=]", ",", labels) + (" | ..." if len(shown) > 10 else "")
    return why, n


def replace_pricing_tiers(conference_id: int, tiers: List[Dict[str, Any]], ctx=None, conf: Optional[Dict[str, Any]] = None,
                          carried: Optional[List[Dict[str, Any]]] = None, purge_only: bool = False,
                          partial_read: bool = False, map_owned: bool = False, map_none: bool = False,
                          map_ai: bool = False) -> Dict[str, int]:
    """Contract-on tier write of the scraper. FW8 owner rule 2026-12-09 (supersedes the FW5 / FW6 / FW7 / FW7b stored-tier
    rules): NEW values are saved only when they pass the contract; STORED values are never removed because a run could not
    confirm them. check_tiers runs BEFORE anything is deleted; refused proposals are always copied (old_value NULL).
      (a) nothing stored (no stored tiers, nothing carried): tonight's contract-kept proposals are inserted.
      (b) stored tiers exist and the read is COMPLETE (_stored_tiers_unconfirmed == []: own page read, not degraded, the
          page identifies the event, fee walk complete, every stored tier's page read tonight, >= 1 tier kept, no proposal
          refused as unsure, FW10: no stored price dropped that tonight's pages still show next to its label - an amount
          kept under a new label, an amount gone from the page, static junk and an amount refused tonight as junk do not
          count): the kept set REPLACES the stored set - each removed stored tier is copied first with
          `replaced_by_contract` (or the static rule it fails: data_contract.tier_static_reason / centre charge). This is how
          real price changes (early bird ending, new rates, withdrawn categories) reach the site. A result identical to the
          stored set (label / price / currency / early bird / session) copies nothing; no write at all when the evidence
          columns are equal too; same prices with new evidence swap the rows without a copy.
      (c) every other case (purge_only, empty kept set, partial_read, own page not read / degraded / event not identified, a
          stored tier whose page was not read tonight, a proposal refused as unsure, FW10: a stored price tonight's pages
          still show but the kept set drops - `stored_price_still_on_page`): the stored tiers stay UNCHANGED (no
          static purge either - old junk goes in the separate one-off clean-up), nothing is deleted, tonight's kept proposals
          are NOT written beside them, and one `stored_tiers_kept_unconfirmed` flag per conference is counted and logged
          with its conditions (skipped when tonight's kept set equals the stored set: every stored price was re-found).
    `carried`: stored tiers of replaced course sessions (replace_course_sessions; already copied `session_replaced` and
    gone with their session by the cascade). They count as stored: on (c) they are re-inserted unchanged on their new
    session; on (b) they are replaced. Deletes only the copied ids (S-M5).
    `map_owned` (pricing fix, Dec 2026): the tiers come from a COMPLETE pricing-step read of a source on PRICING_MAP_SOURCES;
    `map_none`: that map says the event's own site publishes no prices. See _stored_tiers_unconfirmed for both.
    `map_ai`: the AI reader gave (some of) those tiers; a kept set smaller than the stored set then keeps the stored set.
    Returns counts {kept, kept_stored, removed, refused, identical, unconfirmed}. OFF: the old delete + insert."""
    tiers = list(tiers or [])
    carried = list(carried or [])
    on, source_id = _contract_on_for(conference_id, conf, ctx=ctx)
    if not on:
        delete_pricing_tiers(conference_id)
        if tiers:
            insert_pricing_tiers(conference_id, tiers)
        return {"kept": len(tiers), "kept_stored": 0, "removed": 0, "refused": 0, "identical": 0}
    ctx = _need_ctx(ctx, f"replace_pricing_tiers conference={conference_id}", source_id)
    quarantine.require(supabase)
    conf = conf if conf is not None else (_read_conference(conference_id) or {})
    stored = supabase.table("pricing_tiers").select("*").eq("conference_id", conference_id).execute().data or []
    bs = _brake_session_for(conference_id, ctx)
    unit = bs.units.get(conference_id) if bs is not None else None
    if unit is not None:
        # RD4: this course's session set is staged: the tiers on its replaced sessions go with them (the cascade), so the
        # stored set this write sees is what will be stored when the sessions land
        stored = [t for t in stored if str(t.get("session_id")) not in unit.stored_ids]
    if purge_only:
        tiers = []
    kept, rejected, field_rejections = _check_tiers_boundary(tiers, conf, ctx) if tiers else ([], [], [])
    writer = "remediator" if ctx.writer == "remediator" else "scraper"
    copies = _refusal_copies(conference_id, rejected, field_rejections, ctx, source_id)
    old = stored + carried
    if not old:
        # (a) nothing stored: tonight's kept proposals are new values that passed the contract
        quarantine.record(supabase, copies)
        if map_owned and any(code in _MAP_SET_REFUSAL_CODES for _t, code, _d in rejected):
            # Pricing fix (Dec 2026): a pricing-map read is one set; when part of it could not be confirmed on the page,
            # none of it is written (12 of 16 rand rows refused would have shown 4 prices as the whole fee table)
            _log_rejection(ctx, source_id, f"conference={conference_id} new tiers={len(kept)}", "pricing_tiers", None,
                           STORED_TIERS_KEPT_UNCONFIRMED, f"map_owned partial set not written; refused={len(rejected)}")
            return {"kept": 0, "kept_stored": 0, "removed": 0, "refused": len(rejected), "identical": 0,
                    "unconfirmed": 0}
        rows = _tier_rows_contract(conference_id, kept, writer)
        if rows and bs is not None:
            _brake_stage_tiers(bs, conference_id, source_id, ctx, counted=True, old=[], rows=rows, reason=HELD_FILL)
        elif rows:
            supabase.table("pricing_tiers").insert(rows).execute()
        return {"kept": len(kept), "kept_stored": 0, "removed": 0, "refused": len(rejected), "identical": 0,
                "unconfirmed": 0}
    why, counts = _stored_tiers_unconfirmed(old, kept, rejected, conf, ctx, purge_only, partial_read,
                                            map_owned=map_owned, map_none=map_none and not tiers,
                                            map_ai=map_ai)
    if why:
        # (c) the read was not complete or the check was unsure: the stored tiers stay exactly as they are
        quarantine.record(supabase, copies)
        same = not carried and sorted(map(_tier_core, kept), key=repr) == sorted(map(_tier_core, stored), key=repr)
        if not same:
            detail = (f"conditions={','.join(why)}; stored={len(old)}; new_not_written={len(kept)}"
                      + "".join(f"; {k}={v}" for k, v in sorted(counts.items())))
            _log_rejection(ctx, source_id, f"conference={conference_id} stored tiers={len(old)}", "pricing_tiers", None,
                           STORED_TIERS_KEPT_UNCONFIRMED, detail)
            record_contract_flag(ctx, conference_id, PRICING_FLAG_FIELD, STORED_TIERS_KEPT_UNCONFIRMED, detail,
                                 _tiers_summary(old), source_id)
        else:
            clear_contract_flag(conference_id, PRICING_FLAG_FIELD, source_id)     # every stored price re-found tonight
        if carried and unit is not None:
            _brake_stage_tiers(bs, conference_id, source_id, ctx, counted=False, old=old,
                               rows=[_stored_row_for_insert(x, conference_id) for x in carried], reason="carried")
        elif carried:
            supabase.table("pricing_tiers").insert([_stored_row_for_insert(x, conference_id) for x in carried]).execute()
        return {"kept": 0, "kept_stored": len(old), "removed": 0, "refused": len(rejected), "identical": int(same),
                "unconfirmed": int(not same)}
    # (b) a COMPLETE read with >= 1 kept tier and no unsure refusal: the kept set replaces the stored set
    clear_contract_flag(conference_id, PRICING_FLAG_FIELD, source_id)
    identical = not carried and sorted(map(_tier_core, kept), key=repr) == sorted(map(_tier_core, stored), key=repr)
    if identical:
        quarantine.record(supabase, copies)
        same_evidence = sorted(map(_tier_evidence, kept), key=repr) == sorted(map(_tier_evidence, stored), key=repr)
        if not same_evidence and unit is not None:
            _brake_stage_tiers(bs, conference_id, source_id, ctx, counted=False, old=stored,
                               rows=_tier_rows_contract(conference_id, kept, writer),
                               delete_ids=[x.get("id") for x in stored if x.get("id") is not None], reason="evidence_swap")
        elif not same_evidence:
            # same prices, new evidence: swap the rows without copying (nothing a reader sees is removed)
            ids = [x.get("id") for x in stored if x.get("id") is not None]
            if ids:
                supabase.table("pricing_tiers").delete().eq("conference_id", conference_id).in_("id", ids).execute()
            supabase.table("pricing_tiers").insert(_tier_rows_contract(conference_id, kept, writer)).execute()
        return {"kept": len(kept), "kept_stored": 0, "removed": 0, "refused": len(rejected), "identical": 1,
                "unconfirmed": 0}
    removal = []
    for x in stored:
        why_x = data_contract.tier_static_reason(x, conf, ctx)
        if why_x is None and _is_centre_charge_tier(x):
            why_x = ("fee_centre_charge", "charge to training centres")
        code = why_x[0] if why_x else REPLACED_BY_CONTRACT
        _log_rejection(ctx, source_id, f"conference={conference_id} stored tier={str(x.get('tier_label'))[:40]!r}",
                       "pricing_tiers", None, code,
                       why_x[1] if why_x else "replaced by the new contract-kept set (complete read)")
        removal.append(_qrow(ctx, source_id, "pricing_tiers", code, row_id=x.get("id"), conference_id=conference_id, old=x))
    if bs is not None:
        # RD4: a real price change of an existing event: staged (the removal copies are made when it lands, or it is held)
        quarantine.record(supabase, copies)
        _brake_stage_tiers(bs, conference_id, source_id, ctx, counted=True, old=old,
                           rows=_tier_rows_contract(conference_id, kept, writer), copies=removal,
                           delete_ids=[x.get("id") for x in stored if x.get("id") is not None],
                           reason=(removal[0]["reason_code"] if removal else REPLACED_BY_CONTRACT))
        return {"kept": len(kept), "kept_stored": 0, "removed": len(stored), "refused": len(rejected), "identical": 0,
                "unconfirmed": 0}
    copies += removal
    quarantine.record(supabase, copies)                     # every copy BEFORE the delete (fail closed)
    ids = [x.get("id") for x in stored if x.get("id") is not None]
    if ids:
        supabase.table("pricing_tiers").delete().eq("conference_id", conference_id).in_("id", ids).execute()
    rows = _tier_rows_contract(conference_id, kept, writer)
    if rows:
        supabase.table("pricing_tiers").insert(rows).execute()
    return {"kept": len(kept), "kept_stored": 0, "removed": len(stored), "refused": len(rejected), "identical": 0,
            "unconfirmed": 0}


def _sessions_contract(course_id: int, sessions: List[Dict[str, Any]], ctx, conf, source_id) -> List[Dict[str, Any]]:
    """The sessions data_contract.check_sessions keeps; the refused ones are logged, counted and copied first."""
    ctx = _need_ctx(ctx, f"insert_course_sessions course={course_id}", source_id)
    quarantine.require(supabase)
    conf = conf if conf is not None else (_read_conference(course_id) or {})
    verdict = data_contract.check_sessions(sessions, conf, ctx)
    copies = []
    for s_, code, detail in verdict.rejected:
        _log_rejection(ctx, source_id, f"course={course_id} session={s_.get('start_date')}", "course_sessions", None, code, detail)
        copies.append(_qrow(ctx, source_id, "course_sessions", code, conference_id=course_id, new=s_))
    quarantine.record(supabase, copies)
    return verdict.kept


def _future_session_course_ids() -> set:
    """ids of courses that still have a session starting today or later (paged past the 1000-row cap)."""
    today = date.today().isoformat()
    ids: set = set()
    offset, page = 0, 1000
    while True:
        batch = (supabase.table("course_sessions").select("course_id")
                 .gte("start_date", today).order("course_id").range(offset, offset + page - 1)
                 .execute().data or [])
        ids.update(r["course_id"] for r in batch)
        if len(batch) < page:
            return ids
        offset += page


def _archive_matching(apply_filters) -> int:
    """Archive the not-yet-archived conferences matched by `apply_filters(query)`, EXCEPT any course
    with a session still ahead (its last session decides, not the parent's dates). Candidates are
    read first and archived by id in small chunks (no huge NOT-IN URL). Returns the count archived."""
    protected = _future_session_course_ids()
    candidates: list = []
    offset, page = 0, 1000
    while True:
        batch = (apply_filters(supabase.table("conferences").select("id").eq("archived", False))
                 .order("id").range(offset, offset + page - 1).execute().data or [])
        candidates.extend(r["id"] for r in batch)
        if len(batch) < page:
            break
        offset += page
    ids = [i for i in candidates if i not in protected]
    if len(ids) != len(candidates):
        logger.info(f"archival: kept {len(candidates) - len(ids)} course(s) with future sessions")
    for k in range(0, len(ids), 100):
        supabase.table("conferences").update({
            "archived": True,
            "updated_at": datetime.utcnow().isoformat()
        }).in_("id", ids[k:k + 100]).eq("archived", False).execute()
    return len(ids)


def archive_expired_conferences() -> int:
    """Mark conferences whose end_date has passed as archived.

    On-demand rows are excluded — their start_date IS the access deadline,
    so the archival logic for is_on_demand rows uses start_date instead of
    end_date and is handled in archive_undated_past_conferences below.
    A course with any course_sessions row starting today or later is never archived.
    Returns the number of rows archived.
    """
    today = date.today().isoformat()
    n = _archive_matching(lambda q: q.lt("end_date", today).eq("is_on_demand", False))
    # On-demand rows expire when their start_date (= access deadline) passes
    n += _archive_matching(lambda q: q.lt("start_date", today).eq("is_on_demand", True))
    return n


def archive_stale_conferences(stale_days: int = 14) -> int:
    """
    Archive events that have not been confirmed by a recent scrape (i.e. their
    listing has disappeared from the source). Implements the L3 staleness
    rule from HQ LESSONS #2.

    SOURCE-HEALTH GUARD: only archive rows whose source has completed at
    least one SUCCESSFUL scrape in the stale window. Without this guard, a
    source that fails 14 days straight (e.g. network flakes on rcem.ac.uk,
    Cloudflare-challenged host, matrix job crash) would silently vaporise
    its entire catalogue on day 14 — the stale-detection would fire on
    every row it stopped stamping last_seen_at on.

    Returns the number of rows archived.
    """
    threshold = (datetime.utcnow() - timedelta(days=stale_days)).isoformat()

    # Identify sources with at least one successful scrape in the window.
    # NB: only status == 'success' counts as healthy, so 'failed' and
    # 'blocked' (anti-bot) runs never vouch for a source.
    # Page through the window: PostgREST returns at most 1000 rows per
    # request, and with 100 sources x 14 days the success log is ~1400 rows.
    # On 2026-10-16 the single select stopped at 1000 rows / 86 sources, so
    # the 14 newest (batch 4) were reported "no success in 14 days" and their
    # stale rows were never archived.
    healthy_source_ids: set = set()
    page_size = 1000
    offset = 0
    while True:
        batch = (
            supabase.table("scraper_logs")
            .select("source_id")
            .eq("status", "success")
            .gte("run_started_at", threshold)
            .order("run_started_at")
            .range(offset, offset + page_size - 1)
            .execute()
            .data
            or []
        )
        healthy_source_ids.update(row["source_id"] for row in batch)
        if len(batch) < page_size:
            break
        offset += page_size

    if not healthy_source_ids:
        logger.warning(
            "archive_stale_conferences: NO sources have a successful "
            f"scrape in the last {stale_days} days — skipping archival "
            "sweep entirely to avoid mass-vaporising the catalogue"
        )
        return 0

    unhealthy_all = supabase.table("scraper_sources").select("id").execute().data or []
    unhealthy_source_ids = [
        r["id"] for r in unhealthy_all if r["id"] not in healthy_source_ids
    ]
    if unhealthy_source_ids:
        logger.warning(
            f"archive_stale_conferences: {len(unhealthy_source_ids)} source(s) "
            f"had no success in {stale_days} days — their rows will NOT be "
            f"archived: {sorted(unhealthy_source_ids)}"
        )

    # Only archive rows whose source is healthy AND the row itself is stale
    # F2 (contract ON sources only): a successful re-read of the event's own page (last_detail_at inside the window) counts
    # as "seen" even when the listing no longer shows the event. Sources the contract is OFF for keep the old test.
    healthy = sorted(healthy_source_ids)
    seen_by_reread = {sid for sid in healthy if data_contract.contract_on(sid)} if _contract_env_active() else set()
    candidates: list = []
    offset = 0
    while healthy:
        batch = (supabase.table("conferences")
                 .select("id,source_id,start_date,end_date,last_detail_at,last_detail_attempt_at,last_detail_outcome")
                 .lt("last_seen_at", threshold).eq("archived", False).in_("source_id", healthy)
                 .order("id").range(offset, offset + page_size - 1).execute().data or [])
        candidates.extend(batch)
        if len(batch) < page_size:
            break
        offset += page_size
    candidates = [r for r in candidates
                  if not (r.get("source_id") in seen_by_reread and r.get("last_detail_at") and str(r["last_detail_at"]) >= threshold)]

    # Standing archive rule R5 (owner, 2026-12-11): a row is never archived for leaving the listing while its date is
    # still ahead (or a course session is). Past / undated rows go as before.
    today = date.today().isoformat()
    protected_courses = _future_session_course_ids() if candidates else set()
    to_archive: list = []
    kept = 0
    for r in candidates:
        verdict = unlisted_future_verdict(r, today, r["id"] in protected_courses)
        if verdict is None:
            to_archive.append(r["id"])
            continue
        if verdict == "gone":
            to_archive.append(r["id"])
            logger.info(f"archive_stale: id={r['id']} future-dated but its own page is gone / cancelled -> archived")
            continue
        kept += 1
        ctx = tool_context("archive_stale", r.get("source_id"))
        record_contract_flag(ctx, r["id"], "archived", verdict,
                             f"left the listing; own page last read: {r.get('last_detail_outcome') or 'never'}; "
                             f"dates {r.get('start_date')}..{r.get('end_date')}", source_id=r.get("source_id"))
    if kept:
        logger.warning(f"archive_stale_conferences: kept {kept} future-dated row(s) that left the listing (flagged)")
    want = set(to_archive)
    to_archive = _brake_archive_stale([r for r in candidates if r["id"] in want], stale_days)
    archived_n = 0
    for k in range(0, len(to_archive), 100):
        res = (supabase.table("conferences")
               .update({"archived": True, "updated_at": datetime.utcnow().isoformat()})
               .in_("id", to_archive[k:k + 100]).eq("archived", False).execute())
        archived_n += len(res.data) if res.data else 0
    return archived_n


def unlisted_future_verdict(row: Dict[str, Any], today: str, has_future_session: bool = False) -> Optional[str]:
    """Rule R5 for one row that has left its source's listing. None = not future-dated, archive as before.
    'gone' = future-dated but its own page was read and is gone (HTTP 404/410, an error page) or says cancelled
    (last_detail_outcome 'error_page'): archive. Otherwise the row is KEPT and the returned contract-flag code says why:
    'archive_kept_unlisted_unreadable' (own page failed / blocked / challenged) or 'archive_kept_unlisted' (page read
    fine or never re-read; not cancelled)."""
    last = row.get("end_date") or row.get("start_date")
    if not has_future_session and not (last and str(last)[:10] >= today):
        return None
    outcome = row.get("last_detail_outcome")
    if outcome == "error_page":
        return "gone"
    if outcome in ("failed", "blocked"):
        return "archive_kept_unlisted_unreadable"
    return "archive_kept_unlisted"


def archive_undated_past_conferences() -> int:
    """Events with no end_date but a start_date that has already passed → archive.

    Excludes on-demand rows whose start_date is the access deadline — those
    are handled by archive_expired_conferences above so we don't get
    duplicate archive sweeps over the same row.
    """
    today = date.today().isoformat()
    return _archive_matching(
        lambda q: q.is_("end_date", "null").lt("start_date", today).eq("is_on_demand", False))


def close_passed_abstract_deadlines() -> int:
    """
    Flip abstract_open = FALSE on rows whose abstract_deadline has passed.

    The scraper extracts abstract_open from the source page's text ("abstracts
    open" etc.), but the source rarely updates that phrasing the moment the
    deadline passes — so without a cleanup pass the directory keeps showing
    closed submissions as still open. The deadline date is the source of
    truth, so this just enforces consistency between the two fields.

    Returns the number of rows updated.
    """
    today = date.today().isoformat()
    response = supabase.table("conferences").update({
        "abstract_open": False,
        "updated_at": datetime.utcnow().isoformat()
    }).eq("abstract_open", True).lt("abstract_deadline", today).eq("archived", False).execute()
    return len(response.data) if response.data else 0


def bump_last_seen(conference_id: int) -> None:
    """Update last_seen_at for a conference confirmed by the current scrape."""
    supabase.table("conferences").update({
        "last_seen_at": datetime.utcnow().isoformat()
    }).eq("id", conference_id).execute()


def update_source_last_full_walk(source_id: int) -> None:
    """Record that we just completed a full multi-page walk of this source."""
    supabase.table("scraper_sources").update({
        "last_full_walk_at": datetime.utcnow().isoformat()
    }).eq("id", source_id).execute()


def insert_scraper_log(log_data: Dict[str, Any]) -> None:
    """Write a scraper run log entry."""
    supabase.table("scraper_logs").insert(log_data).execute()




# ======================================================================================================================
# F1 / F2 bookkeeping, un-archiving, source facts (docs/brief_f_db_api.md)
# ======================================================================================================================
DETAIL_OUTCOMES = ("ok", "failed", "blocked", "error_page")
_DETAIL_COLUMNS: Dict[str, bool] = {}


def _detail_columns_exist() -> bool:
    """True when conferences.last_detail_attempt_at exists (migration 20261208000000 applied); probed once per process."""
    if "conferences" in _DETAIL_COLUMNS:
        return _DETAIL_COLUMNS["conferences"]
    try:
        supabase.table("conferences").select("last_detail_attempt_at,last_detail_outcome,detail_hash").limit(1).execute()
        _DETAIL_COLUMNS["conferences"] = True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        if any(m in text for m in ("42703", "PGRST204", "does not exist")):
            _DETAIL_COLUMNS["conferences"] = False
            logger.warning("conferences.last_detail_attempt_at columns not found; the attempt / outcome / hash will not be written")
        else:
            logger.warning(f"detail-columns probe failed ({type(e).__name__}); skipping them this call")
            return False
    return _DETAIL_COLUMNS["conferences"]


def mark_detail_read(conference_id: int, outcome: str, detail_hash: Optional[str] = None, seen: bool = True,
                     fresh: bool = True) -> None:
    """Record one re-read of an event's own page. Bookkeeping only: no contract, no quarantine.

    Always sets last_detail_attempt_at = now and last_detail_outcome; outcome 'ok' also sets last_detail_at = now (the last
    SUCCESSFUL read), last_seen_at = now when `seen`, and detail_hash when given. Until migration 20261208000000 is applied
    only the pre-existing columns (last_detail_at / last_seen_at) are written.

    `fresh=False` (LOW e, an AI-deferred read): the read is recorded (attempt / outcome / seen) but last_detail_at and
    detail_hash are NOT moved, so the freshness plan still sees the row as old and reads it FIRST the next night (its bucket
    sorts by last_detail_at, oldest first) instead of last.

    D3-FX: 'error_page' also stamps gone_on (London date) once; 'ok' clears it (see _mark_gone_on)."""
    if outcome not in DETAIL_OUTCOMES:
        raise ValueError(f"mark_detail_read: outcome {outcome!r} is not one of {DETAIL_OUTCOMES}")
    now = datetime.utcnow().isoformat()
    patch = {}
    if _detail_columns_exist():
        patch.update({"last_detail_attempt_at": now, "last_detail_outcome": outcome})
    if outcome == "ok":
        if fresh:
            patch["last_detail_at"] = now
        if seen:
            patch["last_seen_at"] = now
        if fresh and detail_hash is not None and _detail_columns_exist():
            patch["detail_hash"] = detail_hash
    bs = _BRAKE_SESSION
    if bs is not None and "detail_hash" in patch and conference_id in bs.touched:
        # RD4: this row's changes are staged; its hash is stamped by brake_end() after they land / are held (a run that
        # dies first leaves the old hash, so the next run re-reads and re-proposes them)
        bs.hashes[conference_id] = patch.pop("detail_hash")
    if patch:
        supabase.table("conferences").update(patch).eq("id", conference_id).execute()
    if outcome in ("error_page", "ok"):
        _mark_gone_on(conference_id, outcome)


# ---- D3-FX (foreman 2026-12-13): conferences.gone_on = the Europe/London date of the FIRST error_page read (404 / 410 or a
# cancelled <title> / first <h1>). The CPD functions (migration 20261213000007) drop an archived row only when it went
# away on or before its last day; last_detail_attempt_at cannot decide that because archived rows are re-read (a 404
# re-read after the end date would move it past the end). Set ONCE (compare-and-swap on gone_on IS NULL); cleared by an
# 'ok' read (the page is back; read first, written only when a date is stored); untouched by failed / blocked reads.
# Bookkeeping: no contract, no quarantine. Fail soft: without the column (migration not applied) nothing is written; a
# failed write is logged, never raised.
_GONE_ON_COLUMN: Dict[int, bool] = {}               # client id -> column present (probed once per process / client)


def _gone_on_column_exists() -> bool:
    """True when conferences.gone_on exists (migration 20261213000007 applied); probed once per client."""
    key = id(supabase)
    if key in _GONE_ON_COLUMN:
        return _GONE_ON_COLUMN[key]
    try:
        supabase.table("conferences").select("gone_on").limit(1).execute()
        _GONE_ON_COLUMN[key] = True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        if any(m in text for m in ("42703", "PGRST204", "does not exist")):
            _GONE_ON_COLUMN[key] = False
            logger.warning("conferences.gone_on column not found; the first-gone date will not be written")
        else:
            logger.warning(f"gone_on probe failed ({type(e).__name__}); skipping the column this call")
            return False
    return _GONE_ON_COLUMN[key]


def london_today() -> str:
    """Today's date in Europe/London (ISO), the calendar the CPD functions compare against."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Europe/London")).date().isoformat()
    except Exception:  # noqa: BLE001 - no tz database: UTC is at most an hour off
        return datetime.now(timezone.utc).date().isoformat()


def _mark_gone_on(conference_id: Any, outcome: str) -> None:
    """error_page: gone_on = London today, only while it is NULL (compare-and-swap: the FIRST gone read wins). ok: read
    the row's gone_on and clear it only when one is stored (a normal nightly read sends no write). Fail soft."""
    if conference_id is None:
        return
    try:
        if not _gone_on_column_exists():
            return
        if outcome == "error_page":
            supabase.table("conferences").update({"gone_on": london_today()}).eq("id", conference_id) \
                .is_("gone_on", "null").execute()
        elif outcome == "ok":
            rows = supabase.table("conferences").select("gone_on").eq("id", conference_id).limit(1).execute().data or []
            if rows and rows[0].get("gone_on") is not None:
                supabase.table("conferences").update({"gone_on": None}).eq("id", conference_id) \
                    .eq("gone_on", rows[0]["gone_on"]).execute()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"gone_on write failed for id={conference_id}: {type(e).__name__}: {str(e)[:160]}")


# ---- D3-T1 (owner 2026-12-13): cancellation notices. A banner / body sentence saying the event is cancelled never archives:
# the row stays live, conferences.cancel_notice holds the sentence (the website shows "This event may have been cancelled -
# check the organiser's site" and a "May be cancelled" tag), and a contract_flags row (field 'cancel_notice') puts it in the
# nightly report / health page. Bookkeeping about the page, not an event fact: no data contract, no quarantine.
CANCEL_NOTICE_FIELD = "cancel_notice"
CANCEL_NOTICE_FLAG = "cancel_notice_kept"
CANCEL_NOTICE_MAX = 300
_CANCEL_NOTICE_COLUMN: Dict[int, bool] = {}          # client id -> column present (probed once per process / client)


def _cancel_notice_column_exists() -> bool:
    """True when conferences.cancel_notice exists (migration of ticket D3-T2 applied); probed once per client."""
    key = id(supabase)
    if key in _CANCEL_NOTICE_COLUMN:
        return _CANCEL_NOTICE_COLUMN[key]
    try:
        supabase.table("conferences").select("cancel_notice").limit(1).execute()
        _CANCEL_NOTICE_COLUMN[key] = True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        if any(m in text for m in ("42703", "PGRST204", "does not exist")):
            _CANCEL_NOTICE_COLUMN[key] = False
            logger.warning("conferences.cancel_notice column not found; cancellation notices are flagged (contract_flags) "
                           "but not stored on the row")
        else:
            logger.warning(f"cancel_notice probe failed ({type(e).__name__}); skipping the column this call")
            return False
    return _CANCEL_NOTICE_COLUMN[key]


def cancel_notice_text(text: Any) -> Optional[str]:
    """The stored form of a notice: trimmed, whitespace-collapsed, cut at 300 characters (None when empty)."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()[:CANCEL_NOTICE_MAX]
    return t or None


def set_cancel_notice(ctx, conference_id: Any, text: Optional[str], source_id: Any = None,
                      booking_url: Optional[str] = None, stored: Any = "unknown") -> bool:
    """Set (text) or clear (None / '') a row's cancellation notice. Set: conferences.cancel_notice = the sentence (<= 300
    chars) + contract_flags (conference_id, 'cancel_notice', reason 'cancel_notice_kept', detail = sentence + booking_url).
    Clear: cancel_notice = NULL + clear_contract_flag(conference_id, 'cancel_notice'). `stored` = the row's current value
    when the caller knows it ("unknown" otherwise): an unchanged value sends no column write. Never touches `archived`.
    The column write is skipped (logged once) while the column does not exist; the flag is still kept. True when anything
    was written. Fail soft: never raises."""
    if conference_id is None:
        return False
    value = cancel_notice_text(text)
    wrote = False
    try:
        if _cancel_notice_column_exists() and (stored == "unknown" or cancel_notice_text(stored) != value):
            supabase.table("conferences").update({"cancel_notice": value}).eq("id", conference_id).execute()
            wrote = True
    except Exception as e:  # noqa: BLE001
        logger.warning(f"cancel_notice write failed for id={conference_id}: {type(e).__name__}: {str(e)[:160]}")
    try:
        if value:
            detail = value + (f" ({booking_url})" if booking_url else "")
            wrote = record_contract_flag(ctx, conference_id, CANCEL_NOTICE_FIELD, CANCEL_NOTICE_FLAG, detail[:500],
                                         source_id=source_id) or wrote
        else:
            wrote = clear_contract_flag(conference_id, CANCEL_NOTICE_FIELD, source_id) or wrote
    except Exception as e:  # noqa: BLE001
        logger.warning(f"cancel_notice flag failed for id={conference_id}: {type(e).__name__}: {str(e)[:160]}")
    return wrote


# ---- D4-BRK (owner 2026-12-14; share condition dropped 2026-12-14, R-T3): the cancellation-label BRAKE. "If one source gets
# 'may be cancelled' on more than 3 events in the same night, hold those labels (don't show them) and list them in the nightly
# report as a possible site-wide notice." A site-wide alert strip / noticeboard about ANOTHER event sits on every page of a
# society's site and would label every event of that source; the detector (llm_agent.cancel_reading) is not changed.
# DESIGN (Level 2, recorded in the ticket report):
#  * One run = one scraper.scrape_source() call for the source. The scraper BUFFERS every notice its reads would show (new or
#    re-confirmed) and decides once at the end of the run (scraper._cancel_brake_close). Below the limit every buffered notice
#    is written exactly as before (set_cancel_notice, same arguments, same order).
#  * Live = the source's archived = false rows counted when the run decides (this run's inserted rows included; a read
#    failure counts 0 live rows = the strictest limit, as the RD4 brake).
#  * Held = the RD4 holding records (data_quarantine, held_at set; migration 20261211000001), one entry per event:
#    table 'conferences', field 'cancel_notice', reason_code CANCEL_HOLD_REASON, old_value = the value stored on the row
#    once the brake acted (NULL when its label was taken down), new_value {"proposed"/"written": the sentence, "key",
#    "group": "<run>|<row>|cancel_notice" (its own group: approving it never applies other held fields of the row),
#    "held": {live, limit, changes}, "booking_url", "cancel_brake": true, "taken_down": the sentence cleared tonight or null}.
#    tools/held_changes.py approve --source N --field cancel_notice releases them: apply_held_group writes each one through
#    set_cancel_notice (column + 'cancel_notice_kept' flag) exactly as the nightly read would have.
#  * Take-down: every live row of the source already SHOWING a label whose sentence (cancel_notice_text, case-folded) equals
#    one of the held sentences is cleared (set_cancel_notice(None): column NULL + its flag cleared) - only after its hold
#    record landed (no record -> nothing taken down, nothing lost). Labels with a different sentence are untouched.
#  * Never touches `archived`.
CANCEL_HOLD_REASON = "cancel_notice_held"
CANCEL_BRAKE_MAX_EVENTS = 3              # "more than 3 events"


def _release_cancel_label(ctx, conference_id: Any, text: Any, source_id: Any = None, booking_url: Optional[str] = None,
                          expected: Any = None) -> bool:
    """FIX1 L1: the owner's release of a held label - the same column value + 'cancel_notice_kept' flag as set_cancel_notice,
    but the column write is conditioned on the value read (`expected`, NULL -> IS NULL) and on archived = false. False when
    it did not land (row changed / archived since); raises on a database error (tools/held_changes.py then leaves the entry
    open and reports it). The flag follows only a landed write."""
    value = cancel_notice_text(text)
    if not value:
        return False
    if not _cancel_notice_column_exists():
        raise RuntimeError("conferences.cancel_notice is missing: a held label cannot be released")
    q = supabase.table("conferences").update({"cancel_notice": value}).eq("id", conference_id).eq("archived", False)
    q = q.is_(CANCEL_NOTICE_FIELD, "null") if expected is None else q.eq(CANCEL_NOTICE_FIELD, expected)
    if not q.execute().data:
        logger.warning(f"held label of id={conference_id} not released: row changed / archived since it was read")
        return False
    detail = value + (f" ({booking_url})" if booking_url else "")
    if not record_contract_flag(ctx, conference_id, CANCEL_NOTICE_FIELD, CANCEL_NOTICE_FLAG, detail[:500],
                                source_id=source_id):
        logger.warning(f"held label of id={conference_id} released but its flag was not written")
    return True


def cancel_brake_trips(n: int) -> bool:
    """True when `n` labels in one run of one source are more than 3 (no share-of-live condition)."""
    return int(n) > CANCEL_BRAKE_MAX_EVENTS


def cancel_notice_norm(text: Any) -> Optional[str]:
    """The comparison form of a notice: cancel_notice_text (whitespace collapsed, <= 300 chars) case-folded."""
    t = cancel_notice_text(text)
    return t.casefold() if t else None


def count_live_events(source_id: Any) -> int:
    """The source's archived = false rows now (paged ids). A read failure is 0 (logged): the strictest limit."""
    return _live_count(source_id)


def _cancel_notice_rows(source_id: Any) -> List[Dict[str, Any]]:
    """Rows of the source carrying a cancel_notice (live or archived): {id, conference_name, cancel_notice, archived}."""
    out: List[Dict[str, Any]] = []
    offset = 0
    while True:
        batch = (supabase.table("conferences").select("id,conference_name,cancel_notice,archived")
                 .eq("source_id", source_id).not_.is_("cancel_notice", "null")
                 .order("id").range(offset, offset + 999).execute().data or [])
        out += [r for r in batch if cancel_notice_text(r.get("cancel_notice"))]
        if len(batch) < 1000:
            return out
        offset += 1000


def hold_cancel_notices(source_id: Any, items: List[Dict[str, Any]], live: int,
                        writer: str = "scraper", keep_ids: Optional[Iterable[Any]] = None,
                        count: Optional[int] = None, take_down: bool = True) -> Dict[str, Any]:
    """D4-BRK: hold one run's labels of a source that tripped the brake. `items` = [{conference_id, notice, booking_url,
    title}] (one per event, the notices the run would have shown). Records one held entry per event (the items, plus every
    live row of the source already showing one of the held sentences), then takes those shown labels down. Writes NO label.
    Returns {"held": [ids recorded or already held], "taken_down": [{conference_id, title, notice}], "sentences": [...],
    "recorded": n, "error": None | text}. Never raises.
    FIX1 (H3): `keep_ids` = rows whose stored label the owner approved (never taken down); `count` = the brake's count
    (proposals + same-sentence labels already shown / held, H1) recorded as held.changes."""
    out: Dict[str, Any] = {"held": [], "taken_down": [], "sentences": [], "recorded": 0, "error": None}
    run_id = current_run_id()
    keep = {str(k) for k in (keep_ids or ())}
    n = count if count is not None else len({i.get("conference_id") for i in items})
    meta = {"live": int(live or 0), "limit": CANCEL_BRAKE_MAX_EVENTS, "changes": n}
    held_norms = {cancel_notice_norm(i.get("notice")) for i in items} - {None}
    seen_s: List[str] = []
    for i in items:
        t = cancel_notice_text(i.get("notice"))
        if t and t.casefold() not in {s.casefold() for s in seen_s}:
            seen_s.append(t)
    out["sentences"] = seen_s
    try:
        stored_rows = _cancel_notice_rows(source_id)
    except Exception as e:  # noqa: BLE001 - without the stored labels nothing is taken down and nothing is recorded
        out["error"] = f"stored labels unreadable ({type(e).__name__})"
        logger.error(f"CANCEL NOTICE HELD source {source_id}: {out['error']}; no label written, none taken down; "
                     f"the run's notices are proposed again next run")
        return out
    stored = {r["id"]: r for r in stored_rows}
    takedown = {r["id"]: r for r in stored_rows
                if take_down and not r.get("archived") and cancel_notice_norm(r.get("cancel_notice")) in held_norms
                and str(r["id"]) not in keep}          # FIX2 (NEW-3): take_down=False after an incomplete context read
    entries: List[Tuple[Any, str, Optional[str]]] = []          # (conference_id, sentence, booking_url)
    done: Set[Any] = set()
    for i in items:
        cid = i.get("conference_id")
        t = cancel_notice_text(i.get("notice"))
        if cid is None or not t or cid in done:
            continue
        done.add(cid)
        entries.append((cid, t, i.get("booking_url")))
    for cid, r in takedown.items():
        if cid not in done:
            done.add(cid)
            entries.append((cid, cancel_notice_text(r.get("cancel_notice")), None))
    try:
        idx = quarantine.held_index(supabase, source_id=source_id, field=CANCEL_NOTICE_FIELD)
    except Exception as e:  # noqa: BLE001 - more entries, never fewer
        logger.warning(f"CANCEL NOTICE HELD source {source_id}: held entries unreadable ({type(e).__name__})")
        idx = {}
    rows = []
    for cid, t, url in entries:
        was = cancel_notice_text((stored.get(cid) or {}).get("cancel_notice"))
        after = None if cid in takedown else was
        key = _brake_key(t)
        out["held"].append(cid)
        if quarantine.held_seen(idx, "conferences", cid, CANCEL_NOTICE_FIELD, key, _brake_key(after)):
            continue                                   # waiting already (same stored value) or rejected by the owner
        rows.append(quarantine.make_row(
            run_id=run_id, source_id=source_id, table_name="conferences", reason_code=CANCEL_HOLD_REASON, writer=writer,
            row_id=cid, conference_id=cid, field=CANCEL_NOTICE_FIELD, old_value=after,
            new_value={"proposed": t, "written": t, "key": key, "group": f"{run_id}|{cid}|{CANCEL_NOTICE_FIELD}",
                       "held": meta, "booking_url": url, "cancel_brake": True,
                       "taken_down": was if cid in takedown else None}))
    try:
        out["recorded"] = len(quarantine.record_held(supabase, rows)) if rows else 0
    except Exception as e:  # noqa: BLE001 - QuarantineUnavailable or an insert failure: hold, but take nothing down
        out["error"] = f"hold records not written ({type(e).__name__})"
        out["held"] = []
        logger.error(f"CANCEL NOTICE HELD source {source_id}: {out['error']} - no label written and none taken down "
                     f"(apply migration 20261211000001); the run's notices are proposed again next run")
        return out
    for cid, r in sorted(takedown.items(), key=lambda kv: str(kv[0])):
        if set_cancel_notice(None, cid, None, source_id=source_id, stored=r.get("cancel_notice")):
            out["taken_down"].append({"conference_id": cid, "title": r.get("conference_name"),
                                      "notice": cancel_notice_text(r.get("cancel_notice"))})
    return out


# ---- D4-BRK fix wave 1 (blind review): ONE per-source decision for every writer that would SHOW a label (the nightly
# scraper run, tools/unarchive_listing_drops.py restores, an approved held un-archive - M2).
#  * H1 (foreman Level 2): the count is the number of LIVE rows that would show a label with one of tonight's sentences
#    after this decision = tonight's counted proposals + stored live labels with the same (normalised) sentence that were
#    not re-read tonight + (Level 2, this ticket) live rows whose OPEN or REJECTED label hold carries the same sentence -
#    so a strip re-read one or two pages a night (weekly rotation) trips, and keeps tripping after a hold took the earlier
#    labels down. Owner-approved labels (H3) never count. Same > 3 rule.
#  * H2 (the RD4 rule of _brake_flush): a proposal identical to an entry still held over the value stored now, or rejected
#    by the owner, is neither shown nor counted (quarantine.held_seen).
#  * H3: a row whose stored label equals a sentence the owner approved for it is left out of the count and is never taken
#    down; re-reading it shows it as before.
#  * Reads fail closed: if the stored labels / held entries cannot be read, nothing is shown (all held).
def cancel_brake_context(source_id: Any) -> Dict[str, Any]:
    """Everything the decision reads for one source: {"live", "stored" (rows with a label), "idx" (held_index of field
    cancel_notice), "entries" (held label entries incl. decided), "error"}. Never raises."""
    out: Dict[str, Any] = {"live": 0, "stored": [], "idx": {}, "entries": [], "error": None, "held_read": False}
    try:
        out["live"] = int(count_live_events(source_id) or 0)
    except Exception as e:  # noqa: BLE001 - 0 live = the strictest limit
        logger.error(f"CANCEL NOTICE source {source_id}: live events not countable ({type(e).__name__}); limit uses 0")
        out["live"] = 0
    try:
        out["stored"] = _cancel_notice_rows(source_id)
        if quarantine.held_available(supabase):
            out["idx"] = quarantine.held_index(supabase, source_id=source_id, field=CANCEL_NOTICE_FIELD)
            out["entries"] = [e for e in quarantine.fetch_held(supabase, source_id=source_id, field=CANCEL_NOTICE_FIELD,
                                                               include_decided=True) if _cancel_hold_entry(e)]
            out["held_read"] = True     # D4-R3 LOW: approvals known -> a take-down may spare them (else never take down)
    except Exception as e:  # noqa: BLE001
        out["error"] = f"stored labels / held labels unreadable ({type(e).__name__})"
    return out


def _live_ids(ids: Iterable[Any]) -> Optional[Set[str]]:
    """str ids of `ids` that are archived = false now; None when unreadable."""
    ids = sorted({i for i in ids if i is not None}, key=str)
    out: Set[str] = set()
    try:
        for k in range(0, len(ids), 200):
            for r in (supabase.table("conferences").select("id,archived").in_("id", ids[k:k + 200]).execute().data or []):
                if not r.get("archived"):
                    out.add(str(r.get("id")))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"CANCEL NOTICE: live state of held rows unreadable ({type(e).__name__})")
        return None
    return out


def cancel_brake_plan(source_id: Any, items: List[Dict[str, Any]], bctx: Dict[str, Any]) -> Dict[str, Any]:
    """The decision (reads only `bctx`, plus the live state of rows that only a held label ties in). `items` = the labels a
    writer would show: [{conference_id, notice, ...}] (one per event). Returns {"show": items to write when the brake does
    not trip (in order), "exempt": approved items (always written), "counted": items that count, "dropped": items already
    held / rejected, "standing": stored live rows with a counted sentence not re-read, "pending": ids tied in by a held
    label, "approved": ids of rows showing an approved label, "count", "live", "limit", "trips"}."""
    stored = {str(r.get("id")): r for r in bctx.get("stored") or []}
    now = datetime.now(timezone.utc).isoformat()
    approved: Dict[str, Set[str]] = {}
    pending: Dict[str, Set[str]] = {}
    raw_id: Dict[str, Any] = {}
    for e in bctx.get("entries") or []:
        cid = str(e.get("conference_id"))
        raw_id[cid] = e.get("conference_id")
        s = cancel_notice_norm(_held_nv(e).get("proposed"))
        if not s:
            continue
        if e.get("decision") == "approved":
            approved.setdefault(cid, set()).add(s)
        elif not e.get("decided_at") or (e.get("decision") == "rejected"
                                         and not (e.get("expires_at") and str(e["expires_at"]) < now)):
            pending.setdefault(cid, set()).add(s)

    def is_approved(cid: Any, text: Any) -> bool:
        n = cancel_notice_norm(text)
        return bool(n) and n in approved.get(str(cid), ())

    show, exempt, counted, dropped = [], [], [], []
    read = {str(i.get("conference_id")) for i in items}
    for it in items:
        cid, text = it.get("conference_id"), cancel_notice_text(it.get("notice"))
        if not text:
            continue
        cur = cancel_notice_text((stored.get(str(cid)) or {}).get("cancel_notice"))
        if quarantine.held_seen(bctx.get("idx") or {}, "conferences", cid, CANCEL_NOTICE_FIELD, _brake_key(text),
                                _brake_key(cur)):
            dropped.append(it)
            continue
        show.append(it)
        if cur and cancel_notice_norm(cur) == cancel_notice_norm(text) and is_approved(cid, cur):
            exempt.append(it)
        else:
            counted.append(it)
    sentences = {cancel_notice_norm(i.get("notice")) for i in counted} - {None}
    standing = [r for k, r in stored.items() if not r.get("archived") and k not in read
                and cancel_notice_norm(r.get("cancel_notice")) in sentences and not is_approved(k, r.get("cancel_notice"))]
    standing_ids = {str(r.get("id")) for r in standing}
    tied = {k for k, ss in pending.items() if ss & sentences and k not in read and k not in standing_ids
            and not is_approved(k, (stored.get(k) or {}).get("cancel_notice"))}
    # FIX2 (NEW-2): a row re-read tonight whose proposal was dropped because its label is already held / rejected still
    # carries the sentence - it counts like a held row that was not re-read (each live row once)
    for it in dropped:
        k = str(it.get("conference_id"))
        if (cancel_notice_norm(it.get("notice")) in sentences and k not in standing_ids
                and not is_approved(k, (stored.get(k) or {}).get("cancel_notice"))):
            tied.add(k)
            raw_id.setdefault(k, it.get("conference_id"))
    pend: List[str] = []
    if tied:
        live_now = _live_ids(raw_id.get(k, k) for k in tied)
        pend = sorted(tied if live_now is None else (tied & live_now))
    live = int(bctx.get("live") or 0)
    count = len({str(i.get("conference_id")) for i in counted}) + len(standing) + len(pend)
    trips = bool(bctx.get("error")) or (count > 0 and cancel_brake_trips(count))
    return {"show": show, "exempt": exempt, "counted": counted, "dropped": dropped, "standing": standing, "pending": pend,
            "approved": sorted(k for k, r in stored.items() if is_approved(k, r.get("cancel_notice"))),
            "count": count, "live": live, "limit": CANCEL_BRAKE_MAX_EVENTS, "trips": trips}


def decide_cancel_notices(source_id: Any, items: List[Dict[str, Any]], writer: str = "scraper") -> Dict[str, Any]:
    """D4-BRK: show or hold the labels one writer would show for ONE source. `items` = [{ctx, conference_id, notice,
    booking_url, stored, name}] in write order. Under the limit every item not already held / rejected is written exactly as
    D3 (set_cancel_notice(ctx, id, sentence, source_id, booking_url, stored)); over it only approved labels are written and
    the rest is held (hold_cancel_notices). Returns {"shown": [items written], "dropped": [items], "hold": None | {n,
    proposed, standing, pending, live, limit, sentences, events, taken_down, error}}. Never raises."""
    out: Dict[str, Any] = {"shown": [], "dropped": [], "hold": None}
    if not items:
        return out
    bctx = cancel_brake_context(source_id)
    plan = cancel_brake_plan(source_id, items, bctx)
    out["dropped"] = plan["dropped"]

    def _write(it):
        try:
            set_cancel_notice(it.get("ctx"), it["conference_id"], it["notice"], source_id=source_id,
                              booking_url=it.get("booking_url"), stored=it.get("stored", "unknown"))
            out["shown"].append(it)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"cancel_notice not applied for id={it.get('conference_id')}: {type(e).__name__}: {e}")

    if not plan["trips"]:
        for it in plan["show"]:
            _write(it)
        return out
    for it in plan["exempt"]:
        _write(it)
    if bctx.get("error"):
        # FIX2 (NEW-3): without a complete read the approvals are unknown - hold the proposals, take NOTHING down
        logger.error(f"CANCEL NOTICE HELD source {source_id}: {bctx['error']}; no label written and none taken down")
    rep = hold_cancel_notices(source_id, [{"conference_id": i["conference_id"], "notice": i["notice"],
                                           "booking_url": i.get("booking_url"), "title": i.get("name")}
                                          for i in plan["counted"]], plan["live"], writer=writer,
                              keep_ids=plan["approved"], count=plan["count"], take_down=not bctx.get("error") and bool(bctx.get("held_read")))
    sentences = list(rep.get("sentences") or []) or list(dict.fromkeys(cancel_notice_text(i["notice"]) for i in plan["counted"]))
    out["hold"] = {"n": plan["count"], "proposed": len(plan["counted"]), "standing": len(plan["standing"]),
                   "pending": len(plan["pending"]), "live": plan["live"], "limit": plan["limit"], "sentences": sentences,
                   "events": [{"conference_id": i["conference_id"], "title": i.get("name")} for i in plan["counted"]],
                   "taken_down": list(rep.get("taken_down") or []), "error": rep.get("error") or bctx.get("error")}
    return out


def close_cancel_holds(source_id: Any, conference_ids: Iterable[Any]) -> int:
    """FIX2 (NEW-4): a complete read of the row's own page found NO notice - its OPEN label holds no longer stand: they are
    closed as 'superseded' (they stop counting toward the brake and leave the owner's queue). Rejected / approved entries are
    untouched. One read of the source's open label holds per call. Returns the number closed; fail soft (logged, 0)."""
    want = {str(c) for c in conference_ids or () if c is not None}
    if not want:
        return 0
    try:
        if not quarantine.held_available(supabase):
            return 0
        ids = [r["id"] for r in quarantine.fetch_held(supabase, source_id=source_id, field=CANCEL_NOTICE_FIELD)
               if _cancel_hold_entry(r) and quarantine.held_open(r) and str(r.get("conference_id")) in want]
        if ids:
            quarantine.mark_decided(supabase, ids, quarantine.SUPERSEDED)
            logger.info(f"CANCEL NOTICE source {source_id}: {len(ids)} open label hold(s) closed - the page no longer "
                        f"shows a notice")
        return len(ids)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"CANCEL NOTICE source {source_id}: open label holds not closed ({type(e).__name__})")
        return 0


def stamp_remediation_attempt(conference_id: int) -> None:
    """The remediator's row-rotation bookkeeping: set `remediation_attempted_at` = now (UTC). Unconditional: no data
    contract, no compare-and-swap, no quarantine - it is a timestamp about the remediator's own visit, never a value about
    the event. Raises nothing the caller must handle beyond the client's own errors (the runner logs and goes on)."""
    supabase.table("conferences").update(
        {"remediation_attempted_at": datetime.now(timezone.utc).isoformat()}).eq("id", conference_id).execute()


def unarchive_conference(conference_id: int, reason: str, ctx=None) -> bool:
    """A re-read that finds future dates un-archives the row (F2). Logs the change; contract ON copies the old
    `archived = true` to data_quarantine first (and needs `ctx`). Compare-and-swap on archived = true. True when it landed."""
    on, source_id = _contract_on_for(conference_id, ctx=ctx)
    row = _read_conference(conference_id, "id,source_id,conference_name,archived")
    if row is None or not row.get("archived"):
        return False
    copies = []
    if on:
        ctx = _need_ctx(ctx, f"unarchive_conference id={conference_id}", source_id)
        copies = [_qrow(ctx, source_id, "conferences", reason or "unarchived", row_id=conference_id,
                        conference_id=conference_id, field="archived", old=True, new={"proposed": False, "written": False})]
    bs = _brake_session_for(conference_id, ctx)
    if bs is not None and _brake_stage_conference(
            bs, conference_id, source_id if source_id is not None else row.get("source_id"),
            {"archived": False, "updated_at": datetime.utcnow().isoformat()}, row, copies, cas={"archived": True},
            writer=getattr(ctx, "writer", None)):
        logger.info(f"unarchive id={conference_id} {str(row.get('conference_name'))[:50]!r}: {reason} -> staged (brake)")
        return True
    quarantine.record(supabase, copies)
    res = (supabase.table("conferences").update({"archived": False, "updated_at": datetime.utcnow().isoformat()})
           .eq("id", conference_id).eq("archived", True).execute())
    landed = bool(res.data)
    logger.info(f"unarchive id={conference_id} {str(row.get('conference_name'))[:50]!r}: {reason} -> {'done' if landed else 'row changed'}")
    return landed


def mark_restored_live(conference_id: Any) -> bool:
    """D3-FX2 (H4): a row an owner restore un-archived after its own page was read fine (tools/unarchive_listing_drops
    page_ok - a notice-only page included - or an approved held un-archive) must STAY live: the read bookkeeping
    archive_stale_conferences / unlisted_future_verdict judge on is reset - last_seen_at = now (not a stale candidate for
    14 days), last_detail_outcome = 'ok' + last_detail_attempt_at = now (never the 'gone' verdict of an old error_page read),
    gone_on = NULL (the CPD functions). last_detail_at and detail_hash are NOT moved, so the nightly read re-reads the row
    first. Written only while the row is live (compare-and-swap on archived = false): a brake-held (still archived) row is
    never touched. Bookkeeping: no contract, no quarantine. True when written; fail soft (logged, never raised)."""
    if conference_id is None:
        return False
    now = datetime.utcnow().isoformat()
    try:
        if _detail_columns_exist():
            patch = {"last_seen_at": now, "last_detail_outcome": "ok", "last_detail_attempt_at": now}
        else:
            patch = {"last_seen_at": now}
        res = supabase.table("conferences").update(patch).eq("id", conference_id).eq("archived", False).execute()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"restore bookkeeping failed for id={conference_id}: {type(e).__name__}: {str(e)[:160]}")
        return False
    if not res.data:
        return False
    _mark_gone_on(conference_id, "ok")
    return True


def source_facts(source_id: int) -> Dict[str, Any]:
    """{'abstract_deadline_counts': {iso date: number of live events of the source carrying it}} for ContractContext.
    source_facts. Cached per process (= per run); reset_source_facts_cache() clears it."""
    if source_id in _SOURCE_FACTS:
        return _SOURCE_FACTS[source_id]
    counts: Dict[str, int] = {}
    offset, page = 0, 1000
    while True:
        batch = (supabase.table("conferences").select("abstract_deadline").eq("source_id", source_id)
                 .eq("archived", False).not_.is_("abstract_deadline", "null")
                 .order("id").range(offset, offset + page - 1).execute().data or [])
        for r in batch:
            d = str(r.get("abstract_deadline") or "")[:10]
            if d:
                counts[d] = counts.get(d, 0) + 1
        if len(batch) < page:
            break
        offset += page
    _SOURCE_FACTS[source_id] = {"abstract_deadline_counts": counts}
    _open_flags(source_id)        # OR-FW2: warm the source's open-flag cache once per run (fail soft) for clear_confirmed_flags
    return _SOURCE_FACTS[source_id]


def flagged_fields(conference_id: int, days: int = 30) -> Set[str]:
    """Fields the contract refused for this row in the last `days` days that were not restored (data_quarantine). The
    remediator (F4) may write a non-NULL field only when it is in this set. {} when the holding table cannot be read."""
    return quarantine.flagged_fields(supabase, conference_id, days)


# ======================================================================================================================
# OR-TA: persisted "kept unconfirmed" flags (public.contract_flags, migration by ticket OR-TD). One row per (conference, field):
# a stored value the contract kept although tonight's write could not confirm it (stored_value_kept_unconfirmed), or stored
# tiers kept after an incomplete read (stored_tiers_kept_unconfirmed, field 'pricing_tiers'). Cleared when a later write
# evidences the field / a complete tier read replaces or re-finds the tiers. Fail soft: a missing table (PGRST205 / 42P01)
# is ONE warning per process and the scrape goes on; any other failure is a warning per call. Never raises.
# ======================================================================================================================
CONTRACT_FLAGS_TABLE = "contract_flags"
PRICING_FLAG_FIELD = "pricing_tiers"
_FLAGS_MISSING_CODES = ("PGRST205", "42P01")
# both caches are per client (id(supabase)): a test / pre-flight that swaps the client starts clean
_FLAGS_MISSING: Set[int] = set()                         # clients whose contract_flags table is missing (warned once)
_OPEN_FLAGS: Dict[tuple, Optional[Set[tuple]]] = {}      # (client, source id) -> {(conference_id, field)} (None = unknown)


def _flags_table_missing(e: Exception) -> bool:
    text = f"{getattr(e, 'code', '')} {e}"
    return any(c in text for c in _FLAGS_MISSING_CODES) or "Could not find the table" in text


def _flags_unavailable(e: Exception, what: str) -> None:
    if _flags_table_missing(e):
        if id(supabase) not in _FLAGS_MISSING:
            logger.warning(f"{CONTRACT_FLAGS_TABLE} table not found (migration OR-TD not applied); kept-unconfirmed flags are "
                           f"counted and logged but not persisted this run")
        _FLAGS_MISSING.add(id(supabase))
    else:
        logger.warning(f"{CONTRACT_FLAGS_TABLE} {what} failed ({type(e).__name__}: {str(e)[:160]}); flag not persisted")


def reset_contract_flags_cache() -> None:
    _FLAGS_MISSING.clear()
    _OPEN_FLAGS.clear()


def _open_flags(source_id: Any) -> Optional[Set[tuple]]:
    """{(conference_id, field)} of the source's open flags, read once per process (None = could not be read: clears are then
    sent unconditionally)."""
    key = (id(supabase), source_id)
    if key in _OPEN_FLAGS:
        return _OPEN_FLAGS[key]
    out: Optional[Set[tuple]] = set()
    try:
        offset, page = 0, 1000
        while True:
            batch = (supabase.table(CONTRACT_FLAGS_TABLE).select("conference_id,field").eq("source_id", source_id)
                     .range(offset, offset + page - 1).execute().data or [])
            out |= {(r.get("conference_id"), r.get("field")) for r in batch}
            if len(batch) < page:
                break
            offset += page
    except Exception as e:  # noqa: BLE001
        out = set() if _flags_table_missing(e) else None     # no table: nothing to clear
    _OPEN_FLAGS[key] = out
    return out


def record_contract_flag(ctx, conference_id: Any, field: str, reason_code: str, detail: str = "",
                         stored_value: Any = None, source_id: Any = None) -> bool:
    """Upsert the flag (conference_id, field): a new row starts first_flagged_on = last_flagged_on = ctx.today; an open one
    moves last_flagged_on / reason_code / detail / stored_value (first_flagged_on kept). `stored_value` = str() of the kept
    value, <= 200 chars (public event facts only). True when written. Fail soft (see the block comment)."""
    if id(supabase) in _FLAGS_MISSING or conference_id is None or not field:
        return False
    sid = source_id if source_id is not None else getattr(ctx, "source_id", None)
    if sid is None:
        return False
    today = getattr(ctx, "today", None) or date.today()
    today = today.isoformat() if hasattr(today, "isoformat") else str(today)[:10]
    upd = {"source_id": sid, "reason_code": reason_code, "detail": (str(detail or "")[:500] or None),
           "stored_value": None if stored_value in (None, "") else str(stored_value)[:200],
           "last_flagged_on": today, "updated_at": datetime.utcnow().isoformat()}
    try:
        res = (supabase.table(CONTRACT_FLAGS_TABLE).update(upd).eq("conference_id", conference_id).eq("field", field)
               .execute())
        if not res.data:
            try:
                supabase.table(CONTRACT_FLAGS_TABLE).insert(
                    {"conference_id": conference_id, "field": field, **upd, "first_flagged_on": today}).execute()
            except Exception as e:  # noqa: BLE001 - another writer inserted it first: move its dates instead
                if "23505" not in f"{getattr(e, 'code', '')} {e}":
                    raise
                (supabase.table(CONTRACT_FLAGS_TABLE).update(upd).eq("conference_id", conference_id).eq("field", field)
                 .execute())
    except Exception as e:  # noqa: BLE001
        _flags_unavailable(e, "write")
        return False
    known = _OPEN_FLAGS.get((id(supabase), sid))
    if known is not None:
        known.add((conference_id, field))
    return True


def clear_contract_flag(conference_id: Any, field: str, source_id: Any = None) -> bool:
    """Delete the flag (conference_id, field) - the field was evidenced / its tiers confirmed. A source whose open flags are
    known sends no delete for a flag it does not have. True when a delete was sent. Fail soft."""
    if id(supabase) in _FLAGS_MISSING or conference_id is None or not field:
        return False
    known = _open_flags(source_id) if source_id is not None else None
    if known is not None and (conference_id, field) not in known:
        return False
    try:
        supabase.table(CONTRACT_FLAGS_TABLE).delete().eq("conference_id", conference_id).eq("field", field).execute()
    except Exception as e:  # noqa: BLE001
        _flags_unavailable(e, "clear")
        return False
    if known is not None:
        known.discard((conference_id, field))
    return True


SELF_CHECK_FLAG = "page_shows_more"


def save_self_checks(ctx, source_id: Any, checks: Dict[str, list], events_missed: Iterable[str] = ()) -> int:
    """extractors/self_check.py: {event URL: [(field, what its page says)]} -> one flag per event and field, cleared once the
    read agrees. An abstract line is flagged only when the nightly abstract reader has had its week and stored nothing.
    `events_missed` (events on the site the reader did not list) sit on the source's first event. Returns the open flags."""
    from extractors.self_check import FIELDS, not_yet_held
    if events_missed:
        gone = (supabase.table("conferences").select("conference_name,start_date").eq("source_id", source_id).eq("archived", True).execute()).data or []
        events_missed = not_yet_held(events_missed, [f"{r.get('conference_name')} {str(r.get('start_date') or '')[:4]}" for r in gone])
    rows = (supabase.table("conferences").select("id,source_url,created_at,abstract_deadline,abstract_open,abstract_deadline_note")
            .eq("source_id", source_id).eq("archived", False).order("id").execute()).data or []
    n = 0
    for i, row in enumerate(rows):
        found = checks.get(row.get("source_url"))
        if found is None and not (i == 0 and events_missed):
            continue
        by = dict(found or [])
        week_old = str(row.get("created_at") or "")[:10] <= (date.today() - timedelta(days=8)).isoformat()
        if not week_old or any(row.get(k) for k in ("abstract_deadline", "abstract_open", "abstract_deadline_note")):
            by.pop("check:abstracts", None)
        if i == 0 and events_missed:
            by["check:events"] = f"{len(list(events_missed))} event(s) on the site were not read: " + "; ".join(events_missed)
        for f in FIELDS:
            if f in by:
                logger.warning(f"SELF-CHECK source {source_id} #{row['id']} {f[6:]}: {by[f][:200]}")
                n += bool(record_contract_flag(ctx, row["id"], f, SELF_CHECK_FLAG, by[f], None, source_id))
            elif found is not None or f == "check:events":
                clear_contract_flag(row["id"], f, source_id)
    have = {r.get("source_url") for r in rows}
    for url, found in checks.items():                      # not stored (a rehearsal, a refused insert): the log still says it
        if url not in have:
            for f, says in found or []:
                logger.warning(f"SELF-CHECK source {source_id} {url} {f[6:]}: {says[:200]}")
    return n


# OR-FW2: fields whose flag only EVIDENCE clears (a value read again without its evidence is still unconfirmed)
EVIDENCE_ONLY_FLAG_FIELDS = frozenset(data_contract.EVIDENCE_FIELDS) | {PRICING_FLAG_FIELD}


def clear_confirmed_flags(conference_id: Any, source_id: Any, fields: Iterable[str]) -> int:
    """OR-FW2: a contract-on re-read that writes nothing (every value equal to the stored row) still re-confirms the values it
    returned: their open kept-unconfirmed flags are cleared - except EVIDENCE_ONLY_FLAG_FIELDS (venue_name, city, cpd_points,
    abstract_deadline, pricing_tiers), which clear only when a write finds their evidence. Uses ONLY the source's open-flag
    cache (warmed by source_facts at the start of the run; nothing cached -> nothing cleared, no extra read). Returns the
    number of flags cleared. Contract off / any failure -> 0 (fail soft)."""
    try:
        if conference_id is None or not _contract_env_active() or not data_contract.contract_on(source_id):
            return 0
        known = _OPEN_FLAGS.get((id(supabase), source_id))
        if not known:
            return 0
        n = 0
        for f in sorted(set(fields or ()) - EVIDENCE_ONLY_FLAG_FIELDS):
            if (conference_id, f) in known and clear_contract_flag(conference_id, f, source_id):
                n += 1
        return n
    except Exception as e:  # noqa: BLE001
        logger.warning(f"clear_confirmed_flags {conference_id}: {type(e).__name__}: {e}")
        return 0


def _conference_flags_after_judge(ctx, source_id, conference_id, existing: Optional[Dict[str, Any]], verdict,
                                  extra: Iterable = (), only_fields: Optional[Set[str]] = None,
                                  confirmed: Optional[Iterable[str]] = None) -> None:
    """Log / count and persist the verdict's kept-unconfirmed flags (+ `extra` (field, stored, detail) of the update path's
    null guard); clear the flag of every field this write evidenced, that a specific rule removed, that a different value
    replaced, or (OR-FW1 N1) that tonight's read returned again with its stored value (`confirmed`) - unless this write
    flags it again."""
    flagged: Dict[str, tuple] = {}
    for r in getattr(verdict, "flags", None) or []:
        flagged[r.field] = (r.old_value, r.detail)
    for f, stored, detail in extra:
        prev = flagged.get(f)
        flagged[f] = (stored, f"{detail}; {prev[1]}" if prev and prev[1] else detail)
    for f, (stored, detail) in flagged.items():
        if only_fields is not None and f not in only_fields:
            continue
        _log_rejection(ctx, source_id, f"id={conference_id}", "conferences", f, data_contract.STORED_VALUE_KEPT_UNCONFIRMED,
                       detail)
        record_contract_flag(ctx, conference_id, f, data_contract.STORED_VALUE_KEPT_UNCONFIRMED, detail, stored, source_id)
    done = set(verdict.evidence or {})
    done |= {f for f, v in (verdict.row or {}).items()
             if v != (existing or {}).get(f) and not (v in (None, "") and (existing or {}).get(f) in (None, ""))}
    done |= {f for f in (confirmed or ()) if (existing or {}).get(f) not in (None, "")}
    for f in done - set(flagged):
        if only_fields is None or f in only_fields:
            clear_contract_flag(conference_id, f, source_id)


def _tiers_summary(tiers: List[Dict[str, Any]]) -> str:
    return " | ".join(f"{' '.join(str(t.get('tier_label') or '').split())[:40]} {t.get('price_gbp')} {t.get('currency') or ''}"
                      .strip() for t in tiers)[:200]


# ======================================================================================================================
# Remediator write paths (moved from remediator/runner.py: _patch_row and the two tier RPC wrappers)
# ======================================================================================================================
REPLACE_TIERS_RPC = "remediator_replace_tiers_if_zero_or_generic"
INSERT_TIERS_RPC = "remediator_insert_tiers_if_empty"
_RPC_ABSENT_CODES = ("PGRST202", "42883")
_REPLACE_RPC: Dict[str, bool] = {}
_REMEDIATOR_PROVENANCE_FIELDS = {"venue_name": "venue", "city": "venue", "abstract_status": "abstract"}


def replace_rpc_available() -> bool:
    """True when the replace-tiers DB function exists. Probed with a no-op call (conference id 0 does not exist: the function
    returns 0 and changes nothing); cached per process. Only PGRST202 / 42883 mean absent; any other error is also treated as
    unavailable for this run (we cannot tell), with its own log line."""
    if "ok" in _REPLACE_RPC:
        return _REPLACE_RPC["ok"]
    try:
        supabase.rpc(REPLACE_TIERS_RPC, {"p_conference_id": 0, "p_tiers": []}).execute()
        _REPLACE_RPC["ok"] = True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        if any(c in text for c in _RPC_ABSENT_CODES) or "Could not find the function" in text:
            logger.warning("remediator: %s is not installed yet (migration 20261027000001 pending): "
                           "skipping zero/partial pricing rows this run", REPLACE_TIERS_RPC)
        else:
            logger.warning("remediator: %s probe failed (%s): skipping zero/partial pricing rows this run",
                           REPLACE_TIERS_RPC, str(e)[:120])
        _REPLACE_RPC["ok"] = False
    return _REPLACE_RPC["ok"]


def _location_companions(row: Optional[dict], field: str, value: Any) -> dict:
    """{col: (new, read)} for the location columns that must be written WITH a city / venue_name patch.

    The scraper's hash fast-skip never re-normalises a row, so a city written alone leaves region / country stale.
    `row` is the conferences row as read. Returns {} when the normaliser cannot run (the plain patch is then used)."""
    if not row:
        return {}
    try:
        merged = {**row, field: value}
        include_country = "country" in row
        res = location.normalise(merged.get("venue_name"), merged.get("city"), merged.get("region"),
                                 merged.get("address_text"), merged.get("event_format"), merged.get("conference_name"),
                                 prior_country=row.get("country"))
    except Exception as e:  # noqa: BLE001 - never lose a fix over the normaliser
        logger.warning(f"remediator: location normaliser failed ({type(e).__name__}: {e}); plain {field} patch")
        return {}
    out = {}
    cols = ("city", "region") + (("country",) if include_country else ())
    for col in cols:
        new = getattr(res, col)
        if col == field:
            new = new or value
        if col != field and (new or None) == (row.get(col) or None):
            continue
        out[col] = (new, row.get(col))
    return out


def _skip_changed(conference_id: int, field: str) -> bool:
    logger.warning(f"remediator: skipped {conference_id}.{field}: row changed since read")
    return False


def _remediator_ctx(ctx, method: str, field: Optional[str] = None):
    """A copy of the caller's context with writer 'remediator' and the evidence method of this write."""
    import dataclasses
    methods = dict(ctx.methods)
    if field:
        methods.setdefault(field, method)
    return dataclasses.replace(ctx, writer="remediator", methods=methods)


def remediator_patch(conference_id: int, field: str, value: Any, expected: Any, ctx, evidence_cols: Optional[dict] = None,
                     existing: Optional[dict] = None, method: str = "remediator") -> bool:
    """Apply one remediator patch to the conferences row. True only if it landed.

    Compare-and-swap (as runner._patch_row did): conditional on the stored value still being what the remediator read
    (`expected`; None means the column was NULL). `field == 'abstract_status'`: `value` is a dict of the abstract columns to
    set and `expected` the row as read (all three abstract columns must still match). venue_name / city / abstract_status need
    `evidence_cols` (venue_evidence_url / venue_evidence_identity or the abstract_ pair, identity own_page|strong) - no
    evidence, no write. city / venue_name also write the location companions (region / country) under the same CAS.
    A description is never patched here (only the description writer publishes).

    Contract ON for the row's source (`ctx` required, writer forced to 'remediator'): the patch is judged by
    check_conference against `existing` (else read); a refusal of the requested field writes nothing, copies the refused
    value to data_quarantine and returns False; accepted values are stored with field_evidence {method}."""
    if field == "description":
        logger.warning(f"remediator: description patch refused for {conference_id} (only the description writer publishes)")
        return False
    if field == "abstract_status" and _abstracts_reserved(ctx, existing, conference_id=conference_id):
        return False
    prefix = _REMEDIATOR_PROVENANCE_FIELDS.get(field)
    cols = dict(evidence_cols or {})
    if prefix is not None:
        url, ident = cols.get(f"{prefix}_evidence_url"), cols.get(f"{prefix}_evidence_identity")
        if not (url and ident in PROVENANCE_IDENTITIES):
            logger.warning(f"remediator: provenance_rejected {conference_id}.{field}: no evidence")
            return False
    on, source_id = _contract_on_for(conference_id, existing, ctx=ctx)
    if field == "specialty" and not on and not _specialty_unchanged(expected, value):
        logger.info(f"remediator: {data_contract.SPECIALTY_FILL_ONLY} {conference_id}: stored {str(expected)[:40]!r} kept")
        return False
    try:
        if field == "abstract_status":
            requested = dict(value)
            payload = {**requested, **cols}
            src = expected if isinstance(expected, dict) else {}
            cas = {c: src.get(c) for c in ("abstract_open", "abstract_deadline", "abstract_deadline_note")}
        else:
            requested = {field: value}
            payload = {field: value}
            companions = {}
            if field in ("venue_name", "city"):
                payload.update(cols)
                companions = _location_companions(existing, field, value)
                for col, (new, _read) in companions.items():
                    payload[col] = new
            cas = {field: expected}
            for col, (_new, read) in companions.items():
                if col != field:
                    cas[col] = read
        if on:
            ctx = _need_ctx(ctx, f"remediator_patch {conference_id}.{field}", source_id)
            rctx = _remediator_ctx(ctx, method, field)
            quarantine.require(supabase)
            ex = existing if existing is not None else _read_conference(conference_id)
            if ex is None:
                return _skip_changed(conference_id, field)
            bs = _brake_session_for(conference_id, rctx)
            deferred: Optional[List[Dict[str, Any]]] = [] if bs is not None else None
            # H3: the remediator writes only the requested field (+ companions); only its refusal / replacement is copied,
            # so nothing it never wrote can later count as "flagged"
            verdict, _ids = _judge_conference(payload, ex, rctx, source_id, f"id={conference_id}", conference_id,
                                              only_fields=set(requested), defer=deferred)
            if not verdict.reject_row:
                _conference_flags_after_judge(rctx, source_id, conference_id, ex, verdict, only_fields=set(requested))
            if verdict.reject_row or (set(requested) & verdict.rejected_fields):
                return False
            fe = _merge_field_evidence(ex, verdict)
            payload = {k: v for k, v in verdict.row.items() if k in payload or k in ("is_non_clinical", "event_type")}
            if any(k not in payload for k in requested):       # a requested key the verdict dropped: nothing to write
                return False
            # RD2 rule E: a stored region / country the companions replace gets its own holding-table copy
            ncopies = _normaliser_change_copies(rctx, source_id, conference_id, ex, payload)
            if fe is not None:
                payload["field_evidence"] = fe
            if bs is not None:
                if not _cas_still_holds(conference_id, cas):
                    quarantine.record(supabase, deferred or [])
                    return _skip_changed(conference_id, field)
                if _brake_stage_conference(bs, conference_id, source_id, payload, ex, (deferred or []) + ncopies, cas=cas,
                                           writer="remediator"):
                    return True                         # RD4: staged; brake_end() writes (CAS) or holds it
                quarantine.record(supabase, deferred or [])
            quarantine.record(supabase, ncopies)
        else:
            bs = _brake_session_for(conference_id, ctx)
            if bs is not None:
                if not _cas_still_holds(conference_id, cas):
                    return _skip_changed(conference_id, field)
                ex = existing if existing is not None else (_read_conference(conference_id) or {})
                if _brake_stage_conference(bs, conference_id, source_id if source_id is not None else ex.get("source_id"),
                                           payload, ex, [], cas=cas, writer="remediator"):
                    return True
        res = _apply_cas(supabase.table("conferences").update(payload).eq("id", conference_id), cas).execute()
        if not res.data:
            return _skip_changed(conference_id, field)
        return True
    except (ContractRequired, quarantine.QuarantineUnavailable):
        raise
    except Exception as e:  # noqa: BLE001
        logger.warning(f"remediator: patch failed for {conference_id}.{field}: {e}")
        return False


def _remediator_tier_rows(tiers: List[Dict[str, Any]], conference_id: int) -> List[Dict[str, Any]]:
    rows = []
    for t in tiers or []:
        if centre_charge.is_centre_charge_text(t.get("tier_label")):
            logger.info(f"remediator: conference {conference_id}: centre-charge tier dropped at write")
            continue
        row = {
            "tier_label": t["tier_label"],
            "price_gbp": t["price_gbp"],
            "currency": t.get("currency"),            # never defaulted; the DB rejects a missing one
            "is_early_bird": t.get("is_early_bird", False),
            "early_bird_deadline": t.get("early_bird_deadline"),
        }
        if t.get("evidence_url") and t.get("evidence_identity"):
            row.update(evidence_url=t["evidence_url"], evidence_identity=t["evidence_identity"], written_by="remediator")
        rows.append(row)
    return rows


def _remediator_tier_rpc(rpc: str, conference_id: int, tiers: List[Dict[str, Any]], ctx, conf: Optional[dict],
                         partial_read: bool = False) -> int:
    on, source_id = _contract_on_for(conference_id, conf, ctx=ctx)
    if on:
        ctx = _need_ctx(ctx, f"{rpc} conference={conference_id}", source_id)
        rctx = _remediator_ctx(ctx, "remediator")
        quarantine.require(supabase)
        c = conf if conf is not None else (_read_conference(conference_id) or {})
        kept, rejected, field_rejections = _check_tiers_boundary(tiers or [], c, rctx)
        quarantine.record(supabase, _refusal_copies(conference_id, rejected, field_rejections, rctx, source_id))
        if not kept:
            return 0
        if rpc == REPLACE_TIERS_RPC and not _remediator_may_replace(conference_id, kept, rejected, c, rctx, source_id,
                                                                    partial_read):
            return 0
        rows = [{k: v for k, v in r.items() if k != "conference_id"}
                for r in _tier_rows_contract(conference_id, kept, "remediator")]
    else:
        rctx = ctx
        rows = _remediator_tier_rows(tiers, conference_id)
    if not rows:
        return 0
    bs = _brake_session_for(conference_id, rctx)
    if bs is not None:
        stored = supabase.table("pricing_tiers").select("*").eq("conference_id", conference_id).execute().data or []
        if rpc == INSERT_TIERS_RPC and stored:
            return 0                                  # the RPC inserts only into an empty set: it would change nothing
        # RD4: staged; brake_end() runs the RPC (copies first) or holds the change
        op = _SetOp(conference_id, source_id, TIERS_FIELD, counted=True, old=stored, new=rows,
                    reason=REPLACED_BY_CONTRACT if stored else HELD_FILL, key=_tier_set_key(rows), old_key=_tier_set_key(stored),
                    data={"kind": "rpc", "rpc": rpc, "rows": rows, "replace": rpc == REPLACE_TIERS_RPC and on},
                    ctx=rctx, writer="remediator")
        _brake_stage_set(bs, op)
        return len(rows)
    return _run_tier_rpc(rpc, conference_id, rows, rctx, source_id, rpc == REPLACE_TIERS_RPC and on)


def _run_tier_rpc(rpc: str, conference_id: int, rows: List[Dict[str, Any]], rctx, source_id: Any, copy_stored: bool) -> int:
    """Call one tier RPC. `copy_stored` (contract-on replace): the stored tiers are copied BEFORE the RPC runs; the copies are
    dropped again when the RPC provably changed nothing."""
    copies: List[int] = []
    copied_ids: List[Any] = []
    if copy_stored:                                   # the tiers about to be replaced, copied BEFORE the RPC runs
        # M1: the reason that removes them (restore --reason replaced_by_contract finds every contract-judged replacement)
        copies, copied_ids = _quarantine_stored_tiers(rctx, source_id, conference_id, REPLACED_BY_CONTRACT)
    try:
        n = supabase.rpc(rpc, {"p_conference_id": conference_id, "p_tiers": rows}).execute().data
    except Exception as e:  # noqa: BLE001
        # S-M4: the call may have committed before the error reached us (a timeout after the replace): the copies are
        # dropped only when the copied tiers are provably still there, else kept (restorable)
        logger.warning(f"remediator: patch failed for {conference_id}.pricing: {e}")
        _discard_if_untouched(conference_id, copies, copied_ids)
        return 0
    if not (isinstance(n, int) and not isinstance(n, bool) and n > 0):
        if n != 0:
            logger.warning(f"remediator: unexpected tier rpc result for {conference_id}: {repr(n)[:80]}")
            _skip_changed(conference_id, "pricing")
            _discard_if_untouched(conference_id, copies, copied_ids)
            return 0
        _skip_changed(conference_id, "pricing")
        quarantine.discard(supabase, copies)          # a clean 0: nothing was replaced, nothing to restore
        return 0
    return n


def _remediator_may_replace(conference_id: int, kept: List[Dict[str, Any]], rejected, conf: Dict[str, Any], rctx,
                            source_id: Any, partial_read: bool) -> bool:
    """OR-TA (owner Q5, 2026-12-10): the remediator's replace RPC is under the same stored-tier rule as
    replace_pricing_tiers - the stored tiers (a lone GBP 0 'Free' tier or a single generic tier ARE stored values) are
    replaced only after a COMPLETE read of every page they came from (_stored_tiers_unconfirmed == []); otherwise nothing is
    replaced, the stored tiers stay and one stored_tiers_kept_unconfirmed flag is counted, logged and persisted. Nothing stored
    (the RPC then inserts) is always allowed."""
    stored = supabase.table("pricing_tiers").select("*").eq("conference_id", conference_id).execute().data or []
    if not stored:
        return True
    why, counts = _stored_tiers_unconfirmed(stored, kept, rejected, conf, rctx, False, partial_read)
    if not why:
        clear_contract_flag(conference_id, PRICING_FLAG_FIELD, source_id)
        return True
    if sorted(map(_tier_core, kept), key=repr) == sorted(map(_tier_core, stored), key=repr):
        clear_contract_flag(conference_id, PRICING_FLAG_FIELD, source_id)          # every stored price re-found
        return False
    detail = (f"remediator replace refused: conditions={','.join(why)}; stored={len(stored)}; new_not_written={len(kept)}"
              + "".join(f"; {k}={v}" for k, v in sorted(counts.items())))
    _log_rejection(rctx, source_id, f"conference={conference_id} stored tiers={len(stored)}", "pricing_tiers", None,
                   STORED_TIERS_KEPT_UNCONFIRMED, detail)
    record_contract_flag(rctx, conference_id, PRICING_FLAG_FIELD, STORED_TIERS_KEPT_UNCONFIRMED, detail,
                         _tiers_summary(stored), source_id)
    return False


def _discard_if_untouched(conference_id: int, copies: List[int], copied_ids: List[Any]) -> None:
    """Drop the copies only when every copied tier id is still stored (the RPC changed nothing); otherwise - or when that
    cannot be read - keep them."""
    if not copies:
        return
    try:
        have = {r.get("id") for r in (supabase.table("pricing_tiers").select("id").eq("conference_id", conference_id)
                                      .execute().data or [])}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"remediator: tiers of {conference_id} unreadable after a failed rpc ({e}); quarantine copies kept")
        return
    if copied_ids and all(i in have for i in copied_ids):
        quarantine.discard(supabase, copies)
    else:
        logger.warning(f"remediator: tiers of {conference_id} changed around a failed rpc; {len(copies)} quarantine copies kept")


def remediator_insert_tiers(conference_id: int, tiers: List[Dict[str, Any]], ctx, conf: Optional[dict] = None) -> int:
    """Insert tiers through RPC remediator_insert_tiers_if_empty (atomic; inserts only when the conference has no tiers,
    never deletes). Each tier carries its own evidence_url / evidence_identity (the RPC refuses a batch without). Contract ON:
    `ctx` required, check_tiers first (refused tiers copied to data_quarantine), evidence_text stored. Returns the number
    inserted (0 = nothing written: the row had tiers, the batch was refused, or the call failed)."""
    return _remediator_tier_rpc(INSERT_TIERS_RPC, conference_id, tiers, ctx, conf)


def remediator_replace_tiers(conference_id: int, tiers: List[Dict[str, Any]], ctx, conf: Optional[dict] = None,
                             partial_read: bool = False) -> int:
    """Replace an all-zero / single generic tier set through RPC remediator_replace_tiers_if_zero_or_generic. Contract ON:
    as remediator_insert_tiers; OR-TA: the stored tiers are replaced only after a COMPLETE read of every page they came from
    (the stored-tier rule of replace_pricing_tiers, _remediator_may_replace; `partial_read` True = the remediator's fee walk
    was incomplete) - else nothing is replaced and the row is flagged stored_tiers_kept_unconfirmed; the tiers that get
    replaced are copied to data_quarantine BEFORE the RPC (the copies are dropped again when the RPC changed nothing).
    Returns the number inserted."""
    return _remediator_tier_rpc(REPLACE_TIERS_RPC, conference_id, tiers, ctx, conf, partial_read)


# ======================================================================================================================
# Description publish (moved from description_backup.py; only description_backup calls it)
# ======================================================================================================================
DESCRIPTION_PROTECTED_QUALITY = "blanked_wrong_info"
_DESCRIPTION_NOT_PROTECTED = f"description_quality.is.null,description_quality.neq.{DESCRIPTION_PROTECTED_QUALITY}"


def publish_description(conference_id: int, new_description: Optional[str], expected_old: Optional[str], quality: str,
                        extra: Optional[Dict[str, Any]] = None, *, client=None, guard_protected: bool = True) -> bool:
    """Compare-and-swap write of conferences.description (+ description_quality, description_checked_at, + `extra`). True
    only if a row matched (description still equals `expected_old`; None = IS NULL; and, with `guard_protected`, the row is not
    coded 'blanked_wrong_info'). Errors propagate: description_backup.write_with_backup decides what a failure means.

    ONLY description_backup.py may call this (the description writer: it checks that the text describes the event, backs the old
    text up first, and refuses protected rows). `client` lets that module pass its own Supabase client (tests); default is this
    module's."""
    from datetime import timezone
    cl = client if client is not None else supabase
    payload = {"description": new_description, "description_quality": quality,
               "description_checked_at": datetime.now(timezone.utc).isoformat()}
    if extra:
        payload.update(extra)
    q = cl.table("conferences").update(payload).eq("id", conference_id)
    if guard_protected:
        q = q.or_(_DESCRIPTION_NOT_PROTECTED)
    q = q.is_("description", "null") if expected_old is None else q.eq("description", expected_old)
    return bool(q.execute().data)


# ======================================================================================================================
# Generic compare-and-swap patches for repair tools (additive; not in docs/brief_f_db_api.md)
# ======================================================================================================================
def patch_conference(conference_id: int, patch: Dict[str, Any], *, expected: Optional[Dict[str, Any]] = None, ctx=None,
                     existing: Optional[Dict[str, Any]] = None) -> bool:
    """One UPDATE of conferences conditioned on `expected` ({column: value as read}; None -> IS NULL). True only if it landed.

    Contract OFF: exactly that update (no updated_at, no normaliser: a repair tool plans its own patch). Contract ON (`ctx`
    required, e.g. tool_context('repair_x', source_id)): the stored row (`existing`, else read) is merged with the patch and
    judged by check_conference; refused / replaced values are copied to data_quarantine first; the verdict row and merged
    field_evidence are written under the same CAS. A `description` in the patch is dropped (only the description writer
    publishes one)."""
    patch = dict(patch)
    if patch.pop("description", None) is not None:
        logger.warning(f"patch_conference id={conference_id}: description dropped (only the description writer publishes)")
    if "venue_address" in patch or "venue_address" in (expected or {}):
        # FX1 L2: same probe as insert / update - no venue_address column yet -> the value is not written (nor CAS-checked)
        _drop_venue_address_if_missing(patch)
        if expected is not None and "venue_address" in expected and not _venue_address_column_exists():
            expected = {k: v for k, v in expected.items() if k != "venue_address"}
        if not patch:
            return False
    if _owner_change_refused(conference_id, patch, existing, "patch_conference"):
        return False
    had = bool(patch)
    _drop_abstracts(patch, ctx, existing, conference_id=conference_id)
    if had and not patch:
        return False
    on, source_id = _contract_on_for(conference_id, existing, ctx=ctx)
    if not on:
        had = "specialty" in patch
        _specialty_fill_only_off(conference_id, patch, existing, expected, what="patch_conference")
        if had and not patch:
            return False
        res = _apply_cas(supabase.table("conferences").update(dict(patch)).eq("id", conference_id), expected).execute()
        return bool(res.data)
    ctx = _need_ctx(ctx, f"patch_conference id={conference_id}", source_id)
    quarantine.require(supabase)
    ex = existing if existing is not None else _read_conference(conference_id)
    if ex is None:
        return False
    verdict, _ids = _judge_conference(dict(patch), ex, ctx, source_id, f"id={conference_id}", conference_id)
    if verdict.reject_row:
        return False
    _conference_flags_after_judge(ctx, source_id, conference_id, ex, verdict, only_fields=set(patch))
    row = dict(verdict.row)
    # OA F1 (2026-12-12): a stored region / country this patch replaces gets its holding-table copy like every other write
    # (ISUOG #2531 'Belgium' was patched on 2026-12-11 with no copy). Recorded before the write; a failed CAS leaves an
    # extra copy, never a missing one.
    quarantine.record(supabase, _normaliser_change_copies(ctx, source_id, conference_id, ex, row,
                                                          already={r.field for r in verdict.rejections}))
    fe = _merge_field_evidence(ex, verdict)
    if fe is not None:
        row["field_evidence"] = fe
    if not row:
        return False
    return bool(_apply_cas(supabase.table("conferences").update(row).eq("id", conference_id), expected).execute().data)


def patch_course_session(session_id: Any, patch: Dict[str, Any], *, expected: Optional[Dict[str, Any]] = None, ctx=None,
                         existing: Optional[Dict[str, Any]] = None, conf: Optional[Dict[str, Any]] = None) -> bool:
    """One UPDATE of course_sessions conditioned on `expected`. True only if it landed. Contract ON (ctx required): the merged
    session must pass check_sessions (else nothing is written, the proposal is copied to data_quarantine), and each stored
    value the patch changes is copied to data_quarantine before the write."""
    ex = existing
    on, source_id = False, None
    if _contract_env_active():
        if ex is None:
            rows = supabase.table("course_sessions").select("*").eq("id", session_id).limit(1).execute().data or []
            ex = dict(rows[0]) if rows else None
        course_id = (ex or {}).get("course_id")
        if course_id is not None:
            on, source_id = _contract_on_for(course_id, conf, ctx=ctx)
    if not on:
        return bool(_apply_cas(supabase.table("course_sessions").update(dict(patch)).eq("id", session_id), expected).execute().data)
    ctx = _need_ctx(ctx, f"patch_course_session id={session_id}", source_id)
    quarantine.require(supabase)
    course_id = ex.get("course_id")
    parent = conf if conf is not None else (_read_conference(course_id) or {})
    verdict = data_contract.check_sessions([{**ex, **patch}], parent, ctx)
    if verdict.rejected:
        copies = []
        for _s, code, detail in verdict.rejected:
            _log_rejection(ctx, source_id, f"course={course_id} session={session_id}", "course_sessions", None, code, detail)
            copies.append(_qrow(ctx, source_id, "course_sessions", code, row_id=session_id, conference_id=course_id,
                                new={"session_id": session_id, "proposed": patch}))
        quarantine.record(supabase, copies)
        return False
    row = {k: v for k, v in verdict.kept[0].items() if k in patch}
    quarantine.record(supabase, [
        _qrow(ctx, source_id, "course_sessions", "repaired", row_id=session_id, conference_id=course_id, field=k, old=ex.get(k),
              new={"session_id": session_id, "proposed": patch[k], "written": row.get(k)})
        for k in row if ex.get(k) not in (None, "") and ex.get(k) != row.get(k)])
    if not row:
        return False
    return bool(_apply_cas(supabase.table("course_sessions").update(row).eq("id", session_id), expected).execute().data)


# ======================================================================================================================
# Restore path (tools/restore_quarantine.py). Bypasses the contract ON PURPOSE: the owner has ordered the old value back.
# ======================================================================================================================
_ROW_BOOKKEEPING_COLUMNS = ("id", "created_at", "updated_at")


def restore_conference_values(conference_id: int, values: Dict[str, Any], expected: Dict[str, Any]) -> bool:
    """Put `values` back on a conference, conditioned on `expected` (the values the contract wrote). True only if it landed.
    A description is never restored here (description_backup.restore is its only way back)."""
    values = {k: v for k, v in (values or {}).items() if k != "description"}
    if not values:
        return False
    return bool(_apply_cas(supabase.table("conferences").update(dict(values)).eq("id", conference_id), expected).execute().data)


def restore_pricing_tier(conference_id: int, tier: Dict[str, Any]) -> bool:
    """Re-insert a quarantined tier row (same columns, new id)."""
    row = {k: v for k, v in tier.items() if k not in _ROW_BOOKKEEPING_COLUMNS}
    row["conference_id"] = conference_id
    return bool(supabase.table("pricing_tiers").insert(row).execute().data)


def restore_course_session(course_id: int, session: Dict[str, Any]) -> bool:
    """Re-insert a quarantined course_sessions row (same columns, new id)."""
    row = {k: v for k, v in session.items() if k not in _ROW_BOOKKEEPING_COLUMNS}
    row["course_id"] = course_id
    return bool(supabase.table("course_sessions").insert(row).execute().data)


# ======================================================================================================================
# RD4 MASS-CHANGE BRAKE (owner decision 2026-12-11 item 8, standing rule R8; board MISSION_BOARD_DATA_ACCURACY.md wave RD)
# ======================================================================================================================
# "If a run would change the same field on more than 10 % of a source's live events (minimum 5 rows), hold those changes
# (not applied, kept in the holding table as "held") and list them in the run report for the owner. They apply only after
# approval, by source and field. This applies to every field, nightly and one-off runs alike."
#
# DESIGN (Level 2, recorded on the board):
#  * BUFFER, never roll back. While a brake session is open (scraper.scrape_source / remediator.remediate_source open one per
#    source: brake_begin ... brake_end), every change this module would make to an EXISTING row of the source is judged by the
#    contract exactly as before and then STAGED instead of written. brake_end() decides per (run id, source, field), then
#    writes the changes of the fields under the limit and records the others as held entries in data_quarantine. A held
#    value is therefore never on the live row, not even for a moment. A crash before brake_end writes nothing staged (the
#    detail hash of a row with staged changes is deferred too, so the next run re-reads and re-proposes it).
#  * Field = each factual conferences column (bookkeeping columns of data_contract._BOOKKEEPING are not fields, except
#    region / country / archived which the site shows), plus `pricing_tiers` (an event's tier set) and `course_sessions` (an
#    event's session set) as one field each. Derived companions are held with their parent on the same row (region / country
#    with city / venue_name, the location_* summaries with course_sessions) so the live row never mixes a new companion with
#    an old parent. RD6 (B1): more than that - a row is held ALL-OR-NOTHING: one held field (over its limit, or a change
#    already held / rejected) holds every field of the row's staged writes and its session set, each recorded with
#    tied_to = the held field and new_value.group = "<run>|<row>"; tools/held_changes.py approves / rejects a group together.
#  * A change = any change of a stored value of an existing row: replace, remove or fill. NOT counted: rows inserted in this
#    run (and their tiers / sessions), refused proposals (the contract changed nothing), date-driven bookkeeping (a session set
#    that only lost finished sessions, a course's start date moving off a date that has passed, the archive / abstract sweeps
#    for dates that passed). archive_stale_conferences (left the listing / page gone) IS counted, per source.
#  * Trigger: changes(run, source, field) > live // 10 and >= 5, i.e. more than brake_limit(live) = max(4, live // 10). Live =
#    the source's archived = false rows at run start: counted when first needed (only a field with >= 5 changes needs it) as
#    the live rows minus the rows this run inserted - every write to an existing row is still staged at that point, so no
#    archive / un-archive of this run has landed yet. A read failure counts as 0 live rows (strictest limit).
#  * A change identical to an entry still held (open) or rejected by the owner is neither applied nor held again (the
#    archive sweep runs after every source of a group; a rejected value is not re-proposed into the site). RD6 (N3): an open
#    entry stands in for tonight's proposal only while it was held over the value stored now (quarantine.held_seen).
#  * Fail safe: if the holding table cannot record a held change (migration 20261211000001 missing, insert failed), that change
#    is NOT applied either, the run logs an ERROR and the row's detail hash is not stamped (it is proposed again next run).
#  * Not braked: tool writers (ctx writer 'tool:*'), owner tools (restore_quarantine, tools/held_changes.py approve,
#    cleanup_stored_junk, unarchive_listing_drops) - they never open a session - and the description (only the description
#    writer publishes it, under its own flag and backups).
BRAKE_DIVISOR = 10                 # "more than 10 % of the source's live events"
BRAKE_MIN_ROWS = 5                 # "minimum 5 rows"
TIERS_FIELD = PRICING_FLAG_FIELD   # 'pricing_tiers'
SESSIONS_FIELD = "course_sessions"
HELD_FILL = "filled"               # reason of a held fill (no stored value): it would have been written as a new value
HELD_REPLACE = "replaced"
ARCHIVE_STALE_REASON = "archive_stale"
_BRAKE_FACTUAL = frozenset({"region", "country", "archived"})
_BRAKE_EXEMPT = (frozenset(data_contract._BOOKKEEPING) - _BRAKE_FACTUAL) | {"id", "created_at", "description", "source_id"}
_BRAKE_TIED: Dict[str, Tuple[str, ...]] = {
    "region": ("city", "venue_name"), "country": ("city", "venue_name"),
    "venue_address": ("venue_name",),      # VP2: a FILL of the new column is a companion of its venue (see _conference_changes)
    "location_count": (SESSIONS_FIELD,), "location_regions": (SESSIONS_FIELD,), "location_sample": (SESSIONS_FIELD,),
    "location_region_counts": (SESSIONS_FIELD,),
}
_BRAKE_SESSION: Optional["_BrakeSession"] = None
_BRAKE_REPORT: List[Dict[str, Any]] = []


def brake_limit(live: Any) -> int:
    """The largest number of changes of one field that still applies: max(BRAKE_MIN_ROWS - 1, live // 10)."""
    try:
        n = max(0, int(live or 0))
    except (TypeError, ValueError):
        n = 0
    return max(BRAKE_MIN_ROWS - 1, n // BRAKE_DIVISOR)


def brake_trips(changes: int, live: Any) -> bool:
    """True when `changes` of one field is more than 10 % of `live` AND at least BRAKE_MIN_ROWS."""
    return int(changes) > brake_limit(live)


def brake_line(source_id: Any, field: str, held: int, live: Any, limit: Any) -> str:
    """The run-report line (counts only: the repo and its Actions logs are public)."""
    return f"BRAKE source {source_id} {field}: {held} change(s) held (live {live}, limit {limit})"


def brake_report() -> List[Dict[str, Any]]:
    """Every (run, source, field) the brake held in this process: [{run_id, source_id, field, held, live, limit, errors}]."""
    return [dict(r) for r in _BRAKE_REPORT]


def reset_brake_report() -> None:
    _BRAKE_REPORT.clear()


def _brake_blank(v: Any) -> Any:
    return None if (v is None or (isinstance(v, str) and not v.strip())) else v


def _brake_key(v: Any) -> str:
    return quarantine._canon(_brake_blank(v))


def _brake_same_field(field: str, old: Any, new: Any) -> bool:
    """Is `new` the value already stored (`old`)? Blank == NULL, 300 == 300.0, '09:00' == '09:00:00', a date == its ISO text."""
    a, b = _brake_blank(old), _brake_blank(new)
    if a is None or b is None:
        return a is None and b is None
    if field in _TIME_COLUMNS:
        return _norm_time(a) == _norm_time(b)
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b)
    if isinstance(a, (date, datetime)) or isinstance(b, (date, datetime)):
        return str(a.isoformat() if hasattr(a, "isoformat") else a)[:10] == str(b.isoformat() if hasattr(b, "isoformat") else b)[:10]
    return a == b or quarantine._canon(a) == quarantine._canon(b)


def _date_driven_field(field: str, old: Any, new: Any, existing: Dict[str, Any]) -> bool:
    """Bookkeeping that follows the calendar, not the page: a course's start date moving off a date that has already passed
    (its first session finished, the next one is the new start)."""
    if field != "start_date" or (existing or {}).get("event_type") != "course":
        return False
    o = _brake_blank(old)
    return o is not None and str(o)[:10] < date.today().isoformat() and _brake_blank(new) is not None


def _conference_changes(existing: Dict[str, Any], payload: Dict[str, Any]) -> Tuple[Dict[str, tuple], Dict[str, tuple]]:
    """({field: (old, new)} counted changes, {field: (old, new)} tied-only changes) of one conferences write."""
    counted: Dict[str, tuple] = {}
    tied: Dict[str, tuple] = {}
    for f, new in (payload or {}).items():
        old = (existing or {}).get(f)
        if _brake_same_field(f, old, new):
            continue
        if f in _BRAKE_EXEMPT:
            if f in _BRAKE_TIED:
                tied[f] = (old, new)
            continue
        if f == "venue_address" and _brake_blank(old) is None:
            # VP2 (Level 2): the new column is filled on every row the reader reads once it exists - a fill is held only with
            # its venue (tied), never counted on its own (it would trip the brake for every source on the first night and
            # hold every row's writes); a REPLACED or removed address counts like any field
            tied[f] = (old, new)
            continue
        if _date_driven_field(f, old, new, existing):
            continue
        counted[f] = (old, new)
    return counted, tied


def _tier_set_key(rows: Iterable[Dict[str, Any]]) -> str:
    return quarantine._canon(sorted((list(_tier_core(t)) for t in rows or []), key=repr))


def _session_keys(rows: Iterable[Dict[str, Any]]) -> List[str]:
    return sorted({k for r in rows or [] for k in r} - {"course_id", "id", "created_at", "updated_at"})


def _session_set_key(rows: Iterable[Dict[str, Any]], keys: Iterable[str]) -> str:
    keys = list(keys)
    return quarantine._canon(sorted((list(_session_core(r, keys)) for r in rows or []), key=repr))


class _ConfOp:
    """A staged conferences write of an existing row."""
    kind = "conf"

    def __init__(self, conference_id: int, source_id: Any, payload: Dict[str, Any], existing: Dict[str, Any],
                 copies: List[Dict[str, Any]], cas: Optional[Dict[str, Any]], writer: Optional[str]):
        self.conference_id, self.source_id = conference_id, source_id
        self.payload, self.existing = dict(payload), dict(existing or {})
        self.copies, self.cas, self.writer = list(copies or []), (dict(cas) if cas else None), writer
        self.counted, self.tied = _conference_changes(self.existing, self.payload)
        self.dropped: Set[str] = set()

    def fields(self) -> Set[str]:
        return set(self.counted) | set(self.tied)


class _SetOp:
    """A staged tier-set or session-set write of an existing event. `data` drives _exec_set_op (and the held entry):
    tiers  {"kind": "tiers", "copies": [quarantine rows], "delete_ids": [...], "rows": [insert rows]}
    rpc    {"kind": "rpc", "rpc": name, "rows": [...], "replace": bool}
    sessions {"kind": "sessions", "rows": [new rows with client ids], "keys": [...]} (+ `deps`: the tier ops of the same
    course staged after it - they run, or are held, with it)."""
    kind = "set"

    def __init__(self, conference_id: int, source_id: Any, field: str, *, counted: bool, old: List[Dict[str, Any]],
                 new: List[Dict[str, Any]], reason: str, key: str, old_key: str, data: Dict[str, Any], ctx, writer):
        self.conference_id, self.source_id, self.field = conference_id, source_id, field
        self.counted, self.old, self.new, self.reason = counted, list(old or []), list(new or []), reason
        self.key, self.old_key, self.data, self.ctx, self.writer = key, old_key, data, ctx, writer
        self.deps: List["_SetOp"] = []
        self.stored_ids: Set[str] = set()


class _BrakeSession:
    def __init__(self, source_id: Any, run_id: str, writer: str, live: Optional[int] = None, include_tools: bool = False):
        self.source_id, self.run_id, self.writer = source_id, run_id, writer
        # OA F1 (owner rule R8: the brake covers one-off runs too): a repair tool that opens its own session is staged
        # like the nightly writers; a tool writing while a scraper/remediator session is open still writes at once.
        self.include_tools = bool(include_tools)
        self.ops: List[Any] = []
        self.inserted: Set[Any] = set()
        self.hashes: Dict[Any, str] = {}
        self.units: Dict[Any, _SetOp] = {}          # course id -> its staged session op
        self.touched: Set[Any] = set()
        self.held_extra: Dict[Tuple[Any, str], Dict[str, Any]] = {}     # D3-FX3: (row, field) -> facts kept with a hold
        self._live: Dict[Any, int] = {}
        if live is not None and source_id is not None:
            self._live[source_id] = int(live)

    def stage(self, op) -> None:
        self.ops.append(op)
        self.touched.add(op.conference_id)

    def live(self, source_id: Any) -> int:
        if source_id not in self._live:
            self._live[source_id] = _live_count(source_id, exclude=self.inserted)
        return self._live[source_id]


def _live_count(source_id: Any, exclude: Iterable[Any] = ()) -> int:
    """archived = false rows of the source (paged), minus `exclude` (rows this run inserted). A read failure is 0 (strict)."""
    skip = {str(x) for x in exclude or ()}
    n, offset = 0, 0
    try:
        while True:
            batch = (supabase.table("conferences").select("id").eq("source_id", source_id).eq("archived", False)
                     .order("id").range(offset, offset + 999).execute().data or [])
            n += sum(1 for r in batch if str(r.get("id")) not in skip)
            if len(batch) < 1000:
                return n
            offset += 1000
    except Exception as e:  # noqa: BLE001
        logger.error(f"BRAKE source {source_id}: live events not countable ({type(e).__name__}); limit uses 0 live events")
        return 0


def brake_begin(source_id: Any, writer: str = "scraper", live: Optional[int] = None,
                run_id: Optional[str] = None, include_tools: bool = False) -> "_BrakeSession":
    """Open the brake session of one source's run (no database access). An open session is flushed first."""
    global _BRAKE_SESSION, _LAST_WRITER
    if _BRAKE_SESSION is not None:
        logger.warning(f"BRAKE: session of source {_BRAKE_SESSION.source_id} still open; flushing it first")
        brake_end()
    if writer:
        _LAST_WRITER = writer
    _BRAKE_SESSION = _BrakeSession(source_id, run_id or current_run_id(), writer, live, include_tools=include_tools)
    return _BRAKE_SESSION


def brake_active() -> bool:
    return _BRAKE_SESSION is not None


def brake_note_held(conference_id: Any, field: str, extra: Dict[str, Any]) -> None:
    """D3-FX3 (NEW-H2): facts a tool attaches to the HELD entry of one staged field of a row (the restore tool: the page's
    cancellation notice + its booking url + the time it read the page), merged into that entry's new_value only when the
    brake holds the change; nothing is written when it applies at once (the tool then writes the notice itself). No-op
    without an open session."""
    if _BRAKE_SESSION is not None and conference_id is not None and field:
        _BRAKE_SESSION.held_extra[(conference_id, field)] = dict(extra or {})


def _brake_session_for(conference_id: Any, ctx=None) -> Optional["_BrakeSession"]:
    """The open session when this write to an existing row must be staged; None = write now (no session, a tool writer, or
    a row this run inserted)."""
    s = _BRAKE_SESSION
    if s is None or conference_id is None:
        return None
    if str(getattr(ctx, "writer", "") or "").startswith("tool:") and not s.include_tools:
        return None
    if conference_id in s.inserted:
        return None
    return s


def _brake_note_insert(conference_id: Any) -> None:
    if _BRAKE_SESSION is not None and conference_id is not None:
        _BRAKE_SESSION.inserted.add(conference_id)


def _brake_stage_conference(s: "_BrakeSession", conference_id: int, source_id: Any, payload: Dict[str, Any],
                            existing: Dict[str, Any], copies: List[Dict[str, Any]], cas: Optional[Dict[str, Any]] = None,
                            writer: Optional[str] = None) -> bool:
    """Stage one conferences write. False (nothing staged; the caller writes now) when it changes no field."""
    if source_id is None:
        source_id = (existing or {}).get("source_id", s.source_id)
    op = _ConfOp(conference_id, source_id if source_id is not None else s.source_id, payload, existing, copies, cas,
                 writer or s.writer)
    if not op.fields():
        return False
    s.stage(op)
    return True


def _brake_stage_set(s: "_BrakeSession", op: _SetOp) -> None:
    """Stage a tier / session set write. A tier op of a course whose session set is staged joins that unit."""
    if op.source_id is None:                      # a contract-off path does not know the row's source: the session's
        op.source_id = s.source_id
    unit = s.units.get(op.conference_id)
    if op.field == TIERS_FIELD and unit is not None:
        unit.deps.append(op)
        s.touched.add(op.conference_id)
        return
    if op.field == SESSIONS_FIELD:
        s.units[op.conference_id] = op
    s.stage(op)


def _change_copy_split(rows: Iterable[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """(copies of a stored conference value this write changes, every other copy)."""
    change, other = [], []
    for r in rows or []:
        (change if (r.get("table_name") == "conferences" and r.get("field") and quarantine.removes_stored(r)) else other).append(r)
    return change, other


def _held_meta(live: int, limit: int, changes: int) -> Dict[str, int]:
    return {"live": live, "limit": limit, "changes": changes}


def _held_group(s: "_BrakeSession", conference_id: Any) -> str:
    """RD6 (B1): the group of every held entry of one row in one run - approved / rejected together."""
    return f"{s.run_id}|{conference_id}"


def _held_conference_rows(s: "_BrakeSession", op: _ConfOp, fields: Dict[str, Optional[str]],
                          meta: Dict[str, Dict[str, int]]) -> List[Dict[str, Any]]:
    """One held entry per held field of a conferences op: its own change copy (reason = why it would have been applied) when
    the write made one, else a new row ('filled' / 'replaced'). `fields` = {field: tied_to or None}."""
    out = []
    group = _held_group(s, op.conference_id)
    fe_new = op.payload.get("field_evidence") if isinstance(op.payload.get("field_evidence"), dict) else {}
    fe_old = op.existing.get("field_evidence") if isinstance(op.existing.get("field_evidence"), dict) else {}
    for f, tied_to in fields.items():
        old, new = (op.counted.get(f) or op.tied.get(f))
        ev = fe_new.get(f) if fe_new.get(f) != fe_old.get(f) else None
        extra = {"key": _brake_key(new), "held": meta.get(f) or meta.get(tied_to or "") or {}, "group": group}
        extra.update(quarantine.json_safe(s.held_extra.get((op.conference_id, f)) or {}))     # D3-FX3 (NEW-H2)
        if ev:
            extra["evidence"] = ev
        if tied_to:
            extra["tied_to"] = tied_to
        mine = [c for c in op.copies if c.get("field") == f]
        if mine:
            for c in mine:
                nv = dict(c.get("new_value") or {}) if isinstance(c.get("new_value"), dict) else {"proposed": c.get("new_value")}
                nv.setdefault("written", new)
                nv.update(quarantine.json_safe(extra))
                out.append({**c, "new_value": nv})
            continue
        out.append(quarantine.make_row(
            run_id=s.run_id, source_id=op.source_id, table_name="conferences",
            reason_code=HELD_FILL if _brake_blank(old) is None else HELD_REPLACE, writer=op.writer,
            row_id=op.conference_id, conference_id=op.conference_id, field=f, old_value=old,
            new_value={"proposed": new, "written": new, **extra}))
    return out


def _held_set_row(s: "_BrakeSession", op: _SetOp, meta: Dict[str, int], reason: Optional[str] = None,
                  tied_to: Optional[str] = None) -> Dict[str, Any]:
    nv: Dict[str, Any] = {"proposed": op.new, "key": op.key, "old_key": op.old_key, "kind": op.data.get("kind"),
                          "keep_old": bool(op.data.get("keep_old")), "held": meta,
                          "group": _held_group(s, op.conference_id)}
    if tied_to:
        nv["tied_to"] = tied_to
    if op.field == SESSIONS_FIELD:
        nv["keys"] = op.data.get("keys")
        nv["tiers"] = [{"kind": d.data.get("kind"), "delete_ids": d.data.get("delete_ids") or [],
                        "rows": d.data.get("rows") or [], "reason": d.reason, "counted": d.counted} for d in op.deps]
    return quarantine.make_row(run_id=s.run_id, source_id=op.source_id, table_name=op.field, reason_code=reason or op.reason,
                               writer=op.writer, row_id=None, conference_id=op.conference_id, field=op.field,
                               old_value=op.old, new_value=nv)


def _exec_conf_op(op: _ConfOp, skip: Set[str]) -> bool:
    """Write the op without the fields in `skip` (held / already held). The change copies of the written fields go first
    (fail closed). Returns True when something was written."""
    payload = {k: v for k, v in op.payload.items() if k not in skip}
    payload.pop("description", None)                  # never staged (only the description writer publishes); kept out anyway
    if skip and isinstance(payload.get("field_evidence"), dict):
        fe = dict(payload["field_evidence"])
        old_fe = op.existing.get("field_evidence") if isinstance(op.existing.get("field_evidence"), dict) else {}
        for f in skip:
            if f in old_fe:
                fe[f] = old_fe[f]
            else:
                fe.pop(f, None)
        if fe == old_fe:
            payload.pop("field_evidence")
        else:
            payload["field_evidence"] = fe
    if not any(k != "updated_at" for k in payload):
        return False
    quarantine.record(supabase, [c for c in op.copies if c.get("field") not in skip])
    q = supabase.table("conferences").update(payload).eq("id", op.conference_id)
    if op.cas:
        q = _apply_cas(q, op.cas)
    res = q.execute()
    if op.cas and not res.data:
        logger.warning(f"BRAKE: staged write of {op.conference_id} skipped: row changed since read")
        return False
    return True


def _exec_set_op(op: _SetOp) -> None:
    d = op.data
    kind = d.get("kind")
    if kind == "sessions":
        ids = _quarantine_stored_sessions(op.ctx, op.source_id, op.conference_id, "replaced")
        if ids:
            supabase.table("course_sessions").delete().eq("course_id", op.conference_id).in_("id", ids).execute()
        if d.get("rows"):
            supabase.table("course_sessions").insert(d["rows"]).execute()
        for dep in op.deps:
            _exec_set_op(dep)
        return
    if kind == "rpc":
        _run_tier_rpc(d["rpc"], op.conference_id, d["rows"], op.ctx, op.source_id, bool(d.get("replace")))
        return
    quarantine.record(supabase, d.get("copies") or [])        # every copy BEFORE the delete (fail closed)
    if d.get("relabel"):
        # FX2 B2: a staged relabel_pricing_tier - only the label changes, compare-and-swapped on the label read
        for x in d["relabel"]:
            res = (supabase.table("pricing_tiers").update({"tier_label": x["new_label"]}).eq("id", x["tier_id"])
                   .eq("conference_id", op.conference_id).eq("tier_label", x["expected_label"]).execute())
            if not res.data:
                logger.warning(f"BRAKE: staged relabel of tier {x['tier_id']} skipped: label changed since read")
        return
    if d.get("delete_ids"):
        supabase.table("pricing_tiers").delete().eq("conference_id", op.conference_id).in_("id", d["delete_ids"]).execute()
    if d.get("rows"):
        supabase.table("pricing_tiers").insert(d["rows"]).execute()


def brake_end() -> Dict[str, Any]:
    """Flush the open session: decide per (source, field), write what may be written, hold the rest. Never raises.
    Returns {"run_id", "source_id", "braked": [{source_id, field, held, live, limit}], "lines": [...], "errors": n,
    "applied_ops": n, "skipped_held": n}."""
    global _BRAKE_SESSION
    s = _BRAKE_SESSION
    _BRAKE_SESSION = None
    out: Dict[str, Any] = {"run_id": None, "source_id": None, "braked": [], "lines": [], "errors": 0, "applied_ops": 0,
                           "skipped_held": 0}
    if s is None:
        return out
    out["run_id"], out["source_id"] = s.run_id, s.source_id
    failed_rows: Set[Any] = set()
    try:
        _brake_flush(s, out, failed_rows)
    except Exception as e:  # noqa: BLE001 - the flush must never crash the run; what was not written stays unwritten
        out["errors"] += 1
        logger.error(f"BRAKE source {s.source_id}: flush failed ({type(e).__name__}); unwritten staged changes dropped")
        failed_rows |= set(s.touched)
    # the detail hash of a row with staged changes: stamped after its writes / holds; not when they failed (re-read next run)
    for cid, dh in s.hashes.items():
        if cid in failed_rows:
            continue
        try:
            supabase.table("conferences").update({"detail_hash": dh}).eq("id", cid).execute()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"BRAKE: detail hash of {cid} not stamped ({type(e).__name__})")
    for line in out["lines"]:
        logger.warning(line)
    return out


def _tier_op_defines_set(op: "_SetOp") -> bool:
    """A tier op that states the event's whole tier set (a replace / a fill / the insert-only-into-empty RPC), not rows added
    beside the stored ones."""
    return op.field == TIERS_FIELD and not op.data.get("keep_old")


def _dedupe_tier_ops(ops: List[Any]) -> List[Any]:
    """RD6 (N6): one event's tier set staged twice in one session. Every op was judged against the set stored at staging time,
    so running both would insert both new sets (the second op's delete ids are already gone). The LAST op that states the
    whole set wins; earlier tier ops of the same event are dropped (rows added beside the stored set AFTER it still run)."""
    last: Dict[Any, int] = {}
    for i, op in enumerate(ops):
        if op.kind == "set" and _tier_op_defines_set(op):
            last[op.conference_id] = i
    out = []
    for i, op in enumerate(ops):
        if op.kind == "set" and op.field == TIERS_FIELD and op.conference_id in last and i < last[op.conference_id]:
            logger.info(f"BRAKE: an earlier staged tier write of {op.conference_id} replaced by a later one of the same run")
            continue
        if op.kind == "set" and op.deps:
            op.deps = _dedupe_tier_ops(op.deps)
        out.append(op)
    return out


def _brake_flush(s: "_BrakeSession", out: Dict[str, Any], failed_rows: Set[Any]) -> None:
    if not s.ops:
        return
    s.ops = _dedupe_tier_ops(s.ops)
    # 1. changes identical to an entry already held (open, over the value stored now) or rejected: neither applied nor held
    try:
        sids = sorted({op.source_id for op in s.ops if op.source_id is not None}, key=str)
        idx = quarantine.held_index(supabase, source_id=sids or None) if quarantine.held_available(supabase) else {}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"BRAKE source {s.source_id}: held entries unreadable ({type(e).__name__}); none assumed")
        idx = {}

    def _seen(table, cid, field, key, old_key) -> bool:
        return quarantine.held_seen(idx, table, cid, field, key, old_key)

    ops = []
    dropped_units: Dict[Any, List[str]] = {}          # row -> its fields whose change is already held / rejected
    for op in s.ops:
        if op.kind == "conf":
            for f in list(op.fields()):
                old, new = op.counted.get(f) or op.tied.get(f)
                if _seen("conferences", op.conference_id, f, _brake_key(new), _brake_key(old)):
                    op.dropped.add(f)
                    op.counted.pop(f, None)
                    op.tied.pop(f, None)
                    out["skipped_held"] += 1
                    dropped_units.setdefault(op.conference_id, []).append(f)
            ops.append(op)
        elif _seen(op.field, op.conference_id, op.field, op.key, op.old_key):
            out["skipped_held"] += 1
            if op.field == SESSIONS_FIELD:
                dropped_units.setdefault(op.conference_id, []).append(op.field)
        else:
            ops.append(op)
    # 2. count per (source, field): distinct events. Counted from the proposals BEFORE any tie (RD6 Level 2): a field held
    # only because another field of its row was held never adds to its own count and never trips a limit by itself.
    counts: Dict[tuple, Set[Any]] = {}
    for op in ops:
        if op.kind == "conf":
            for f in op.counted:
                counts.setdefault((op.source_id, f), set()).add(op.conference_id)
        else:
            if op.counted:
                counts.setdefault((op.source_id, op.field), set()).add(op.conference_id)
            for d in op.deps:
                if d.counted:
                    counts.setdefault((op.source_id, TIERS_FIELD), set()).add(op.conference_id)
    held_fields: Dict[tuple, Dict[str, int]] = {}
    for (sid, f), ids in counts.items():
        if len(ids) >= BRAKE_MIN_ROWS:
            live = s.live(sid)
            if brake_trips(len(ids), live):
                held_fields[(sid, f)] = _held_meta(live, brake_limit(live), len(ids))

    def _over(sid, f) -> bool:
        return (sid, f) in held_fields

    def _session_own(op) -> bool:
        return bool((op.counted and _over(op.source_id, op.field))
                    or any(d.counted and _over(op.source_id, TIERS_FIELD) for d in op.deps))

    # 3. RD6 (B1): a row is held ALL-OR-NOTHING. Its unit = every conferences op of the row in this session + its session set
    # (with that set's tier writes). One held field (over its limit, or a change already held / rejected) holds every field
    # of the unit: the live row never mixes a new start_date with an old end_date, a new city with an old region / country,
    # or new sessions with old parent dates / location summaries. A tier set of its own (not a course's session tiers) is its
    # own field and stays independent.
    triggers: Dict[Any, List[str]] = {}
    for op in ops:
        if op.kind == "conf":
            own = sorted(f for f in op.counted if _over(op.source_id, f))
            if own:
                triggers.setdefault(op.conference_id, []).extend(own)
        elif op.field == SESSIONS_FIELD and _session_own(op):
            triggers.setdefault(op.conference_id, []).append(SESSIONS_FIELD)
    for cid, fs in dropped_units.items():
        triggers.setdefault(cid, []).extend(sorted(fs))
    unit_parent = {cid: fs[0] for cid, fs in triggers.items() if fs}
    unit_fields: Dict[Any, Set[str]] = {}
    for op in ops:
        if op.conference_id not in unit_parent:
            continue
        uf = unit_fields.setdefault(op.conference_id, set(dropped_units.get(op.conference_id, ())))
        if op.kind == "conf":
            uf |= op.fields()
        elif op.field == SESSIONS_FIELD:
            uf.add(SESSIONS_FIELD)
    held_n: Dict[tuple, int] = {}
    held_err: Dict[tuple, int] = {}

    def _bump(key, n=1, err=False):
        (held_err if err else held_n)[key] = (held_err if err else held_n).get(key, 0) + n

    for op in ops:
        sid = op.source_id
        cid = op.conference_id
        parent = unit_parent.get(cid)
        try:
            if op.kind == "conf":
                hold: Dict[str, Optional[str]] = {}
                if parent is not None:
                    mine = unit_fields.get(cid, set())
                    fields = op.fields()
                    for f in [k for k in op.payload if k in fields]:    # payload order: deterministic entries
                        # tied_to (Level 2): a field over its own limit is held on its own merit (None) - unless it is a
                        # companion whose parent is over its limit too (region with city: decided with its city); a
                        # companion (region / country / location_*) of a held parent is tied to that parent; any other
                        # field is tied to the row's first held field
                        companion_of = next((p for p in _BRAKE_TIED.get(f, ()) if p in mine), None)
                        if _over(sid, f):
                            hold[f] = companion_of if (companion_of and _over(sid, companion_of)) else None
                        elif companion_of is not None:
                            hold[f] = companion_of
                        else:
                            hold[f] = parent if parent != f else None
                meta = {f: held_fields.get((sid, f)) for f in hold}
                meta.update({p: held_fields.get((sid, p)) for p in set(hold.values()) if p})
                if hold:
                    rows = _held_conference_rows(s, op, hold, {k: v for k, v in meta.items() if v})
                    try:
                        quarantine.record_held(supabase, rows)
                        for f in hold:
                            _bump((sid, f))
                    except quarantine.QuarantineUnavailable:
                        failed_rows.add(cid)
                        for f in hold:
                            _bump((sid, f), err=True)
                if _exec_conf_op(op, set(hold) | op.dropped):
                    out["applied_ops"] += 1
                continue
            held_set = (op.field == SESSIONS_FIELD and parent is not None) or (
                op.field == TIERS_FIELD and op.counted and _over(sid, TIERS_FIELD))
            if held_set:
                own = _session_own(op) if op.field == SESSIONS_FIELD else True
                tied_to = None if own else parent
                field_meta = (held_fields.get((sid, op.field)) or held_fields.get((sid, TIERS_FIELD))
                              or held_fields.get((sid, tied_to or "")) or _held_meta(s.live(sid), brake_limit(s.live(sid)), 0))
                try:
                    quarantine.record_held(supabase, [_held_set_row(s, op, field_meta, tied_to=tied_to)])
                    _bump((sid, op.field))
                    for d in op.deps:
                        if d.counted and _over(sid, TIERS_FIELD):
                            _bump((sid, TIERS_FIELD))
                except quarantine.QuarantineUnavailable:
                    failed_rows.add(cid)
                    _bump((sid, op.field), err=True)
                continue
            _exec_set_op(op)
            out["applied_ops"] += 1
        except quarantine.QuarantineUnavailable as e:
            out["errors"] += 1
            failed_rows.add(cid)
            logger.error(f"BRAKE source {sid}: write of {cid} not done: holding table unavailable "
                         f"({type(e).__name__})")
        except Exception as e:  # noqa: BLE001
            out["errors"] += 1
            failed_rows.add(cid)
            logger.error(f"BRAKE source {sid}: staged write of {cid} failed ({type(e).__name__}: {str(e)[:120]})")
    for (sid, f), meta in sorted(held_fields.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        n, err = held_n.get((sid, f), 0), held_err.get((sid, f), 0)
        row = {"run_id": s.run_id, "source_id": sid, "field": f, "held": n, "live": meta["live"], "limit": meta["limit"],
               "errors": err}
        out["braked"].append(row)
        _BRAKE_REPORT.append(row)
        if n:
            out["lines"].append(brake_line(sid, f, n, meta["live"], meta["limit"]))
        if err:
            out["errors"] += err
            logger.error(f"BRAKE source {sid} {f}: {err} change(s) NOT applied and NOT recorded - the holding table cannot "
                         f"record held changes (apply migration 20261211000001); they are proposed again next run")
    # fields held only because another field of their row was held (not over their own limit) are reported as companions
    for (sid, f), n in held_n.items():
        if (sid, f) not in held_fields:
            logger.info(f"BRAKE source {sid} {f}: {n} change(s) held with another field of the same row")
    unreported = sum(n for (sid, f), n in held_err.items() if (sid, f) not in held_fields)
    if unreported:
        out["errors"] += unreported
        logger.error(f"BRAKE source {s.source_id}: {unreported} companion change(s) NOT applied and NOT recorded - the "
                     f"holding table cannot record held changes; they are proposed again next run")


def _brake_stage_tiers(bs: "_BrakeSession", conference_id: int, source_id: Any, ctx, *, counted: bool,
                       old: List[Dict[str, Any]], rows: List[Dict[str, Any]], reason: str,
                       copies: Optional[List[Dict[str, Any]]] = None, delete_ids: Optional[List[Any]] = None,
                       keep_old: bool = False) -> None:
    """Stage a tier-set write (RD4). `keep_old`: the rows are inserted beside the stored ones (the proposed set is old + rows)."""
    new_set = (list(old) + list(rows)) if keep_old else list(rows)
    op = _SetOp(conference_id, source_id, TIERS_FIELD, counted=counted, old=old, new=rows, reason=reason,
                key=_tier_set_key(new_set), old_key=_tier_set_key(old),
                data={"kind": "tiers", "copies": list(copies or []), "delete_ids": list(delete_ids or []), "rows": list(rows),
                      "keep_old": keep_old},
                ctx=ctx, writer=getattr(ctx, "writer", None))
    _brake_stage_set(bs, op)


def _brake_archive_stale(rows: List[Dict[str, Any]], stale_days: int = 14) -> List[Any]:
    """RD4: the stale sweep's archives (left the listing / own page gone) are changes of the field `archived`, per source. An
    archive identical to a held entry still open or rejected is skipped; more than brake_limit(live) of one source are held
    (recorded, not archived). Returns the ids that may be archived. Runs outside any brake session (main.py housekeeping)."""
    if not rows:
        return []
    key, old_key = _brake_key(True), _brake_key(False)
    try:
        idx = quarantine.held_index(supabase, field="archived") if quarantine.held_available(supabase) else {}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"archive_stale: held entries unreadable ({type(e).__name__}); none assumed")
        idx = {}
    by_src: Dict[Any, List[Dict[str, Any]]] = {}
    for r in rows:
        if quarantine.held_seen(idx, "conferences", r["id"], "archived", key, old_key):
            continue
        by_src.setdefault(r.get("source_id"), []).append(r)
    allowed: List[Any] = []
    run_id = current_run_id()
    for sid, rs in sorted(by_src.items(), key=lambda kv: str(kv[0])):
        if len(rs) >= BRAKE_MIN_ROWS:
            live = _live_count(sid)
            if brake_trips(len(rs), live):
                limit = brake_limit(live)
                meta = _held_meta(live, limit, len(rs))
                held = [quarantine.make_row(run_id=run_id, source_id=sid, table_name="conferences",
                                            reason_code=ARCHIVE_STALE_REASON, writer="archive_stale", row_id=r["id"],
                                            conference_id=r["id"], field="archived", old_value=False,
                                            new_value={"proposed": True, "written": True, "key": key, "held": meta,
                                                       "group": f"{run_id}|{r['id']}", "stale_days": int(stale_days)})
                        for r in rs]
                row = {"run_id": run_id, "source_id": sid, "field": "archived", "held": len(rs), "live": live, "limit": limit,
                       "errors": 0}
                try:
                    quarantine.record_held(supabase, held)
                    logger.warning(brake_line(sid, "archived", len(rs), live, limit))
                except quarantine.QuarantineUnavailable:
                    row["held"], row["errors"] = 0, len(rs)
                    logger.error(f"BRAKE source {sid} archived: {len(rs)} change(s) NOT applied and NOT recorded - the "
                                 f"holding table cannot record held changes (apply migration 20261211000001)")
                _BRAKE_REPORT.append(row)
                continue
        allowed += [r["id"] for r in rs]
    return allowed



# ---------------------------------------------------------------------------------------------------------------------
# RD4: the owner's approval of a held entry (tools/held_changes.py approve). Bypasses the brake AND the contract ON PURPOSE
# (like the restore path): the value was judged by the contract when it was proposed and the owner has now approved it.
# Compare-and-swap against the stored value the entry was held over; the value it replaces is copied to data_quarantine
# first (a normal, restorable copy under the entry's own reason), so "nothing is lost" holds for approvals too.
# ---------------------------------------------------------------------------------------------------------------------
HELD_APPROVER = "held_changes"


HELD_APPLIED = "applied"
HELD_CHANGED = "changed_since"
HELD_MISSING = "missing"
HELD_UNSUPPORTED = "unsupported"
HELD_SUPERSEDED = "superseded"          # an earlier entry of the same field in the same group (the later one wins)
HELD_STATE_CURRENT = "current"          # the stored value is still the one the entry was held over
HELD_STATE_ALREADY = "already"          # the stored value already IS the held proposal (a later run applied it)


def _held_nv(entry: Dict[str, Any]) -> Dict[str, Any]:
    return entry.get("new_value") if isinstance(entry.get("new_value"), dict) else {}


# FIX2 (NEW-5): labels of approved held un-archives that the label brake did not show (held now, or already held /
# rejected): [{conference_id, source_id, held, n, live, taken_down, error}]; tools/held_changes.py prints and clears them.
LABEL_NOTES: List[Dict[str, Any]] = []


def _cancel_hold_entry(entry: Dict[str, Any]) -> bool:
    """D4-BRK: a cancellation label held by the label brake (hold_cancel_notices)."""
    return (entry.get("table_name") == "conferences" and entry.get("field") == CANCEL_NOTICE_FIELD
            and entry.get("reason_code") == CANCEL_HOLD_REASON)


def _archive_still_due(row: Dict[str, Any], entry: Dict[str, Any]) -> bool:
    """RD6 (N4): a held archive of archive_stale_conferences may still be applied only while the archive rule still holds for
    the row NOW: not seen in the listing for `stale_days` (its last_seen_at older than the threshold), not re-read fine inside
    the window (F2, contract-on sources), and not future-dated with a page that is not gone (rule R5, unlisted_future_verdict).
    A row that returned to the listing or got a future date is not archived by an old approval."""
    days = _held_nv(entry).get("stale_days") or 14
    try:
        days = int(days)
    except (TypeError, ValueError):
        days = 14
    threshold = (datetime.utcnow() - timedelta(days=days)).isoformat()
    seen = row.get("last_seen_at")
    if not seen or str(seen) >= threshold:
        return False
    sid = row.get("source_id")
    if (_contract_env_active() and data_contract.contract_on(sid) and row.get("last_detail_at")
            and str(row["last_detail_at"]) >= threshold):
        return False
    today = date.today().isoformat()
    future_session = bool(supabase.table("course_sessions").select("course_id").eq("course_id", row.get("id"))
                          .gte("start_date", today).limit(1).execute().data or [])
    return unlisted_future_verdict(row, today, future_session) in (None, "gone")


def _held_entry_state(entry: Dict[str, Any], row: Optional[Dict[str, Any]]) -> str:
    """Where one held entry stands against the stored data (read only): HELD_STATE_CURRENT | HELD_STATE_ALREADY |
    HELD_CHANGED | HELD_MISSING | HELD_UNSUPPORTED."""
    table, cid, nv = entry.get("table_name"), entry.get("conference_id"), _held_nv(entry)
    if row is None:
        return HELD_MISSING
    if table == "conferences":
        f = entry.get("field")
        if not f or f == "description":
            return HELD_UNSUPPORTED
        new = nv.get("written", nv.get("proposed"))
        if _brake_same_field(f, row.get(f), new):
            return HELD_STATE_ALREADY
        if not _brake_same_field(f, row.get(f), entry.get("old_value")):
            return HELD_CHANGED
        if (f == "archived" and entry.get("reason_code") == ARCHIVE_STALE_REASON and new is True
                and not _archive_still_due(row, entry)):
            return HELD_CHANGED
        return HELD_STATE_CURRENT
    if table == "pricing_tiers":
        stored = supabase.table("pricing_tiers").select("*").eq("conference_id", cid).execute().data or []
        key = _tier_set_key(stored)
    elif table == "course_sessions":
        keys = nv.get("keys") or _session_keys(nv.get("proposed") or [])
        stored = supabase.table("course_sessions").select("*").eq("course_id", cid).execute().data or []
        key = _session_set_key(stored, keys)
    else:
        return HELD_UNSUPPORTED
    if key == nv.get("old_key"):
        return HELD_STATE_CURRENT
    return HELD_STATE_ALREADY if key == nv.get("key") else HELD_CHANGED


def held_group_states(entries: List[Dict[str, Any]]) -> Dict[Any, str]:
    """RD6: {entry id: state} of one group (one row's held entries); read only. An earlier entry of a field that a later entry
    of the same group also holds is HELD_SUPERSEDED (the later proposal is the one that stands)."""
    entries = sorted(entries, key=lambda e: e.get("id") or 0)
    if not entries:
        return {}
    last: Dict[tuple, Any] = {}
    for e in entries:
        last[(e.get("table_name"), e.get("field"))] = e.get("id")
    cid = entries[0].get("conference_id")
    row = _read_conference(cid)
    out: Dict[Any, str] = {}
    for e in entries:
        if last[(e.get("table_name"), e.get("field"))] != e.get("id"):
            out[e.get("id")] = HELD_SUPERSEDED
        else:
            out[e.get("id")] = _held_entry_state(e, row)
    return out


def apply_held_group(entries: List[Dict[str, Any]]) -> Dict[Any, str]:
    """RD6 (B1): apply ONE row's held entries together (the owner's approval). All-or-nothing per row: every entry must still
    stand over the value stored now (compare-and-swap per row) - if any one changed since (or the row is gone), NOTHING of the
    group is written and every entry answers HELD_CHANGED / HELD_MISSING (tools/held_changes.py closes them as superseded).
    The conferences fields go in ONE update conditioned on every stored value read; the replaced values are copied to
    data_quarantine first. Returns {entry id: status}. Raises on a database error."""
    entries = sorted(entries, key=lambda e: e.get("id") or 0)
    states = held_group_states(entries)
    live = [e for e in entries if states.get(e.get("id")) != HELD_SUPERSEDED]
    res = {e.get("id"): HELD_SUPERSEDED for e in entries if states.get(e.get("id")) == HELD_SUPERSEDED}
    blocking = [states[e.get("id")] for e in live if states[e.get("id")] not in (HELD_STATE_CURRENT, HELD_STATE_ALREADY)]
    if blocking:
        why = HELD_MISSING if HELD_MISSING in blocking else (HELD_CHANGED if HELD_CHANGED in blocking else HELD_UNSUPPORTED)
        res.update({e.get("id"): why for e in live})
        return res
    if not live:
        return res
    cid = live[0].get("conference_id")
    ctx = tool_context(HELD_APPROVER, live[0].get("source_id"))
    # D4-BRK: a held cancellation label is released exactly as the nightly read would have shown it (set_cancel_notice:
    # the column + its 'cancel_notice_kept' flag); the state check above proved the row still holds the value it was held over
    label_entries = [e for e in live if _cancel_hold_entry(e) and states[e.get("id")] == HELD_STATE_CURRENT]
    conf_entries = [e for e in live if e.get("table_name") == "conferences" and states[e.get("id")] == HELD_STATE_CURRENT
                    and not _cancel_hold_entry(e)]
    for e in label_entries:
        nv = _held_nv(e)
        row = _read_conference(cid, "id,source_id,cancel_notice,archived")
        if row is None:
            res.update({x.get("id"): HELD_MISSING for x in live})
            return res
        if row.get("archived") or not _brake_same_field(CANCEL_NOTICE_FIELD, row.get(CANCEL_NOTICE_FIELD), e.get("old_value")):
            # FIX1 L2 (Level 2): a row archived since the hold is not shown - the entry is closed as superseded (never written
            # onto an archived row); a later restore re-reads the page and its label goes through the brake again (M2)
            res.update({x.get("id"): HELD_CHANGED for x in live})
            return res
        # FIX1 L1: compare-and-swap on the value read (and archived = false); a write that does not land is not 'applied'
        if not _release_cancel_label(ctx, cid, nv.get("written", nv.get("proposed")),
                                     source_id=e.get("source_id") or row.get("source_id"),
                                     booking_url=nv.get("booking_url"), expected=row.get(CANCEL_NOTICE_FIELD)):
            res.update({x.get("id"): HELD_CHANGED for x in live})
            return res
    unarchive_entry = next((e for e in conf_entries if e.get("field") == "archived"
                            and _held_nv(e).get("written", _held_nv(e).get("proposed")) is False), None)
    if conf_entries:
        row = _read_conference(cid)
        if row is None:
            res.update({e.get("id"): HELD_MISSING for e in live})
            return res
        if unarchive_entry is not None and _gone_since_held(row, unarchive_entry):
            # D3-FX3 (NEW-M5): a read AFTER the restore was proposed found the page gone - the late approval must not
            # bring the row back nor wipe that evidence (mark_restored_live). Nothing of the group is written.
            logger.warning(f"held un-archive of id={cid} not applied: the page was read as gone after it was held "
                           f"(last_detail_outcome={row.get('last_detail_outcome')}, gone_on={row.get('gone_on')})")
            res.update({e.get("id"): HELD_CHANGED for e in live})
            return res
        patch: Dict[str, Any] = {}
        cas: Dict[str, Any] = {}
        copies = []
        fe = dict(row.get("field_evidence") or {}) if isinstance(row.get("field_evidence"), dict) else {}
        fe_changed = False
        for e in conf_entries:
            f, nv = e.get("field"), _held_nv(e)
            new = nv.get("written", nv.get("proposed"))
            if _brake_blank(row.get(f)) is not None:
                copies.append(_qrow(ctx, e.get("source_id"), "conferences", e.get("reason_code") or HELD_REPLACE,
                                    row_id=cid, conference_id=cid, field=f, old=row.get(f),
                                    new={"proposed": new, "written": new, "approved_held": e.get("id")}))
            patch[f] = new
            if not isinstance(row.get(f), (dict, list)):
                cas[f] = row.get(f)
            if nv.get("evidence"):
                fe[f] = nv["evidence"]
                fe_changed = True
            elif f in fe:
                fe.pop(f)
                fe_changed = True
        if fe_changed:
            patch["field_evidence"] = fe
        patch.pop("description", None)                # never held (only the description writer publishes it); kept out anyway
        cas.pop("description", None)
        patch["updated_at"] = datetime.utcnow().isoformat()
        quarantine.record(supabase, copies)
        if not _apply_cas(supabase.table("conferences").update(patch).eq("id", cid), cas).execute().data:
            res.update({e.get("id"): HELD_CHANGED for e in live})
            return res
        if patch.get("archived") is False and mark_restored_live(cid):
            # D3-FX2 (H4): an approved un-archive is not undone by the next archive sweep. D3-FX3 (NEW-H2): the cancellation
            # notice the restore tool read on the page goes live WITH the row (flagged, "may have been cancelled")
            # D4-BRK FIX1 (M2): the label goes through the same per-source decision as the nightly read (the restore itself
            # is unchanged; only the label may be held)
            nv = _held_nv(unarchive_entry) if unarchive_entry is not None else {}
            if nv.get("cancel_notice"):
                lab = decide_cancel_notices(row.get("source_id"), [{
                    "ctx": ctx, "conference_id": cid, "notice": cancel_notice_text(nv["cancel_notice"]),
                    "booking_url": nv.get("booking_url"), "stored": "unknown", "name": row.get("conference_name")}],
                    writer=HELD_APPROVER) or {}
                # FIX2 (NEW-5): a label the brake held (or found held / rejected already) is reported by held_changes.py
                if lab.get("hold") or lab.get("dropped"):
                    h = lab.get("hold") or {}
                    LABEL_NOTES.append({"conference_id": cid, "source_id": row.get("source_id"),
                                        "held": bool(lab.get("hold")), "n": h.get("n"), "live": h.get("live"),
                                        "taken_down": [t.get("conference_id") for t in h.get("taken_down") or []],
                                        "error": h.get("error")})
    for e in live:
        if e.get("table_name") == "conferences" or states[e.get("id")] == HELD_STATE_ALREADY:
            res[e.get("id")] = HELD_APPLIED
            continue
        nv = _held_nv(e)
        if e.get("table_name") == "pricing_tiers":
            res[e.get("id")] = _approve_tiers(e, cid, nv, ctx)
        else:
            res[e.get("id")] = _approve_sessions(e, cid, nv, ctx)
    return res


def _held_ts(v: Any) -> Optional[datetime]:
    """A stored timestamp / date as an aware UTC datetime (naive = UTC); None when absent or unreadable."""
    if v is None or v == "":
        return None
    try:
        t = v if isinstance(v, datetime) else datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _gone_since_held(row: Dict[str, Any], entry: Dict[str, Any]) -> bool:
    """D3-FX3 (NEW-M5): True when the row's CURRENT read bookkeeping is newer evidence that the page is gone than the held
    un-archive: last_detail_outcome = 'error_page' from a read after the proposal (the restore tool's read time
    new_value.read_at, else the entry's removed_at; no time known = treated as newer), or gone_on later than the
    proposal's day."""
    nv = _held_nv(entry)
    held_at = _held_ts(nv.get("read_at")) or _held_ts(entry.get("removed_at"))
    if row.get("last_detail_outcome") == "error_page":
        attempt = _held_ts(row.get("last_detail_attempt_at"))
        if held_at is None or (attempt is not None and attempt > held_at):
            return True
    gone = str(row.get("gone_on") or "")[:10]
    return bool(gone and held_at is not None and gone > held_at.date().isoformat())


def apply_held_change(entry: Dict[str, Any]) -> str:
    """Apply one held entry on its own (a group of one). Returns 'applied' | 'changed_since' (the stored value is no longer
    the one it was held over: nothing written) | 'missing' (the row is gone) | 'unsupported'. Raises on a database error.
    tools/held_changes.py approves whole groups (apply_held_group)."""
    return apply_held_group([entry]).get(entry.get("id"), HELD_UNSUPPORTED)


def _approve_tiers(entry: Dict[str, Any], cid: Any, nv: Dict[str, Any], ctx) -> str:
    if _read_conference(cid, "id") is None:
        return "missing"
    stored = supabase.table("pricing_tiers").select("*").eq("conference_id", cid).execute().data or []
    if _tier_set_key(stored) != nv.get("old_key"):
        return "applied" if _tier_set_key(stored) == nv.get("key") else "changed_since"
    rows = [dict({k: v for k, v in r.items() if k != "id"}, conference_id=cid) for r in (nv.get("proposed") or [])]
    if not nv.get("keep_old"):
        _copies, ids = _quarantine_stored_tiers(ctx, entry.get("source_id"), cid,
                                                entry.get("reason_code") or REPLACED_BY_CONTRACT)
        if ids:
            supabase.table("pricing_tiers").delete().eq("conference_id", cid).in_("id", ids).execute()
    if rows:
        supabase.table("pricing_tiers").insert(rows).execute()
    return "applied"


def _approve_sessions(entry: Dict[str, Any], cid: Any, nv: Dict[str, Any], ctx) -> str:
    if _read_conference(cid, "id") is None:
        return "missing"
    keys = nv.get("keys") or _session_keys(nv.get("proposed") or [])
    stored = supabase.table("course_sessions").select("*").eq("course_id", cid).execute().data or []
    if _session_set_key(stored, keys) != nv.get("old_key"):
        return "applied" if _session_set_key(stored, keys) == nv.get("key") else "changed_since"
    src = entry.get("source_id")
    ids = _quarantine_stored_sessions(ctx, src, cid, entry.get("reason_code") or "replaced")
    if ids:
        supabase.table("course_sessions").delete().eq("course_id", cid).in_("id", ids).execute()
    rows = [dict(r, course_id=cid) for r in (nv.get("proposed") or [])]
    if rows:
        supabase.table("course_sessions").insert(rows).execute()
    for d in nv.get("tiers") or []:
        dele = [i for i in (d.get("delete_ids") or []) if i is not None]
        if dele:
            _copies, got = _quarantine_stored_tiers(ctx, src, cid, d.get("reason") or REPLACED_BY_CONTRACT, dele)
            if got:
                supabase.table("pricing_tiers").delete().eq("conference_id", cid).in_("id", got).execute()
        trows = [dict({k: v for k, v in r.items() if k != "id"}, conference_id=cid) for r in (d.get("rows") or [])]
        if trows:
            supabase.table("pricing_tiers").insert(trows).execute()
    return "applied"



def _cas_still_holds(conference_id: Any, cas: Optional[Dict[str, Any]]) -> bool:
    """RD4: a staged remediator write keeps its answer honest - the compare-and-swap it will run at brake_end() is checked
    against the stored row now too (a row already changed since the remediator read it is skipped at once, as before the
    brake); brake_end() runs the same CAS again on the write itself."""
    if not cas:
        return True
    rows = supabase.table("conferences").select(",".join(["id", *cas])).eq("id", conference_id).execute().data or []
    if not rows:
        return False
    row = rows[0]
    return all(_brake_same_field(c, row.get(c), v) for c, v in cas.items())


# ======================================================================================================================
# EV-D7 DUPLICATE EVENTS (owner 2026-12-14): the same event stored twice by one source after a site move (RCPCH 1884/3622,
# 1887/3625: the old course address answers 301 to the new one, the listing links only the new one, so the new address was
# inserted as a second row while the old row kept being re-read through the redirect).
#   * dedupe_title_key: the title key the scraper's insert guard (scraper._dedupe_twin) and the merge / scan tool
#     (tools/merge_duplicate_events.py) share - case / accents / whitespace / punctuation-insensitive, '&' = 'and'.
#   * conference_references / plan_reference_moves / apply_reference_moves: the user data that points at a conference id
#     (saves, reminders, notifications incl. the conference_ids array, CPD entries and prompt dismissals, community
#     contributions / facts / tiers), moved from a merged-away row to the surviving row with compare-and-swap. The row's own
#     data (pricing_tiers, course_sessions, course_centres, course_session_history, contract_flags, event_page_text,
#     description_backups, field_checks, data_quarantine, event_type_degree_backfill, contradiction_runs.row_ids) stays on
#     the merged-away row, which is archived, never deleted (project convention): the survivor keeps its stored values.
#   * hold_merged_event_copy: the holding copy (data_quarantine) of the merged-away row, its tiers and its sessions.
# ======================================================================================================================
import unicodedata as _unicodedata

_TITLE_KEY_RX = re.compile(r"[^0-9a-z]+")


def dedupe_title_key(title: Any) -> str:
    """'How to Manage: Common cardiac problems' -> 'how to manage common cardiac problems'. Case, accents, whitespace and
    punctuation are ignored; '&' reads as 'and'. '' for an empty title (never matches)."""
    t = _unicodedata.normalize("NFKD", str(title or "")).casefold().replace("&", " and ")
    t = "".join(ch for ch in t if not _unicodedata.combining(ch))
    return " ".join(_TITLE_KEY_RX.sub(" ", t).split())


# Tables whose rows are MOVED to the survivor (user data / community data that names the event).
MERGE_MOVED_TABLES: Tuple[str, ...] = (
    "user_reminders", "saved_conferences", "notifications", "cpd_entries", "cpd_prompt_dismissals",
    "community_contributions", "community_facts", "community_tiers")
NOTIFICATIONS_ARRAY = "notifications.conference_ids"
# Tables whose rows STAY with the merged-away (archived) row: its own data and history. (table, id column, is_array)
MERGE_KEPT_TABLES: Tuple[Tuple[str, str, bool], ...] = (
    ("pricing_tiers", "conference_id", False), ("course_sessions", "course_id", False),
    ("course_centres", "course_id", False), ("course_session_history", "course_id", False),
    ("contract_flags", "conference_id", False), ("event_page_text", "conference_id", False),
    ("description_backups", "conference_id", False), ("field_checks", "conference_id", False),
    ("data_quarantine", "conference_id", False), ("event_type_degree_backfill", "conference_id", False),
    ("contradiction_runs", "row_ids", True))
_REF_COLUMNS: Dict[str, str] = {
    "saved_conferences": "id,user_id,conference_id,saved_at",
    "user_reminders": "id,user_id,conference_id,reminder_type,lead_time_days,source,status",
    "notifications": "id,user_id,conference_id",
    "cpd_entries": "id,user_id,conference_id",
    "cpd_prompt_dismissals": "user_id,conference_id",
    "community_contributions": "id,conference_id",
    "community_facts": "id,conference_id",
    "community_tiers": "id,conference_id",
}
MERGE_HOLD_REASON = "duplicate_merged"


def conference_references(conference_id: int, client=None) -> Dict[str, Any]:
    """Read-only: every row of MERGE_MOVED_TABLES naming `conference_id`, the notifications whose conference_ids array holds
    it, and the row counts of MERGE_KEPT_TABLES. {"moved": {table: [rows]}, "kept": {table: count}}."""
    cl = client or supabase
    moved: Dict[str, List[Dict[str, Any]]] = {}
    for t in MERGE_MOVED_TABLES:
        moved[t] = list(cl.table(t).select(_REF_COLUMNS[t]).eq("conference_id", conference_id).execute().data or [])
    moved[NOTIFICATIONS_ARRAY] = list(cl.table("notifications").select("id,user_id,conference_ids")
                                      .contains("conference_ids", [str(conference_id)]).execute().data or [])
    kept: Dict[str, int] = {}
    for t, col, is_array in MERGE_KEPT_TABLES:
        q = cl.table(t).select(col, count="exact")
        q = q.contains(col, [str(conference_id)]) if is_array else q.eq(col, conference_id)
        res = q.limit(1).execute()
        kept[t] = int(getattr(res, "count", None) or 0)
    return {"moved": moved, "kept": kept}


def _uid8(v: Any) -> str:
    return str(v or "")[:8]


def plan_reference_moves(drop_id: int, keep_id: int, drop_refs: Dict[str, List[Dict[str, Any]]],
                         keep_refs: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """The operations that move `drop_id`'s user data to `keep_id` (pure; Level 2 collision rules, ticket EV-D7):
      * user_reminders: moved, unless the user already has the same (type, lead) reminder on the survivor (unique key):
        then it is LEFT on the archived row (the reminder resync cancels reminders of archived events). Runs first, so
        deleting a duplicate save below cancels nothing but those leftovers (saved_conferences AFTER DELETE trigger).
      * saved_conferences: moved; a user who saved BOTH keeps one save - the survivor's - with the earlier saved_at
        (set_saved_at when the dropped save is older), and the dropped save is deleted.
      * notifications.conference_id: moved. notifications.conference_ids: drop_id replaced by keep_id (no duplicate id).
      * cpd_entries: moved, unless the user has an entry on the survivor too (unique user + event): LEFT on the archived row
        (two logs of one event - reflections are never merged or deleted automatically; reported).
      * cpd_prompt_dismissals: moved; a duplicate (user already dismissed the survivor) is deleted.
      * community_contributions / community_facts / community_tiers: moved.
    Each op: {"table", "op": move|delete|set_saved_at|array_replace|leave, "id" or "user_id", ...}."""
    ops: List[Dict[str, Any]] = []
    keep_rem = {(r.get("user_id"), r.get("reminder_type"), r.get("lead_time_days")) for r in keep_refs.get("user_reminders", [])}
    for r in drop_refs.get("user_reminders", []):
        key = (r.get("user_id"), r.get("reminder_type"), r.get("lead_time_days"))
        if key in keep_rem:
            ops.append({"table": "user_reminders", "op": "leave", "id": r["id"], "user": _uid8(r.get("user_id")),
                        "reason": "survivor has the same reminder (unique key); left on the archived row"})
        else:
            ops.append({"table": "user_reminders", "op": "move", "id": r["id"], "user": _uid8(r.get("user_id"))})
    keep_saves = {r.get("user_id"): r for r in keep_refs.get("saved_conferences", [])}
    for r in drop_refs.get("saved_conferences", []):
        k = keep_saves.get(r.get("user_id"))
        if k is None:
            ops.append({"table": "saved_conferences", "op": "move", "id": r["id"], "user": _uid8(r.get("user_id"))})
            continue
        if r.get("saved_at") and (not k.get("saved_at") or str(r["saved_at"]) < str(k["saved_at"])):
            ops.append({"table": "saved_conferences", "op": "set_saved_at", "id": k["id"], "user": _uid8(r.get("user_id")),
                        "saved_at": r["saved_at"], "reason": "saved both: the survivor's save keeps the earlier saved_at"})
        ops.append({"table": "saved_conferences", "op": "delete", "id": r["id"], "user": _uid8(r.get("user_id")),
                    "reason": "saved both: one save kept (the survivor's)"})
    for r in drop_refs.get("notifications", []):
        ops.append({"table": "notifications", "op": "move", "id": r["id"]})
    for r in drop_refs.get(NOTIFICATIONS_ARRAY, []):
        old = list(r.get("conference_ids") or [])
        new: List[Any] = []
        for v in old:
            v2 = keep_id if v == drop_id else v
            if v2 not in new:
                new.append(v2)
        ops.append({"table": NOTIFICATIONS_ARRAY, "op": "array_replace", "id": r["id"], "old": old, "new": new})
    keep_cpd = {r.get("user_id") for r in keep_refs.get("cpd_entries", [])}
    for r in drop_refs.get("cpd_entries", []):
        if r.get("user_id") in keep_cpd:
            ops.append({"table": "cpd_entries", "op": "leave", "id": r["id"], "user": _uid8(r.get("user_id")),
                        "reason": "user logged both events; left on the archived row (never merged automatically)"})
        else:
            ops.append({"table": "cpd_entries", "op": "move", "id": r["id"], "user": _uid8(r.get("user_id"))})
    keep_dis = {r.get("user_id") for r in keep_refs.get("cpd_prompt_dismissals", [])}
    for r in drop_refs.get("cpd_prompt_dismissals", []):
        op = "delete" if r.get("user_id") in keep_dis else "move"
        ops.append({"table": "cpd_prompt_dismissals", "op": op, "user_id": r.get("user_id"), "user": _uid8(r.get("user_id"))})
    for t in ("community_contributions", "community_facts", "community_tiers"):
        for r in drop_refs.get(t, []):
            ops.append({"table": t, "op": "move", "id": r["id"]})
    return ops


def apply_reference_moves(ops: List[Dict[str, Any]], drop_id: int, keep_id: int, client=None) -> Dict[str, int]:
    """Run plan_reference_moves' ops, each a compare-and-swap (the row must still name drop_id / still be later / still hold
    drop_id in its array). Returns {"<table> <op>": landed count, "<table> <op> skipped": not landed}."""
    cl = client or supabase
    out: Dict[str, int] = {}

    def note(op: Dict[str, Any], landed: bool) -> None:
        k = f"{op['table']} {op['op']}" + ("" if landed else " skipped")
        out[k] = out.get(k, 0) + 1

    for op in ops:
        t, kind = op["table"], op["op"]
        if kind == "leave":
            note(op, True)
            continue
        if t == NOTIFICATIONS_ARRAY:
            res = (cl.table("notifications").update({"conference_ids": op["new"]}).eq("id", op["id"])
                   .contains("conference_ids", [str(drop_id)]).execute())
        elif t == "cpd_prompt_dismissals":
            q = cl.table(t)
            q = q.update({"conference_id": keep_id}) if kind == "move" else q.delete()
            res = q.eq("user_id", op["user_id"]).eq("conference_id", drop_id).execute()
        elif kind == "move":
            res = cl.table(t).update({"conference_id": keep_id}).eq("id", op["id"]).eq("conference_id", drop_id).execute()
        elif kind == "delete":
            res = cl.table(t).delete().eq("id", op["id"]).eq("conference_id", drop_id).execute()
        elif kind == "set_saved_at":
            res = (cl.table(t).update({"saved_at": op["saved_at"]}).eq("id", op["id"]).eq("conference_id", keep_id)
                   .gt("saved_at", op["saved_at"]).execute())
        else:
            raise ValueError(f"unknown reference op {kind!r}")
        note(op, bool(res.data))
    return out


def hold_merged_event_copy(keep_id: int, drop_row: Dict[str, Any], tiers: List[Dict[str, Any]],
                           sessions: List[Dict[str, Any]], *, run_id: str, writer: str, client=None) -> List[int]:
    """The holding copy of a merged-away event (data_quarantine, reason 'duplicate_merged'), recorded BEFORE any merge write:
    the whole conferences row (field NULL - restore never rewrites a whole row; the row itself stays, archived), each of its
    pricing tiers and each course session (row_id = their own id; they stay on the archived row, so restore_quarantine reports
    them 'present'). Fail closed: quarantine.record raises QuarantineUnavailable when nothing could be recorded."""
    cl = client or supabase
    cid = drop_row.get("id")
    sid = drop_row.get("source_id")
    note = {"merged_into": keep_id}
    rows = [quarantine.make_row(run_id=run_id, source_id=sid, table_name="conferences", reason_code=MERGE_HOLD_REASON,
                                writer=writer, row_id=cid, conference_id=cid, field=None,
                                old_value={k: v for k, v in drop_row.items() if k not in ("search_vector", "pricing_tiers")},
                                new_value=note)]
    for t in tiers or []:
        rows.append(quarantine.make_row(run_id=run_id, source_id=sid, table_name="pricing_tiers",
                                        reason_code=MERGE_HOLD_REASON, writer=writer, row_id=t.get("id"), conference_id=cid,
                                        old_value=t, new_value=note))
    for s in sessions or []:
        rows.append(quarantine.make_row(run_id=run_id, source_id=sid, table_name="course_sessions",
                                        reason_code=MERGE_HOLD_REASON, writer=writer, row_id=s.get("id"), conference_id=cid,
                                        old_value=s, new_value=note))
    return quarantine.record(cl, rows, dedupe=False)
