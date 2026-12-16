"""Refresh RCoA (source 40) from Rai's Mac (Rai's RCoA flags, 2026-12-16).

RCoA is not on the nightly GitHub scrape: rcoa.ac.uk's Cloudflare check refuses GitHub's servers, so the source stays
inactive (scraper_sources.active = false) and is run from the Mac when Rai asks.

  ./.venv/bin/python tools/rcoa_refresh.py                 # DRY RUN: reads RCoA, writes NOTHING, prints a before/after
  ./.venv/bin/python tools/rcoa_refresh.py --apply         # the normal scrape of source 40 (scraper.scrape_source)

Dry run: opens the RCoA listing and every event page in the same browser the scraper uses, reads dates, location, CPD
and fee pictures (vision), and compares with what MedConf stores now: new events, events no longer listed, and per
event the stored vs newly read prices. Descriptions are not generated in the dry run (no text model calls).
--apply: scrape_source(recheck_all=True) for source 40 as main.py --run-now --recheck-all does for an active source (same data contract,
same database.py writes), then logs the run. Run with the production environment (DATA_CONTRACT_SOURCES=all).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SOURCE_ID = 40


def _fmt_tiers(tiers) -> str:
    if not tiers:
        return "none"
    return "; ".join(f"{t.get('tier_label')} {t.get('currency') or 'GBP'} {float(t.get('price_gbp') or 0):,.2f}"
                     for t in tiers)


def _key(u) -> str:
    return str(u or "").split("?")[0].split("#")[0].rstrip("/").lower()


def dry_run() -> int:
    from database import supabase as db
    from browser import BrowserController
    from extractors.rcoa import RCoAExtractor
    stored = (db.table("conferences").select("id,conference_name,start_date,end_date,city,venue_name,cpd_points,"
                                            "source_url,booking_url,pricing_tiers(tier_label,price_gbp,currency)")
              .eq("source_id", SOURCE_ID).eq("archived", False).order("start_date").execute().data or [])
    by_url = {}
    for r in stored:
        for u in (r.get("source_url"), r.get("booking_url")):
            if u:
                by_url[_key(u)] = r
    t0 = time.time()
    br = BrowserController()
    br.launch()
    try:
        ext = RCoAExtractor({"id": SOURCE_ID, "source_name": "Royal College of Anaesthetists"})
        ext.browser = br
        shells = ext.list_shells_override() or []
        print(f"DRY RUN (nothing written): {len(shells)} events listed on rcoa.ac.uk, {len(stored)} live on MedConf\n")
        seen = set()
        for sh in shells:
            pg = ext._nav(sh["booking_url"])
            d = ext.extract_detail(pg, sh, lambda prompt: None) if pg is not None else {}
            old = by_url.get(_key(sh["booking_url"]))
            if old:
                seen.add(old["id"])
            tag = "NEW  " if not old else "[%s]" % old["id"]
            print(f"{tag} {sh['title']}  {d.get('start_date') or sh.get('start_date')}"
                  f"..{d.get('end_date') or ''}  {d.get('city') or d.get('venue_name') or ''}  CPD {d.get('cpd_points')}")
            print(f"        {sh['booking_url']}")
            if old:
                print(f"        stored: {old.get('start_date')}..{old.get('end_date') or ''}  "
                      f"{old.get('city') or old.get('venue_name') or ''}  CPD {old.get('cpd_points')}")
                print(f"        prices stored: {_fmt_tiers(old.get('pricing_tiers'))}")
            print(f"        prices read:   {_fmt_tiers(d.get('pricing_tiers'))}")
        gone = [r for r in stored if r["id"] not in seen]
        if gone:
            print("\nOn MedConf but no longer listed by RCoA (archived after 14 days unseen, or when their date passes):")
            for r in gone:
                print(f"  [{r['id']}] {r['conference_name']} {r.get('start_date')}  {r.get('source_url')}")
    finally:
        try:
            br.close()
        except Exception:  # noqa: BLE001
            pass
    print(f"\nelapsed {time.time() - t0:.0f} s")
    return 0


def apply() -> int:
    from database import supabase as db
    from logger import log_scrape_run
    from scraper import scrape_source, finish_shape
    src = db.table("scraper_sources").select("*").eq("id", SOURCE_ID).execute().data
    if not src:
        print("source 40 not found")
        return 1
    t0 = time.time()
    # recheck_all: re-read every event page each run (RCoA is ~25 events, minutes). Without it a stored event whose page
    # hasn't changed is skipped, so a fixed picture reader would only reach it at its weekly re-read (16 Dec 2026).
    summary = finish_shape(scrape_source(src[0], recheck_all=True))
    log_scrape_run(summary)
    print({k: summary.get(k) for k in ("status", "events_found", "events_new", "events_updated", "events_skipped",
                                       "error_message") if k in summary})
    print(f"elapsed {time.time() - t0:.0f} s")
    return 0 if summary.get("status") in ("success", "partial", "verified_empty") else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="scrape and save (default: dry run, nothing written)")
    args = ap.parse_args(argv)
    return apply() if args.apply else dry_run()


if __name__ == "__main__":
    raise SystemExit(main())
