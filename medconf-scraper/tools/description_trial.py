"""Round C trial of the description rewrite on a fresh RANDOM 50 live events (owner update 2, 2026-12-06).

Runs on description_batch.run_batch (stored page text, fingerprint memory, 5-8 events at once behind one rate limiter).
Stratified as before: ESMO, AACR, EANM, Advance HE, RCGP, RCR, SAM and SCCM get >= 2 rows each, the rest is spread across other
sources, and some rows that currently pass the check are included. Rows of an earlier run (--exclude-run, read from
description_backups), every id in reports/descriptions/trial_50.json (the previous trial's 50) and rows coded blanked_wrong_info are never picked. --ids rows (e.g. the trial's 3149) are forced through the
same run (same run_id) and reported in a separate section.

With --apply every result is written via description_backup.write_with_backup under run_id `trialC-<date>-<seed>` (old text kept 30
days; undo with tools/restore_descriptions.py) and every page read is stored in event_page_text. Without --apply NOTHING is written.
Reports: reports/descriptions/trial_50_round_c.md and .json (trial_50.* is never touched). Old / new text, page details, issues and reasons in the
reports have e-mail addresses and phone numbers redacted.

  ./.venv/bin/python tools/description_trial.py --seed 20261207 --n 50                       # dry run
  ./.venv/bin/python tools/description_trial.py --seed 20261207 --apply --ids 3149           # the foreman only
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
OUT_DIR = ROOT.parent / "reports" / "descriptions"
REQUIRED = ("ESMO", "AACR", "EANM", "Advance HE", "RCGP", "RCR", "SAM", "SCCM")
PER_REQUIRED = 2
MIN_PASSING = 8
DEFAULT_EXCLUDE_RUN = "trial-2026-12-06-20261206"
DEFAULT_NAME = "trial_50_round_c"
EXCLUDED_QUALITY = ("blanked_wrong_info",)
COMMUNITY_SOURCE_ID = 1000       # user-submitted URLs: never sampled (and description_batch never fetches them)

_EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE_RX = re.compile(r"(?<![\w/])(?:\+|0)\d[\d\s().-]{7,}\d(?!\w)")


def _phone(m) -> str:
    digits = re.sub(r"\D", "", m.group(0))
    return "[phone]" if len(digits) >= 9 and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", m.group(0).strip()) else m.group(0)


def redact(text):
    """E-mail addresses and phone numbers out of a text excerpt (the repo is public)."""
    if not text:
        return text
    return _PHONE_RX.sub(_phone, _EMAIL_RX.sub("[email]", text))


def redact_obj(x):
    """redact() over strings nested in lists / tuples / dicts (page_detail, issues, reasons)."""
    if isinstance(x, str):
        return redact(x)
    if isinstance(x, (list, tuple)):
        return [redact_obj(i) for i in x]
    if isinstance(x, dict):
        return {k: redact_obj(v) for k, v in x.items()}
    return x


def _key(s) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def select_sample(rows, soc, passes, n=50, seed=0, exclude_ids=()):
    """Return (picked rows, {'required_missing': [...]}). `passes(row)` -> True when the stored text passes the check.
    Rows in `exclude_ids`, rows coded blanked_wrong_info and community rows (source 1000, user-submitted URLs) are never picked."""
    skip = {int(i) for i in exclude_ids}
    rows = [r for r in rows if r["id"] not in skip and r.get("description_quality") not in EXCLUDED_QUALITY
            and r.get("source_id") != COMMUNITY_SOURCE_ID]
    rng = random.Random(seed)
    by_src = defaultdict(list)
    for r in rows:
        by_src[r.get("source_id")].append(r)
    picked, used, missing = [], set(), []

    def take(r):
        if r["id"] not in used:
            used.add(r["id"])
            picked.append(r)

    for label in REQUIRED:
        pool = [r for r in rows if _key(soc.get(r.get("source_id"))) == _key(label)]
        if len(pool) < PER_REQUIRED:
            missing.append(label)
        rng.shuffle(pool)
        pool.sort(key=lambda r: not passes(r))      # a passing row first (stable), the rest random
        if pool:
            take(pool[0])
            for r in pool[1:][:PER_REQUIRED - 1]:
                take(r)
    others = [s for s in by_src if _key(soc.get(s)) not in {_key(x) for x in REQUIRED}]
    rng.shuffle(others)
    for s in others:
        rng.shuffle(by_src[s])
    i = 0
    while len(picked) < n and any(by_src[s] for s in others):
        s = others[i % len(others)]
        i += 1
        if by_src[s]:
            take(by_src[s].pop())
    picked = picked[:n]
    have = sum(1 for r in picked if passes(r))
    if have < MIN_PASSING:
        spare = [r for r in rows if r["id"] not in used and passes(r)]
        rng.shuffle(spare)
        swappable = [r for r in picked if not passes(r) and _key(soc.get(r.get("source_id"))) not in {_key(x) for x in REQUIRED}]
        for old, new in zip(swappable, spare[:MIN_PASSING - have]):
            picked[picked.index(old)] = new
    return picked, {"required_missing": missing}


def previous_run_ids(client, run_id):
    """conference_ids whose description was written by `run_id` (description_backups). Read only."""
    if not run_id:
        return set()
    out, o = set(), 0
    while True:
        b = (client.table("description_backups").select("conference_id").eq("run_id", run_id)
             .order("id").range(o, o + 999).execute().data) or []
        out |= {int(x["conference_id"]) for x in b}
        if len(b) < 1000:
            return out
        o += 1000


class ExcludeFileError(RuntimeError):
    """The previous trial's report (trial_50.json) is missing or unreadable, so its rows could not be excluded (N8f)."""


