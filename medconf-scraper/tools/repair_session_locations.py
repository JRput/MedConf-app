"""Fill NULL town / region / country on FUTURE course_sessions rows (RDISP D2d, ticket §5).

Fill-only: a stored value is never overwritten. Uses `location.fill_session_gaps`: the shared normaliser (known
town -> region), homonym towns with evidence (Gillingham, Perth, Boston), and the curated NHS trust table
(`data/nhs_trusts.json`; the town only when the session has none).

Dry run (default): prints every row that would change, writes nothing.
--apply: PATCH each row compare-and-swap (`col IS NULL`, so a row edited since the read is skipped and counted).
Needs the foreman's go (Level 3): never run --apply from a ticket.

Run from medconf-scraper/:
    ./.venv/bin/python tools/repair_session_locations.py
    ./.venv/bin/python tools/repair_session_locations.py --apply
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import location  # noqa: E402

PAGE = 1000
COLS = "id,course_id,start_date,venue_name,city,region,country"
FILL = ("city", "region", "country")


def fetch_future_sessions(cl, today: str) -> list:
    rows, start = [], 0
    while True:
        batch = (cl.table("course_sessions").select(COLS).gte("start_date", today).order("id")
                 .range(start, start + PAGE - 1).execute().data or [])
        rows += batch
        if len(batch) < PAGE:
            return rows
        start += PAGE


def plan(rows: list) -> list:
    """[(row, patch, reasons)] for rows with something to fill; patch holds only columns that are NULL on the row."""
    out = []
    for r in rows:
        patch, reasons = location.fill_session_gaps(r)
        patch = {c: v for c, v in patch.items() if c in FILL and r.get(c) in (None, "") and v}
        if patch:
            out.append((r, patch, reasons))
    return out


def _cas_patch(row: dict, patch: dict, source_id=None) -> bool:
    """One compare-and-swap UPDATE (`col IS NULL` for every written column) through database.py, the one writer."""
    import database          # lazy: importing it opens the Supabase client
    return database.patch_course_session(row["id"], dict(patch), expected={col: None for col in patch},
                                         ctx=database.tool_context("repair_session_locations", source_id))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="write (compare-and-swap); default is a dry run")
    args = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from supabase import create_client
    url, key = os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY")
    if not url or not key:
        print("SUPABASE_URL / SUPABASE_KEY missing")
        return 2
    cl = create_client(url, key)
    today = date.today().isoformat()
    rows = fetch_future_sessions(cl, today)
    planned = plan(rows)
    names = {}
    ids = sorted({r["course_id"] for r, _p, _w in planned})
    for i in range(0, len(ids), 100):
        for c in cl.table("conferences").select("id,conference_name,source_id").in_("id", ids[i:i + 100]).execute().data or []:
            names[c["id"]] = c
    print(f"future sessions read: {len(rows)}; rows that would change: {len(planned)}")
    print("id | course | src | start | venue | city / region / country (stored) -> patch | why")
    for r, p, why in planned:
        c = names.get(r["course_id"], {})
        print(f"{r['id']} | {c.get('conference_name')} | {c.get('source_id')} | {r['start_date']} | {r.get('venue_name')} | "
              f"{r.get('city')} / {r.get('region')} / {r.get('country')} -> {p} | {', '.join(why)}")
    print("by patch:", dict(Counter(tuple(sorted(p)) for _r, p, _w in planned)))
    if not args.apply:
        print("dry run: nothing written")
        return 0
    done = skipped = errors = 0
    for r, p, _w in planned:
        try:
            if _cas_patch(r, p, (names.get(r["course_id"]) or {}).get("source_id")):
                done += 1
            else:
                skipped += 1
        except Exception as e:  # noqa: BLE001
            errors += 1
            print(f"  id={r['id']}: {type(e).__name__}: {str(e)[:160]}")
    print({"written": done, "skipped_row_changed": skipped, "errors": errors})
    return 0


if __name__ == "__main__":
    sys.exit(main())
