"""Delete description backups past their 30-day expiry. Dry run by default.

  ./.venv/bin/python tools/purge_description_backups.py [--apply]

Schedule: add a step to the weekly workflow `refresh-fx-rates.yml` (Mon 05:37 UTC) or `send-weekly-digest.yml`
running `python tools/purge_description_backups.py --apply` (needs SUPABASE_URL / SUPABASE_KEY; no workflow was edited here).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main(argv=None, client=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    if client is None:
        from dotenv import load_dotenv
        from supabase import create_client
        load_dotenv(ROOT / ".env")
        client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    from description_backup import purge_expired
    print(json.dumps(purge_expired(client, dry_run=not a.apply)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
