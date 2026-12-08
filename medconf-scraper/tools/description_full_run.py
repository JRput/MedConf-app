"""The FULL RUN of the description writer over every live event (TICKET_DESCRIPTIONS owner update 3, ticket E4). Two phases, run in
this order by the foreman; dry run by default, `--apply` is for the foreman only.

  --phase read     Reads (and with --apply stores, description_store.save_page) the page of every live row (archived = false, minus
                   description_quality 'blanked_wrong_info'). NO AI call: description_batch.run_batch(read_only=True). Same read path
                   as the batch: stored text reused, host-grouped httpx reads, browser retry on up to 3 browsers at once (DESCRIPTION_BROWSERS), every read saved as it is final. Community rows (source 1000)
                   and safe-fetch runs are never fetched (reported 'skipped'). Report per source: rows, ok / no_usable_text /
                   page_refused / fetch_failed (with the refusal / detail code) and read time.
  --phase write    Every live row goes through the writer ONCE, the stored "already OK" text included: every id is a force id, so
                   the remembered page fingerprints are ignored for this run. With --apply every write goes through
                   description_backup.write_with_backup under ONE run_id `fullrun-<stamp>` (undo: tools/restore_descriptions.py
                   --run-id fullrun-<stamp>). Report per source: rewritten / trimmed / unchanged_ok / kept / blank / left, the failure
                   codes (description_rewrite.FAILURE_CODES, incl. old_not_description), AI calls, tokens, minutes. At the end every
                   live description is scanned with description_quality.describes_event and the run prints
                   `live descriptions failing the positive check: N` (must be 0) and lists the ones that fail.
  --estimate       Times a seeded random sample READ (dry, read_only, nothing written) and prints a realistic estimate for the
                   whole live set with the arithmetic: the reads not yet stored (page phase) plus the AI calls from trial C
                   (41 calls for 23 AI rows = 1.78 calls per row, 14.6 s per call, 6 workers, 30 calls / minute).

Categories of the write report: rewritten (a new text), trimmed (the old text with fee / society / postcode / off-topic sentences
taken out), unchanged_ok (the writer's text equals the stored one, or the page could not be read and the stored text is fine), kept (the
writer could not produce a text and the stored one was left because it passes the positive check), blank (nothing publishable: the
row is blanked, with its reason), left (no stored text and no new one). carried / skipped / remembered are reported separately.

Selection (all phases): --source N, --ids a,b,c, --random N (seeded, --seed), --limit N; none = every live row.
Reports go to reports/descriptions/full_run_<phase>_<stamp>.md / .json / .jsonl (owner files, not committed). E-mail addresses and
phone numbers are redacted from every excerpt.

  ./.venv/bin/python tools/description_full_run.py --estimate --random 40 --seed 20261207
  ./.venv/bin/python tools/description_full_run.py --phase read --source 17                  # dry run, one source
  ./.venv/bin/python tools/description_full_run.py --phase read --apply                      # the foreman only
  ./.venv/bin/python tools/description_full_run.py --phase write --apply                     # the foreman only
  options: --workers 5-8 (default 6), --rpm (env DESCRIPTION_RPM, default 30), --max-calls, --max-minutes
"""
from __future__ import annotations

import argparse
import json
import logging
import random
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
OUT_DIR = ROOT.parent / "reports" / "descriptions"
RUN_PREFIX = "fullrun-"
EXCLUDED_QUALITY = ("blanked_wrong_info",)
PAGE_OUTCOMES = ("ok", "no_usable_text", "page_refused", "fetch_failed")
PAGE_NAME = {"refused": "page_refused"}          # PageResult.outcome -> report name
BROWSER_RETRY = ("fetch_failed", "no_usable_text")

# Trial C (applied 2026-12-06, MISSION_BOARD_DESCRIPTIONS): 50 rows, 41 AI calls in 23 AI rows, 4.0 min at 6 workers / 30 calls per
# minute, 14.6 s per AI call (reports/descriptions/trial_50_round_c.json).
TRIAL_C = {"rows": 50, "calls": 41, "ai_rows": 23, "minutes": 4.0, "workers": 6, "rpm": 30, "ai_seconds_per_call": 14.6}


