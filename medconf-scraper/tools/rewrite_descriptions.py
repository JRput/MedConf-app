"""Rewrite live event descriptions that fail the shared quality check (TICKET_DESCRIPTIONS Fix 2/3).

For every selected live row the event's OWN page is fetched (robots + identity gates, see
description_rewrite.py), cleaned, and the text chain writes 2-3 sentences from that text only.
Only a validated text is stored. When no good text can be produced the stored text is blanked (NULL: the website
then shows "The organiser hasn't published a summary") ONLY if it is harmful (description_quality.NULL_ON_NO_GOOD:
empty, junk_markup, wrong_edition, template, fees_admin, other_event, truncated); a row whose only failure is
`too_thin` or `contains_logistics` KEEPS its text (coded). --strict-blank blanks on any failure.

Dry run is the default and writes nothing to the database. --apply writes with compare-and-swap
on the description that was read (a changed row is skipped and logged) and sets
conferences.description_quality when that column exists. Transient failures (page could not be
fetched, LLM down) never change a row.

  ./.venv/bin/python tools/rewrite_descriptions.py --ids 2814,3195         # dry run, chosen rows
  ./.venv/bin/python tools/rewrite_descriptions.py --source 26 --limit 20  # dry run, one source
  ./.venv/bin/python tools/rewrite_descriptions.py --sample 50             # owner sample file
  ./.venv/bin/python tools/rewrite_descriptions.py --apply [selection]     # the foreman only

Each run writes reports/descriptions/rewrite_dryrun_<stamp>.jsonl (rewrite_apply_<stamp>.jsonl with --apply) (one line per row: id, page URL,
sha256 of the source text, model, tokens, outcome) and prints a token + wall-time summary.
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
from urllib.parse import urldefrag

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


def select_failing(rows, prices, ids=None, source=None):
    from description_rewrite import row_fails_check
    out = []
    for r in rows:
        if ids is not None and r["id"] not in ids:
            continue
        if source is not None and r.get("source_id") != source:
            continue
        reason = row_fails_check(r, prices.get(r["id"]))
        if reason:
            out.append((r, reason))
    return out


def stratified_sample(failing, n, seed=SAMPLE_SEED):
    """n rows: every reason represented, quotas roughly proportional, and within a reason the
    biggest sources first (round-robin over sources, biggest failing count first)."""
    rng = random.Random(seed)
    by_reason = defaultdict(list)
    for r, reason in failing:
        by_reason[reason].append(r)
    total = sum(len(v) for v in by_reason.values())
    if total <= n:
        return [(r, reason) for reason, v in by_reason.items() for r in v]
    quota = {k: min(len(v), max(2, round(n * len(v) / total))) for k, v in by_reason.items()}
    while sum(quota.values()) > n:       # trim the largest quota that stays >= 2
        k = max((k for k in quota if quota[k] > 2), key=lambda k: quota[k])
        quota[k] -= 1
    while sum(quota.values()) < n:       # top up where rows remain
        k = max((k for k in quota if quota[k] < len(by_reason[k])), key=lambda k: len(by_reason[k]) - quota[k])
        quota[k] += 1
    pick = []
    src_size = Counter(r.get("source_id") for r, _ in failing)
    for reason, rs in sorted(by_reason.items()):
        groups = defaultdict(list)
        for r in rs:
            groups[r.get("source_id")].append(r)
        for g in groups.values():
            rng.shuffle(g)
        order = sorted(groups, key=lambda s: (-src_size[s], str(s)))
        got = []
        while len(got) < quota[reason]:
            progressed = False
            for s in order:
                if groups[s] and len(got) < quota[reason]:
                    got.append(groups[s].pop())
                    progressed = True
            if not progressed:
                break
        pick += [(r, reason) for r in got]
    return pick


def process(rows_with_reason, rows, prices, soc, llm, workers=4):
    from description_rewrite import rewrite_row, make_browser_fetch
    import robots_gate
    browser_fetch = make_browser_fetch()
    shell = defaultdict(list)
    base_count = Counter()
    for r in rows:
        shell[r.get("source_id")].append(r.get("conference_name") or "")
        for u in {urldefrag(x)[0].rstrip("/") for x in (r.get("source_url"), r.get("booking_url"), r.get("organiser_url")) if x}:
            base_count[u] += 1

    def one(item):
        r, reason = item
        url = (r.get("source_url") or "")
        shared = bool(url) and base_count[urldefrag(url)[0].rstrip("/")] > 1
        def paced_fetch(u):
            from extractors.http_fetch import fetch_html
            try:
                robots_gate.pace(u)
            except Exception:  # noqa: BLE001
                pass
            return fetch_html(u, browser=None)

        titles = [t for t in shell[r.get("source_id")] if t and t != r.get("conference_name")]
        res = rewrite_row(r, llm, prices=prices.get(r["id"]), shell_titles=titles, shared=shared,
                          fetch=paced_fetch, browser_fetch=browser_fetch,
                          is_shared=lambda u: base_count[urldefrag(u)[0].rstrip("/")] > 1)
        return r, reason, res

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        return list(ex.map(one, rows_with_reason))


def decide(res, reason, strict_blank=False) -> str:
    """'written' / 'nulled' / 'kept' / 'left' for one result (what apply_one would do)."""
    from description_rewrite import NO_GOOD, no_good_action
    if res.outcome == "written":
        return "written"
    if res.outcome in NO_GOOD:
        return "nulled" if no_good_action(reason, strict_blank) == "null" else "kept"
    return "left"


def apply_one(client, row, res, quality_col, reason=None, strict_blank=False):
    """Compare-and-swap write. Returns 'written' / 'nulled' / 'kept' / 'skipped_changed' / 'left'.
    A kept row only gets its quality code (text untouched)."""
    kind = decide(res, reason, strict_blank)
    if kind == "left":
        return "left"
    now = datetime.utcnow().isoformat()
    if kind == "written":
        payload, q = {"description": res.new_text}, "ok"
    elif kind == "nulled":
        payload, q = {"description": None}, "blanked"
    else:
        if not quality_col or not reason:
            return "kept"
        payload, q = {}, reason
    if quality_col:
        payload["description_quality"] = q
        payload["description_checked_at"] = now
    qb = client.table("conferences").update(payload).eq("id", row["id"])
    old = row.get("description")
    qb = qb.is_("description", "null") if old is None else qb.eq("description", old)
    got = qb.execute().data
    return kind if got else "skipped_changed"


def render_sample(items, soc, stamp, totals, strict_blank=False):
    L = [f"# Description rewrite sample ({len(items)} rows, dry run {stamp})", "",
         f"Seed {SAMPLE_SEED}; stratified over reasons, biggest sources first. Nothing was written to production.",
         f"Models answered: {', '.join(f'{m} x{n}' for m, n in totals['models'].most_common()) or 'n/a'}. "
         f"Outcomes: {', '.join(f'{k} {v}' for k, v in totals['outcomes'].most_common())}.",
         f"Would happen ({'strict-blank' if strict_blank else 'default'} rule): "
         f"{', '.join(f'{k} {v}' for k, v in totals['actions'].most_common())}.", "",
         "| id | source | reason | outcome | action |", "|---|---|---|---|---|"]
    for r, reason, res in items:
        L.append(f"| {r['id']} | {soc.get(r.get('source_id'), r.get('source_id'))} | {reason} | {res.outcome} | "
                 f"{decide(res, reason, strict_blank)} |")
    L.append("")
    for r, reason, res in items:
        from description_rewrite import TRANSIENT
        act = decide(res, reason, strict_blank)
        new = (res.new_text if res.outcome == "written"
               else "— unchanged: page or model unavailable, retried later —" if res.outcome in TRANSIENT
               else f"— kept as is (coded `{reason}`) —" if act == "kept"
               else BLANK_NOTE)
        L += [f"## {r['id']} — {r.get('conference_name')}", "",
              f"- Source: {soc.get(r.get('source_id'), r.get('source_id'))} · reason: `{reason}` · outcome: `{res.outcome}`"
              + (f" ({res.detail})" if res.detail and res.outcome != "written" else ""),
              f"- Page: {res.page_url or '—'} ({res.page_which or '—'}, fetch: {res.fetch or '—'}) · model: {res.model or '—'}",
              f"- OLD: {(r.get('description') or '(empty)').strip()}",
              f"- NEW: {new}", ""]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", help="comma-separated conference ids (also rows that currently pass: not selected)")
    ap.add_argument("--source", type=int)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--sample", type=int, help="random stratified N failing rows -> reports/descriptions/sample_<N>.md")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--strict-blank", action="store_true",
                    help="NULL the stored text whenever no good rewrite is produced (default: keep too_thin / contains_logistics text)")
    ap.add_argument("--apply", action="store_true", help="write (compare-and-swap); default is a dry run")
    a = ap.parse_args()

    t0 = time.time()
    client = _client()
    rows, prices, soc = load_world(client)
    ids = {int(x) for x in a.ids.split(",")} if a.ids else None
    failing = select_failing(rows, prices, ids, a.source)
    if ids:
        missing = ids - {r["id"] for r, _ in failing}
        if missing:
            print(f"note: ids not failing the check (or not live): {sorted(missing)}")
    if a.sample:
        failing = stratified_sample(failing, a.sample)
    elif a.limit:
        failing = failing[:a.limit]
    print(f"live rows {len(rows)}; selected {len(failing)}; mode={'APPLY' if a.apply else 'dry-run'}")

    from description_rewrite import make_llm
    results = process(failing, rows, prices, soc, make_llm(), a.workers)

    quality_col = has_quality_column(client) if a.apply else False
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    totals = {"outcomes": Counter(), "models": Counter(), "pt": 0, "ct": 0, "calls": 0, "applied": Counter(),
              "actions": Counter()}
    log_path = OUT_DIR / f"rewrite_{'apply' if a.apply else 'dryrun'}_{stamp}.jsonl"
    with open(log_path, "w", encoding="utf-8") as fh:
        for r, reason, res in results:
            totals["outcomes"][res.outcome] += 1
            if res.model:
                totals["models"][res.model] += 1
            totals["pt"] += res.prompt_tokens
            totals["ct"] += res.completion_tokens
            totals["calls"] += res.calls
            totals["actions"][decide(res, reason, a.strict_blank)] += 1
            line = {**res.log_fields(r["id"]), "reason": reason, "new_text": res.new_text,
                    "old_text": r.get("description"), "seconds": round(res.seconds, 1),
                    "action": decide(res, reason, a.strict_blank)}
            if a.apply:
                line["applied"] = apply_one(client, r, res, quality_col, reason, a.strict_blank)
                totals["applied"][line["applied"]] += 1
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    wall = time.time() - t0
    if a.sample:
        path = OUT_DIR / f"sample_{a.sample}.md"
        path.write_text(render_sample(results, soc, stamp, totals, a.strict_blank), encoding="utf-8")
        print(f"sample written: {path}")
    print(f"log: {log_path}")
    print("outcomes: " + ", ".join(f"{k}={v}" for k, v in totals["outcomes"].most_common()))
    print("actions: " + ", ".join(f"{k}={v}" for k, v in totals["actions"].most_common()))
    if a.apply:
        print("applied: " + ", ".join(f"{k}={v}" for k, v in totals["applied"].most_common()))
    print(f"models: {dict(totals['models'])}")
    print(f"LLM calls {totals['calls']}; tokens prompt {totals['pt']} completion {totals['ct']} "
          f"total {totals['pt'] + totals['ct']}; wall {wall:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
