"""The holding table of the data contract (Brief F3 "Nothing is lost"; board MISSION_BOARD_DATA_ACCURACY.md design 3).

`public.data_quarantine` (migration 20261208000000): every value the contract removes or replaces, and every value it
refuses to store, is copied here BEFORE the write, kept `retention_days(run_id)` days (expires_at, set on every copy: env
QUARANTINE_DAYS, default 30; a run whose id starts with "trial-" keeps its copies TRIAL_DAYS = 90 days so the owner's review
of the trial is never pre-empted), restorable with tools/restore_quarantine.py. tools/purge_quarantine.py deletes only copies
past their own expires_at.

This module holds the helpers database.py uses; it never touches `conferences`, `pricing_tiers` or `course_sessions`
(only database.py writes those). The table is service-only (RLS on, no policy).

FAIL CLOSED: a contract-on write must not run without its copy. `record()` / `require()` raise QuarantineUnavailable when the
table is absent (migration not applied) or the insert fails; database.py lets that propagate, so nothing is written.

ROW SHAPE (one row per removed / replaced / refused value; Level-2 granularity, recorded in the board log):
  * `row_id` is TEXT (a course_sessions id is a UUID): always stored as a string - the id of the removed row.
  * conferences, one field:  table_name 'conferences', row_id = conference id, field = column,
        old_value = the stored value that was there (NULL when there was none),
        new_value = {"proposed": <what the writer tried to store>, "written": <what the contract stored>}
        (restore puts old_value back only while the column still holds `written`).
  * conferences, whole row refused (reject_row / refused insert): field NULL, row_id NULL for an insert,
        new_value = {"proposed_row": {...}} (nothing to restore: the row never existed / never changed).
  * pricing_tiers: one row per tier, field NULL.
        replaced / deleted stored tier: row_id = tier id, old_value = the tier row as stored, new_value NULL
        (restore re-inserts it); refused proposal: row_id NULL, old_value NULL, new_value = the tier as proposed.
  * course_sessions: same, one row per session (row_id = the session's UUID, old_value = the session row as stored).
  * conferences.archived (un-archive): field 'archived', old_value true, new_value {"proposed": false, "written": false}.

HELD ENTRIES (RD4 mass-change brake, owner rule R8 2026-12-11; migration 20261211000001 adds held_at / decided_at / decision):
  a change the brake held back is NOT on the live row; its entry has held_at set and carries the stored value (old_value),
  new_value {"proposed", "written" (what would have been stored), "key" (canonical proposal, for "already held"),
  "evidence" (conferences: the field_evidence entry it would have written), "held": {"live", "limit", "changes"},
  "tied_to" (a companion held with its parent field)} and reason_code = the reason it would have been applied (the contract /
  'replaced' / 'nulled' / 'filled' / 'archive_stale' ...). Sets (pricing_tiers / course_sessions) hold ONE entry per event:
  field = the table name, old_value = the stored set, new_value {"proposed": the new rows, "key", "old_key", ...}.
  Held entries are never purged before a decision (expired()), never returned by fetch() (so restore_quarantine.py and
  flagged_fields never see them as removals) and are decided only by tools/held_changes.py (approve / reject).
  RD6: every entry of one row's held write carries new_value "group" (run id | conference id): a row is held all-or-nothing
  and approved / rejected as one group. Decision 'superseded' closes an entry whose row changed since it was held (or an
  identical duplicate of another open entry): it is neither applied nor a rejection.
"""
from __future__ import annotations

import datetime as _dt
import decimal
import logging
from typing import Any, Dict, Iterable, List, Optional, Set

logger = logging.getLogger(__name__)

TABLE = "data_quarantine"
PAGE = 1000
DEFAULT_DAYS = 30
TRIAL_DAYS = 90
TRIAL_PREFIX = "trial-"
# FW8-T3: the writer stamped on every copy made by tools/cleanup_stored_junk.py. Such a copy is a SUBSET removed from a
# still-live price list, so tools/restore_quarantine.py puts it back next to the surviving tiers (additive restore).
CLEANUP_WRITER = "tool:cleanup_stored_junk"