def redact(t):
    from description_trial import redact as _r
    return _r(t)


def redact_obj(x):
    from description_trial import redact_obj as _r
    return _r(x)


# ---------------------------------------------------------------- selection

def select(rows, ids=None, source=None, random_n=0, limit=None, seed=0):
    """Live rows to process: --ids, else --source, else all; then --random N (seeded sample of that selection), then --limit.
    Rows coded blanked_wrong_info are never selected."""
    from rewrite_descriptions import select_rows
    live = [r for r in rows if r.get("description_quality") not in EXCLUDED_QUALITY]
    base = select_rows(live, set(ids) if ids else None, source, 0, None)
    if random_n:
        base = random.Random(seed).sample(base, min(random_n, len(base)))
    return base[:limit] if limit else base


# ---------------------------------------------------------------- categories + per-source tables

def _code_of(detail) -> str:
    """The refusal / failure code at the start of a page detail ('own_page_names_other_shell', 'weak:acronym_row', 'http 403' ...)."""
    d = (detail or "").strip()
    return re.split(r"[\s(,;]", d, maxsplit=1)[0][:48] if d else ""


def page_name(rr) -> str:
    """ok / no_usable_text / page_refused / fetch_failed, or 'skipped' / 'carried' for a row that was not read."""
    if rr.action in ("skipped", "carried"):
        return rr.action
    o = rr.page_outcome
    return PAGE_NAME.get(o, o) if o else "carried"


def write_category(rr) -> str:
    """rewritten / trimmed / unchanged_ok / kept / blank / left, or the batch's own word (carried / skipped / remembered)."""
    a = rr.action
    if a == "rewritten":
        return "trimmed" if (rr.reason or "").startswith("trimmed:") else "rewritten"
    if a == "left":
        return "kept" if (rr.old_text or "").strip() else "left"
    return a


def per_source_read(rows):
    """{source label: stats} for the read phase."""
    out = defaultdict(lambda: {"rows": 0, "ok": 0, "no_usable_text": 0, "page_refused": 0, "fetch_failed": 0, "skipped": 0,
                               "carried": 0, "stored_text": 0, "details": Counter(), "read_seconds": 0.0})
    for r in rows:
        s = out[r.source or "?"]
        s["rows"] += 1
        n = page_name(r)
        s[n] = s.get(n, 0) + 1
        if r.stored_text:
            s["stored_text"] += 1
        s["read_seconds"] += r.page_seconds or 0.0
        if n in ("no_usable_text", "page_refused", "fetch_failed"):
            s["details"][f"{n}:{_code_of(r.page_detail) or '-'}"] += 1
    return dict(out)


def per_source_write(rows):
    """{source label: stats} for the write phase."""
    out = defaultdict(lambda: {"rows": 0, "rewritten": 0, "trimmed": 0, "unchanged_ok": 0, "kept": 0, "blank": 0, "left": 0,
                               "carried": 0, "skipped": 0, "remembered": 0, "codes": Counter(), "calls": 0, "tokens": 0,
                               "seconds": 0.0})
    for r in rows:
        s = out[r.source or "?"]
        s["rows"] += 1
        c = write_category(r)
        s[c] = s.get(c, 0) + 1
        if r.code:
            s["codes"][r.code] += 1
        s["calls"] += r.calls
        s["tokens"] += r.tokens
        s["seconds"] += r.seconds or 0.0
    return dict(out)


def _fmt(d) -> str:
    return ", ".join(f"{k} {v}" for k, v in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))) or "-"


# ---------------------------------------------------------------- the positive check over every live description

def positive_scan(client=None, rows=None):
    """([(row, verdict)], errors): every live description failing describes_event (the same function as the writer, the safety net
    and the health page; description_quality.describes_event_gated, i.e. data_contract.describes_event_strict for a row whose
    source the contract is ON for). `rows` None: read the live rows from the database now."""
    import description_safety_net as net
    if rows is None:
        rows, _ = net.load_live(client)
    return net.failing_rows(rows)


# ---------------------------------------------------------------- reports

