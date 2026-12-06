"""Trial of the description rewrite on a RANDOM 50 live events (owner, 2026-12-05).

Stratified: ESMO, AACR, EANM, Advance HE, RCGP, RCR, SAM and SCCM get >= 2 rows each, the rest spread across
other sources, and some rows that currently pass the quality check are included. Each row goes through
description_rewrite.process_row; with --apply the result is written via description_backup.write_with_backup
under one run_id (`trial-<date>-<seed>`; old text kept 30 days; undo with tools/restore_descriptions.py).
Without --apply nothing is written to the database. Writes reports/descriptions/trial_50.md and trial_50.json.

  ./.venv/bin/python tools/description_trial.py [--seed N] [--n 50]           # dry run
  ./.venv/bin/python tools/description_trial.py --seed N --apply              # the foreman only
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
OUT_DIR = ROOT.parent / "reports" / "descriptions"
REQUIRED = ("ESMO", "AACR", "EANM", "Advance HE", "RCGP", "RCR", "SAM", "SCCM")
PER_REQUIRED = 2
MIN_PASSING = 8


def _key(s) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def select_sample(rows, soc, passes, n=50, seed=0):
    """Return (picked rows, {'required_missing': [...]}). `passes(row)` -> True when the stored text passes the check."""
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
            rest = pool[1:]
            for r in rest[:PER_REQUIRED - 1]:
                take(r)
    # the rest: round-robin over the other sources in random order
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
    # guarantee some passing rows
    have = sum(1 for r in picked if passes(r))
    if have < MIN_PASSING:
        spare = [r for r in rows if r["id"] not in used and passes(r)]
        rng.shuffle(spare)
        swappable = [r for r in picked if not passes(r) and _key(soc.get(r.get("source_id"))) not in {_key(x) for x in REQUIRED}]
        for old, new in zip(swappable, spare[:MIN_PASSING - have]):
            picked[picked.index(old)] = new
    return picked, {"required_missing": missing}


def _tokens(res) -> int:
    t = getattr(res, "tokens", 0)
    if isinstance(t, dict):
        return int(sum(v for v in t.values() if isinstance(v, (int, float))))
    return int(t or 0)


def run_trial(client, rows, soc, passes, process, *, seed, n=50, apply=False, out_dir=OUT_DIR, writer=None,
              workers=4, today=None):
    """Select, process, (optionally) write, and write the report. `process(row, source)` -> RewriteResult;
    `writer` defaults to description_backup.write_with_backup."""
    if writer is None:
        from description_backup import write_with_backup as writer
    day = (today or date.today()).isoformat()
    run_id = f"trial-{day}-{seed}"
    picked, info = select_sample(rows, soc, passes, n, seed)
    t0 = time.time()

    def one(r):
        src = soc.get(r.get("source_id"))
        try:
            return r, process(r, src)
        except Exception as e:  # noqa: BLE001
            return r, e

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        results = list(ex.map(one, picked))
    items = []
    for r, res in results:
        src = soc.get(r.get("source_id"))
        if isinstance(res, Exception):
            items.append({"id": r["id"], "title": r.get("conference_name"), "source": src, "action": "error",
                          "reason": f"{type(res).__name__}: {res}", "url": None, "how": None,
                          "old": r.get("description"), "new": None, "written": False, "tokens": 0, "model": None})
            continue
        page = getattr(res, "page", None)
        written = False
        if apply and res.action in ("rewritten", "blank"):
            new = res.new_text if res.action == "rewritten" else None
            written = bool(writer(client, r["id"], old_text=r.get("description"), new_text=new,
                                  new_quality="rewritten" if res.action == "rewritten" else "blanked",
                                  run_id=run_id, reason=res.reason or res.action))
        items.append({"id": r["id"], "title": r.get("conference_name"), "source": src, "action": res.action,
                      "reason": res.reason, "url": getattr(page, "url", None), "how": getattr(page, "how", None),
                      "page_outcome": getattr(page, "outcome", None),
                      "old": r.get("description"), "new": res.new_text if res.action == "rewritten" else None,
                      "written": written, "tokens": _tokens(res), "model": getattr(res, "model", None),
                      "issues": [a.get("issues") for a in (getattr(res, "checks", {}) or {}).get("attempts", [])]})
    summary = {"run_id": run_id, "seed": seed, "n": len(items), "applied": apply,
               "wall_seconds": round(time.time() - t0, 1),
               "actions": dict(Counter(i["action"] for i in items)),
               "per_source": dict(Counter(i["source"] or "?" for i in items)),
               "written": sum(1 for i in items if i["written"]),
               "tokens": sum(i["tokens"] for i in items),
               "required_missing": info["required_missing"],
               "blanks": [{"id": i["id"], "source": i["source"], "reason": i["reason"]} for i in items if i["action"] == "blank"]}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "trial_50.json").write_text(json.dumps({"summary": summary, "rows": items}, indent=2, ensure_ascii=False))
    (out_dir / "trial_50.md").write_text(render_md(summary, items))
    return summary, items


def render_md(s, items) -> str:
    L = [f"# Description trial — {s['n']} live events", "",
         f"- run_id: `{s['run_id']}`  (seed {s['seed']})",
         f"- mode: {'APPLIED (old text backed up 30 days; restore: tools/restore_descriptions.py --run-id ' + s['run_id'] + ' --apply)' if s['applied'] else 'DRY RUN — nothing written'}",
         "- actions: " + ", ".join(f"{k} {v}" for k, v in sorted(s["actions"].items())) + f"  (rows written: {s['written']})",
         "- per source: " + ", ".join(f"{k} {v}" for k, v in sorted(s["per_source"].items())),
         f"- NVIDIA tokens: {s['tokens']}   wall time: {s['wall_seconds']} s"]
    if s["required_missing"]:
        L.append("- required sources with < 2 live rows: " + ", ".join(s["required_missing"]))
    L += ["", "## Blanks", ""]
    L += [f"- {b['id']} ({b['source']}): {b['reason']}" for b in s["blanks"]] or ["- none"]
    L += ["", "## Rows", ""]
    for i in items:
        L += [f"### {i['id']} — {i['title']}", f"- source: {i['source']}",
              f"- page: {i['url'] or 'none'}" + (f" (read via {i['how']})" if i.get("how") else ""),
              f"- outcome: **{i['action']}**" + (f" — {i['reason']}" if i.get("reason") else "") + ("  [written]" if i["written"] else ""),
              *([f"- issues (per attempt): {i['issues']}"] if i.get("issues") and i["action"] != "rewritten" else []),
              f"- old: {i['old'] if i['old'] else '(empty)'}",
              f"- new: {i['new'] if i['new'] else ('(blank)' if i['action'] == 'blank' else '(unchanged)')}", ""]
    return "\n".join(L) + "\n"


def make_process(client, prices, process_row):
    """The per-row callable: each row's tier prices go to process_row so fee contradictions are checked."""
    return lambda r, src: process_row(r, source=src, client=client, prices=prices.get(r["id"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=int(date.today().strftime("%Y%m%d")))
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    from rewrite_descriptions import _client, load_world
    from description_rewrite import row_fails_check, process_row
    client = _client()
    rows, prices, soc = load_world(client)
    print(f"seed {a.seed}  run_id trial-{date.today().isoformat()}-{a.seed}  live rows {len(rows)}  apply={a.apply}")
    passes = lambda r: row_fails_check(r, prices.get(r["id"])) is None  # noqa: E731
    s, _ = run_trial(client, rows, soc, passes, make_process(client, prices, process_row),
                     seed=a.seed, n=a.n, apply=a.apply, workers=a.workers)
    print(json.dumps({k: v for k, v in s.items() if k != "blanks"}))
    print(f"report: {OUT_DIR / 'trial_50.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
