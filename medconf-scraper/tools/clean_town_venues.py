"""One-off clean-up of STORED town-only venues (wave VP, owner 2026-12-11/12: "city-as-venue values like ACEP's 'Irving, Texas'").

A live conference whose stored venue_name is only a town / region / country (location.is_city_as_venue: ACEP #2562 "Irving,
Texas" with city Irving) has no venue. The contract's specific rule `location_city_as_venue` (data_contract._city_as_venue_rule)
already removes such a value on the row's next complete read; this tool applies the SAME rule now, row by row, so the owner sees
the before -> after in one report instead of over a week of nightly re-reads.

How a row is judged: data_contract.check_conference({}, stored_row, ctx) - the contract alone decides; a row is listed only when
the verdict empties venue_name with reason location_city_as_venue (so a town-only venue whose words would not all survive in
city / region / country - "Hong Kong SAR, China" with no country - stays, exactly as on a nightly read). Nothing else in the
verdict is written: the patch is {venue_name: None} plus the city the rule fills when city is empty.

--apply (refused unless DATA_CONTRACT_SOURCES=all, the production value - otherwise database.py takes the contract-off path):
  - per source inside database.brake_begin(..., include_tools=True) / brake_end() (owner rule R8: the mass-change brake covers
    one-off runs too) - a source whose count is over its limit gets its rows HELD for `tools/held_changes.py approve`;
  - each row is re-read just before its write and skipped when venue_name changed since the plan;
  - the write is database.update_conference (the braked path) with a tool context; the contract copies the old value to the
    holding table (reason location_city_as_venue) before it lands.
Restore: tools/restore_quarantine.py --run-id <run id> --field venue_name [--apply].

Run from medconf-scraper/:
    ./.venv/bin/python tools/clean_town_venues.py                   # dry run, all sources
    DATA_CONTRACT_SOURCES=all ./.venv/bin/python tools/clean_town_venues.py --run-id oa-apply-20261212 --apply
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import data_contract  # noqa: E402

TOOL = "clean_town_venues"
WRITER = f"tool:{TOOL}"


def _live(client, sources: Optional[List[int]]) -> List[Dict[str, Any]]:
    out, off = [], 0
    while True:
        q = client.table("conferences").select("*").eq("archived", False).not_.is_("venue_name", "null")
        if sources:
            q = q.in_("source_id", sources)
        rows = q.order("id").range(off, off + 999).execute().data or []
        out += rows
        if len(rows) < 1000:
            return out
        off += 1000


def plan_row(db, row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """{venue_name: None[, city: town]} when the contract's city-as-venue rule empties this stored venue, else None."""
    ctx = db.tool_context(TOOL, row.get("source_id"))
    v = data_contract.check_conference({}, dict(row), ctx)
    if not any(r.field == "venue_name" and r.reason_code == data_contract.LOCATION_CITY_AS_VENUE for r in v.rejections):
        return None
    if v.row.get("venue_name", row.get("venue_name")) not in (None, ""):
        return None
    patch: Dict[str, Any] = {"venue_name": None}
    if row.get("city") in (None, "") and v.row.get("city"):
        patch["city"] = v.row["city"]
    return patch


def scan(db, client, sources: Optional[List[int]]) -> List[Dict[str, Any]]:
    plans = []
    for row in _live(client, sources):
        p = plan_row(db, row)
        if p is not None:
            plans.append({"id": row["id"], "source_id": row.get("source_id"), "title": row.get("conference_name"),
                          "venue_name": row.get("venue_name"), "city": row.get("city"), "patch": p})
    return plans


def apply(db, client, plans: List[Dict[str, Any]], run_id: str) -> Dict[str, int]:
    db.set_run_id(run_id)
    stats = {"written_or_staged": 0, "skipped_changed": 0}
    by_src: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for p in plans:
        by_src[p["source_id"]].append(p)
    for sid, items in sorted(by_src.items(), key=lambda kv: str(kv[0])):
        db.brake_begin(sid, writer=WRITER, run_id=run_id, include_tools=True)
        try:
            for p in items:
                fresh = (client.table("conferences").select("*").eq("id", p["id"]).limit(1).execute().data or [None])[0]
                if not fresh or fresh.get("venue_name") != p["venue_name"] or fresh.get("archived"):
                    p["status"] = "skipped_changed"
                    stats["skipped_changed"] += 1
                    continue
                db.update_conference(p["id"], dict(p["patch"]), ctx=db.tool_context(TOOL, sid), existing=fresh)
                p["status"] = "written_or_staged"
                stats["written_or_staged"] += 1
        finally:
            db.brake_end()
    return stats


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--source", type=int, action="append", help="source id (repeatable); default every source")
    ap.add_argument("--run-id", default="clean-town-venues", help="holding-table run id")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    if args.apply and (os.environ.get("DATA_CONTRACT_SOURCES") or "").strip().lower() != "all":
        print("ABORT: --apply needs DATA_CONTRACT_SOURCES=all (the production value) so the contract path writes the copies.")
        return 2
    import database as db
    plans = scan(db, db.supabase, args.source)
    per: Dict[Any, int] = defaultdict(int)
    for p in plans:
        per[p["source_id"]] += 1
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {len(plans)} stored town-only venues in {len(per)} sources")
    for sid, n in sorted(per.items(), key=lambda kv: -kv[1]):
        print(f"  source {sid}: {n}")
    for p in plans:
        print(f"  #{p['id']} (src {p['source_id']}) venue {p['venue_name']!r} city {p['city']!r} -> {p['patch']}")
    if args.apply:
        print(apply(db, db.supabase, plans, args.run_id))
        print("held rows (if any): ./.venv/bin/python tools/held_changes.py list")
    return 0


if __name__ == "__main__":
    sys.exit(main())
