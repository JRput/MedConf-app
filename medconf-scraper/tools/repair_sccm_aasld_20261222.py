"""One-off repair (owner OK 22 Dec 2026): clear the wrong SCCM organiser names and the AASLD all-day start times.

SCCM (52): every calendar card shares one page, and the shared organiser hook gave each card the FIRST "Hosted by"
sentence on it ("the New Jersey Chapter", later "the Florida Chapter"). The reader now takes only the card's own
"Hosted by X." sentence (main b828209). This tool reads the live calendar with that reader and NULLs organiser_name on
every live source-52 row whose own card names no host or a different one. A card that names a host is left for the
nightly read to write (a value needs page evidence; a tool can only NULL). A row whose card is not on the calendar is
left alone.

AASLD (87): all-day items are 00:00 - 23:59 ("12:00 am - 11:59 pm" on the page); the stored start time is wrong.
NULLs start_time on the listed events only, compare-and-swap on the value read.

Every write goes through database.patch_conference (compare-and-swap on the value read, contract judgement, the old
value copied to data_quarantine first). Restore with tools/restore_quarantine.py --run-id sccm-aasld-20261222 [--apply].

    ./.venv/bin/python tools/repair_sccm_aasld_20261222.py            # dry run
    ./.venv/bin/python tools/repair_sccm_aasld_20261222.py --apply
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RUN_ID = "sccm-aasld-20261222"
SCCM, AASLD = 52, 87
AASLD_ALL_DAY_IDS = (6063, 6064, 6066, 6067, 6069, 6070, 6072)


def card_hosts(listing_html: str) -> Dict[str, Optional[str]]:
    """ident -> the card's own host (None = the card names none). Pure."""
    from extractors.sccm import parse_cards
    return {c["ident"]: c.get("host") for c in parse_cards(listing_html)}


def plan_sccm(rows: List[Dict[str, Any]], hosts: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """Rows to NULL: stored organiser set, own card found on the calendar, and the card names no host or another one."""
    out = []
    for r in rows:
        stored = r.get("organiser_name")
        if not stored:
            continue
        frag = ""
        for key in ("source_url", "booking_url"):
            u = str(r.get(key) or "")
            if "#evt-" in u:
                frag = u.split("#evt-", 1)[1]
                break
        if not frag or frag not in hosts:
            continue
        if hosts[frag] != stored:
            out.append({**r, "_card_host": hosts[frag]})
    return out


def _null(db, row: Dict[str, Any], field: str, apply: bool) -> str:
    if not apply:
        return "would null"
    landed = db.patch_conference(row["id"], {field: None}, expected={field: row[field]},
                                 ctx=db.tool_context("repair_sccm_aasld_20261222", row.get("source_id")))
    return "nulled" if landed else "changed since read, skipped"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    os.environ.setdefault("QUARANTINE_RUN_ID", RUN_ID)
    import database as db
    db.set_run_id(RUN_ID)
    from extractors.http_fetch import fetch_html
    from extractors.sccm import LISTING_URL

    html = fetch_html(LISTING_URL)
    if not html:
        print("SCCM calendar could not be read: nothing done for SCCM")
        hosts: Dict[str, Optional[str]] = {}
    else:
        hosts = card_hosts(html)
        print(f"SCCM calendar: {len(hosts)} cards, {sum(1 for h in hosts.values() if h)} name a host")
    cols = "id,source_id,conference_name,organiser_name,source_url,booking_url"
    rows = (db.supabase.table("conferences").select(cols).eq("source_id", SCCM).eq("archived", False)
            .execute().data or [])
    todo = plan_sccm(rows, hosts) if hosts else []
    print(f"{'APPLY' if args.apply else 'DRY RUN'} SCCM: {len(todo)} of {len(rows)} live rows to clear")
    for r in todo:
        print(f"  #{r['id']} {r['conference_name'][:60]!r}: {r['organiser_name']!r} -> NULL "
              f"(card host {r['_card_host']!r}) {_null(db, r, 'organiser_name', args.apply)}")

    arows = (db.supabase.table("conferences").select("id,source_id,conference_name,start_time")
             .in_("id", list(AASLD_ALL_DAY_IDS)).execute().data or [])
    print(f"{'APPLY' if args.apply else 'DRY RUN'} AASLD: {len(arows)} rows")
    for r in arows:
        if r.get("source_id") != AASLD or not r.get("start_time"):
            print(f"  #{r['id']} skipped (source {r.get('source_id')}, start_time {r.get('start_time')!r})")
            continue
        print(f"  #{r['id']} {r['conference_name'][:60]!r}: start_time {r['start_time']!r} -> NULL "
              f"{_null(db, r, 'start_time', args.apply)}")
    print(f"undo: ./.venv/bin/python tools/restore_quarantine.py --run-id {RUN_ID} --apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