def previous_trial_ids(path=None, strict=False):
    """Ids listed in the previous trial's report (reports/descriptions/trial_50.json, rows[].id); empty when the file is missing
    or unreadable. Every one of them is excluded from a new sample (FV-B L2). `strict=True` (the command line, N8f) raises
    ExcludeFileError instead of failing open."""
    path = Path(path) if path else OUT_DIR / "trial_50.json"
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        if strict:
            raise ExcludeFileError(f"{path} cannot be read ({type(e).__name__}); the previous trial's rows could not be excluded") from e
        return set()
    rows = data.get("rows", []) if isinstance(data, dict) else data
    out = set()
    for r in rows if isinstance(rows, list) else []:
        try:
            out.add(int(r["id"] if isinstance(r, dict) else r))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def excluded_ids(client, run_id, trial_json=None):
    """Rows a new trial must not pick: those the previous run WROTE (description_backups of `run_id`) plus every id of the
    previous trial's 50 (trial_50.json)."""
    return set(previous_run_ids(client, run_id)) | previous_trial_ids(trial_json)


def universe_stats(rows, stored, now=None):
    """What the full run would have to do: live rows not yet decided, those without stored page text, and how they spread over
    hosts (the page reads run one thread per host)."""
    import description_batch as B
    from datetime import datetime, timezone
    now = now or datetime.now(timezone.utc)
    live = [r for r in rows if r.get("description_quality") not in EXCLUDED_QUALITY]
    undecided = [r for r in live if B._never_decided(stored.get(r["id"])) or B._flagged(stored.get(r["id"]))]
    need_read = [r for r in undecided
                 if not (stored.get(r["id"]) and stored[r["id"]].main_text) and not B._fresh_failure(stored.get(r["id"]), now)]
    hosts = Counter(B.host_of(r) for r in need_read)
    return {"live": len(live), "undecided": len(undecided), "with_stored_text": len(undecided) - len(need_read),
            "need_read": len(need_read), "hosts": len(hosts), "max_host_rows": max(hosts.values()) if hosts else 0}


