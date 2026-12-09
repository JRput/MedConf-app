"""Put values back from the data contract's holding table (`data_quarantine`; Brief F3 "Nothing is lost").

Select what to restore with at least one of --source N, --reason CODE, --run-id ID, --conference-id N (they combine as AND).
Only rows not yet restored are considered (`restored_at IS NULL`); a copy is kept until its expires_at (30 days; a `trial-`
run's copies 90 days - quarantine.retention_days).

DRY RUN by default: prints what would be restored and writes nothing. --apply writes, through database.py, and stamps
`restored_at` only on copies whose value is back ('restored', 'already_restored'); a no-op is never stamped (fix wave 3, M1).

What "restore" means (Level-2 rules, recorded in MISSION_BOARD_DATA_ACCURACY.md):
  * conferences, one field: the old value goes back ONLY while the column still holds the value the contract wrote
    (compare-and-swap; NULL -> IS NULL). A row edited / rewritten since is left alone and reported `skipped_changed`.
    A copy that never changed the stored value (a refused proposal; old value NULL; value kept) has nothing to restore:
    `noop`, never stamped.
  * pricing_tiers: a tier row that was replaced / deleted is re-inserted ONLY when the conference currently has no tiers at
    all (restoring next to a newer set would mix two price lists); otherwise `skipped_changed`. A tier id that still
    exists is `present`. Per conference only ONE run's tiers come back - the latest run among the selected copies (the
    latest wipe); a tier copied by an older run is `skipped_older_generation` (never two generations mixed). Stored tiers a
    contract write removed carry the reason that removed them (`replaced_by_contract`, or the static rule they failed), so
    `--reason replaced_by_contract` / `--reason fee_policy` finds them.
  * course_sessions: a session is re-inserted unless the course already has a session starting that day.
  * a per-session tier (session_id set; `session_replaced` copies) is re-attached to its own session when it still exists,
    else to the course's current session matching the quarantined copy of the old one (start date, and end date / city /
    venue); with none it is reported `skipped_no_session` and nothing is written (FW5 LOW d: never an FK error).
  * rows that only record a refused proposal (no old value) and whole-row refusals are `noop`.
The restore bypasses the contract on purpose (the owner ordered the old value back); the next scrape judges it again, so a
value the contract refuses for a good reason will be removed again unless the rule is changed first.

Run from medconf-scraper/:
    ./.venv/bin/python tools/restore_quarantine.py --source 14                 # dry run
    ./.venv/bin/python tools/restore_quarantine.py --reason no_evidence --source 14 --apply
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import quarantine  # noqa: E402


def _written(row: Dict[str, Any]) -> Any:
    """The value the contract wrote for a conferences copy ({'proposed', 'written'} envelope), or a sentinel when unknown."""
    nv = row.get("new_value")
    if isinstance(nv, dict) and "written" in nv:
        return nv["written"]
    return _UNKNOWN


_UNKNOWN = object()


def _as_int(v: Any) -> Any:
    """data_quarantine.row_id is text: the integer id of a conference / tier, else the value as it is."""
    try:
        return int(v)
    except (TypeError, ValueError):
        return v


def _same(a: Any, b: Any) -> bool:
    if a == b:
        return True
    try:
        return float(a) == float(b) and not isinstance(a, bool) and not isinstance(b, bool)
    except (TypeError, ValueError):
        return False


def _restore_conference_field(db, client, row: Dict[str, Any], apply: bool) -> str:
    field, cid = row.get("field"), row.get("conference_id") or _as_int(row.get("row_id"))
    old, written = row.get("old_value"), _written(row)
    if not field or cid is None or old is None or written is _UNKNOWN or _same(old, written):
        return "noop"
    cur = client.table("conferences").select(f"id,{field}").eq("id", cid).limit(1).execute().data or []
    if not cur:
        return "skipped_missing"
    now = cur[0].get(field)
    if _same(now, old):
        return "already_restored"
    if not _same(now, written):
        return "skipped_changed"
    if not apply:
        return "would_restore"
    return "restored" if db.restore_conference_values(cid, {field: old}, {field: written}) else "skipped_changed"


_SESSION_MATCH_KEYS = ("start_date", "end_date", "city", "venue_name")


def _session_for_tier(client, cid: Any, old_session_id: Any, old_sessions: Dict[str, Dict[str, Any]]) -> Any:
    """FW5 (LOW d): the session a restored per-session tier hangs on. Its own session when that row still exists; else the
    course's current session matching the quarantined copy of the old one (same start date, and end date / city / venue
    where the copy has them); else None (the tier cannot be re-attached: `skipped_no_session`)."""
    if client.table("course_sessions").select("id").eq("id", old_session_id).limit(1).execute().data or []:
        return old_session_id
    was = old_sessions.get(str(old_session_id))
    if not was or not was.get("start_date"):
        return None
    cur = client.table("course_sessions").select("*").eq("course_id", cid).eq("start_date", was["start_date"]).execute().data or []
    for s in cur:
        if all(was.get(k) in (None, "") or str(s.get(k) or "") == str(was.get(k)) for k in _SESSION_MATCH_KEYS):
            return s.get("id")
    return None


def _restore_tier(db, client, row: Dict[str, Any], apply: bool, empty_at_start: Dict[Any, bool],
                  generation: Optional[Dict[Any, Any]] = None, old_sessions: Optional[Dict[str, Dict[str, Any]]] = None) -> str:
    old, cid = row.get("old_value"), row.get("conference_id")
    if not isinstance(old, dict) or cid is None:
        return "noop"
    if generation is not None and generation.get(cid) not in (None, row.get("run_id")):
        return "skipped_older_generation"
    tid = old.get("id") or _as_int(row.get("row_id"))
    if tid is not None and (client.table("pricing_tiers").select("id").eq("id", tid).limit(1).execute().data or []):
        return "present"
    if cid not in empty_at_start:     # decided once per conference, BEFORE this call re-inserts its first tier
        empty_at_start[cid] = not client.table("pricing_tiers").select("id").eq("conference_id", cid).limit(1).execute().data
    if not empty_at_start[cid]:
        return "skipped_changed"
    if not (client.table("conferences").select("id").eq("id", cid).limit(1).execute().data or []):
        return "skipped_missing"
    if old.get("session_id") not in (None, ""):
        sid = _session_for_tier(client, cid, old["session_id"], old_sessions or {})
        if sid is None:
            return "skipped_no_session"
        old = dict(old, session_id=sid)
    if not apply:
        return "would_restore"
    return "restored" if db.restore_pricing_tier(cid, old) else "skipped_changed"


def _restore_session(db, client, row: Dict[str, Any], apply: bool) -> str:
    old, cid = row.get("old_value"), row.get("conference_id")
    if not isinstance(old, dict) or cid is None:
        return "noop"
    day = old.get("start_date")
    q = client.table("course_sessions").select("id").eq("course_id", cid)
    if day:
        q = q.eq("start_date", day)
    if q.limit(1).execute().data:
        return "present"
    if not (client.table("conferences").select("id").eq("id", cid).limit(1).execute().data or []):
        return "skipped_missing"
    if not apply:
        return "would_restore"
    return "restored" if db.restore_course_session(cid, old) else "skipped_changed"


_DONE = {"restored", "already_restored"}          # M1: only copies whose value is back are stamped; never a no-op


def _tier_generations(rows: List[Dict[str, Any]]) -> Dict[Any, Any]:
    """{conference_id: run_id of the LATEST selected stored-tier copy} (latest = highest copy id)."""
    best: Dict[Any, tuple] = {}
    for r in rows:
        if r.get("table_name") != "pricing_tiers" or not isinstance(r.get("old_value"), dict):
            continue
        cid = r.get("conference_id")
        key = (r.get("id") or 0)
        if cid is not None and (cid not in best or key > best[cid][0]):
            best[cid] = (key, r.get("run_id"))
    return {cid: v[1] for cid, v in best.items()}


def restore(db, client, rows: List[Dict[str, Any]], apply: bool = False) -> Dict[str, Any]:
    """Restore `rows` (data_quarantine rows, oldest first). `db` = the database module (the only writer), `client` = a
    reader/Supabase client. Returns {'apply', 'counts', 'rows': [{id, table, field, status}]}; with apply, copies in a final
    state ('restored', 'already_restored', 'present', 'noop') get restored_at."""
    out_rows, counts, to_mark, empty_at_start = [], Counter(), [], {}
    generation = _tier_generations(rows)
    old_sessions = {str(r["old_value"].get("id")): r["old_value"] for r in rows
                    if r.get("table_name") == "course_sessions" and isinstance(r.get("old_value"), dict)
                    and r["old_value"].get("id") is not None}
    for row in sorted(rows, key=lambda r: r.get("id") or 0):
        t = row.get("table_name")
        try:
            if t == "conferences":
                status = _restore_conference_field(db, client, row, apply)
            elif t == "pricing_tiers":
                status = _restore_tier(db, client, row, apply, empty_at_start, generation, old_sessions)
            elif t == "course_sessions":
                status = _restore_session(db, client, row, apply)
            else:
                status = "noop"
        except Exception as e:  # noqa: BLE001
            status = f"error:{type(e).__name__}"
            print(f"  quarantine id={row.get('id')}: {type(e).__name__}: {str(e)[:160]}")
        counts[status] += 1
        out_rows.append({"id": row.get("id"), "table": t, "row_id": row.get("row_id"), "conference_id": row.get("conference_id"),
                         "field": row.get("field"), "reason": row.get("reason_code"), "status": status})
        if apply and status in _DONE and row.get("id") is not None:
            to_mark.append(row["id"])
    if apply and to_mark:
        quarantine.mark_restored(client, to_mark)
    return {"apply": apply, "counts": dict(counts), "rows": out_rows}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--source", type=int, help="restore the copies made for this source id")
    ap.add_argument("--reason", help="restore the copies with this reason code (e.g. no_evidence)")
    ap.add_argument("--run-id", dest="run_id", help="restore the copies of this quarantine run id")
    ap.add_argument("--conference-id", dest="conference_id", type=int, help="restore the copies of this conference / course")
    ap.add_argument("--apply", action="store_true", help="write (compare-and-swap); default is a dry run")
    args = ap.parse_args(argv)
    if args.source is None and not args.reason and not args.run_id and args.conference_id is None:
        ap.error("give at least one of --source, --reason, --run-id, --conference-id")
    import database as db            # lazy: importing it opens the Supabase client
    quarantine.require(db.supabase)
    rows = quarantine.fetch(db.supabase, source_id=args.source, reason=args.reason, run_id=args.run_id,
                            conference_id=args.conference_id)
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {len(rows)} quarantined value(s) selected")
    res = restore(db, db.supabase, rows, apply=args.apply)
    for r in res["rows"]:
        if r["status"] not in ("noop",):
            print(f"  #{r['id']} {r['table']}{'.' + r['field'] if r['field'] else ''} "
                  f"conf={r['conference_id']} [{r['reason']}] -> {r['status']}")
    print("summary:", res["counts"], "" if args.apply else " (dry run, nothing written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
