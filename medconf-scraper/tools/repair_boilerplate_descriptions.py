"""Null live conference descriptions that match the shared boilerplate list.

Dry-run (default): lists id, title, society. Never writes.
--apply: PATCH description = NULL where description still equals the value read
         (compare-and-swap). Only rows where is_boilerplate(description) is true.

Run from medconf-scraper/:  ./.venv/bin/python tools/repair_boilerplate_descriptions.py [--apply]
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))


def find_rows(rows):
    from description_boilerplate import is_boilerplate
    return [r for r in rows if r.get("description") and is_boilerplate(r["description"])]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    from scan_duplicate_descriptions import fetch_all
    rows, soc = fetch_all()
    hits = find_rows(rows)
    for r in hits:
        print(f"{r['id']}\t{soc.get(r['source_id']) or '?'}\t{r['conference_name']}\t"
              f"{r['description'].strip()[:70]!r}")
    print(f"{len(hits)} rows carry boilerplate descriptions "
          f"({'APPLY' if a.apply else 'dry run'})")
    if not a.apply:
        return 0
    from supabase import create_client
    c = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    done = 0
    for r in hits:
        res = (c.table("conferences").update({"description": None})
               .eq("id", r["id"]).eq("description", r["description"]).execute())
        done += len(res.data or [])
    print(f"nulled {done}/{len(hits)} (rest changed since read)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
