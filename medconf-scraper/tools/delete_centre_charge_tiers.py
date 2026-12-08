"""Delete pricing_tiers rows that record a society's charge to its COURSE CENTRES.

Matches every live `pricing_tiers` row (all sources) whose `tier_label` satisfies
`centre_charge.is_centre_charge_text` (e.g. Resuscitation Council UK "Course fees are
decided locally by the course centre; ... only charges the course centre", GBP 31.57).

Dry run (default): lists matches and per-source counts, writes nothing.
--apply: deletes each matched row with a compare-and-swap condition on id AND
         tier_label (a row edited since the read is skipped and reported).

Run from medconf-scraper/:  ./.venv/bin/python tools/delete_centre_charge_tiers.py [--apply]
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from centre_charge import is_centre_charge_text  # noqa: E402

PAGE = 1000


def _client():
    from dotenv import load_dotenv
    from supabase import create_client
    load_dotenv(ROOT / ".env")
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])


def scan(sb) -> list[dict]:
    """Every pricing_tiers row matching the wording, with its conference's source."""
    hits, start = [], 0
    while True:
        rows = (sb.table("pricing_tiers")
                .select("id,conference_id,tier_label,price_gbp,currency,written_by,evidence_url")
                .order("id").range(start, start + PAGE - 1).execute().data or [])
        hits += [r for r in rows if is_centre_charge_text(r.get("tier_label"))]
        if len(rows) < PAGE:
            break
        start += PAGE
    ids = sorted({r["conference_id"] for r in hits})
    conf = {}
    for i in range(0, len(ids), 100):
        for c in (sb.table("conferences").select("id,source_id,conference_name")
                  .in_("id", ids[i:i + 100]).execute().data or []):
            conf[c["id"]] = c
    for r in hits:
        c = conf.get(r["conference_id"], {})
        r["source_id"], r["conference_name"] = c.get("source_id"), c.get("conference_name")
    return hits


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="delete the matched rows (CAS on id + label)")
    args = ap.parse_args(argv)
    sb = _client()
    hits = scan(sb)
    for r in hits:
        print(f"tier {r['id']:>6}  conf {r['conference_id']:>5}  src {r['source_id']}  "
              f"{r['currency']} {r['price_gbp']}  by={r['written_by']}  "
              f"{(r['conference_name'] or '')[:40]!r}  {r['tier_label'][:90]!r}")
    per = Counter(r["source_id"] for r in hits)
    print(f"\n{len(hits)} matching rows; per source: {dict(per)}")
    if not args.apply:
        print("DRY RUN - nothing deleted. Re-run with --apply to delete.")
        return 0
    import database          # the one writer of pricing_tiers (Brief F3); lazy: importing it opens the Supabase client
    deleted = skipped = 0
    for r in hits:
        n = database.delete_pricing_tiers_where(
            r["conference_id"], [r["id"]], ctx=database.tool_context("delete_centre_charge_tiers", r.get("source_id")),
            reason="centre_charge", expected_labels={r["id"]: r["tier_label"]})      # CAS on id + label
        if n:
            deleted += 1
        else:
            skipped += 1
            print(f"skipped (row changed or gone): tier {r['id']}")
    print(f"deleted {deleted}, skipped {skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
