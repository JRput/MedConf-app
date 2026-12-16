"""Remove the FPM (source 35) "Annual PMST fee" price from FPM events (Rai's flags, 2026-12-16).

£1,365 is the annual fee of FPM's Pharmaceutical Medicine Specialty Training (PMST), published on a training page, not
on any event page. The old remediator (before the data contract) stored it as a ticket price on the Virtual Town Hall
(4343) and the FPM Parliamentary Breakfast (4589), with no evidence text. Neither event page shows a fee. The FPM
extractor now reads the Town Hall's "free members-only event" sentence as a £0 tier, so a nightly read replaces it
there; the Breakfast publishes no price yet ("Bookings will open shortly"), so nothing nightly can remove it. This
tool removes it.

Candidates: tiers of live source-35 conferences whose label names the PMST / specialty-training fee. Each tier is
copied to data_quarantine first (reason `fpm_training_fee`), then deleted through database.delete_pricing_tiers_where
(compare-and-swap on id + label). Restore: tools/restore_quarantine.py --run-id <run id> --apply.

Dry-run (default) never writes.
Run from medconf-scraper/:  ./.venv/bin/python tools/remove_fpm_training_fee.py [--apply] [--run-id ID]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SOURCE_ID = 35
REASON = "fpm_training_fee"
_TRAINING_FEE_RX = re.compile(r"\bPMST\b|\bspecialty\s+training\b", re.I)


def is_training_fee(label) -> bool:
    return bool(_TRAINING_FEE_RX.search(str(label or "")))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="quarantine, then delete; default is a dry run")
    ap.add_argument("--run-id", dest="run_id",
                    default=os.environ.get("QUARANTINE_RUN_ID") or f"fpm-training-fee-{_dt.date.today():%Y%m%d}")
    args = ap.parse_args(argv)
    os.environ["QUARANTINE_RUN_ID"] = args.run_id

    import database
    db = database.supabase
    confs = (db.table("conferences").select("id,conference_name,start_date").eq("source_id", SOURCE_ID)
             .eq("archived", False).order("id").execute().data or [])
    print(f"{'APPLY' if args.apply else 'DRY RUN'} run_id={args.run_id}: {len(confs)} live FPM events")
    removed = 0
    for c in confs:
        tiers = db.table("pricing_tiers").select("id,tier_label,price_gbp,currency,evidence_text") \
            .eq("conference_id", c["id"]).execute().data or []
        bad = [t for t in tiers if is_training_fee(t.get("tier_label"))]
        print(f"[{c['id']}] {c['conference_name']!r} {c.get('start_date')}: {len(tiers)} tier(s)")
        for t in tiers:
            mark = "REMOVE" if t in bad else "keep  "
            print(f"    {mark} {t['tier_label']!r} {t['price_gbp']} {t.get('currency')} evidence={bool(t.get('evidence_text'))}")
        if args.apply and bad:
            n = database.delete_pricing_tiers_where(
                c["id"], [t["id"] for t in bad], ctx=database.tool_context("remove_fpm_training_fee", SOURCE_ID),
                reason=REASON, expected_labels={t["id"]: t["tier_label"] for t in bad})
            removed += n
            print(f"    deleted {n} of {len(bad)}")
    print(f"\nsummary: removed={removed}" + ("" if args.apply else "  (dry run, nothing written)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
