"""Delete expired rows from the data contract's holding table (`data_quarantine`; Brief F3 "kept 30 days").

A copy is deleted only when it is past its own `expires_at` (set when the copy is made: 30 days, QUARANTINE_DAYS when set,
90 days for a `trial-` run - quarantine.retention_days). Copies still inside their retention - restored or not - are never
touched (fix wave 3 LOW f: the restored-30-days rule is gone, so the owner's trial review is never pre-empted). RD4: a held
change of the mass-change brake that still waits for the owner's decision is never deleted, whatever its expires_at
(quarantine.expired skips it; purge() checks again); after the decision it is kept 30 days.

DRY RUN by default: prints what would be deleted (counts by reason and source) and deletes nothing. --apply deletes. Goes
through quarantine.py (data_quarantine is not one of the protected conference tables; database.py is not involved).

Run from medconf-scraper/:
    ./.venv/bin/python tools/purge_quarantine.py              # dry run
    ./.venv/bin/python tools/purge_quarantine.py --apply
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


def purge(client, apply: bool = False, now=None) -> Dict[str, Any]:
    """{'apply', 'selected', 'deleted', 'by_reason', 'by_source'}. With apply False nothing is written."""
    rows = [r for r in quarantine.expired(client, now=now) if not quarantine.held_open(r)]
    out = {"apply": apply, "selected": len(rows), "deleted": 0,
           "by_reason": dict(Counter(r.get("reason_code") for r in rows)),
           "by_source": dict(Counter(r.get("source_id") for r in rows))}
    if apply and rows:
        out["deleted"] = quarantine.delete_ids(client, [r["id"] for r in rows])
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="delete; default is a dry run")
    args = ap.parse_args(argv)
    import database as db            # lazy: importing it opens the Supabase client
    quarantine.require(db.supabase)
    res = purge(db.supabase, apply=args.apply)
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {res['selected']} expired quarantine copy(ies) selected")
    for k in ("by_reason", "by_source"):
        for name, n in sorted(res[k].items(), key=lambda kv: -kv[1]):
            print(f"  {k[3:]} {name}: {n}")
    print(f"deleted: {res['deleted']}" + ("" if args.apply else "  (dry run, nothing deleted)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
