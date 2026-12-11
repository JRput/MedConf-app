"""List (dry run, default) and optionally un-archive rows the OLD listing-absence rule archived while their date was
still ahead (owner's standing archive rule R5, 2026-12-11: never archive a future-dated event only because it left the
listing).

Selection: archived = true, updated_at within the last N days (the archive stamp), and the row's last date
(end_date, else start_date) is today or later. A row archived for a date reason has a PAST last date, so a future-dated
archived row was archived by the listing-absence sweep (or by hand - read the outcome column before restoring).

    ./.venv/bin/python tools/unarchive_listing_drops.py                      # dry run, last 30 days
    ./.venv/bin/python tools/unarchive_listing_drops.py --days 60
    ./.venv/bin/python tools/unarchive_listing_drops.py --conference-id 3889 --apply

--apply needs at least one --conference-id and un-archives exactly those ids (and only if they are in the selection),
through database.unarchive_conference (contract ON: the old value is copied to data_quarantine first). Never run --apply
from a ticket: it is the owner's call."""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

COLS = ("id,source_id,conference_name,start_date,end_date,last_seen_at,last_detail_outcome,"
        "is_on_demand,updated_at")
PAGE = 1000


def select_rows(client, days: int = 30, today: str = None) -> list:
    """Archived rows (archived within `days`) whose last date is today or later, oldest id first."""
    today = today or date.today().isoformat()
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()
    out, offset = [], 0
    while True:
        batch = (client.table("conferences").select(COLS).eq("archived", True).gte("updated_at", since)
                 .order("id").range(offset, offset + PAGE - 1).execute().data or [])
        out.extend(batch)
        if len(batch) < PAGE:
            break
        offset += PAGE
    return [r for r in out if str(r.get("end_date") or r.get("start_date") or "")[:10] >= today
            and (r.get("end_date") or r.get("start_date"))]


def format_row(r: dict) -> str:
    return (f"id={r['id']} src={r.get('source_id')} {str(r.get('conference_name'))[:60]!r} "
            f"{r.get('start_date')}..{r.get('end_date')} last_seen={str(r.get('last_seen_at'))[:10]} "
            f"detail={r.get('last_detail_outcome') or 'never'} archived~{str(r.get('updated_at'))[:10]}")


def run(client, days: int, ids: list, apply: bool, out=print, unarchive=None) -> int:
    rows = select_rows(client, days)
    out(f"{len(rows)} archived row(s) with a future date, archived in the last {days} day(s):")
    for r in rows:
        out("  " + format_row(r))
    if not apply:
        out("dry run: nothing changed. Re-run with --conference-id N [--conference-id M] --apply to restore.")
        return 0
    if not ids:
        out("--apply needs at least one --conference-id; nothing changed.")
        return 2
    import database
    unarchive = unarchive or (lambda r: database.unarchive_conference(
        r["id"], "R5: archived only because it left the listing; date still ahead (owner restore)",
        ctx=database.tool_context("unarchive_listing_drops", r.get("source_id"))))
    by_id = {r["id"]: r for r in rows}
    done = 0
    for i in ids:
        if i not in by_id:
            out(f"  id={i}: not in the selection above, skipped")
            continue
        ok = unarchive(by_id[i])
        out(f"  id={i}: {'un-archived' if ok else 'row changed / not archived, skipped'}")
        done += bool(ok)
    return 0 if done == len(ids) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--conference-id", type=int, action="append", default=[], dest="ids")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    from database import supabase
    return run(supabase, a.days, a.ids, a.apply)


if __name__ == "__main__":
    sys.exit(main())