def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def estimate_full_run(rows, universe, workers, rpm):
    """Estimated wall time of a full run, from the measured per-row numbers of this trial. Phase 1 (pages) and phase 2 (AI) run one
    after the other. Returns {'minutes', 'lines': [...arithmetic...], ...}."""
    n = len(rows)
    read = [r for r in rows if not r.stored_text and r.page_outcome is not None and r.action != "carried"]
    ai_rows = [r for r in rows if r.calls > 0]
    calls = sum(r.calls for r in rows)
    page_s = _mean(r.page_seconds for r in read)
    frac_ai = len(ai_rows) / n if n else 0.0
    calls_per_ai_row = calls / len(ai_rows) if ai_rows else 0.0
    lat = sum(r.ai_seconds for r in rows) / calls if calls else 0.0
    N, N_read = universe.get("undecided", 0), universe.get("need_read", 0)
    hosts, max_host = max(1, universe.get("hosts", 0)), universe.get("max_host_rows", 0)
    par = min(workers, hosts)
    page_wall = max(N_read * page_s / par, max_host * page_s)
    calls_full = N * frac_ai * calls_per_ai_row
    ai_wall = max(calls_full * lat / workers, calls_full * 60.0 / rpm)
    total = page_wall + ai_wall
    lines = [
        f"measured in the trial: {len(read)} page reads averaging {page_s:.1f} s; {len(ai_rows)} of {n} rows needed AI "
        f"({frac_ai:.0%}) with {calls_per_ai_row:.2f} calls each; {lat:.1f} s per AI call",
        f"universe now: {universe.get('live', 0)} live rows, {N} not yet decided, {N_read} of them need a page read "
        f"(no stored text), spread over {universe.get('hosts', 0)} hosts (largest host: {max_host} rows)",
        f"page phase = max({N_read} reads x {page_s:.1f} s / {par} hosts in parallel, {max_host} rows x {page_s:.1f} s on the "
        f"busiest host) = {page_wall / 60:.1f} min",
        f"AI phase = {N} rows x {frac_ai:.0%} x {calls_per_ai_row:.2f} calls = {calls_full:.0f} calls; "
        f"max({calls_full:.0f} x {lat:.1f} s / {workers} workers, {calls_full:.0f} calls x 60 / {rpm} per minute) = {ai_wall / 60:.1f} min",
        f"estimated full run = {page_wall / 60:.1f} + {ai_wall / 60:.1f} = {total / 60:.0f} min "
        f"(sample is stratified, not the natural mix; stored page text from the scraper removes the page phase)"]
    return {"minutes": round(total / 60, 1), "page_minutes": round(page_wall / 60, 1), "ai_minutes": round(ai_wall / 60, 1),
            "page_seconds_mean": round(page_s, 2), "ai_fraction": round(frac_ai, 3), "calls_per_ai_row": round(calls_per_ai_row, 2),
            "ai_seconds_per_call": round(lat, 2), "calls_full": round(calls_full), "universe": universe, "lines": lines}


def run_trial(client, rows, soc, passes, *, sources, prices, seed, n=50, apply=False, exclude_ids=(), ids=(),
              out_dir=OUT_DIR, name=DEFAULT_NAME, universe=None, today=None, run_batch=None, **batch_kw):
    """Select, run description_batch.run_batch (same run_id for the sample and the --ids rows), write the report files.
    `batch_kw`: workers, rpm, max_calls, max_minutes, llm, browser, page_getter, process, writer, store."""
    if run_batch is None:
        from description_batch import run_batch
    day = (today or date.today()).isoformat()
    run_id = f"trialC-{day}-{seed}"
    ids = [int(i) for i in ids]
    by_id = {r["id"]: r for r in rows}
    picked, info = select_sample(rows, soc, passes, n, seed, exclude_ids=set(exclude_ids) | set(ids))
    extra = [by_id[i] for i in ids if i in by_id]
    info["ids_missing"] = [i for i in ids if i not in by_id]
    batch_rows = picked + extra
    report = run_batch(client, batch_rows, sources=sources, apply=apply, run_id=run_id,
                       prices_by_conf=prices, force_ids=ids, today=today, **batch_kw)
    main_ids = {r["id"] for r in picked}
    main = [r for r in report.rows if r.id in main_ids]
    extra_rows = [r for r in report.rows if r.id not in main_ids]
    est = estimate_full_run(main, universe, report.workers, report.rpm) if universe else None
    t = report.totals
    calls = [r.calls for r in main]
    toks = [r.tokens for r in main]
    ai_n = sum(1 for c in calls if c)
    summary = {
        "run_id": run_id, "seed": seed, "n": len(main), "applied": apply, "exclude_ids": len(set(exclude_ids)),
        "required_missing": info["required_missing"], "ids_missing": info["ids_missing"],
        "actions": dict(Counter(r.action for r in main)), "applied_counts": dict(Counter(r.applied for r in main)),
        "codes": dict(Counter(r.code for r in main if r.code)),
        "decisions": dict(Counter(r.decision for r in main)),
        "per_source": dict(Counter(r.source or "?" for r in main)),
        "ai_calls": sum(calls), "ai_rows": ai_n,
        "calls_per_event_avg": round(sum(calls) / len(main), 2) if main else 0, "calls_per_event_max": max(calls, default=0),
        "tokens": sum(toks), "tokens_per_event_avg": round(sum(toks) / len(main)) if main else 0,
        "tokens_per_event_max": max(toks, default=0),
        "prompt_tokens": sum(r.prompt_tokens for r in main), "completion_tokens": sum(r.completion_tokens for r in main),
        "minutes": round(t.get("wall_seconds", 0) / 60, 1), "page_minutes": round(t.get("phase1_seconds", 0) / 60, 1),
        "ai_phase_minutes": round(t.get("phase2_seconds", 0) / 60, 1),
        "remembered": t.get("remembered", 0), "carried_over": t.get("carried_over", 0), "budget_stop": t.get("budget_stop"),
        "waiting_for_cooldown": t.get("waiting_for_cooldown", 0), "gave_up": t.get("gave_up", 0),
        "failures": sum(1 for r in main if r.code and r.action in ("left", "blank")),
        "workers": report.workers, "rpm": report.rpm, "estimate": est,
        "blanks": [{"id": r.id, "source": r.source, "reason": redact(r.reason)} for r in main if r.action == "blank"],
        "extra_ids": [r.id for r in extra_rows]}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.json").write_text(json.dumps(
        {"summary": summary, "rows": [_json_row(r) for r in main], "extra_rows": [_json_row(r) for r in extra_rows]},
        indent=2, ensure_ascii=False))
    (out_dir / f"{name}.md").write_text(render_md(summary, main, extra_rows))
    return summary, report


