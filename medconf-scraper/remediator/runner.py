"""Remediator orchestrator.

For one source:
  1. Load source row + all scraped conferences + their pricing
  2. Detect gaps per row
  3. For each (row, gap), run the fixer with the source page text
  4. Validate the proposed value
  5. Patch DB if valid; otherwise record as couldn't-fix
  6. Write report

Writes (Brief F4): every write goes through database.py (`remediator_patch`, `remediator_insert_tiers`,
`remediator_replace_tiers`); this module only reads Supabase. For a source with data_contract.contract_on(id) the
remediator fills only NULL / contract-flagged fields, from the event's own page or a STRONG sub-page, with a
ContractContext(writer='remediator') built per write (see `_build_ctx`); vision / LLM values carry that method.
"""

from __future__ import annotations
import logging
import os
import time
from datetime import datetime, timezone
from collections import defaultdict
from typing import Any, Iterable, Optional

from .detector import detect_gaps_for_rows, order_gap_rows
from .fetcher import PageCache
from .fixers import REGISTRY as FIXERS
from .validators import validate
from .report import write_report
from .explorer import (
    EXPLORERS, set_source_deadline, get_source_deadline, source_time_up,
    reset_fetch_state, fetch_stats, close_render_browser, documents_used,
)
from .learned_patterns import (
    record_success, get_promoted_patterns, resolve_subpage, patterns_path, record_failure,
)
import re
import money
import data_contract
from evidence import EvidenceText
from urllib.parse import urldefrag, urlsplit, urlunsplit

logger = logging.getLogger(__name__)

# Hard wall-clock budget per source (2026-10-03). Group E of the nightly job
# was cancelled at its 90-min cap because one slow source (FPH 860 s, then
# ESC/ACPGBI) could eat the whole group. After this many seconds the
# remaining rows of the source are skipped with a warning; the report says so.
LLM_CALL_HARD_S = float(os.environ.get("REMEDIATOR_LLM_CALL_HARD_S", "75"))
SOURCE_BUDGET_S = float(os.environ.get("REMEDIATOR_SOURCE_BUDGET_S", "600"))


def _get_supabase():
    """The Supabase client, for READS only. Every write goes through database.py (Brief F4)."""
    from database import supabase
    return supabase


def _database():
    """database.py (lazy: importing it creates the client). The ONE writer of conferences /
    pricing_tiers / course_sessions: remediator_patch / remediator_insert_tiers /
    remediator_replace_tiers / replace_rpc_available (docs/brief_f_db_api.md)."""
    import database
    return database


def _llm_call_factory():
    """Mint a tight llm_call closure using the existing scraper LLM client."""
    from openai import OpenAI
    from config import KIMI_API_KEY, KIMI_BASE_URL
    from llm_client import chat_completion
    from vision import call_with_hard_timeout
    # max_retries=0: SDK retries multiplied each hang (see vision._client_get).
    client = OpenAI(api_key=KIMI_API_KEY, base_url=KIMI_BASE_URL, max_retries=0)

    def call(prompt: str, *, max_tokens: int = 800) -> Optional[str]:
        try:
            # Hard wall-clock cap per call, also clipped to what is left of
            # the source budget (+10 s grace) so one hung call can't overrun it.
            cap = LLM_CALL_HARD_S
            dl = get_source_deadline()
            if dl is not None:
                cap = max(10.0, min(cap, dl - time.time() + 10.0))
            resp = call_with_hard_timeout(
                lambda: chat_completion(
                    client,
                    chain="text",
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.0,
                    max_tokens=max_tokens,
                    timeout=60.0,
                ),
                cap,
            )
            return (resp.choices[0].message.content or "").strip()
        except Exception as e:
            logger.warning(f"remediator LLM call failed: {e}")
            return None

    return call


# Fixer order within a row: the owner's three fields first, so the per-source
# budget is spent on fees / abstracts / venue before anything else.
FIELD_PRIORITY = ("pricing", "abstract_status", "venue_name", "city")
# Fields whose evidence is an amount/date/place on the page: a page shared by several
# rows must not feed them whole-page text (venue/city added 2026-10-27 with the
# venue explorer; the explorer itself is skipped on shared pages).
SHARED_GUARDED_FIELDS = ("pricing", "abstract_status", "venue_name", "city")
WINDOW_AFTER = 1800


def _order_fields(gaps: list) -> list:
    rank = {f: i for i, f in enumerate(FIELD_PRIORITY)}
    return sorted(gaps, key=lambda f: rank.get(f, len(rank)))  # stable


def _base_url(url: Optional[str]) -> str:
    """Grouping key: no #fragment. The QUERY is kept: `?id=1` and `?id=2` are different
    events (ALSG, CoSRH), only a #fragment means the same page."""
    if not url:
        return ""
    p = urlsplit(urldefrag(url)[0])
    return urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip("/"), p.query, ""))


def _shared_bases(rows: list) -> set:
    counts: dict = defaultdict(int)
    for r in rows:
        b = _base_url(r.get("source_url"))
        if b:
            counts[b] += 1
    return {b for b, n in counts.items() if n >= 2}


