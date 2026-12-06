"""Null live conference descriptions that match the shared boilerplate list.

Dry-run (default): lists id, title, society. Never writes.
--apply: blank the description (NULL, coded 'refused' = fillable) where it still equals the value read, through
         description_backup.write_with_backup (30-day backup, compare-and-swap, protected rows skipped): the only
         code that writes conferences.description (owner update 3, 2026-12-06). Only rows where
         is_boilerplate(description) is true. Restore with tools/restore_descriptions.py --run-id <printed id>.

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
    from datetime import datetime, timezone
    from description_backup import write_with_backup
    from supabase import create_client
    c = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    run_id = f"boilerplate-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    done = 0
    for r in hits:
        if write_with_backup(c, r["id"], old_text=r["description"], new_text=None, new_quality="refused",
                             run_id=run_id, reason="boilerplate"):
            done += 1
    print(f"nulled {done}/{len(hits)} (rest changed since read or protected); run id {run_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
