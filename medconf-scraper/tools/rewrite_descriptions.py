"""Rewrite live event descriptions to the owner's brief format (TICKET_DESCRIPTIONS, owner update 2026-12-05 evening).

Per row (description_rewrite.process_row): read the event's own page exactly as the scraper does
(description_pages.get_event_page), then
  - unchanged_ok  the stored text passes the check and is not a copy of the page;
  - rewritten     any failing / thin / copied text becomes ONE plain 2-3 sentence paragraph in our own words,
                  every claim checked against the page (validator + LLM claim check, one retry);
  - blank         ONLY when the page has no usable text, or a junk stored text could not be fixed;
  - left          the page could not be fetched / was refused (row untouched), or a non-junk old text was kept
                  after two failed attempts ('kept:validation_failed').

Dry run is the default and writes nothing. --apply writes through description_backup.write_with_backup
(compare-and-swap on the old text, old text backed up for 30 days) under one run_id.

  ./.venv/bin/python tools/rewrite_descriptions.py --ids 2579,1467          # dry run, chosen rows
  ./.venv/bin/python tools/rewrite_descriptions.py --ids 2579 --random 10   # plus 10 random live rows
  ./.venv/bin/python tools/rewrite_descriptions.py --source 26 --limit 20   # dry run, one source
  ./.venv/bin/python tools/rewrite_descriptions.py --apply [selection]      # the foreman only

Each run writes reports/descriptions/rewrite_dryrun_<stamp>.jsonl (rewrite_apply_<stamp>.jsonl with --apply): one line
per row (id, url, how, model, tokens, action, reason, old/new text) and prints a per-source summary
(rewritten / unchanged_ok / blank + reason / left), tokens and wall time.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT_DIR = ROOT.parent / "reports" / "descriptions"
SAMPLE_SEED = 20261205
BLANK_NOTE = "— blank: organiser summary sentence shown —"


def _page(client, table, select, flt=None):
    rows, o = [], 0
    while True:
        q = client.table(table).select(select)
        if flt:
            q = flt(q)
        b = q.order("id").range(o, o + 999).execute().data
        rows += b
        if len(b) < 1000:
            break
        o += 1000
    return rows


def _client():
    from dotenv import load_dotenv
    from supabase import create_client
    load_dotenv(ROOT / ".env")
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])


def has_quality_column(client) -> bool:
    try:
        client.table("conferences").select("description_quality").limit(1).execute()
        return True
    except Exception:  # noqa: BLE001
        return False


def load_world(client):
    rows = _page(client, "conferences", "*", lambda q: q.eq("archived", False))
    prices = defaultdict(list)
    for t in _page(client, "pricing_tiers", "conference_id,price_gbp"):
        if t.get("price_gbp") is not None:
            prices[t["conference_id"]].append(float(t["price_gbp"]))
    soc = {s["id"]: s["society"] for s in client.table("scraper_sources").select("id,society").execute().data}
    for r in rows:
        r["_society"] = soc.get(r.get("source_id"))          # in memory only: the row's own organiser for the check
    return rows, prices, soc


def select_rows(rows, ids=None, source=None, random_n=0, limit=None, seed=SAMPLE_SEED):
    """Rows to process: --ids (any live row), else --source; plus --random N further live rows; --limit caps."""
    picked = []
    if ids is not None:
        picked = [r for r in rows if r["id"] in ids]
    elif source is not None:
        picked = [r for r in rows if r.get("source_id") == source]
    if random_n:
        rng = random.Random(seed)
        have = {r["id"] for r in picked}
        pool = [r for r in rows if r["id"] not in have and (source is None or r.get("source_id") == source)]
        picked += rng.sample(pool, min(random_n, len(pool)))
    elif ids is None and source is None:
        picked = list(rows)
    return picked[:limit] if limit else picked


def process(selected, sources, prices, llm, workers=4, process_row=None, browser=None):
    from description_rewrite import process_row as _pr
    pr = process_row or _pr

    def one(r):
        src = sources.get(r.get("source_id")) or {"id": r.get("source_id")}
        res = pr({**r, "_society": src.get("society")}, source=src, llm=llm, prices=prices.get(r["id"]),
                 browser=browser)
        return r, res

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        return list(ex.map(one, selected))


def apply_one(client, row, res, run_id, quality_col=False):
    """'rewritten' / 'blanked' / 'skipped_changed' / 'left' (via description_backup.write_with_backup)."""
    if res.action not in ("rewritten", "blank"):
        return "left"
    from description_backup import write_with_backup
    new = res.new_text if res.action == "rewritten" else None
    ok = write_with_backup(client, row["id"], old_text=row.get("description"), new_text=new,
                           new_quality="ok" if res.action == "rewritten" else "blanked",
                           run_id=run_id, reason=res.reason)
    return ("rewritten" if res.action == "rewritten" else "blanked") if ok else "skipped_changed"


def summarise(results, soc):
    """{source label: Counter(action / 'blank:<reason>')} for the per-source summary."""
    out = defaultdict(Counter)
    for r, res in results:
        label = str(soc.get(r.get("source_id"), r.get("source_id")))
        key = res.action if res.action != "blank" else "blank:" + res.reason.split(":", 1)[-1][:40]
        out[label][key] += 1
    return out


def render_table(results):
    L = ["| id | action | reason | old -> new |", "|---|---|---|---|"]
    for r, res in results:
        old = (r.get("description") or "(empty)").strip().replace("|", "/")
        new = (res.new_text or "(no change)" if res.action != "blank" else "(blank)").replace("|", "/")
        L.append(f"| {r['id']} | {res.action} | {res.reason} | OLD: {old} -> NEW: {new} |")
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", help="comma-separated conference ids (any live row)")
    ap.add_argument("--source", type=int)
    ap.add_argument("--random", type=int, default=0, help="N extra random live rows")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--apply", action="store_true", help="write via write_with_backup; default is a dry run")
    a = ap.parse_args()

    t0 = time.time()
    client = _client()
    rows, prices, soc = load_world(client)
    sources = {s["id"]: s for s in client.table("scraper_sources").select("*").execute().data}
    ids = {int(x) for x in a.ids.split(",")} if a.ids else None
    selected = select_rows(rows, ids, a.source, a.random, a.limit)
    if ids:
        missing = ids - {r["id"] for r in selected}
        if missing:
            print(f"note: ids not live / not found: {sorted(missing)}")
    mode = "APPLY" if a.apply else "dry-run"
    print(f"live rows {len(rows)}; selected {len(selected)}; mode={mode}")

    from description_rewrite import make_llm
    results = process(selected, sources, prices, make_llm(), a.workers)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = f"rewrite-{stamp}"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = OUT_DIR / f"rewrite_{'apply' if a.apply else 'dryrun'}_{stamp}.jsonl"
    tot = Counter()
    models = Counter()
    with open(log_path, "w", encoding="utf-8") as fh:
        for r, res in results:
            line = {**res.log_fields(r["id"]), "old_text": r.get("description"), "new_text": res.new_text,
                    "checks": res.checks, "seconds": round(res.seconds, 1)}
            if a.apply:
                line["applied"] = apply_one(client, r, res, run_id)
                tot["applied:" + line["applied"]] += 1
            fh.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
            tot["tokens"] += res.tokens
            tot["calls"] += res.calls
            if res.model:
                models[res.model] += 1
    print(f"log: {log_path}" + (f"  run_id: {run_id}" if a.apply else ""))
    print("per source:")
    for label, c in sorted(summarise(results, soc).items()):
        print(f"  {label}: " + ", ".join(f"{k}={v}" for k, v in c.most_common()))
    print("totals: " + ", ".join(f"{k}={v}" for k, v in Counter(res.action for _, res in results).most_common()))
    blanks = [(r["id"], res.reason) for r, res in results if res.action == "blank"]
    if blanks:
        print("blanks: " + "; ".join(f"{i}: {why}" for i, why in blanks))
    if a.apply:
        print("applied: " + ", ".join(f"{k[8:]}={v}" for k, v in tot.items() if k.startswith("applied:")))
    print(f"models: {dict(models)}; LLM calls {tot['calls']}; tokens {tot['tokens']}; wall {time.time() - t0:.0f}s")
    if not a.apply:
        print(render_table(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
