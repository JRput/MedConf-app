"""EV-L3 (owner 2026-12-14): put the reviewed RCPCH (31) / RCPath (26) rows on the place the FIXED readers produce.

  * RCPCH AAC Training Day rows: the location field says "Online" -> event_format 'online', venue / city / region / country NULL
    (the stored city "London" came from the remediator's 2026-10-21 bare known-city heuristic reading the site footer).
  * RCPath external events: the `.event-panel` "Address:" line (and the banner "To be held in London") -> the place it names,
    or 'online' for "Virtual event, United Kingdom".
  * scraper_sources 31: listing URL /events -> /news-events/events (the old URL 301-redirects there).

Only the REVIEWED ids below are ever written. For each one the tool fetches the row's own page (one request per row, >= 2 s
apart), runs the source's fixed reader on it, canonicalises the place with location.normalise and prints stored -> planned.

Dry run (default): prints the table and the listing-URL plan. Never writes.
--apply: each changed row through database.patch_conference (the one writer of conferences; contract judgement, every removed or
         replaced value copied to data_quarantine first), compare-and-swap on the five place columns as read, run id
         `repair-online-location-20261214`; then the one-row scraper_sources update, conditioned on the old URL.
--ids 3128,3131: restrict to some reviewed ids (an id outside the reviewed list is refused).

Run from medconf-scraper/:  ./.venv/bin/python tools/repair_online_location.py [--apply] [--ids ...]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RUN_ID = "repair-online-location-20261214"
REVIEWED = {3128: 31, 3131: 31, 3133: 31, 2997: 31, 5984: 26, 5985: 26, 5986: 26, 5987: 26}
PLACE = ("event_format", "venue_name", "city", "region", "country")
COLS = "id,source_id,conference_name,source_url,archived," + ",".join(PLACE)
LISTING = {
    "id": 31,
    "base_url": ("https://www.rcpch.ac.uk/events", "https://www.rcpch.ac.uk/news-events/events"),
    "pagination_template": ("https://www.rcpch.ac.uk/events?page={n}", "https://www.rcpch.ac.uk/news-events/events?page={n}"),
}
MIN_GAP_S = 2.1


def read_place(source_id: int, html: str, page) -> dict:
    """The fixed reader's place for one page: {'event_format', 'venue_name', 'city', 'region', '_loc_text'}."""
    page.set_content(html)
    if source_id == 31:
        from extractors.rcpch import RCPCHExtractor
        ext = RCPCHExtractor.__new__(RCPCHExtractor)
        fields = ext._read_fields(page)
        out = ext._extract_venue(fields.get("location_text"), fields.get("body_text", ""))
        out["_loc_text"] = fields.get("location_text")
        return out
    if source_id == 26:
        from extractors.rcpath import RCPathExtractor
        ext = RCPathExtractor.__new__(RCPathExtractor)
        banner = ext._extract_banner(page)
        out = ext._extract_venue(page, banner.get("location_hint"))
        out["_loc_text"] = banner.get("location_hint")
        return out
    raise ValueError(f"source {source_id} is not covered by this tool")


def plan(stored: dict, reading: dict, address_text=None) -> dict:
    """The five place columns the fixed reader implies, or {} when the reader found nothing (the stored row stays)."""
    fmt = reading.get("event_format")
    if fmt == "online":
        return {"event_format": "online", "venue_name": None, "city": None, "region": None, "country": None}
    if fmt == "in_person" and (reading.get("city") or reading.get("venue_name") or reading.get("region")):
        import location
        r = location.normalise(reading.get("venue_name"), reading.get("city"), reading.get("region"), address_text,
                               "in_person", stored.get("conference_name"))
        return {"event_format": "in_person", "venue_name": r.venue_name, "city": r.city, "region": r.region,
                "country": r.country}
    return {}


def changes(stored: dict, target: dict) -> dict:
    return {k: v for k, v in target.items() if (stored.get(k) or None) != (v or None)}


