"""Rewrite live event descriptions to the owner's brief format (TICKET_DESCRIPTIONS, owner update 2, round C).

Runs on description_batch.run_batch: stored page text is reused (no second fetch), a description is rewritten only when its page
fingerprint changed or the text is broken / junk / missing, 5-8 events run at once behind one rate limiter, with a nightly AI budget
and a queue (new and upcoming events first, the rest carried to the next night). Per row (description_rewrite.process_row):
  - remembered    same page fingerprint as the last decision: skipped, zero AI;
  - unchanged_ok  the stored text passes the check and is not a copy of the page;
  - rewritten     failing / thin / copied text becomes ONE plain 2-3 sentence paragraph in our own words, every claim checked against
                  the page in code (one AI call per event);
  - blank         ONLY when junk text could not be fixed or the page has no usable text;
  - left          the page could not be fetched / was refused, or a non-junk old text was kept after a rejected draft.
Failures carry a code: timeout, empty_answer, rate_limited, llm_error, rejected_by_check, fetch_failed, page_refused, no_usable_text.

Dry run is the default and writes NOTHING (not even event_page_text). --apply writes through description_backup.write_with_backup
(compare-and-swap on the old text, old text backed up for 30 days) under one run_id and stores every page read.

  ./.venv/bin/python tools/rewrite_descriptions.py --ids 2579,1467          # dry run, chosen rows
  ./.venv/bin/python tools/rewrite_descriptions.py --ids 2579 --random 10   # plus 10 random live rows
  ./.venv/bin/python tools/rewrite_descriptions.py --source 26 --limit 20   # dry run, one source
  ./.venv/bin/python tools/rewrite_descriptions.py --apply [selection]      # the foreman only
  options: --workers 5-8 (default 6), --rpm (env DESCRIPTION_RPM, default 30), --max-calls (env DESCRIPTION_MAX_CALLS),
           --max-minutes (env DESCRIPTION_MAX_MINUTES), --force (ignore the remembered fingerprint)

Each run writes reports/descriptions/rewrite_dryrun_<stamp>.jsonl (rewrite_apply_<stamp>.jsonl with --apply): one line per row (id,
url, how, model, tokens, action, reason, code, applied; e-mail addresses / phones redacted in the text excerpts) and prints a per-source
summary, failure codes, tokens and wall time.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict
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


def _redact(t):
    from tools.description_trial import redact
    return redact(t)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", help="comma-separated conference ids (any live row)")
    ap.add_argument("--source", type=int)
    ap.add_argument("--random", type=int, default=0, help="N extra random live rows")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=6, help="5-8")
    ap.add_argument("--rpm", type=int, default=None)
    ap.add_argument("--max-calls", type=int, default=None)
    ap.add_argument("--max-minutes", type=float, default=None)
    ap.add_argument("--force", action="store_true", help="rewrite the selected rows even when their page fingerprint is unchanged")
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

    from description_batch import run_batch
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = f"rewrite-{stamp}"
    report = run_batch(client, selected, sources=sources, apply=a.apply, run_id=run_id, workers=a.workers, rpm=a.rpm,
                       max_calls=a.max_calls, max_minutes=a.max_minutes, prices_by_conf=prices,
                       force_ids=[r["id"] for r in selected] if a.force else ())

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = OUT_DIR / f"rewrite_{'apply' if a.apply else 'dryrun'}_{stamp}.jsonl"
    with open(log_path, "w", encoding="utf-8") as fh:
        for r in report.rows:
            line = {"id": r.id, "url": r.url, "how": r.page_how, "page_outcome": r.page_outcome, "stored_text": r.stored_text,
                    "decision": r.decision, "model": r.model, "tokens": r.tokens, "action": r.action, "reason": r.reason,
                    "calls": r.calls, "code": r.code, "applied": r.applied, "seconds": r.seconds, "page_seconds": r.page_seconds,
                    "ai_seconds": r.ai_seconds, "old_text": _redact(r.old_text), "new_text": _redact(r.new_text)}
            fh.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
    t = report.totals
    print(f"log: {log_path}" + (f"  run_id: {run_id}" if a.apply else ""))
    per = defaultdict(Counter)
    for r in report.rows:
        key = r.action if r.action != "blank" else "blank:" + (r.reason or "").split(":", 1)[-1][:40]
        per[r.source or "?"][key] += 1
    print("per source:")
    for label, c in sorted(per.items()):
        print(f"  {label}: " + ", ".join(f"{k}={v}" for k, v in c.most_common()))
    print("totals: " + ", ".join(f"{k}={v}" for k, v in Counter(t["actions"]).most_common()))
    if t["codes"]:
        print("failure codes: " + ", ".join(f"{k}={v}" for k, v in sorted(t["codes"].items())))
    blanks = [(r.id, r.reason) for r in report.rows if r.action == "blank"]
    if blanks:
        print("blanks: " + "; ".join(f"{i}: {why}" for i, why in blanks))
    print("applied: " + ", ".join(f"{k}={v}" for k, v in sorted(t["applied"].items())))
    if t["carried_over"]:
        print(f"carried over to the next run: {t['carried_over']} (budget stop: {t['budget_stop']})")
    print(f"AI calls {t['calls']}; tokens {t['tokens']}; remembered {t['remembered']}; wall {time.time() - t0:.0f}s "
          f"(pages {t['phase1_seconds']}s, decide+write {t['phase2_seconds']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