def _squash(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


def identity_window(row: dict, text: str, sibling_titles: Iterable[str] = ()) -> Optional[str]:
    """Slice of a shared page that belongs to THIS row: from the row's full
    title up to the next sibling's title (or WINDOW_AFTER chars). None when the
    title is not on the page, or only occurs inside a longer sibling title.

    Deliberately stricter than explorer.external_identity_ok, which accepts any
    single title token and so passes every sibling on a shared page.
    """
    title = _squash(row.get("conference_name")).lower()
    body = _squash(text)
    low = body.lower()
    if len(title) < 6 or not low:
        return None
    sibs = {_squash(t).lower() for t in sibling_titles}
    sibs = {t for t in sibs if len(t) >= 6 and t != title}
    longer = [t for t in sibs if title in t]
    start = -1
    pos = low.find(title)
    while pos >= 0:
        inside = any(
            low.startswith(t, q) for t in longer
            for q in range(max(0, pos - len(t) + len(title)), pos + 1))
        if not inside:
            start = pos
            break
        pos = low.find(title, pos + 1)
    if start < 0:
        return None
    end = start + len(title) + WINDOW_AFTER
    for t in sibs:
        j = low.find(t, start + len(title))
        if 0 <= j < end:
            end = j
    return body[start:end]


def _gaps_with_page_amounts(row: dict, gaps: list, tiers: list, page_text: Optional[str],
                            shared: bool, sibling_titles: Iterable[str] = ()) -> list:
    """Re-run the detector's pricing check with `page_amount_count` for a row that
    already has tiers: a page showing more distinct fee amounts than stored tiers
    means the stored set is partial. Uses the row's own text (the identity window
    on a shared page, nothing when the row's title is not on it). Only rows already
    in the work list are re-checked: no extra page is fetched for them."""
    if "pricing" in gaps or not tiers or not page_text or row.get("is_on_demand"):
        return gaps
    text = identity_window(row, page_text, sibling_titles) if shared else page_text
    if not text:
        return gaps
    from .detector import detect_gaps
    from .signals import page_amount_count
    n = page_amount_count(text)
    if "pricing" in detect_gaps(row, True, tiers=tiers, page_amount_count=n):
        logger.info("remediator: %s: page shows %d fee amounts vs %d stored tiers: pricing gap",
                    row.get("id"), n, len(tiers))
        row["_pricing_gap_kind"] = "partial"
        return [*gaps, "pricing"]
    if n > len(tiers):
        logger.info("remediator: %s: page shows %d fee amounts vs %d stored tiers: advisory only "
                    "(stored set is not replaceable by the SQL rule)", row.get("id"), n, len(tiers))
    return gaps


def _cached_only(cache, url: str):
    """(text, html) when `url` is ALREADY in the page cache; None otherwise. Never fetches."""
    store = getattr(cache, "_cache", None)
    if not isinstance(store, dict) or url not in store:
        return None
    html_store = getattr(cache, "_html_cache", None)
    return store.get(url), (html_store.get(url) if isinstance(html_store, dict) else None)


def replay_gate(row: dict, sub_url: str, cache, shell_titles: Iterable[str]) -> tuple:
    """(page_text | None, reason) for replaying a promoted sub-page on `row` (FV6, fail closed).

    The page is fetched only when `sub_url` sits strictly under the row's own booking /
    source path; any other URL is read only if it is already in the cache (a per-event
    URL is never fetched for every same-domain row). Either way the page must pass
    extractors.discovery.page_identity as STRONG, with every title of the source as
    shell titles. Reasons: "ok", "fetch_failed" (no demotion), "not_under_own_path",
    "identity_<verdict>:<detail>"."""
    from extractors.discovery import page_identity, own_paths, under_own_paths, STRONG
    if under_own_paths(sub_url, row):
        text = cache.get(sub_url)
        html = cache.get_html(sub_url) if text else None
    else:
        got = _cached_only(cache, sub_url)
        if got is None:
            return None, "not_under_own_path"
        text, html = got
    if not text:
        return None, "fetch_failed"
    verdict, detail = page_identity(row, sub_url, html or "", text, own=own_paths(row),
                                    shell_titles=list(shell_titles or ()))
    if verdict != STRONG:
        return None, f"identity_{verdict}:{detail}"
    return text, "ok"


COMMUNITY_SOURCE_ID = 1000


_DOC_SUFFIXES = (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".odt", ".rtf")


def _is_document_url(url) -> bool:
    """True when the URL path (ignoring query/fragment) is a document file. Documents
    are evidence for pricing, never a booking/organiser destination."""
    from urllib.parse import urlparse
    return urlparse(str(url or "")).path.lower().endswith(_DOC_SUFFIXES)


def _url_patches_allowed(row: dict, source_id: Optional[int] = None) -> bool:
    """Community rows (source 1000) never get organiser_url / booking_url /
    source_url patched from fetched content: a hostile page must not be able to
    publish a link of its choosing without a moderator. Regardless of the
    safe-fetch flag."""
    sid = row.get("source_id", source_id)
    return sid != COMMUNITY_SOURCE_ID


def _host_is_uk(url: Optional[str]) -> bool:
    host = (urlsplit(url or "").hostname or "").lower()
    return host == "uk" or host.endswith(".uk")


def _free_tier_currency(row: dict, page_text: Optional[str]) -> Optional[str]:
    """Currency for a free-event verdict's £0 tier. The fixer hard-codes GBP; that
    only stands when the source/organiser site is .uk. Otherwise the currency the
    page itself evidences, else None (the tier is not written). Never defaulted."""
    if _host_is_uk(row.get("source_url")) or _host_is_uk(row.get("organiser_url")):
        return "GBP"
    return money.detect_currency(page_text or "")


def _with_currency(value: list, method: Optional[str], row: dict, page_text: Optional[str]) -> Optional[list]:
    """Drop every tier that has no currency (log line each); None when nothing is left."""
    out = []
    for t in value or []:
        if not isinstance(t, dict):
            continue
        if method and "free_event" in method:
            cur = _free_tier_currency(row, page_text)
            if not cur:
                logger.info("remediator: %s: free-event tier dropped: no .uk site and no currency on the page",
                            row.get("id"))
                continue
            t = {**t, "currency": cur}
        elif not t.get("currency"):
            logger.info("remediator: %s: tier %r dropped: no currency", row.get("id"),
                        str(t.get("tier_label"))[:60])
            continue
        out.append(t)
    return out or None


REPLACE_TIERS_RPC = "remediator_replace_tiers_if_zero_or_generic"   # the DB function database.py calls


def replace_rpc_available(supabase=None) -> bool:
    """True when the replace-tiers DB function exists (database.replace_rpc_available probes it with a
    no-op call). `supabase` is accepted for call-site compatibility and ignored."""
    return bool(_database().replace_rpc_available())


# ----------------------------------------------------------------------------- Brief F4: the data contract
# With data_contract.contract_on(source_id) the remediator fills only a field that is NULL or that the contract
# flagged, only from the event's own page or a STRONG sub-page, only through database.py; it never overwrites an
# accepted extractor value. With the switch off nothing below changes what is written.

# gap field -> the conferences columns it would write
_GAP_COLUMNS = {
    "venue_name": ("venue_name",),
    "city": ("city",),
    "event_format": ("event_format",),
    "cpd_points": ("cpd_points",),
    "specialty": ("specialty",),
    "abstract_status": ("abstract_open", "abstract_deadline", "abstract_deadline_note"),
}
_PRICING_FLAG_NAMES = ("pricing", "pricing_tiers", "tiers")


def _filled(v) -> bool:
    return v not in (None, "")


def _db_row(row: Optional[dict]) -> Optional[dict]:
    """The row as read, without the runner's private `_...` working keys (`_page_html` ...)."""
    if row is None:
        return None
    return {k: v for k, v in row.items() if not str(k).startswith("_")}


# OR-FW1 (N3): explorer audit-trail notes that mean a fee / registration candidate was NOT read this run (a fetch failed,
# the walk's fetch budget ran out, a vision / LLM step that reads fee tables failed). Level 2: a page the identity gate
# rejected (subpage_rejected / *_identity_rejected) was read and judged, so it does not make the walk incomplete.
_INCOMPLETE_WALK_NOTES = ("explore_budget_exhausted", "pdf_fetch_failed", "external_fetch_failed", "vision_failed",
                          "llm_classify_failed")


def _fee_walk_incomplete(result) -> bool:
    """True when the explorer result's audit trail shows a fee candidate it could not read (_INCOMPLETE_WALK_NOTES)."""
    trail = getattr(result, "audit_trail", None)
    notes = getattr(trail, "notes", None) or []
    return any(m in str(n) for n in notes for m in _INCOMPLETE_WALK_NOTES)


def _method_tag(method: Optional[str]) -> str:
    """field_evidence method for a fixer / explorer method string: 'vision' and 'llm' values are the lower-confidence
    ones (the nightly accuracy sample always includes them); everything else is 'remediator'."""
    m = (method or "").lower()
    if "vision" in m:
        return "vision"
    if re.search(r"(?:^|[^a-z])llm(?:[^a-z]|$)", m):
        return "llm"
    return "remediator"


def _skip_overwrite(row: dict, field: str) -> None:
    logger.info("remediator_overwrite_skipped: %s.%s already holds a value the contract has not flagged",
                row.get("id"), field)


def _field_attemptable(row: dict, field: str, flagged: set, tiers: Optional[list] = None) -> bool:
    """Contract-on gate: may the remediator write `field` at all? Only when the column is NULL or flagged.
    abstract_status counts when any of its three columns is NULL / flagged (the value is trimmed again at the
    write); pricing when the row has no tiers or the contract flagged the tiers."""
    if field == "pricing":
        return not tiers or any(f in flagged for f in _PRICING_FLAG_NAMES)
    cols = _GAP_COLUMNS.get(field)
    if cols is None:
        return False                      # description and anything else: never the remediator's to write
    return any(data_contract.remediator_value_unset(c, row) or c in flagged for c in cols)


def _trim_abstract_value(row: dict, value: dict, flagged: set) -> dict:
    """The abstract_status value limited to keys whose column is NULL or flagged (and keys that change nothing)."""
    out = {}
    for k, v in value.items():
        cur = row.get(k)
        if not data_contract.remediator_value_unset(k, row) and cur != v and k not in flagged:
            _skip_overwrite(row, k)
            continue
        out[k] = v
    return out


def _field_policy(source_id) -> dict:
    """The source's extractor FIELD_POLICY (binding for every writer)."""
    from extractors import EXTRACTOR_REGISTRY
    cls = EXTRACTOR_REGISTRY.get(int(source_id))
    return dict(getattr(cls, "FIELD_POLICY", None) or {})


def _strong_text(url: str, cache) -> Optional[str]:
    """Text of a STRONG sub-page the value was read from: the explorer's fetch cache first, then the page cache."""
    try:
        from .explorer import FETCH_CACHE
        got = FETCH_CACHE.get(url)
        if got and got[0]:
            return got[0]
    except Exception:  # noqa: BLE001
        pass
    try:
        return cache.get(url)
    except Exception:  # noqa: BLE001
        return None


def _build_ctx(source_id, row: dict, *, flagged: set, field_policy: dict, facts: dict,
               own_url: Optional[str] = None, own_text: Optional[str] = None,
               strong: Iterable = (), methods: Optional[dict] = None):
    """ContractContext(writer='remediator'): the evidence corpus is the event's own page text plus the STRONG
    sub-page texts the value was read from (nothing else counts as evidence)."""
    corpus = []
    if own_text:
        corpus.append(EvidenceText(own_url or row.get("source_url") or "", "own_page", "page", own_text))
    for url, text in strong:
        if text:
            corpus.append(EvidenceText(url, "strong", "subpage", text))
    return data_contract.ContractContext(
        source_id, "remediator", corpus=corpus, flagged=set(flagged), field_policy=dict(field_policy),
        source_facts=dict(facts), is_on_demand=row.get("is_on_demand"), methods=dict(methods or {}))


def _skip_changed(conference_id: int, field: str) -> bool:
    logger.warning(f"remediator: skipped {conference_id}.{field}: row changed since read")
    return False


# Fields whose value must carry provenance (the page it was read from + how sure we are it is
# this event's). Mirrors the DB rule: only "own_page" / "strong" evidence is writable.
PROVENANCE_FIELDS = ("pricing", "venue_name", "city", "abstract_status")
PROVENANCE_IDENTITIES = ("own_page", "strong")


def _clean_evidence(ev) -> Optional[tuple]:
    """(url, identity) when `ev` is a usable pair, else None."""
    try:
        url, ident = ev
    except (TypeError, ValueError):
        return None
    if url and ident in PROVENANCE_IDENTITIES:
        return str(url), ident
    return None


def _evidence_columns(field: str, ev: tuple) -> dict:
    prefix = "abstract" if field == "abstract_status" else "venue"
    return {f"{prefix}_evidence_url": ev[0], f"{prefix}_evidence_identity": ev[1]}


def _patch_row(supabase, conference_id: int, field: str, value: Any,
               expected: Any = None, replace: bool = False, evidence=None, row: Optional[dict] = None,
               ctx=None, method: str = "remediator", partial_read: bool = False) -> bool:
    """Apply one patch to the conferences row (or its tiers). Returns True only if it landed.

    Every write goes through database.py (Brief F4; `supabase` is accepted for call-site compatibility and
    ignored): `remediator_patch` (compare-and-swap on the value read, `expected`; None = the column was NULL;
    the location normaliser's region / country companions; the data contract when the source is switched on),
    `remediator_insert_tiers` / `remediator_replace_tiers` (the atomic tier RPCs behind `check_tiers`).
    `ctx` is the ContractContext (required by database.py for a contract-on source, None otherwise);
    `method` is the field_evidence method ('remediator' | 'llm' | 'vision').
    `partial_read` (OR-FW1 N3): the explorer's fee walk was incomplete (_fee_walk_incomplete) - a replace then keeps the
    stored tiers (database.remediator_replace_tiers, the stored-tier rule).
    """
    if field == "description":
        # Only the description writer publishes conferences.description (description_backup.write_with_backup; owner update 3,
        # 2026-12-06): a description the remediator finds is source text, never a generic patch.
        logger.warning(f"remediator: description patch refused for {conference_id} (only the description writer publishes)")
        return False
    ev = _clean_evidence(evidence)
    if field in ("venue_name", "city", "abstract_status") and ev is None:
        # write boundary: no evidence url + own_page/strong identity, no write
        logger.warning(f"remediator: provenance_rejected {conference_id}.{field}: no evidence")
        return False
    try:
        db = _database()
        existing = _db_row(row)
        if field == "pricing":
            # Atomic: the DB function inserts only if the conference has no tiers at that instant. Never
            # deletes. With replace=True (row's pricing gap is all-zero / one generic tier) the replace function
            # swaps the tiers under its own rules instead (all-zero or one generic label only).
            rows = []
            from centre_charge import is_centre_charge_text
            for t in value:
                if is_centre_charge_text(t.get("tier_label")):
                    logger.info(f"remediator: conference {conference_id}: centre-charge tier dropped at write")
                    continue
                rows.append({
                    "tier_label": t["tier_label"],
                    "price_gbp": t["price_gbp"],
                    "currency": t.get("currency"),   # never defaulted; the DB rejects a missing one
                    "is_early_bird": t.get("is_early_bird", False),
                    "early_bird_deadline": t.get("early_bird_deadline"),
                })
                if ev:
                    rows[-1].update(evidence_url=ev[0], evidence_identity=ev[1],
                                    written_by="remediator")
            if not rows:
                return False
            if replace:
                n = db.remediator_replace_tiers(conference_id, rows, ctx, existing or {"id": conference_id},
                                                partial_read=partial_read)
            else:
                n = db.remediator_insert_tiers(conference_id, rows, ctx, existing or {"id": conference_id})
            if not (isinstance(n, int) and not isinstance(n, bool) and n > 0):
                return _skip_changed(conference_id, field)
            return True
        # value is a dict of field updates for abstract_status (`expected` is then the row as read: all three
        # columns the patch may touch must still hold the values read); a single column value otherwise.
        evidence_cols = _evidence_columns(field, ev) if field in ("venue_name", "city", "abstract_status") else None
        landed = db.remediator_patch(
            conference_id, field, value,
            _db_row(expected) if field == "abstract_status" and isinstance(expected, dict) else expected,
            ctx, evidence_cols=evidence_cols, existing=existing, method=method)
        if not landed:
            return _skip_changed(conference_id, field)
        return True
    except Exception as e:
        logger.warning(f"remediator: patch failed for {conference_id}.{field}: {e}")
        return False


def remediate_source(source_id: int, only_ids: Optional[Iterable[int]] = None) -> dict:
    """Run the full remediator pass on one source. Returns the summary dict.
    `only_ids` restricts the pass to those conference ids (targeted re-runs).

    RD4 mass-change brake (owner rule R8): the pass runs inside a brake session of database.py - every change to a row is
    staged and written (or held for the owner, tools/held_changes.py) when the source is done; database.brake_end() logs one
    'BRAKE source N <field>: K change(s) held (live L, limit T)' line per braked field and the summary carries the counts
    (`brake_held` {field: K}, `brake_errors`)."""
    db = None
    try:
        db = _database()
        if hasattr(db, "brake_begin"):
            db.brake_begin(source_id, writer="remediator")
    except Exception as e:  # noqa: BLE001
        logger.error(f"remediator source {source_id}: mass-change brake not opened ({type(e).__name__}: {e})")
    rep: dict = {}
    try:
        summary = _remediate_source(source_id, only_ids)
    finally:
        if db is not None and hasattr(db, "brake_end"):
            try:
                rep = db.brake_end() or {}
            except Exception as e:  # noqa: BLE001
                logger.error(f"remediator source {source_id}: mass-change brake flush failed ({type(e).__name__}: {e})")
    held = {b["field"]: b["held"] for b in rep.get("braked") or [] if b.get("held")}
    if held or rep.get("errors"):
        summary["brake_held"] = held
        summary["brake_errors"] = rep.get("errors", 0)
    return summary


def _remediate_source(source_id: int, only_ids: Optional[Iterable[int]] = None) -> dict:
    started = time.time()
    sb = _get_supabase()

    source_rows = (
        sb.table("scraper_sources").select("*").eq("id", source_id).execute().data
        or []
    )
    if not source_rows:
        raise RuntimeError(f"source {source_id} not found")
    source = source_rows[0]
    society = source.get("society")

    # Pull live conferences for this source
    conferences = []
    start = 0
    while True:
        chunk = (
            sb.table("conferences")
            .select("*")
            .eq("source_id", source_id)
            .eq("archived", False)
            .range(start, start + 999)
            .execute()
            .data
            or []
        )
        conferences.extend(chunk)
        if len(chunk) < 1000:
            break
        start += 1000

    if not conferences:
        return {
            "source_id": source_id,
            "events_scraped": 0,
            "patches_applied": [],
            "patches_couldnt_fix": [],
        }

    # Pricing tier presence per conference
    conf_ids = [c["id"] for c in conferences]
    tiers = (
        sb.table("pricing_tiers").select("conference_id,tier_label,price_gbp").in_("conference_id", conf_ids)
        .execute().data
        or []
    )
    pricing_by_conf: dict = defaultdict(list)
    for t in tiers:
        pricing_by_conf[t["conference_id"]].append(t)

    # Detect gaps
    gaps_per_row = detect_gaps_for_rows(conferences, pricing_by_conf)
    gaps_per_row = order_gap_rows(gaps_per_row)
    if _database()._abstracts_reserved(None, {"source_id": source.get("id")}):      # abstract_nightly.py is their only reader
        gaps_per_row = [(r, gs) for r, gs in ((r, [g for g in gs if g != "abstract_status"]) for r, gs in gaps_per_row) if gs]
    try:   # pricing fix (Dec 2026): the nightly scrape's pricing step owns this source's prices
        import pricing_switch
        from extractors import EXTRACTOR_REGISTRY
        _cls = EXTRACTOR_REGISTRY.get(int(source.get("id") or 0))
        # same test as the scrape hook (llm_agent._pricing_map_mode / _apply_pricing_map): only a source whose reader has
        # a map, navigates to its event pages and is under the data contract has a pricing step that owns its prices
        from extractors.pricing_maps import map_for
        if (pricing_switch.pricing_map_on(source.get("id")) and map_for(source.get("id"), _cls) is not None
                and getattr(_cls, "DETAIL_NAVIGATION", True) is not False
                and data_contract.contract_on(source.get("id"))):
            gaps_per_row = [(r, [g for g in gs if g != "pricing"]) for r, gs in gaps_per_row]
            gaps_per_row = [(r, gs) for r, gs in gaps_per_row if gs]
            logger.info(f"remediator: source {source.get('id')} is on PRICING_MAP_SOURCES: pricing skipped")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"remediator: pricing switch unreadable: {e}")
    if only_ids is not None:
        _keep = {int(i) for i in only_ids}
        gaps_per_row = [(r, g) for r, g in gaps_per_row if r["id"] in _keep]
    replace_ok_cache: dict = {}

    def replace_ok() -> bool:
        if "v" not in replace_ok_cache:
            replace_ok_cache["v"] = replace_rpc_available(sb)
        return replace_ok_cache["v"]

    if any(r.get("_pricing_gap_kind") in ("zero", "partial") for r, _ in gaps_per_row) \
            and not replace_ok():
        trimmed = []
        for r, g in gaps_per_row:
            if r.get("_pricing_gap_kind") in ("zero", "partial"):
                g = [x for x in g if x != "pricing"]
            if g:
                trimmed.append((r, g))
        gaps_per_row = trimmed
    events_with_gaps = len(gaps_per_row)
    logger.info(
        f"remediator source {source_id}: first rows this run: "
        f"{[r['id'] for r, _ in gaps_per_row[:3]]}"
    )
    logger.info(
        f"remediator source {source_id}: "
        f"{events_with_gaps}/{len(conferences)} rows have gaps"
    )

    # Brief F4: the data contract for this source (off = today's behaviour, byte for byte)
    contract = data_contract.contract_on(source_id)
    field_policy: dict = {}
    facts: dict = {}
    contract_ready = True
    flagged_cache: dict = {}
    if contract:
        try:
            field_policy = _field_policy(source_id)
            facts = _database().source_facts(source_id) or {}
        except Exception as e:  # noqa: BLE001 - fail closed: no write without the rules
            logger.error(f"remediator source {source_id}: contract setup failed ({type(e).__name__}: {e}); "
                         f"no writes this run")
            contract_ready = False
        logger.info(f"remediator source {source_id}: data contract ON (writer=remediator)")

    def flagged_for(cid) -> set:
        """Fields the contract refused earlier on this row (database.flagged_fields), looked up once per row and
        only when a gap field already holds a value. A failed lookup is an empty set (fail closed: nothing is
        overwritten)."""
        if cid not in flagged_cache:
            try:
                flagged_cache[cid] = set(_database().flagged_fields(cid) or ())
            except Exception as e:  # noqa: BLE001
                logger.warning(f"remediator: flagged_fields({cid}) failed ({type(e).__name__}: {e}); "
                               f"treating nothing as flagged")
                flagged_cache[cid] = set()
        return flagged_cache[cid]

    def link_may_write(row: dict, col: str) -> bool:
        """organiser_url / booking_url: today a placeholder (empty or the listing page itself) may be replaced;
        under the contract only a NULL column or one the contract flagged may be written."""
        cur = row.get(col)
        if not contract:
            return cur in (None, "", row.get("source_url"))
        if cur in (None, ""):
            return True
        if col in flagged_for(row["id"]) and cur == row.get("source_url"):
            return True
        _skip_overwrite(row, col)
        return False

    def link_ctx(row: dict, own_url, own_text):
        return (_build_ctx(source_id, row, flagged=flagged_cache.get(row["id"], set()), field_policy=field_policy,
                           facts=facts, own_url=own_url, own_text=own_text)
                if contract else None)

    shared_bases = _shared_bases(conferences)
    logger.info(f"remediator source {source_id}: {len(shared_bases)} shared page URL(s); "
                f"learned patterns file: {patterns_path()}")
    llm_call = _llm_call_factory()
    reset_fetch_state()
    set_source_deadline(started + SOURCE_BUDGET_S)
    rows_skipped = 0
    attempted = 0
    budget_exhausted = False
    skipped_rows: list = []
    patches_applied: list = []
    patches_rejected: list = []
    patches_couldnt_fix: list = []
    explorer_trails: list = []  # audit trails from Tier 2 escalations

    with PageCache() as cache:
        for row, gaps in gaps_per_row:
            if source_time_up():
                rows_skipped += 1
                skipped_rows.append(row)
                if not budget_exhausted:
                    budget_exhausted = True
                continue
            attempted += 1
            try:
                # rotation bookkeeping through database.py: an unconditional timestamp (no contract, no compare-and-swap)
                _database().stamp_remediation_attempt(row["id"])
            except Exception as e:
                logger.warning(f"remediator: attempt stamp failed for {row['id']}: {e}")
            flagged: set = set()
            if contract:
                # fill NULL / flagged fields only; skipped BEFORE any page is fetched
                if not contract_ready:
                    gaps = []
                else:
                    row_tiers = pricing_by_conf.get(row["id"]) or []
                    if any(g != "description" and not _field_attemptable(row, g, set(), row_tiers)
                           for g in gaps):
                        flagged = flagged_for(row["id"])
                    kept = []
                    for g in gaps:
                        if g != "description" and _field_attemptable(row, g, flagged, row_tiers):
                            kept.append(g)
                        elif g != "description":
                            _skip_overwrite(row, g)
                    gaps = kept
                if not gaps:
                    continue
            url = row.get("source_url")
            shared = _base_url(url) in shared_bases
            fetch_url = urldefrag(url)[0] if (url and shared) else url
            page_text = cache.get(fetch_url) if fetch_url else None
            page_html = cache.get_html(fetch_url) if fetch_url else None
            unfixed = []
            row = {**row, "_detail_is_multipage": bool(source.get("detail_is_multipage")),
                   "_page_html": page_html or ""}
            if not contract:
                gaps = _gaps_with_page_amounts(
                    row, gaps, pricing_by_conf.get(row["id"]) or [], page_text, shared,
                    [c.get("conference_name") or "" for c in conferences
                     if c["id"] != row["id"] and _base_url(c.get("source_url")) == _base_url(url)])
            if row.get("_pricing_gap_kind") in ("zero", "partial") and "pricing" in gaps \
                    and not replace_ok():
                gaps = [x for x in gaps if x != "pricing"]   # nothing could be written
            done_fields: set = set()
            for field in _order_fields(gaps):
                if field in done_fields:
                    continue
                fixer = FIXERS.get(field)
                f_text, f_html, f_url = page_text, page_html, url
                if shared and field in SHARED_GUARDED_FIELDS:
                    win = identity_window(
                        row, page_text or "",
                        [c.get("conference_name") or "" for c in conferences
                         if c["id"] != row["id"]
                         and _base_url(c.get("source_url")) == _base_url(url)])
                    if win is None:
                        logger.info(
                            f"remediator: shared-page guard: skipped "
                            f"{row['id']}.{field} (page {_base_url(url)} is shared "
                            f"and the row's title is not on it)")
                        unfixed.append(field)
                        continue
                    # Window text only; no promoted replay or explorer (both
                    # sweep the whole shared page / its links per row).
                    # (venue/city: the explorer is skipped too, f_url=None, it would
                    # read the whole page and its links.)
                    f_text, f_html, f_url = win, None, None
                value: Any = None
                method: Optional[str] = None
                trail_dict: Optional[dict] = None
                result = None
                ev: Optional[tuple] = None       # (evidence_url, identity) of `value`
                strong_texts: dict = {}          # STRONG sub-page url -> text the value was read from (contract corpus)

                # TIER 1 — quick fixer
                if fixer:
                    try:
                        if field == "specialty":
                            value, method = fixer(row, f_text or "",
                                                  llm_call, society=society)
                        else:
                            value, method = fixer(row, f_text or "", llm_call)
                        if value is not None:
                            # the quick fixer reads the row's own page text
                            ev = (fetch_url or url, "own_page")
                    except Exception as e:
                        logger.warning(
                            f"remediator: fixer {field} crashed on {row['id']}: {e}"
                        )

                # TIER 1.5 — try previously-promoted patterns before Tier 2.
                # If Tier 2 explorer has previously found <field> via
                # <method>/<subpage> on this domain 3+ times, skip the LLM
                # step and go straight to that sub-page. Saves an LLM
                # call per event on well-known sources.
                if value is None and f_url:
                    try:
                        promoted = get_promoted_patterns(f_url, field)
                        for p in promoted:
                            sub = p.get("subpage_path")
                            if not sub:
                                continue
                            sub_url = resolve_subpage(f_url, sub)
                            sub_text, why = replay_gate(
                                row, sub_url, cache,
                                [c.get("conference_name") or "" for c in conferences])
                            if why == "fetch_failed":
                                continue
                            if sub_text is None:
                                logger.info("remediator: promoted page %s skipped for %s (%s)",
                                            sub_url, row["id"], why)
                                try:
                                    record_failure(p)
                                except Exception as e:
                                    logger.warning(f"learned_patterns failure record failed: {e}")
                                continue
                            # Re-run the fixer against the sub-page text
                            if fixer:
                                try:
                                    if field == "specialty":
                                        v, m = fixer(row, sub_text, llm_call, society=society)
                                    else:
                                        v, m = fixer(row, sub_text, llm_call)
                                    if v is not None:
                                        value = v
                                        method = f"promoted:{p['method']}:{sub}"
                                        ev = (sub_url, "strong")   # replay_gate: page_identity STRONG
                                        strong_texts[sub_url] = sub_text
                                        break
                                except Exception:
                                    pass
                    except Exception as e:
                        logger.debug(f"promoted-pattern replay failed: {e}")

                result = None
                # TIER 2 — explorer escalation when Tier 1 returns null
                if value is None and field in EXPLORERS and f_url and not source_time_up():
                    try:
                        explorer = EXPLORERS[field]
                        result = explorer(
                            # Shared page: the organiser_url hop is only a loose token/date
                            # identity check, which passes every sibling. Skip it.
                            row={**(({**row, "organiser_url": None}) if shared else row),
                                 # Level 2: carried on the row copy so the three
                                 # explorers keep one signature (page_identity gate)
                                 "_shell_titles": [c.get("conference_name") or ""
                                                   for c in conferences],
                                 "_single_event_site": len(conferences) == 1},
                            page_text=f_text or "",
                            page_html=f_html,
                            base_url=url,
                            llm_call=llm_call,
                        )
                        trail_dict = result.to_dict()
                        explorer_trails.append({
                            "conference_id": row["id"],
                            "conference_name": (row.get("conference_name") or "")[:60],
                            **trail_dict,
                        })
                        # Side finding from a nav page (abstract deadline on
                        # an "Abstracts" page found while hunting for fees).
                        _ab = (getattr(result, "extras", None) or {}).get("abstract_status")
                        _abev = (getattr(result, "extras", None) or {}).get("abstract_status_evidence") or {}
                        _abev = (_abev.get("url"), _abev.get("identity"))
                        if _ab and field == "pricing" and "abstract_status" in gaps \
                                and _clean_evidence(_abev) is None:
                            logger.warning(f"remediator: provenance_rejected {row['id']}.abstract_status "
                                           f"(nav side finding): no evidence")
                        elif _ab and field == "pricing" and "abstract_status" in gaps \
                                and validate("abstract_status", _ab):
                            if contract:     # fill NULL / flagged keys only
                                _ab = _trim_abstract_value(row, _ab, flagged) if isinstance(_ab, dict) else {}
                            _ab_tag = _method_tag(f"explorer:nav_abstract:{result.method}")
                            _ab_strong = ({_abev[0]: _strong_text(_abev[0], cache)}
                                          if contract and _abev[1] == "strong" else {})
                            _ab_ctx = (_build_ctx(source_id, row, flagged=flagged, field_policy=field_policy,
                                                  facts=facts, own_url=fetch_url or url, own_text=f_text,
                                                  strong=_ab_strong.items(),
                                                  methods={c: _ab_tag for c in _GAP_COLUMNS["abstract_status"]})
                                       if contract else None)
                            if _ab and _patch_row(sb, row["id"], "abstract_status", _ab,
                                                  expected=row, evidence=_abev, row=row,
                                                  method=_ab_tag, ctx=_ab_ctx):
                                done_fields.add("abstract_status")
                                patches_applied.append({
                                    "conference_id": row["id"],
                                    "conference_name": (row.get("conference_name") or "")[:60],
                                    "field": "abstract_status",
                                    "value_before": "(complex)",
                                    "value_after": str(_ab)[:200],
                                    "method": "explorer:nav_abstract",
                                })
                        if result.found and result.value is not None:
                            value = result.value
                            method = f"explorer:{result.method}"
                            ev = _clean_evidence((getattr(result, "evidence_url", None),
                                                  getattr(result, "evidence_identity", None)))
                            if contract and ev and ev[1] == "strong":
                                strong_texts[ev[0]] = _strong_text(ev[0], cache)
                            if contract:
                                # a document that passed document_gate + document_text_gate and gave the value:
                                # evidence like any STRONG sub-page (kind 'subpage'), so PDF-only fees are judged
                                strong_texts.update(documents_used(result.audit_trail))
                            # Record for learning loop
                            try:
                                subpath = None
                                if result.method.startswith("subpage"):
                                    if result.audit_trail.subpages_fetched:
                                        subpath = result.audit_trail.subpages_fetched[-1]
                                record_success(
                                    source_url=url, field=field,
                                    method=result.method,
                                    subpage_path=subpath,
                                )
                            except Exception as e:
                                logger.warning(f"learned_patterns record failed: {e}")
                    except Exception as e:
                        logger.warning(
                            f"remediator: explorer {field} crashed on {row['id']}: {e}"
                        )

                if value is not None and field == "pricing":
                    value = _with_currency(value, method, row, f_text or page_text)

                if value is None:
                    # No fees, but the explorer reached an external event page:
                    # keep it as organiser_url so the next run can retry cheaply.
                    _ext = getattr(result, "external_url", None) if (result is not None and field == "pricing") else None
                    if _ext and _is_document_url(_ext):
                        logger.info("link_follow skipped: document url %s", _ext)
                        _ext = None
                    if _ext and not shared and _url_patches_allowed(row, source_id) and link_may_write(row, "organiser_url"):
                        if _patch_row(sb, row["id"], "organiser_url", _ext,
                                      expected=row.get("organiser_url"), row=row,
                                      ctx=link_ctx(row, fetch_url or url, f_text)):
                            patches_applied.append({
                                "conference_id": row["id"],
                                "conference_name": (row.get("conference_name") or "")[:60],
                                "field": "organiser_url",
                                "value_before": str(row.get("organiser_url"))[:80],
                                "value_after": _ext[:200],
                                "method": "external_link_recorded:no_fees_found",
                            })
                    unfixed.append(field)
                    continue
                if field in PROVENANCE_FIELDS and _clean_evidence(ev) is None:
                    logger.warning(f"remediator: provenance_rejected {row['id']}.{field}: "
                                   f"no evidence url/identity ({method}); counted unfixed")
                    patches_rejected.append({
                        "conference_id": row["id"],
                        "field": field,
                        "rejected_value": str(value)[:200],
                        "method": f"provenance_rejected:{method}",
                    })
                    unfixed.append(field)
                    continue
                if not validate(field, value):
                    patches_rejected.append({
                        "conference_id": row["id"],
                        "field": field,
                        "rejected_value": str(value)[:200],
                        "method": method,
                    })
                    unfixed.append(field)
                    continue
                if contract and field == "abstract_status":
                    # the contract: only NULL / flagged columns are written
                    value = _trim_abstract_value(row, value, flagged) if isinstance(value, dict) else {}
                    if not value:
                        unfixed.append(field)
                        continue
                tag = _method_tag(method)
                ctx = (_build_ctx(source_id, row, flagged=flagged, field_policy=field_policy, facts=facts,
                                  own_url=fetch_url or url, own_text=f_text, strong=strong_texts.items(),
                                  methods={c: tag for c in _GAP_COLUMNS.get(field, (field,))})
                       if contract else None)
                if _patch_row(sb, row["id"], field, value,
                              expected=row if field == "abstract_status" else row.get(field),
                              replace=(field == "pricing"
                                       and row.get("_pricing_gap_kind") in ("zero", "partial")),
                              evidence=ev, row=row, ctx=ctx, method=tag,
                              partial_read=(field == "pricing" and _fee_walk_incomplete(result))):
                    if contract and field not in ("pricing", "abstract_status"):
                        row[field] = value      # later fields of this row are judged against what was just written
                    patches_applied.append({
                        "conference_id": row["id"],
                        "conference_name": (row.get("conference_name") or "")[:60],
                        "field": field,
                        "value_before": str(row.get(field))[:80] if field not in ("pricing", "abstract_status") else "(complex)",
                        "value_after": str(value)[:200],
                        "method": method,
                    })
                    # Tier 3 found fees on an external page: point the
                    # organiser link (and the booking link, if it was just
                    # the listing page) at it.
                    ext = getattr(result, "external_url", None) if field == "pricing" else None
                    if ext and _is_document_url(ext):
                        logger.info("link_follow skipped: document url %s", ext)
                        ext = None
                    if ext and not shared and _url_patches_allowed(row, source_id):
                        link_patches = {}
                        if link_may_write(row, "organiser_url"):
                            link_patches["organiser_url"] = ext
                        if link_may_write(row, "booking_url"):
                            link_patches["booking_url"] = ext
                        for lf, lv in link_patches.items():
                            if _patch_row(sb, row["id"], lf, lv, expected=row.get(lf), row=row,
                                          ctx=link_ctx(row, fetch_url or url, f_text)):
                                patches_applied.append({
                                    "conference_id": row["id"],
                                    "conference_name": (row.get("conference_name") or "")[:60],
                                    "field": lf,
                                    "value_before": str(row.get(lf))[:80],
                                    "value_after": lv[:200],
                                    "method": f"external_link_follow:{method}",
                                })
                else:
                    unfixed.append(field)
            if unfixed:
                patches_couldnt_fix.append({
                    "conference_id": row["id"],
                    "conference_name": (row.get("conference_name") or "")[:60],
                    "fields": unfixed,
                })

    # Capped description rewrite (DESCRIPTION_REWRITE=1; default off = nothing below runs).
    # Same function as tools/rewrite_descriptions.py; compare-and-swap writes through _patch_row.
    description_rewrites: list = []
    from remediator.fixers import description as _desc_fixer
    if _desc_fixer.rewrite_enabled():
        try:
            description_rewrites = _desc_fixer.rewrite_batch(
                conferences, pricing_by_conf,
                lambda cid, fld, val, expected=None: _patch_row(sb, cid, fld, val, expected=expected),
                stop=source_time_up)
        except Exception as e:
            logger.warning(f"remediator source {source_id}: description rewrite failed: {e}")

    set_source_deadline(None)
    close_render_browser()
    duration = time.time() - started
    oldest_unattempted_days = None
    if skipped_rows:
        now_dt = datetime.now(timezone.utc)
        ages = []
        for r in skipped_rows:
            v = r.get("remediation_attempted_at")
            if not v:
                ages.append(None)
                continue
            d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            ages.append((now_dt - d).total_seconds() / 86400)
        known = [a for a in ages if a is not None]
        oldest_unattempted_days = (
            "never" if any(a is None for a in ages) else round(max(known), 1)
        )
        stale7 = sum(1 for a in ages if a is None or a > 7)
        logger.warning(
            f"remediator source {source_id}: time budget {SOURCE_BUDGET_S:.0f}s "
            f"exhausted — attempted {attempted}, skipped {rows_skipped}; "
            f"{stale7} rows unattempted for >7 days (oldest: {oldest_unattempted_days})"
        )
    stats = {k: (round(v, 1) if isinstance(v, float) else v) for k, v in fetch_stats.items()}
    logger.info(f"remediator source {source_id}: done in {duration:.0f}s, fetch stats {stats}")
    report_path = write_report(
        source_id=source_id,
        source_name=source.get("source_name") or "?",
        society=society,
        events_scraped=len(conferences),
        events_with_gaps=events_with_gaps,
        patches_applied=patches_applied,
        patches_rejected=patches_rejected,
        patches_couldnt_fix=patches_couldnt_fix,
        duration_sec=duration,
        explorer_trails=explorer_trails,
        budget_exhausted=budget_exhausted,
        rows_skipped=rows_skipped,
        budget_s=SOURCE_BUDGET_S,
        fetch_stats=stats,
    )

    return {
        "source_id": source_id,
        "events_scraped": len(conferences),
        "events_with_gaps": events_with_gaps,
        "patches_applied": len(patches_applied),
        "patches_rejected": len(patches_rejected),
        "patches_couldnt_fix": len(patches_couldnt_fix),
        "duration_sec": round(duration, 1),
        "budget_exhausted": budget_exhausted,
        "rows_skipped_by_budget": rows_skipped,
        "attempted": attempted,
        "skipped_budget": rows_skipped,
        "oldest_unattempted_days": oldest_unattempted_days,
        "report_path": str(report_path),
    }