def _t(v, n=34):
    s = "∅" if v in (None, "") else str(v).replace("\n", " ")
    return s if len(s) <= n else s[: n - 1] + "…"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--ids", help="comma-separated subset of the reviewed ids")
    a = ap.parse_args(argv)
    ids = sorted(REVIEWED)
    if a.ids:
        ids = sorted(int(x) for x in a.ids.split(",") if x.strip())
        bad = [i for i in ids if i not in REVIEWED]
        if bad:
            sys.exit(f"refusing: ids {bad} are not in the reviewed list {sorted(REVIEWED)}")

    import database                                   # lazy: opens the Supabase client (reads only in a dry run)
    from extractors.http_fetch import fetch_html
    from evidence import EvidenceText, text_from_html

    rows = {r["id"]: r for r in (database.supabase.table("conferences").select(COLS).in_("id", ids).execute().data or [])}
    missing = [i for i in ids if i not in rows]
    if missing:
        print(f"rows not found: {missing}")

    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    page = browser.new_page()
    last_hit: dict = {}
    plans = []
    try:
        for cid in ids:
            row = rows.get(cid)
            if row is None:
                continue
            if row.get("source_id") != REVIEWED[cid]:
                print(f"{cid}: source {row.get('source_id')} != reviewed {REVIEWED[cid]} - skipped")
                continue
            url = row.get("source_url") or ""
            host = urlparse(url).netloc
            wait = MIN_GAP_S - (time.monotonic() - last_hit.get(host, 0.0))
            if wait > 0:
                time.sleep(wait)
            html = fetch_html(url)
            last_hit[host] = time.monotonic()
            if not html:
                print(f"{cid}: page fetch failed ({url}) - skipped")
                continue
            reading = read_place(row["source_id"], html, page)
            address = reading.get("_loc_text") if row["source_id"] == 31 else None
            target = plan(row, reading, address)
            plans.append((row, reading, target, changes(row, target), html))
    finally:
        browser.close()
        pw.stop()

    print("id\tsrc\tarch\tfield\tstored -> planned\t(reader location text)")
    n_changes = 0
    for row, reading, target, diff, _ in plans:
        if not diff:
            print(f"{row['id']}\t{row['source_id']}\t{row.get('archived')}\t-\tno change\t({_t(reading.get('_loc_text'), 60)})")
            continue
        for k in PLACE:
            if k in diff:
                n_changes += 1
                print(f"{row['id']}\t{row['source_id']}\t{row.get('archived')}\t{k}\t{_t(row.get(k))} -> {_t(diff[k])}"
                      f"\t({_t(reading.get('_loc_text'), 60)})")

    src = (database.supabase.table("scraper_sources").select("id,base_url,pagination_template")
           .eq("id", LISTING["id"]).execute().data or [{}])[0]
    listing_patch = {}
    for col in ("base_url", "pagination_template"):
        old, new = LISTING[col]
        if src.get(col) == old:
            listing_patch[col] = new
            print(f"scraper_sources {LISTING['id']}\t{col}\t{old} -> {new}")
        elif src.get(col) == new:
            print(f"scraper_sources {LISTING['id']}\t{col}\talready {new}")
        else:
            print(f"scraper_sources {LISTING['id']}\t{col}\tunexpected {src.get(col)!r} - left alone")

    rows_changed = sum(1 for p in plans if p[3])
    print(f"\nrows read={len(plans)} rows to change={rows_changed} field changes={n_changes} "
          f"listing columns to change={len(listing_patch)}")
    if not a.apply:
        return 0

    import data_contract
    off = sorted({r["source_id"] for r, _, _, d, _ in plans if d and not data_contract.contract_on(r["source_id"])})
    if off:
        # the holding-table copies are made by the contract-on write path only (production: DATA_CONTRACT_SOURCES=all)
        sys.exit(f"refusing to apply: the data contract is off for source(s) {off}; "
                 f"run with {data_contract.ENV_SWITCH}=all so every removed value is copied to data_quarantine first")
    database.set_run_id(RUN_ID)
    applied = skipped = 0
    for row, _reading, target, diff, html in plans:
        if not diff:
            continue
        ctx = database.tool_context("repair_online_location", row["source_id"],
                                    corpus=[EvidenceText(row["source_url"], "own_page", "page", text_from_html(html))])
        expected = {k: row.get(k) for k in PLACE}
        if database.patch_conference(row["id"], dict(target), expected=expected, ctx=ctx):
            applied += 1
            print(f"patched {row['id']}")
        else:
            skipped += 1
            print(f"row {row['id']} changed since read (or refused by the contract) - skipped")
    if listing_patch:
        q = database.supabase.table("scraper_sources").update(listing_patch).eq("id", LISTING["id"])
        for col in listing_patch:
            q = q.eq(col, LISTING[col][0])
        res = q.execute()
        print(f"scraper_sources {LISTING['id']} listing URL {'updated' if res.data else 'NOT updated (changed since read)'}")
    print(f"applied {applied}, skipped {skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
