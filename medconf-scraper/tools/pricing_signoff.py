"""Pricing-map sign-off sheet for one source (pricing fix, Dec 2026). READ-ONLY: reads the stored rows and prices, opens
each live event page in a real browser, runs the source's pricing map and writes a side-by-side sheet. Writes nothing to
the database.

    cd medconf-scraper && ./.venv/bin/python tools/pricing_signoff.py --source 17 [--limit 40]
    ... --maps test --out ../reports/pricing_pilot/test48   (the 48 shortlisted sources' test maps, 16 Dec 2026)

Output: reports/pricing_pilot/signoff/source_<id>.md (+ .json). Per event: what is stored now (old way) next to what
the pricing map reads, and a verdict per price: same / new / changed / gone. 'Read incomplete' means the new way would
keep the stored prices unchanged.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OUT = Path(__file__).resolve().parent.parent.parent / "reports" / "pricing_pilot" / "signoff"


def _key(t):
    return (" ".join(str(t.get("tier_label") or "").split()).lower(), float(t.get("price_gbp") or 0),
            (t.get("currency") or "").upper())


def _fmt(t):
    return f"{t.get('currency') or ''} {float(t.get('price_gbp') or 0):,.2f}".strip()


def compare(stored, new):
    """[(label, stored, new, verdict)] matched by label (the same price first when a label appears more than once -
    ESGO lists "Student · Early-bird rate" for members AND non-members), every stored price kept in the sheet."""
    rows, left = [], defaultdict(list)
    for t in stored:
        left[_key(t)[0]].append(t)
    for t in new:
        lab = _key(t)[0]
        pool = left.get(lab) or []
        old = next((o for o in pool if _key(o)[1:] == _key(t)[1:]), None) or (pool[0] if pool else None)
        if old is None:
            rows.append((t.get("tier_label"), "", _fmt(t), "new"))
            continue
        pool.remove(old)
        verdict = "same" if _key(old)[1:] == _key(t)[1:] else "changed"
        rows.append((t.get("tier_label"), _fmt(old), _fmt(t), verdict))
    for pool in left.values():
        for old in pool:
            rows.append((old.get("tier_label"), _fmt(old), "", "gone"))
    return rows


def render(url: str, page) -> str | None:
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        try:
            page.wait_for_load_state("networkidle", timeout=15_000)
        except Exception:  # noqa: BLE001
            pass
        return page.content()
    except Exception as e:  # noqa: BLE001
        print(f"  could not open {url}: {type(e).__name__}")
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=int, required=True)
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--maps", choices=("live", "test"), default="live",
                    help="live = extractors/pricing_maps.MAPS; test = extractors/pricing_maps_test.TEST_MAPS")
    ap.add_argument("--budget-seconds", type=int, default=0, help="stop opening new events after this long (0 = no limit)")
    ap.add_argument("--out", default=None, help="output folder (default reports/pricing_pilot/signoff)")
    a = ap.parse_args()
    out = Path(a.out).resolve() if a.out else OUT

    from database import supabase
    from extractors.pricing_step import read_prices, browser_render
    if a.maps == "test":
        from extractors.pricing_maps_test import TEST_MAPS as MAPS
    else:
        from extractors.pricing_maps import MAPS
    pmap = MAPS.get(a.source)
    if pmap is None:
        print(f"source {a.source} has no pricing map ({a.maps} maps)")
        return 2
    confs = (supabase.table("conferences").select("id,conference_name,source_url,start_date,end_date")
             .eq("source_id", a.source).eq("archived", False).order("start_date").limit(a.limit).execute().data or [])
    ids = [c["id"] for c in confs]
    tiers = defaultdict(list)
    if ids:
        for t in (supabase.table("pricing_tiers").select("conference_id,tier_label,price_gbp,currency")
                  .in_("conference_id", ids).execute().data or []):
            tiers[t["conference_id"]].append(t)

    from playwright.sync_api import sync_playwright
    events, counts = [], defaultdict(int)
    with sync_playwright() as pw:
        br = pw.chromium.launch(headless=True)
        page = br.new_page()
        import time
        t0, skipped = time.monotonic(), 0
        for c in confs:
            if a.budget_seconds and time.monotonic() - t0 > a.budget_seconds:
                skipped += 1
                continue
            url = c.get("source_url")
            stored = tiers.get(c["id"], [])
            try:
                html = render(url, page) if url else None
                res = read_prices(pmap, html, url or "", event=c,
                                  render=browser_render(page) if pmap.booking_render else None)
            except Exception as e:  # noqa: BLE001 - one broken event page never stops the sheet
                print(f"  {c['id']}: browser failed ({type(e).__name__}); new browser page")
                try:
                    page.close()
                except Exception:  # noqa: BLE001
                    pass
                page = br.new_page()
                events.append({"id": c["id"], "name": c["conference_name"], "url": url, "start": c.get("start_date"),
                               "outcome": "read incomplete: stored prices kept",
                               "notes": [f"browser failed ({type(e).__name__})"],
                               "rows": [(t.get("tier_label"), _fmt(t), "(kept)", "kept") for t in stored]})
                counts["incomplete_events"] += 1
                continue
            if res.complete:
                rows = compare(stored, res.tiers)
                for r in rows:
                    counts[r[3]] += 1
                outcome = "read complete"
            else:
                rows = [(t.get("tier_label"), _fmt(t), "(kept)", "kept") for t in stored]
                counts["incomplete_events"] += 1
                outcome = "read incomplete: stored prices kept"
            events.append({"id": c["id"], "name": c["conference_name"], "url": url, "start": c.get("start_date"),
                           "outcome": outcome, "notes": res.notes, "rows": rows})
            print(f"  {c['id']} {str(c['conference_name'])[:50]!r}: {outcome}, {len(res.tiers)} read, {len(stored)} stored")
        br.close()

    out.mkdir(parents=True, exist_ok=True)
    md = [f"# Pricing sign-off: source {a.source}", "",
          f"Checked {date.today().isoformat()} on the live site, {len(events)} live events (read-only)."
          + (f" {skipped} more not opened (time budget)." if skipped else ""), "",
          f"Map: location `{pmap.location}`" + (f", section `{pmap.section}`" if pmap.section else "")
          + f", layout `{pmap.layout}`.", "",
          "| Verdict | Count |", "| --- | --- |"]
    for k in ("same", "new", "changed", "gone", "incomplete_events"):
        md.append(f"| {k.replace('_', ' ')} | {counts.get(k, 0)} |")
    for e in events:
        md += ["", f"## {e['name']} ({e['start']})", "", f"[event page]({e['url']}) - {e['outcome']}", ""]
        if e["rows"]:
            md += ["| Price | Stored now | New way | Verdict |", "| --- | --- | --- | --- |"]
            md += [f"| {str(r[0]).replace('|', '/')} | {r[1]} | {r[2]} | {r[3]} |" for r in e["rows"]]
        else:
            md.append("No prices stored and none read.")
        if e["notes"]:
            md.append("")
            md.append("Notes: " + "; ".join(e["notes"]))
    (out / f"source_{a.source}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out / f"source_{a.source}.json").write_text(json.dumps(events, indent=1, default=str), encoding="utf-8")
    print(f"wrote {out / f'source_{a.source}.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