def _json_row(r):
    d = {k: getattr(r, k) for k in ("id", "title", "source", "url", "page_outcome", "page_how", "stored_text",
                                    "decision", "action", "code", "calls", "prompt_tokens", "completion_tokens",
                                    "seconds", "page_seconds", "ai_seconds", "applied", "model")}
    d.update(tokens=r.tokens, old=redact(r.old_text), new=redact(r.new_text), issues=redact_obj(r.issues),
             page_detail=redact(r.page_detail), reason=redact(r.reason))
    return d


def _fmt_counts(d):
    return ", ".join(f"{k} {v}" for k, v in sorted(d.items())) or "none"


def render_md(s, main, extra) -> str:
    L = [f"# Description trial (round C) — {s['n']} live events", "",
         f"- run_id: `{s['run_id']}`  (seed {s['seed']}; {s['exclude_ids']} rows of earlier runs excluded)",
         f"- mode: {'APPLIED (old text backed up 30 days; restore: tools/restore_descriptions.py --run-id ' + s['run_id'] + ' --apply)' if s['applied'] else 'DRY RUN — nothing written (not even event_page_text)'}",
         f"- settings: {s['workers']} workers, {s['rpm']} AI calls / minute",
         "", "## Summary", "",
         "- outcomes: " + _fmt_counts(s["actions"]),
         "- written to the database: " + _fmt_counts(s["applied_counts"]),
         "- failure reasons by code: " + _fmt_counts(s["codes"]),
         f"- retry rule for failed attempts: {s.get('waiting_for_cooldown', 0)} rows waiting for cooldown (tried before, "
         f"retried after the cooldown), {s.get('gave_up', 0)} rows gave up after 3 tries (not retried until the page changes)",
         "- decisions: " + _fmt_counts(s["decisions"]) + f"  (remembered {s['remembered']}, carried over by the budget {s['carried_over']}"
         + (f", budget stop: {s['budget_stop']}" if s["budget_stop"] else "") + ")",
         f"- AI calls: {s['ai_calls']} in {s['ai_rows']} rows; per event: average {s['calls_per_event_avg']}, max {s['calls_per_event_max']}",
         f"- tokens: {s['tokens']} (prompt {s['prompt_tokens']}, completion {s['completion_tokens']}); per event: average "
         f"{s['tokens_per_event_avg']}, max {s['tokens_per_event_max']}",
         f"- time: **{s['minutes']} minutes** for the {s['n']} (pages {s['page_minutes']} min, then AI + writes {s['ai_phase_minutes']} min)",
         "- per source: " + _fmt_counts(s["per_source"])]
    if s["required_missing"]:
        L.append("- required sources with < 2 live rows: " + ", ".join(s["required_missing"]))
    if s["ids_missing"]:
        L.append("- --ids not found among live rows: " + ", ".join(map(str, s["ids_missing"])))
    est = s.get("estimate")
    L += ["", "## Estimated time for the full run", ""]
    if est:
        L += [f"**About {est['minutes']} minutes** (target: inside one night).", ""] + [f"- {x}" for x in est["lines"]]
    else:
        L.append("- not computed (no universe statistics)")
    L += ["", "## AI calls and tokens per event", "",
          "| id | source | outcome | code | decision | calls | tokens | seconds |", "|---|---|---|---|---|---|---|---|"]
    for r in main + extra:
        L.append(f"| {r.id} | {r.source or '?'} | {r.action} | {r.code or ''} | {r.decision} | {r.calls} | {r.tokens} | {r.seconds:.1f} |")
    L += ["", "## Blanks", ""]
    L += [f"- {b['id']} ({b['source']}): {b['reason']}" for b in s["blanks"]] or ["- none"]
    L += ["", "## Rows", ""]
    for r in main:
        L += _entry(r)
    if extra:
        L += ["", "## Extra rows (--ids, forced through the same run)", ""]
        for r in extra:
            L += _entry(r)
    return "\n".join(L) + "\n"


