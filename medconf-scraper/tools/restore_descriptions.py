"""Restore descriptions from the 30-day backup (description_backups). Dry run by default.

  ./.venv/bin/python tools/restore_descriptions.py --run-id trial-2026-12-05-20261205          # dry run
  ./.venv/bin/python tools/restore_descriptions.py --run-id trial-2026-12-05-20261205 --apply
  ./.venv/bin/python tools/restore_descriptions.py --ids 2814,3195 --apply

A row is restored only if its current text still equals the text the run wrote (compare-and-swap); rows edited
since are skipped and listed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _client():
    from dotenv import load_dotenv
    from supabase import create_client
    load_dotenv(ROOT / ".env")
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])


def main(argv=None, client=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-id")
    ap.add_argument("--ids", help="comma-separated conference ids")
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    a = ap.parse_args(argv)
    ids = [int(x) for x in a.ids.split(",") if x.strip()] if a.ids else None
    if not a.run_id and not ids:
        ap.error("give --run-id and/or --ids")
    from description_backup import restore
    res = restore(client or _client(), run_id=a.run_id, ids=ids, dry_run=not a.apply)
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}))
    for r in res["rows"]:
        print(f"  {r['id']:>6}  {r['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