def retention_days(run_id: Optional[str] = None) -> int:
    """Days a copy is kept: env QUARANTINE_DAYS (a positive int) when set, else TRIAL_DAYS for a `trial-` run, else 30."""
    import os
    raw = (os.environ.get("QUARANTINE_DAYS") or "").strip()
    if raw:
        try:
            n = int(raw)
            if n > 0:
                return n
        except ValueError:
            pass
        logger.error("QUARANTINE_DAYS=%r is not a positive integer; using the default", raw)
    return TRIAL_DAYS if str(run_id or "").startswith(TRIAL_PREFIX) else DEFAULT_DAYS

# reasons that say "this writer may not write this field" - the stored value was never judged wrong, so they never
# mark a field as "flagged" for the remediator (F4)
WRITER_DISCIPLINE_CODES = frozenset({
    "description_wrong_writer", "remediator_overwrite", "authoritative_field", "field_policy", "fee_policy",
})

_AVAILABLE: Dict[int, bool] = {}          # id(client) -> table probed present


class QuarantineUnavailable(RuntimeError):
    """The holding table cannot be written: a contract-on write must stop (fail closed)."""


def json_safe(v: Any) -> Any:
    """A JSON-serialisable copy of `v` (dates -> ISO text, Decimal -> float/str, sets -> sorted lists)."""
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return float(v) if v == v.to_integral_value() or abs(v) < 10 ** 12 else str(v)
    if isinstance(v, dict):
        return {str(k): json_safe(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [json_safe(x) for x in v]
    if isinstance(v, (set, frozenset)):
        return sorted((json_safe(x) for x in v), key=str)
    return str(v)


def table_available(client, refresh: bool = False) -> bool:
    """True when data_quarantine can be read. A positive answer is cached per client; a negative one never is."""
    key = id(client)
    if not refresh and _AVAILABLE.get(key):
        return True
    try:
        client.table(TABLE).select("id").limit(1).execute()
    except Exception as e:  # noqa: BLE001
        logger.error("data_quarantine is not usable (%s: %s)", type(e).__name__, str(e)[:160])
        _AVAILABLE.pop(key, None)
        return False
    _AVAILABLE[key] = True
    return True


def require(client) -> None:
    """Raise QuarantineUnavailable unless the holding table is there. Called before any contract-on write."""
    if not table_available(client):
        raise QuarantineUnavailable("data_quarantine is missing or unreadable: a contract-on write must not run "
                                    "without its copy (apply migration 20261208000000)")


def make_row(*, run_id: str, source_id: Optional[int], table_name: str, reason_code: str, writer: Optional[str],
             row_id: Any = None, conference_id: Optional[int] = None, field: Optional[str] = None,
             old_value: Any = None, new_value: Any = None) -> Dict[str, Any]:
    """One data_quarantine row (JSON-safe). expires_at = now + retention_days(run_id)."""
    if table_name not in ("conferences", "pricing_tiers", "course_sessions"):
        raise ValueError(f"data_quarantine.table_name {table_name!r} is not allowed")
    expires = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(days=retention_days(run_id))
    return {
        "run_id": str(run_id), "source_id": source_id, "table_name": table_name, "expires_at": expires.isoformat(),
        "row_id": None if row_id is None else str(row_id), "conference_id": conference_id, "field": field,
        "old_value": json_safe(old_value), "new_value": json_safe(new_value),
        "reason_code": str(reason_code), "writer": writer,
    }


def removes_stored(r: Dict[str, Any]) -> bool:
    """FW6 (M-3): the copy holds a STORED value the write removes / replaces (a tier / session row as stored, a conference
    value that changes). Such a copy is ALWAYS inserted - no copy, no write. A refused proposal (old_value NULL) or a
    conference copy whose stored value stays (written == old) removes nothing."""
    old = r.get("old_value")
    if old is None:
        return False
    if r.get("table_name") == "conferences":
        nv = r.get("new_value")
        if isinstance(nv, dict) and "written" in nv and _canon(nv.get("written")) == _canon(old):
            return False
    return True


def _canon_value(v: Any) -> Any:
    """JSON value with integral floats as ints (jsonb hands 300.0 back as 300) and dict keys sorted by json.dumps."""
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, dict):
        return {str(k): _canon_value(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_canon_value(x) for x in v]
    return v


def _canon(v: Any) -> str:
    import json
    return json.dumps(_canon_value(json_safe(v)), sort_keys=True, default=str)


def _dedupe_key(r: Dict[str, Any]) -> tuple:
    cid = r.get("conference_id")
    return (r.get("table_name"), None if r.get("row_id") is None else str(r.get("row_id")),
            None if cid is None else str(cid), r.get("field"), r.get("reason_code"), r.get("writer"),
            _canon(r.get("old_value")), _canon(r.get("new_value")))


_DEDUPE_COLUMNS = "id,table_name,row_id,conference_id,field,reason_code,writer,old_value,new_value"


def _existing_copy_keys(client, conference_ids: List[Any]) -> Set[tuple]:
    """Keys of the un-restored, unexpired copies already held for these conferences (FW6 M-3)."""
    now = _dt.datetime.now(_dt.timezone.utc).isoformat()
    keys: Set[tuple] = set()
    ids = sorted({c for c in conference_ids if c is not None}, key=str)
    for i in range(0, len(ids), 100):
        chunk = ids[i:i + 100]
        for r in _paged(lambda chunk=chunk: client.table(TABLE).select(_DEDUPE_COLUMNS).is_("restored_at", "null")
                        .gt("expires_at", now).in_("conference_id", chunk)):
            keys.add(_dedupe_key(r))
    return keys


def _drop_duplicates(client, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """FW6 (M-3, Level 2): a copy that removes nothing (removes_stored False: a refused proposal, a stored value that stays)
    is skipped when an identical un-restored, unexpired copy (same table, row / conference, field, reason, writer, old and
    new value) is already held, or appears earlier in this batch - an extractor re-proposing the same refused tiers every
    night must not grow the table without bound. A copy of a removed STORED value is never skipped. A failed lookup skips
    nothing (every copy is inserted)."""
    cands = [r for r in rows if not removes_stored(r) and r.get("conference_id") is not None]
    if not cands:
        return rows
    try:
        held = _existing_copy_keys(client, [r.get("conference_id") for r in cands])
    except Exception as e:  # noqa: BLE001 - more copies, never fewer
        logger.warning("data_quarantine: duplicate lookup failed (%s); every copy is inserted", str(e)[:160])
        return rows
    out, seen, skipped = [], set(), 0
    for r in rows:
        if removes_stored(r) or r.get("conference_id") is None:
            out.append(r)
            continue
        k = _dedupe_key(r)
        if k in held or k in seen:
            skipped += 1
            continue
        seen.add(k)
        out.append(r)
    if skipped:
        logger.info("data_quarantine: %d identical refused-value copies already held; not copied again", skipped)
    return out


def record(client, rows: Iterable[Dict[str, Any]], dedupe: bool = True) -> List[int]:
    """Insert the copies. Returns the ids of the copies INSERTED ([] for no rows). Raises QuarantineUnavailable on any failure
    (fail closed). FW6 (M-3): `dedupe` (default) skips a copy that removes nothing when an identical un-restored copy is
    already held (_drop_duplicates); a copy of a removed stored value is always inserted."""
    rows = list(rows)
    if not rows:
        return []
    require(client)
    if dedupe:
        rows = _drop_duplicates(client, rows)
        if not rows:
            return []
    ids: List[int] = []
    try:
        for i in range(0, len(rows), 200):
            got = client.table(TABLE).insert(rows[i:i + 200]).execute().data or []
            ids += [r["id"] for r in got if isinstance(r, dict) and r.get("id") is not None]
    except Exception as e:  # noqa: BLE001
        _AVAILABLE.pop(id(client), None)
        raise QuarantineUnavailable(f"data_quarantine insert failed ({type(e).__name__}: {str(e)[:160]})") from e
    if len(ids) != len(rows):
        # the insert answered but did not hand every id back: the copies cannot be tracked, which is not "safe"
        raise QuarantineUnavailable(f"data_quarantine insert returned {len(ids)} id(s) for {len(rows)} row(s)")
    return ids


def attach(client, ids: Iterable[int], *, conference_id: Optional[int] = None, row_id: Any = None) -> None:
    """Best effort: after an insert gave the new row its id, stamp it on the copies made for that row."""
    ids = list(ids)
    patch = {k: v for k, v in (("conference_id", conference_id),
                               ("row_id", None if row_id is None else str(row_id))) if v is not None}
    if not ids or not patch:
        return
    try:
        client.table(TABLE).update(patch).in_("id", ids).execute()
    except Exception as e:  # noqa: BLE001
        logger.warning("data_quarantine: could not attach row id to %d copies (%s)", len(ids), e)


def discard(client, ids: Iterable[int]) -> None:
    """Best effort: remove copies whose write turned out not to happen (an RPC that changed nothing)."""
    ids = list(ids)
    if not ids:
        return
    try:
        client.table(TABLE).delete().in_("id", ids).execute()
    except Exception as e:  # noqa: BLE001
        logger.warning("data_quarantine: could not delete %d unused copies (%s); marking them restored", len(ids), e)
        mark_restored(client, ids)


def mark_restored(client, ids: Iterable[int]) -> None:
    ids = list(ids)
    if not ids:
        return
    try:
        client.table(TABLE).update({"restored_at": _dt.datetime.now(_dt.timezone.utc).isoformat()}).in_("id", ids).execute()
    except Exception as e:  # noqa: BLE001
        logger.warning("data_quarantine: could not mark %d copies restored (%s)", len(ids), e)


# ---------------------------------------------------------------- RD4: held entries
HELD_COLUMNS = ("held_at", "decided_at", "decision")
HELD_DECISIONS = ("approved", "rejected", "superseded")
SUPERSEDED = "superseded"
SET_TABLES = ("pricing_tiers", "course_sessions")
_HELD_AVAILABLE: Dict[int, bool] = {}
_HELD_WARNED: Set[int] = set()


def is_held(r: Dict[str, Any]) -> bool:
    """True for a held entry of the mass-change brake (decided or not)."""
    return bool(r.get("held_at"))


def held_open(r: Dict[str, Any]) -> bool:
    """A held entry still waiting for the owner's decision."""
    return is_held(r) and not r.get("decided_at")


def held_available(client, refresh: bool = False) -> bool:
    """True when data_quarantine has the held columns (migration 20261211000001). Positive answers are cached per client."""
    key = id(client)
    if not refresh and _HELD_AVAILABLE.get(key):
        return True
    try:
        client.table(TABLE).select("id," + ",".join(HELD_COLUMNS)).limit(1).execute()
    except Exception as e:  # noqa: BLE001
        if key not in _HELD_WARNED:              # once per client: the brake logs an ERROR itself when it has to hold
            _HELD_WARNED.add(key)
            logger.warning("data_quarantine has no held columns (%s: %s); the mass-change brake cannot record held "
                           "changes", type(e).__name__, str(e)[:160])
        _HELD_AVAILABLE.pop(key, None)
        return False
    _HELD_AVAILABLE[key] = True
    return True


def _nv(r: Dict[str, Any]) -> Dict[str, Any]:
    return r.get("new_value") if isinstance(r.get("new_value"), dict) else {}


def _blank(v: Any) -> Any:
    return None if (v is None or (isinstance(v, str) and not v.strip())) else v


def held_old_key(r: Dict[str, Any]) -> str:
    """RD6 (N3): the canonical stored value a held entry was held over (a set entry: its old_key)."""
    if r.get("table_name") in SET_TABLES:
        return str(_nv(r).get("old_key"))
    return _canon(_blank(r.get("old_value")))


def held_identity(r: Dict[str, Any]) -> tuple:
    """RD6 (N5): two held entries with this same identity are the same change (same source, row, field, stored value and
    proposal) - whatever run or worker recorded them."""
    cid = r.get("conference_id")
    return (str(r.get("source_id")), r.get("table_name"), None if cid is None else str(cid), r.get("field"),
            held_old_key(r), str(_nv(r).get("key")))


def _open_held_identities(client, conference_ids: List[Any]) -> Set[tuple]:
    ids = sorted({c for c in conference_ids if c is not None}, key=str)
    keys: Set[tuple] = set()
    for i in range(0, len(ids), 100):
        chunk = ids[i:i + 100]
        for r in _paged(lambda chunk=chunk: client.table(TABLE).select("*").not_.is_("held_at", "null")
                        .is_("decided_at", "null").in_("conference_id", chunk)):
            if held_open(r):
                keys.add(held_identity(r))
    return keys


def record_held(client, rows: Iterable[Dict[str, Any]], held_at: Optional[str] = None) -> List[int]:
    """Insert held entries (held_at stamped). Raises QuarantineUnavailable when the held columns are missing or the insert
    fails: the caller then does NOT apply the change (fail safe) and logs an error. RD6 (N5): an entry identical
    (held_identity) to one still open - or to an earlier one of this batch - is not inserted again (parallel group workers
    each run the archive sweep). A failed lookup inserts every entry: a duplicate that slips through a race is closed as
    'superseded' by tools/held_changes.py approve / reject."""
    rows = [dict(r) for r in rows]
    if not rows:
        return []
    if not held_available(client):
        raise QuarantineUnavailable("data_quarantine cannot record held changes (apply migration 20261211000001)")
    try:
        existing = _open_held_identities(client, [r.get("conference_id") for r in rows])
    except Exception as e:  # noqa: BLE001 - more entries, never fewer (duplicates are closed at decision time)
        logger.warning("data_quarantine: open held entries unreadable (%s); every held entry is inserted", str(e)[:160])
        existing = set()
    out, seen = [], set()
    for r in rows:
        k = held_identity(r)
        if k in existing or k in seen:
            continue
        seen.add(k)
        out.append(r)
    if len(out) < len(rows):
        logger.info("data_quarantine: %d held entr(y/ies) identical to an open one; not recorded again", len(rows) - len(out))
    if not out:
        return []
    stamp = held_at or _dt.datetime.now(_dt.timezone.utc).isoformat()
    for r in out:
        r["held_at"] = stamp
    return record(client, out, dedupe=False)


def fetch_held(client, *, source_id=None, field=None, run_id=None, include_decided: bool = False,
               decision=None) -> List[Dict[str, Any]]:
    """Held entries (oldest first, paged). Undecided only unless `include_decided`; `decision` narrows to decided ones. []
    when the held columns are missing (nothing can be held then)."""
    if not held_available(client):
        return []
    out: List[Dict[str, Any]] = []
    offset = 0
    while True:
        q = client.table(TABLE).select("*").not_.is_("held_at", "null")
        if not include_decided and decision is None:
            q = q.is_("decided_at", "null")
        q = _eq_or_in(q, "source_id", source_id)
        q = _eq_or_in(q, "run_id", run_id)
        q = _eq_or_in(q, "field", field)
        q = _eq_or_in(q, "decision", decision)
        batch = q.order("id").range(offset, offset + PAGE - 1).execute().data or []
        out += [r for r in batch if is_held(r)]
        if len(batch) < PAGE:
            return out
        offset += PAGE


def held_index(client, *, source_id=None, field=None) -> Dict[tuple, Dict[str, Any]]:
    """{(table_name, str(conference_id), field): {"open": {key}, "rejected": {key}, "open_old": {key: {old key}}}} of the
    held entries still open or rejected (and not expired): a change identical to one of them is neither applied nor held
    again (held_seen). Raises on a read failure (the caller decides); {} when the held columns are missing."""
    if not held_available(client):
        return {}
    now = _dt.datetime.now(_dt.timezone.utc).isoformat()
    idx: Dict[tuple, Dict[str, Set[str]]] = {}
    rows = fetch_held(client, source_id=source_id, field=field, include_decided=True)
    for r in rows:
        state = "open" if not r.get("decided_at") else ("rejected" if r.get("decision") == "rejected" else None)
        if state is None or (r.get("expires_at") and str(r["expires_at"]) < now and state != "open"):
            continue
        nv = r.get("new_value") if isinstance(r.get("new_value"), dict) else {}
        key = nv.get("key")
        if key is None:
            continue
        slot = idx.setdefault((r.get("table_name"), str(r.get("conference_id")), r.get("field")),
                              {"open": set(), "rejected": set(), "open_old": {}})
        slot[state].add(str(key))
        if state == "open":
            slot["open_old"].setdefault(str(key), set()).add(held_old_key(r))
    return idx


def held_seen(idx: Dict[tuple, Dict[str, Any]], table: str, conference_id: Any, field: str, key: Any, old_key: Any) -> bool:
    """RD6 (N3): is this proposal already decided / waiting? A REJECTED identical proposal always is. An OPEN identical one is
    only while it was held over the value stored now (old_key): once the stored value moved on (A -> B held, A -> C applied
    later), the stale entry no longer stands in for tonight's proposal (C -> B is judged afresh); the stale entry is closed as
    'superseded' when the owner decides."""
    slot = idx.get((table, str(conference_id), field))
    if not slot:
        return False
    k = str(key)
    if k in slot.get("rejected", ()):
        return True
    return str(old_key) in slot.get("open_old", {}).get(k, ())


def mark_decided(client, ids: Iterable[int], decision: str) -> int:
    """Stamp the owner's decision on held entries (decided_at = now, decision, expires_at = now + retention so the record is
    kept after the decision). Returns the number of ids sent. Raises on failure (a decision that was not stored is not silent)."""
    if decision not in HELD_DECISIONS:
        raise ValueError(f"decision must be one of {HELD_DECISIONS}")
    ids = list(ids)
    if not ids:
        return 0
    now = _dt.datetime.now(_dt.timezone.utc)
    patch = {"decided_at": now.isoformat(), "decision": decision,
             "expires_at": (now + _dt.timedelta(days=retention_days())).isoformat()}
    for i in range(0, len(ids), 200):
        client.table(TABLE).update(patch).in_("id", ids[i:i + 200]).is_("decided_at", "null").execute()
    return len(ids)


def _eq_or_in(q, column: str, value):
    """RD1: one value -> eq, several -> in_ (OR within one filter kind); None / empty list = no filter."""
    if value is None:
        return q
    if isinstance(value, (list, tuple, set, frozenset)):
        vals = list(value)
        if not vals:
            return q
        return q.eq(column, vals[0]) if len(vals) == 1 else q.in_(column, vals)
    return q.eq(column, value)


def fetch(client, *, source_id=None, reason=None, run_id=None, conference_id=None, include_restored: bool = False,
          table_name=None, days: Optional[int] = None, field=None) -> List[Dict[str, Any]]:
    """Copies matching the filters, oldest first (paged past the 1000-row cap). Restored rows are left out by default.
    RD1: source_id / reason / run_id / conference_id / table_name / field each take one value or a list; different filters
    combine with AND, the values of one filter with OR. RD4: held entries of the mass-change brake are NEVER returned (they
    are not removals: the held value was never applied) - tools/held_changes.py reads them with fetch_held()."""
    out: List[Dict[str, Any]] = []
    offset = 0
    while True:
        q = client.table(TABLE).select("*")
        if not include_restored:
            q = q.is_("restored_at", "null")
        q = _eq_or_in(q, "source_id", source_id)
        q = _eq_or_in(q, "reason_code", reason)
        q = _eq_or_in(q, "run_id", run_id)
        q = _eq_or_in(q, "conference_id", conference_id)
        q = _eq_or_in(q, "table_name", table_name)
        q = _eq_or_in(q, "field", field)
        if days is not None:
            since = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=days)).isoformat()
            q = q.gte("removed_at", since)
        batch = q.order("id").range(offset, offset + PAGE - 1).execute().data or []
        out += [r for r in batch if not is_held(r)]
        if len(batch) < PAGE:
            return out
        offset += PAGE


RESTORED_KEEP_DAYS = 30


def _paged(make_query) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    offset = 0
    while True:
        batch = make_query().order("id").range(offset, offset + PAGE - 1).execute().data or []
        out += batch
        if len(batch) < PAGE:
            return out
        offset += PAGE


def expired(client, now: Optional[_dt.datetime] = None) -> List[Dict[str, Any]]:
    """Copies that may be deleted: past their own `expires_at` - and nothing else (fix wave 3 LOW f: a restored copy is kept
    to its expiry too, so a 90-day trial copy is never purged early). Oldest first, no duplicates. RD4: a held entry still
    waiting for the owner's decision is never expired (its expires_at only starts counting at the decision)."""
    now = now or _dt.datetime.now(_dt.timezone.utc)
    by_id: Dict[Any, Dict[str, Any]] = {}
    for r in _paged(lambda: client.table(TABLE).select("*").lt("expires_at", now.isoformat())):
        if held_open(r):
            continue
        by_id[r["id"]] = r
    return [by_id[k] for k in sorted(by_id)]


def delete_ids(client, ids: Iterable[int]) -> int:
    """Delete the copies with these ids (the retention purge). Raises on failure: a purge that did not happen is not silent."""
    ids = list(ids)
    for i in range(0, len(ids), 200):
        client.table(TABLE).delete().in_("id", ids[i:i + 200]).execute()
    return len(ids)


def _flag_codes() -> Set[str]:
    """Reason codes that mean "the contract judged the stored value wrong and removed it": every data_contract refusal code
    except writer discipline and the codes where the contract itself SETS a value (classification, online format)."""
    import data_contract
    return (set(data_contract.CONTRACT_REASON_CODES) - set(WRITER_DISCIPLINE_CODES)
            - {data_contract.CLASSIFICATION_RECOMPUTED, data_contract.LOCATION_FORMAT_FROM_TEXT})


def _removed_value(r: Dict[str, Any]) -> bool:
    """The copy records a stored value that the write actually removed / changed (not a refused proposal next to a value
    that stayed)."""
    old = r.get("old_value")
    if old in (None, ""):
        return False
    nv = r.get("new_value")
    if not (isinstance(nv, dict) and "written" in nv):
        return False
    written = nv.get("written")
    if written == old:
        return False
    try:
        return not (float(written) == float(old) and not isinstance(old, bool) and not isinstance(written, bool))
    except (TypeError, ValueError):
        return True


def flagged_fields(client, conference_id: int, days: int = 30) -> Set[str]:
    """Conference columns the CONTRACT removed from this row in the last `days` days (not restored). H3 (fix wave 3): only
    the contract's own refusals of a value that was actually stored and then removed count - never the `replaced` /
    `nulled` bookkeeping copies of an ordinary update (a specialty v2 relabel), never a refused proposal that left the
    stored value in place, never a copy made by the remediator itself (its checked-but-not-written values), never
    writer-discipline codes. The remediator (F4) may write a NON-NULL field only when it is in this set."""
    try:
        rows = fetch(client, conference_id=conference_id, table_name="conferences", days=days)
    except Exception as e:  # noqa: BLE001
        logger.warning("flagged_fields(%s): data_quarantine unreadable (%s); no field is flagged", conference_id, e)
        return set()
    codes = _flag_codes()
    return {r["field"] for r in rows if r.get("field") and r.get("reason_code") in codes
            and r.get("writer") != "remediator" and _removed_value(r)}
