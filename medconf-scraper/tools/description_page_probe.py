"""Read-only probe of description_pages.get_event_page (TICKET_DESCRIPTIONS Phase B1).

For N random live rows per active source it reads the event's own page and prints, per source, the outcome
(ok / no_usable_text / refused / fetch_failed), how it was read and how many characters of text came back,
then the totals. Writes nothing to the database.

  ./.venv/bin/python tools/description_page_probe.py                      # 3 rows per active source
  ./.venv/bin/python tools/description_page_probe.py --per-source 2
  ./.venv/bin/python tools/description_page_probe.py --sources 17,18,51 --per-source 5 --show
  ./.venv/bin/python tools/description_page_probe.py --ids 3071,2443

--show prints the first 300 characters of each text. --seed fixes the sample.
"""
from __future__ import annotations

import argparse
import os
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

COLS = "id,source_id,conference_name,source_url,booking_url,organiser_url,start_date"


def _client():
    from dotenv import load_dotenv
    from supabase import create_client
    load_dotenv(ROOT / ".env")
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])


def _rows(client, flt=None):
    out, o = [], 0
    while True:
        q = client.table("conferences").select(COLS).eq("archived", False)
        if flt:
            q = flt(q)
        b = q.order("id").range(o, o + 999).execute().data
        out += b
        if len(b) < 1000:
            return out
        o += 1000


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-source", type=int, default=3)
    ap.add_argument("--sources", help="comma-separated source ids (default: every active source with live rows)")
    ap.add_argument("--ids", help="comma-separated conference ids (overrides the sampling)")
    ap.add_argument("--seed", type=int, default=20261206)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)

    import description_pages as P
    client = _client()
    rows = _rows(client)
    sources = {s["id"]: s for s in client.table("scraper_sources").select("id,source_name,society,active").execute().data}
    P.set_world(None)
    world = P.get_world()

    if a.ids:
        want = {int(x) for x in a.ids.split(",") if x.strip()}
        picks = [r for r in rows if r["id"] in want]
    else:
        only = {int(x) for x in a.sources.split(",")} if a.sources else None
        by = defaultdict(list)
        for r in rows:
            sid = r.get("source_id")
            s = sources.get(sid)
            if sid is None or not s or (only is None and not s.get("active")) or (only and sid not in only):
                continue
            by[sid].append(r)
        rng = random.Random(a.seed)
        picks = []
        for sid, rs in sorted(by.items()):
            rng.shuffle(rs)
            picks += rs[:a.per_source]

    browser = P.PageBrowser()

    def one(r):
        res = P.get_event_page(r, source=sources.get(r.get("source_id")), browser=browser, world=world)
        return r, res

    with ThreadPoolExecutor(max_workers=max(1, a.workers)) as ex:
        results = list(ex.map(one, picks))
    browser.close()

    per = defaultdict(list)
    for r, res in results:
        per[r["source_id"]].append((r, res))
    totals = Counter()
    print(f"{'src':>4} {'name':<26} {'ok':>3} {'nut':>3} {'ref':>3} {'ff':>3}  rows (id: outcome/how/chars [detail])")
    for sid in sorted(per):
        c = Counter(res.outcome for _, res in per[sid])
        totals.update(c)
        name = (sources.get(sid, {}).get("source_name") or "")[:26]
        cells = "; ".join(
            f"{r['id']}: {res.outcome}/{res.how}/{len(res.text or '')}" + (f" [{(res.detail or '')[:60]}]" if res.detail else "")
            for r, res in per[sid])
        print(f"{sid:>4} {name:<26} {c['ok']:>3} {c['no_usable_text']:>3} {c['refused']:>3} {c['fetch_failed']:>3}  {cells}")
        if a.show:
            for r, res in per[sid]:
                if res.text:
                    print(f"       {r['id']} {r['conference_name'][:50]} <- {res.url}\n       {res.text[:300]!r}")
    n = sum(totals.values())
    print(f"\nTOTAL rows {n}: ok {totals['ok']}  no_usable_text {totals['no_usable_text']}  "
          f"refused {totals['refused']}  fetch_failed {totals['fetch_failed']}")
    # no_usable_text rows whose raw page carries >= 3 <p> paragraphs of >= 12 words (target 0: a miss of the reader)
    import re as _re
    from extractors.http_fetch import fetch_html
    suspect = []
    for r, res in results:
        if res.outcome != "no_usable_text":
            continue
        raw = fetch_html(res.url or r.get("source_url"), browser=None) or ""
        paras = [_re.sub(r"<[^>]+>", " ", m) for m in _re.findall(r"(?is)<p\b[^>]*>(.*?)</p>", raw)]
        n = sum(len(p.split()) >= 12 for p in paras)
        if n >= 3:
            suspect.append((r["id"], r["source_id"], n))
    print(f"no_usable_text rows with >= 3 raw <p> paragraphs of >= 12 words: {len(suspect)}  {suspect}")
    allbad = [sid for sid, v in per.items() if v and all(res.outcome in ("no_usable_text", "refused") for _, res in v)]
    if allbad:
        print("sources where every probed row is no_usable_text / refused:", ", ".join(map(str, sorted(allbad))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