def _entry(r):
    return [f"### {r.id} — {r.title}", f"- source: {r.source}",
            f"- page: {r.url or 'none'}" + (f" (read via {r.page_how})" if r.page_how else "")
            + (" [stored text]" if r.stored_text else ""),
            f"- page outcome: {r.page_outcome}" + (f" — {redact(r.page_detail)}" if r.page_detail else ""),
            f"- outcome: **{r.action}**" + (f" — {redact(r.reason)}" if r.reason else "") + (f"  [code {r.code}]" if r.code else "")
            + (f"  [{r.applied}]" if r.applied else ""),
            f"- calls {r.calls}, tokens {r.tokens}, {r.seconds:.1f} s (page {r.page_seconds:.1f} s, AI {r.ai_seconds:.1f} s)",
            *([f"- issues (per attempt): {redact_obj(r.issues)}"] if r.issues and r.action != "rewritten" else []),
            f"- old: {redact(r.old_text) if r.old_text else '(empty)'}",
            f"- new: {redact(r.new_text) if r.new_text else ('(blank)' if r.action == 'blank' else '(unchanged)')}", ""]


def make_process(client, prices, process_row):
    """Compatibility shim (round A/B callers, test_description_fvb): a per-row callable that hands the row's tier prices to
    process_row. run_trial itself passes `prices` to description_batch.run_batch (prices_by_conf), which does the same."""
    return lambda r, src: process_row(r, source=src, client=client, prices=prices.get(r["id"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=int(date.today().strftime("%Y%m%d")))
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--ids", default="", help="comma-separated conference ids forced through the same run (reported separately)")
    ap.add_argument("--exclude-run", default=DEFAULT_EXCLUDE_RUN, help="run_id whose rows are not picked ('' = none)")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--rpm", type=int, default=None)
    ap.add_argument("--max-calls", type=int, default=None)
    ap.add_argument("--max-minutes", type=float, default=None)
    ap.add_argument("--name", default=DEFAULT_NAME, help="report file name (default trial_50_round_c)")
    ap.add_argument("--allow-missing-exclude", action="store_true",
                    help="run even when --exclude-run is given but reports/descriptions/trial_50.json cannot be read")
    a = ap.parse_args(argv)
    if a.exclude_run and not a.allow_missing_exclude:           # N8f: never fail open on the exclusion list
        try:
            previous_trial_ids(strict=True)
        except ExcludeFileError as e:
            print(f"REFUSED: {e}. Restore the file, or pass --allow-missing-exclude to run without it.", file=sys.stderr)
            return 2
    from rewrite_descriptions import _client, load_world
    from description_rewrite import assess
    import description_store
    client = _client()
    rows, prices, soc = load_world(client)
    sources = {s["id"]: s for s in client.table("scraper_sources").select("*").execute().data}
    excl = excluded_ids(client, a.exclude_run)
    ids = [int(x) for x in a.ids.split(",") if x.strip()]
    stored = description_store.load(client, [r["id"] for r in rows])
    universe = universe_stats(rows, stored)
    day = date.today().isoformat()
    print(f"seed {a.seed}  run_id trialC-{day}-{a.seed}  live rows {len(rows)}  excluded {len(excl)}  apply={a.apply}")
    passes = lambda r: assess(r, None, prices.get(r["id"])) is None  # noqa: E731
    s, report = run_trial(client, rows, soc, passes, sources=sources, prices=prices, seed=a.seed, n=a.n, apply=a.apply,
                          exclude_ids=excl, ids=ids, name=a.name, universe=universe, workers=a.workers, rpm=a.rpm,
                          max_calls=a.max_calls, max_minutes=a.max_minutes)
    keep = ("run_id", "n", "applied", "actions", "applied_counts", "codes", "decisions", "ai_calls", "ai_rows",
            "calls_per_event_avg", "calls_per_event_max", "tokens", "tokens_per_event_avg", "tokens_per_event_max", "minutes",
            "page_minutes", "ai_phase_minutes", "remembered", "carried_over", "budget_stop", "waiting_for_cooldown",
            "gave_up")
    print(json.dumps({k: s[k] for k in keep}))
    if s.get("estimate"):
        print("\n".join(s["estimate"]["lines"]))
    print(f"report: {OUT_DIR / (a.name + '.md')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