def _json_row(rr, phase):
    d = {"id": rr.id, "source": rr.source, "title": rr.title, "url": rr.url, "how": rr.page_how, "page_outcome": rr.page_outcome,
         "page_name": page_name(rr), "page_detail": redact(rr.page_detail), "stored_text": rr.stored_text, "decision": rr.decision,
         "action": rr.action, "category": write_category(rr) if phase == "write" else None, "reason": redact(rr.reason),
         "code": rr.code, "applied": rr.applied, "calls": rr.calls, "prompt_tokens": rr.prompt_tokens,
         "completion_tokens": rr.completion_tokens, "seconds": rr.seconds, "page_seconds": rr.page_seconds,
         "browser_seconds": getattr(rr, "browser_seconds", 0.0), "ai_seconds": rr.ai_seconds, "model": rr.model}
    if phase == "write":
        d.update(old_text=redact(rr.old_text), new_text=redact(rr.new_text))
    return d


def render_read_md(meta, totals, per) -> str:
    L = [f"# Full run, read phase — {meta['stamp']}", "",
         f"- mode: {'APPLIED (every page read stored in event_page_text)' if meta['apply'] else 'DRY RUN, nothing written'}; no AI calls",
         f"- rows {totals['rows']}; wall time **{meta['wall_minutes']} min** ({meta['workers']} hosts at a time; browser retries on {meta.get('browsers', 1)} browsers, one host per browser)",
         f"- page outcomes: {_fmt(meta['outcomes'])}",
         f"- stored text reused {meta['stored_text']}; pages read this run {meta['pages_read']}; budget stop: {meta.get('budget_stop') or 'none'}",
         "", "## Per source", "",
         "| source | rows | ok | no_usable_text | page_refused | fetch_failed | skipped | carried | read time (s, summed over threads) | refusal / failure codes |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for label, s in sorted(per.items()):
        L.append(f"| {label} | {s['rows']} | {s['ok']} | {s['no_usable_text']} | {s['page_refused']} | {s['fetch_failed']} | "
                 f"{s['skipped']} | {s['carried']} | {s['read_seconds']:.0f} | {_fmt(s['details'])} |")
    return "\n".join(L) + "\n"


def render_write_md(meta, totals, per, failing) -> str:
    L = [f"# Full run, write phase — {meta['stamp']}", "",
         f"- run_id: `{meta['run_id']}`",
         f"- mode: {'APPLIED, every write backed up 30 days; undo: tools/restore_descriptions.py --run-id ' + meta['run_id'] + ' --apply' if meta['apply'] else 'DRY RUN, nothing written (not even event_page_text)'}",
         f"- rows {totals['rows']}; every row forced (remembered fingerprints ignored); wall time **{meta['wall_minutes']} min** "
         f"({meta['workers']} workers, {meta['rpm']} calls / minute); budget stop: {meta.get('budget_stop') or 'none'}",
         f"- outcomes: {_fmt(meta['categories'])}", f"- written to the database: {_fmt(meta['applied'])}",
         f"- failure codes: {_fmt(meta['codes'])}",
         f"- AI calls {meta['calls']}; tokens {meta['tokens']} (prompt {meta['prompt_tokens']}, completion {meta['completion_tokens']})",
         "", f"**live descriptions failing the positive check: {meta['failing_n']}** (must be 0)"
         + ("" if meta["apply"] else " — dry run: this is today's database, the run wrote nothing"), ""]
    for f in failing:
        L.append(f"- {f['id']} ({f['source']}): {f['reason']} — {f['excerpt']}")
    L += ["", "## Per source", "",
          "| source | rows | rewritten | trimmed | unchanged_ok | kept | blank | left | carried / skipped | failure codes | AI calls | tokens | minutes (summed over workers) |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for label, s in sorted(per.items()):
        L.append(f"| {label} | {s['rows']} | {s['rewritten']} | {s['trimmed']} | {s['unchanged_ok']} | {s['kept']} | {s['blank']} | "
                 f"{s['left']} | {s['carried'] + s['skipped'] + s['remembered']} | {_fmt(s['codes'])} | {s['calls']} | {s['tokens']} | "
                 f"{s['seconds'] / 60:.1f} |")
    blanks = meta.get("blanks") or []
    L += ["", "## Blanks (every one with its reason)", ""] + ([f"- {b['id']} ({b['source']}): {b['reason']}" for b in blanks] or ["- none"])
    return "\n".join(L) + "\n"


def write_reports(out_dir, name, md, data, report_rows, phase):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.md").write_text(md)
    (out_dir / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    if report_rows is not None:
        with open(out_dir / f"{name}.jsonl", "w", encoding="utf-8") as fh:
            for rr in report_rows:
                fh.write(json.dumps(_json_row(rr, phase), ensure_ascii=False, default=str) + "\n")
    return out_dir / f"{name}.md"


# ---------------------------------------------------------------- phases

def run_read(client, rows, *, sources, apply, stamp=None, run_batch=None, out_dir=OUT_DIR, out=print, **kw):
    """The read phase: description_batch.run_batch(read_only=True). Returns (meta, report)."""
    if run_batch is None:
        from description_batch import run_batch
    stamp = stamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    t0 = time.time()
    report = run_batch(client, rows, sources=sources, apply=apply, run_id=f"{RUN_PREFIX}{stamp}", read_only=True,
                       reread_failed=True, **kw)
    per = per_source_read(report.rows)
    t = report.totals
    outcomes = Counter(page_name(r) for r in report.rows)
    meta = {"phase": "read", "stamp": stamp, "apply": apply, "run_id": f"{RUN_PREFIX}{stamp}", "workers": report.workers, "browsers": getattr(report, "browsers", 1),
            "wall_minutes": round((time.time() - t0) / 60, 1), "outcomes": dict(outcomes), "stored_text": t.get("stored_text_rows", 0),
            "pages_read": t.get("pages_read", 0), "budget_stop": t.get("budget_stop"), "ai_calls": t.get("calls", 0)}
    name = f"full_run_read_{stamp}"
    md = render_read_md(meta, t, per)
    path = write_reports(out_dir, name, md, {"meta": meta, "totals": t, "per_source": _plain(per)}, report.rows, "read")
    out(f"read phase: {t['rows']} rows in {meta['wall_minutes']} min; outcomes: {_fmt(outcomes)}; AI calls {t.get('calls', 0)}")
    out("per source (rows ok/no_usable_text/page_refused/fetch_failed):")
    for label, s in sorted(per.items()):
        out(f"  {label}: {s['rows']} {s['ok']}/{s['no_usable_text']}/{s['page_refused']}/{s['fetch_failed']}"
            + (f"  [{_fmt(s['details'])}]" if s["details"] else ""))
    out(f"report: {path}")
    return meta, report


def run_write(client, rows, *, sources, prices, apply, stamp=None, run_batch=None, scan_rows=None, out_dir=OUT_DIR, out=print, **kw):
    """The write phase: every row forced through run_batch (force_ids = every id). Returns (meta, report)."""
    if run_batch is None:
        from description_batch import run_batch
    stamp = stamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = f"{RUN_PREFIX}{stamp}"
    t0 = time.time()
    report = run_batch(client, rows, sources=sources, apply=apply, run_id=run_id, prices_by_conf=prices,
                       force_ids=[r["id"] for r in rows], reread_failed=True, **kw)
    wall = round((time.time() - t0) / 60, 1)
    per = per_source_write(report.rows)
    t = report.totals
    cats = Counter(write_category(r) for r in report.rows)
    failing, errors = positive_scan(client, scan_rows)
    fl = [{"id": r["id"], "source": r.get("_society") or (sources.get(r.get("source_id")) or {}).get("society") or r.get("source_id"),
           "reason": v.reason, "excerpt": redact((r.get("description") or "")[:100])} for r, v in failing]
    blanks = [{"id": r.id, "source": r.source, "reason": redact(r.reason)} for r in report.rows if r.action == "blank"]
    meta = {"phase": "write", "stamp": stamp, "run_id": run_id, "apply": apply, "workers": report.workers, "rpm": report.rpm,
            "wall_minutes": wall, "categories": dict(cats), "applied": dict(Counter(r.applied for r in report.rows)),
            "codes": dict(Counter(r.code for r in report.rows if r.code)), "calls": t.get("calls", 0), "tokens": t.get("tokens", 0),
            "prompt_tokens": t.get("prompt_tokens", 0), "completion_tokens": t.get("completion_tokens", 0),
            "budget_stop": t.get("budget_stop"), "failing_n": len(failing), "failing": fl, "checker_errors": len(errors),
            "blanks": blanks, "carried_over": t.get("carried_over", 0)}
    name = f"full_run_write_{stamp}"
    md = render_write_md(meta, t, per, fl)
    path = write_reports(out_dir, name, md, {"meta": meta, "totals": t, "per_source": _plain(per)}, report.rows, "write")
    out(f"write phase: {t['rows']} rows in {wall} min; outcomes: {_fmt(cats)}; applied: {_fmt(meta['applied'])}")
    out(f"failure codes: {_fmt(meta['codes'])}")
    out(f"AI calls {meta['calls']}; tokens {meta['tokens']}; carried over {meta['carried_over']}"
        + (f"; budget stop {meta['budget_stop']}" if meta["budget_stop"] else ""))
    out("per source (rows: rewritten/trimmed/unchanged_ok/kept/blank/left):")
    for label, s in sorted(per.items()):
        out(f"  {label}: {s['rows']}: {s['rewritten']}/{s['trimmed']}/{s['unchanged_ok']}/{s['kept']}/{s['blank']}/{s['left']}"
            + (f"  [{_fmt(s['codes'])}]" if s["codes"] else ""))
    out(f"live descriptions failing the positive check: {len(failing)}")
    for f in fl:
        out(f"  FAIL {f['id']} ({f['source']}): {f['reason']}")
    out(f"report: {path}" + (f"  run_id: {run_id}" if apply else ""))
    return meta, report


def _plain(per):
    return {k: {a: (dict(b) if isinstance(b, Counter) else b) for a, b in v.items()} for k, v in per.items()}


# ---------------------------------------------------------------- the estimate

def universe_for_full_run(rows, stored, now=None, reread_failed=True):
    """What the full run has to do now: live rows, those with no stored page text that would have to be READ, how they spread over
    hosts, and the rows that are never fetched (community / safe-fetch rows without stored text)."""
    import description_batch as B
    import description_store as store_mod
    from datetime import timezone
    now = now or datetime.now(timezone.utc)
    live = [r for r in rows if r.get("description_quality") not in EXCLUDED_QUALITY]
    need, never = [], []
    for r in live:
        sp = stored.get(r["id"])
        if reread_failed and B._failed_read(sp) and not B._stored_only_reason(r):
            need.append(r)            # the full run reads a failed stored read again
            continue
        if store_mod.as_page_result(sp) is not None or B._fresh_failure(sp, now):
            continue
        (never if B._stored_only_reason(r) else need).append(r)
    hosts = Counter(B.host_of(r) for r in need)
    return {"live": len(live), "need_read": len(need), "never_fetched": len(never), "hosts": len(hosts),
            "max_host_rows": max(hosts.values()) if hosts else 0, "stored": len(live) - len(need) - len(never)}


def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def estimate(sample_rows, universe, workers, rpm, wall_seconds=None, trial=TRIAL_C, browsers=1):
    """Whole-run estimate from a timed sample READ. Phase 1 (pages): the rows without stored text are read one thread per host
    (`workers` hosts at once), the rows whose httpx read failed are then retried with the browser, `browsers` at once. Phase 2 (AI): every
    row whose page is usable is forced through the writer, `calls_per_ai_row` calls each (trial C), `workers` at once behind the
    `rpm` limit. Returns {'minutes', ..., 'lines': [the arithmetic]}."""
    reads = [r for r in sample_rows if not r.stored_text and r.page_outcome is not None and r.action not in ("carried", "skipped")]
    retry = [r for r in reads if r.page_outcome in BROWSER_RETRY or (r.page_how or "") == "browser"]
    retry_ids = {id(r) for r in retry}
    fast = [r for r in reads if id(r) not in retry_ids]
    s_fast, s_slow = _mean(r.page_seconds for r in fast), _mean(r.page_seconds for r in retry)
    s_browser = _mean(getattr(r, "browser_seconds", 0.0) for r in retry) or s_slow    # the retry alone (older reports: the whole row)
    browsers = max(1, int(browsers or 1))
    rfrac = len(retry) / len(reads) if reads else 0.0
    judged = [r for r in sample_rows if r.page_outcome is not None and r.action not in ("carried", "skipped")]
    usable = sum(1 for r in judged if r.page_outcome == "ok") / len(judged) if judged else 0.0
    N_live, N_read = universe["live"], universe["need_read"]
    hosts, max_host = max(1, universe["hosts"]), universe["max_host_rows"]
    par = min(workers, hosts)
    page_fast = N_read * (1 - rfrac) * s_fast / par
    page_busy = max_host * s_fast
    page_slow = N_read * rfrac * s_browser / browsers
    page_wall = max(page_fast, page_busy) + page_slow
    n_ai = (N_live - universe["never_fetched"]) * usable
    cpr = trial["calls"] / trial["ai_rows"]
    lat = trial["ai_seconds_per_call"]
    calls = n_ai * cpr
    ai_by_lat, ai_by_rpm = calls * lat / workers, calls * 60.0 / rpm
    ai_wall = max(ai_by_lat, ai_by_rpm)
    total = page_wall + ai_wall
    lines = [
        f"sample: {len(sample_rows)} rows ({len(reads)} read from the web, {len(sample_rows) - len(reads)} already stored / not read)"
        + (f", sample wall time {wall_seconds:.0f} s" if wall_seconds is not None else ""),
        f"page read: {len(fast)} ordinary reads averaged {s_fast:.1f} s each; {len(retry)} of {len(reads)} reads ({rfrac:.0%}) needed the "
        f"browser retry; those rows averaged {s_slow:.1f} s in all, of which the browser retry alone {s_browser:.1f} s per row "
        f"({browsers} browsers at once)",
        f"live now: {N_live} rows, {N_read} without stored page text (to be read), {universe['stored']} with stored text, "
        f"{universe['never_fetched']} never fetched (community / safe-fetch); the {N_read} reads spread over {universe['hosts']} hosts "
        f"(busiest host: {max_host} rows)",
        f"page phase = max({N_read} x {1 - rfrac:.2f} x {s_fast:.1f} s / {par} hosts at once = {page_fast / 60:.1f} min, "
        f"busiest host {max_host} x {s_fast:.1f} s = {page_busy / 60:.1f} min) + browser retries {N_read} x {rfrac:.2f} x {s_browser:.1f} s / {browsers} browsers "
        f"= {page_slow / 60:.1f} min  =  {page_wall / 60:.1f} min",
        f"usable pages: {usable:.0%} of the sample rows read ok; every usable row is forced through the writer, so AI rows = "
        f"({N_live} - {universe['never_fetched']}) x {usable:.0%} = {n_ai:.0f}",
        f"AI calls = {n_ai:.0f} rows x {trial['calls']}/{trial['ai_rows']} = {cpr:.2f} calls per AI row (trial C) = {calls:.0f} calls",
        f"AI phase = max({calls:.0f} x {lat} s / {workers} workers = {ai_by_lat / 60:.1f} min, {calls:.0f} x 60 / {rpm} per minute = "
        f"{ai_by_rpm / 60:.1f} min) = {ai_wall / 60:.1f} min",
        f"estimated full run = {page_wall / 60:.1f} + {ai_wall / 60:.1f} = {total / 60:.0f} min "
        f"(trial C for scale: {trial['rows']} rows, {trial['calls']} calls, {trial['minutes']} min; the full run forces every row, "
        f"the trial only the {trial['ai_rows']} that needed AI; a retry storm or an NVIDIA slowdown raises the AI part)"]
    return {"minutes": round(total / 60, 1), "page_minutes": round(page_wall / 60, 1), "ai_minutes": round(ai_wall / 60, 1),
            "ai_rows": round(n_ai), "calls": round(calls), "usable_fraction": round(usable, 3), "retry_fraction": round(rfrac, 3),
            "page_seconds_fast": round(s_fast, 2), "page_seconds_browser": round(s_slow, 2), "browser_retry_seconds": round(s_browser, 2),
            "browsers": browsers, "universe": universe, "lines": lines}


def run_estimate(client, rows, *, sources, stored, seed, n, workers=6, rpm=None, run_batch=None, out_dir=OUT_DIR, out=print, stamp=None):
    """Time a seeded random sample READ (dry, read_only, nothing written) and print the estimate for the whole live set."""
    import description_batch as B
    if run_batch is None:
        run_batch = B.run_batch
    stamp = stamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    sample = select(rows, random_n=n, seed=seed)
    t0 = time.time()
    report = run_batch(client, sample, sources=sources, apply=False, run_id=f"{RUN_PREFIX}estimate-{stamp}", read_only=True,
                       workers=workers, rpm=rpm, reread_failed=True)
    wall = time.time() - t0
    est = estimate(report.rows, universe_for_full_run(rows, stored), report.workers, report.rpm, wall, browsers=getattr(report, "browsers", 1))
    per = per_source_read(report.rows)
    out(f"estimate: sample of {len(sample)} live rows (seed {seed}), dry read, nothing written, no AI call (calls {report.totals.get('calls', 0)})")
    out(f"sample outcomes: {_fmt(Counter(page_name(r) for r in report.rows))}")
    for line in est["lines"]:
        out("  " + line)
    md = ["# Full run estimate", "", f"- {datetime.now():%Y-%m-%d %H:%M}; seed {seed}; sample {len(sample)}", "",
          f"**About {est['minutes']:.0f} minutes** for the whole live set.", ""] + [f"- {x}" for x in est["lines"]]
    write_reports(out_dir, f"full_run_estimate_{stamp}", "\n".join(md) + "\n",
                  {"seed": seed, "n": len(sample), "estimate": est, "per_source": _plain(per)}, report.rows, "read")
    return est, report


# ---------------------------------------------------------------- command line

def progress_logging() -> None:
    """Show the batch's progress lines (one per 25 rows per phase, INFO) on stderr; the rest of the run's logging is left as it is."""
    log = logging.getLogger("description_batch")
    if not any(getattr(h, "_progress", False) for h in log.handlers):
        h = logging.StreamHandler()
        h._progress = True
        h.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
        log.addHandler(h)
    log.setLevel(logging.INFO)
    log.propagate = False                      # one line, not a second copy from a root handler


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--phase", choices=("read", "write"))
    ap.add_argument("--estimate", action="store_true", help="time a seeded random sample read (dry) and print the full-run estimate")
    ap.add_argument("--apply", action="store_true", help="write (default: dry run). The foreman only.")
    ap.add_argument("--source", type=int)
    ap.add_argument("--ids", default="")
    ap.add_argument("--random", type=int, default=0, help="a seeded random sample of N rows of the selection")
    ap.add_argument("--seed", type=int, default=20261207)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=6, help="5-8")
    ap.add_argument("--rpm", type=int, default=None)
    ap.add_argument("--max-calls", type=int, default=None)
    ap.add_argument("--max-minutes", type=float, default=None)
    a = ap.parse_args(argv)
    if not a.phase and not a.estimate:
        ap.error("give --phase read|write or --estimate")
    if a.estimate and a.apply:
        ap.error("--estimate never writes: drop --apply")
    progress_logging()
    from rewrite_descriptions import _client, load_world
    import description_store
    client = _client()
    rows, prices, _soc = load_world(client)
    sources = {s["id"]: s for s in client.table("scraper_sources").select("*").execute().data}
    ids = [int(x) for x in a.ids.split(",") if x.strip()]
    if a.estimate:
        stored = description_store.load(client, [r["id"] for r in rows])
        run_estimate(client, rows, sources=sources, stored=stored, seed=a.seed, n=a.random or 40, workers=a.workers, rpm=a.rpm)
        return 0
    selected = select(rows, ids or None, a.source, a.random, a.limit, a.seed)
    print(f"live rows {len(rows)}; selected {len(selected)}; phase={a.phase}; {'APPLY' if a.apply else 'dry run'}")
    kw = {"workers": a.workers}
    if a.phase == "read":
        run_read(client, selected, sources=sources, apply=a.apply, max_minutes=a.max_minutes, **kw)
    else:
        run_write(client, selected, sources=sources, prices=prices, apply=a.apply, rpm=a.rpm, max_calls=a.max_calls,
                  max_minutes=a.max_minutes, **kw)
    return 0


if __name__ == "__main__":
    sys.exit(main())
