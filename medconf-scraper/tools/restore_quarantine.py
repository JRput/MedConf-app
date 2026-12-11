"""Put values back from the data contract's holding table (`data_quarantine`; Brief F3 "Nothing is lost").

Select what to restore with at least one of --source N, --reason CODE, --run-id ID, --conference-id N; --field NAME and
--table NAME narrow further (all repeatable). Different filters combine as AND, repeated values of one filter as OR.
--field / --table alone are refused (too broad): they need --run-id, --source or --conference-id.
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
  * FW8-T3: a tier copied by tools/cleanup_stored_junk.py (writer quarantine.CLEANUP_WRITER) was one junk row taken out of a
    list that is still live, so it is re-inserted NEXT TO the surviving tiers (never when a tier with the same label, price
    and currency is already there: `present`).
  * FW8-T3 (reminders): after pricing tiers of a conference are restored, `public.auto_reminders_for_save(user, conference)`
    runs once for every user who currently saves that conference, so the automatic reminders a removal cancelled (early-bird
    end) come back (the SQL function only ever touches `source='auto'` rows - a manual reminder is never changed). Dry run:
    counts and 8-character user id prefixes only. A failed call is reported, never raised.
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


def _same_tier_present(client, cid: Any, old: Dict[str, Any]) -> bool:
    """A tier with the same label, price and currency is already stored for the conference."""
    cur = client.table("pricing_tiers").select("id,tier_label,price_gbp,currency").eq("conference_id", cid).execute().data or []
    return any(str(t.get("tier_label") or "") == str(old.get("tier_label") or "") and _same(t.get("price_gbp"), old.get("price_gbp"))
               and str(t.get("currency") or "") == str(old.get("currency") or "") for t in cur)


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
    additive = row.get("writer") == quarantine.CLEANUP_WRITER
    if not empty_at_start[cid] and not additive:
        return "skipped_changed"
    if additive and _same_tier_present(client, cid, old):
        return "present"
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


REMINDER_RPC = "auto_reminders_for_save"


def _savers(client, cid: Any) -> List[str]:
    """User ids that currently save the conference (saved_conferences), de-duplicated, paged past the 1000-row cap."""
    out: List[str] = []
    offset = 0
    while True:
        batch = (client.table("saved_conferences").select("user_id").eq("conference_id", cid)
                 .order("user_id").range(offset, offset + 999).execute().data or [])
        out += [str(r["user_id"]) for r in batch if r.get("user_id")]
        if len(batch) < 1000:
            return sorted(set(out))
        offset += 1000


def revive_auto_reminders(client, conference_ids, apply: bool = False) -> Dict[str, Any]:
    """FW8-T3: after pricing tiers came back, re-create the AUTOMATIC reminders a removal cancelled. Calls the service-role SQL
    function public.auto_reminders_for_save(p_user, p_conference) once per user who CURRENTLY saves each conference (never for a
    user who unsaved it). The function only touches rows with source='auto' (insert / re-target / cancelled -> scheduled); a
    'manual' row, a 'sent' row and a switched-off one (switch-off writes source='manual') are never changed.
    Dry run: no call; reports the savers and how many cancelled auto reminders they hold (an upper bound: a reminder is only
    revived when its target date still exists). Logs carry 8-character user id prefixes only (the repo is public)."""
    per: Dict[Any, Dict[str, Any]] = {}
    total = {"conferences": 0, "savers": 0, "revived": 0, "errors": 0}
    for cid in sorted({c for c in conference_ids if c is not None}, key=str):
        try:
            users = _savers(client, cid)
        except Exception as e:  # noqa: BLE001
            total["errors"] += 1
            per[cid] = {"savers": [], "error": type(e).__name__}
            print(f"  reminders conf={cid}: could not read saved_conferences ({type(e).__name__})")
            continue
        info: Dict[str, Any] = {"savers": [u[:8] for u in users], "revived": 0, "cancelled_auto": 0, "errors": 0}
        per[cid] = info
        total["conferences"] += 1
        total["savers"] += len(users)
        if not users:
            continue
        if not apply:
            try:
                cur = (client.table("user_reminders").select("user_id,status,source").eq("conference_id", cid)
                       .eq("source", "auto").eq("status", "cancelled").execute().data or [])
                info["cancelled_auto"] = sum(1 for r in cur if str(r.get("user_id")) in users)
            except Exception as e:  # noqa: BLE001
                info["cancelled_auto"] = None
                print(f"  reminders conf={cid}: could not read user_reminders ({type(e).__name__})")
            continue
        for u in users:
            try:
                data = client.rpc(REMINDER_RPC, {"p_user": u, "p_conference": cid}).execute().data
                n = int(data) if isinstance(data, (int, float)) else 0
                info["revived"] += n
                total["revived"] += n
            except Exception as e:  # noqa: BLE001 - a reminder that could not be revived never undoes the restore
                info["errors"] += 1
                total["errors"] += 1
                print(f"  reminders conf={cid} user={u[:8]}: {type(e).__name__}: {str(e)[:120]}")
    return {"apply": apply, **total, "per_conference": per}


def restore(db, client, rows: List[Dict[str, Any]], apply: bool = False) -> Dict[str, Any]:
    """Restore `rows` (data_quarantine rows, oldest first). `db` = the database module (the only writer), `client` = a
    reader/Supabase client. Returns {'apply', 'counts', 'rows': [{id, table, field, status}]}; with apply, copies in a final
    state ('restored', 'already_restored', 'present', 'noop') get restored_at. FW8-T3: 'reminders' = revive_auto_reminders for
    every conference whose pricing tiers were restored (apply) / would be (dry run)."""
    held = [r for r in rows if quarantine.is_held(r)]
    if held:
        # RD4: a held entry of the mass-change brake is not a removal (its value was never applied): never restored here -
        # tools/held_changes.py approves or rejects it
        print(f"  {len(held)} held change(s) of the mass-change brake skipped (tools/held_changes.py decides them)")
        rows = [r for r in rows if not quarantine.is_held(r)]
    out_rows, counts, to_mark, empty_at_start = [], Counter(), [], {}
    tier_conferences: List[Any] = []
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
        if t == "pricing_tiers" and status == ("restored" if apply else "would_restore"):
            tier_conferences.append(row.get("conference_id"))
    if apply and to_mark:
        quarantine.mark_restored(client, to_mark)
    reminders = revive_auto_reminders(client, tier_conferences, apply=apply) if tier_conferences else None
    return {"apply": apply, "counts": dict(counts), "rows": out_rows, "reminders": reminders}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--source", type=int, action="append", help="restore the copies made for this source id (repeatable)")
    ap.add_argument("--reason", action="append", help="restore the copies with this reason code, e.g. no_evidence (repeatable)")
    ap.add_argument("--run-id", dest="run_id", action="append", help="restore the copies of this quarantine run id (repeatable)")
    ap.add_argument("--conference-id", dest="conference_id", type=int, action="append",
                    help="restore the copies of this conference / course (repeatable)")
    ap.add_argument("--field", action="append", help="only this field, e.g. specialty (repeatable; needs --run-id, --source or --conference-id)")
    ap.add_argument("--table", action="append", choices=["conferences", "pricing_tiers", "course_sessions"],
                    help="only this table (repeatable; needs --run-id, --source or --conference-id)")
    ap.add_argument("--apply", action="store_true", help="write (compare-and-swap); default is a dry run")
    return ap


def parse_selection(argv: Optional[List[str]] = None):
    """Parse argv and validate the selection; returns (args, fetch_kwargs). Exits (argparse error) on a too-broad selection."""
    ap = build_parser()
    args = ap.parse_args(argv)
    if not (args.source or args.reason or args.run_id or args.conference_id or args.field or args.table):
        ap.error("give at least one of --source, --reason, --run-id, --conference-id")
    if (args.field or args.table) and not (args.run_id or args.source or args.conference_id):
        ap.error("--field / --table is too broad on its own: combine it with --run-id, --source or --conference-id")
    kw = dict(source_id=args.source, reason=args.reason, run_id=args.run_id, conference_id=args.conference_id,
              field=args.field, table_name=args.table)
    return args, kw


def main(argv: Optional[List[str]] = None) -> int:
    args, kw = parse_selection(argv)
    import database as db            # lazy: importing it opens the Supabase client
    quarantine.require(db.supabase)
    rows = quarantine.fetch(db.supabase, **kw)
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {len(rows)} quarantined value(s) selected")
    res = restore(db, db.supabase, rows, apply=args.apply)
    for r in res["rows"]:
        if r["status"] not in ("noop",):
            print(f"  #{r['id']} {r['table']}{'.' + r['field'] if r['field'] else ''} "
                  f"conf={r['conference_id']} [{r['reason']}] -> {r['status']}")
    rem = res.get("reminders")
    if rem:
        print(f"automatic reminders: {rem['conferences']} conference(s) with "
              f"{'restored' if args.apply else 'restorable'} tiers, {rem['savers']} current saver(s)"
              + (f", {rem['revived']} reminder row(s) created/revived, {rem['errors']} error(s)" if args.apply
                 else " (dry run: no function call made)"))
        for cid, info in rem["per_conference"].items():
            if info.get("savers"):
                print(f"  conf={cid}: savers {','.join(info['savers'])}; "
                      + (f"revived {info['revived']}" if args.apply else f"cancelled auto reminders held {info['cancelled_auto']}"))
    print("summary:", res["counts"], "" if args.apply else " (dry run, nothing written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
