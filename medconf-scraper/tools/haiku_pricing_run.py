"""Weekly Haiku pricing run (extractors/haiku_pricing.py). TEST BRANCH: DRY RUN ONLY - reads the database, asks Claude
Haiku 5.5, re-checks every price, and writes a results file. Nothing is saved to MedConf and no switch changes.

  python -m tools.haiku_pricing_run --out reports/haiku_pricing/dryrun                  # every candidate, $4.50 stop
  python -m tools.haiku_pricing_run --per-reason 30 --per-source 4 --out ...             # a spread sample
  python -m tools.haiku_pricing_run --ids 3020,4181 --out ...                            # given events only

Saving (database.replace_pricing_tiers with the gate's evidence) is the go-live step and is not built on this branch.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _sb():
    from supabase import create_client
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])


def _fmt(ts):
    return [[t.get("tier_label"), t.get("price_gbp"), t.get("currency")] for t in ts or []]


def _sample(cands, per_reason: int, per_source: int):
    if not per_reason:
        return cands
    by_reason, by_src, out = Counter(), Counter(), []
    for c in cands:
        r = c["reasons"][0]
        if by_reason[r] >= per_reason or (per_source and by_src[(r, c["source_id"])] >= per_source):
            continue
        by_reason[r] += 1
        by_src[(r, c["source_id"])] += 1
        out.append(c)
    return out


def run_event(client, ev, budget, browser, titles) -> dict:
    from extractors import EXTRACTOR_REGISTRY
    from extractors import haiku_pricing as hp
    from extractors.pricing_maps import map_for
    from extractors.pricing_step import read_prices
    url = ev.get("source_url") or ""
    rec = {"id": ev["id"], "source_id": ev["source_id"], "society": ev.get("society"), "name": ev.get("conference_name"),
           "start": ev.get("start_date"), "url": url, "reasons": ev["reasons"], "mode": ev["mode"],
           "stored": _fmt(ev.get("stored")), "steps": [], "usd": 0.0}
    t0 = time.monotonic()
    final, html, text, err = browser.open(url) if url else (None, "", "", "no url")
    rec["event_page"] = "read" if not err else hp.redact(err)[:160]
    pmap = map_for(ev["source_id"], EXTRACTOR_REGISTRY.get(ev["source_id"]))
    res = None
    if pmap is not None and html:
        try:
            res = read_prices(pmap, html, final or url, event={k: ev.get(k) for k in (
                "conference_name", "start_date", "end_date", "event_format")})
            rec["free_read"] = {**res.summary(), "tiers": _fmt(res.tiers)}
        except Exception as e:  # noqa: BLE001
            rec["free_read"] = {"error": f"{type(e).__name__}"}
    others = [t for t in titles.get(ev["source_id"], []) if t != ev.get("conference_name")]
    g = None
    if ev["mode"] == "mapped_first":
        if res is not None and res.complete and res.tiers and not getattr(res, "refused", False):
            rec["decision"] = "free_read_complete"
            rec["notes"] = ["the free map read is complete now: no Haiku needed (the nightly scrape saves it)"]
            rec["seconds"] = round(time.monotonic() - t0, 1)
            return rec
        pages = [(p.url, p.text) for p in (res.pages if res is not None else [])] or ([(final or url, text)] if text else [])
        if pages:
            s1 = hp.read_mapped(client, ev, pages, budget)
            g = hp.gate(ev, s1["answer"], browser, ev.get("stored") or [], res, others, s1["seen"])
            rec["_seen"] = s1["seen"]
            rec["steps"].append({**{k: s1[k] for k in ("step", "stop", "usd", "seconds", "raw_tail")},
                                 "opened": len(s1["opened"]), "status": (s1["answer"] or {}).get("status"),
                                 "complete": (s1["answer"] or {}).get("complete"), "decision": g.decision})
            if g.decision not in ("would_save", "would_replace", "same"):
                g = None
    if g is None:
        s2 = hp.browse(client, ev, budget, browser)
        g = hp.gate(ev, s2["answer"], browser, ev.get("stored") or [], res, others, s2["seen"])
        rec["_seen"] = s2["seen"]
        rec["steps"].append({**{k: s2[k] for k in ("step", "stop", "usd", "seconds", "raw_tail")},
                             "opened": len(s2["opened"]), "status": (s2["answer"] or {}).get("status"),
                             "complete": (s2["answer"] or {}).get("complete"), "decision": g.decision,
                             "reason": hp.redact(str((s2["answer"] or {}).get("reason") or ""))[:200]})
    cited = {hp._key(str(r.get("page") or "")) for r in g.rows}
    rec["_seen"] = {k: hp.redact(v)[:40000] for k, v in (rec.get("_seen") or {}).items() if k in cited and v}
    rec["_gate"] = g
    rec["decision"] = g.decision
    rec["notes"] = g.notes
    rec["rows"] = g.rows
    rec["would_save"] = _fmt(g.tiers) if g.decision in ("would_save", "would_replace") else []
    rec["usd"] = round(sum(s["usd"] for s in rec["steps"]), 5)
    rec["seconds"] = round(time.monotonic() - t0, 1)
    return rec


def regate(path: str, out: str) -> int:
    """Re-run ONLY the save gate on an earlier run's Haiku answers (no Haiku call, no cost): after a gate fix."""
    from types import SimpleNamespace
    from extractors import haiku_pricing as hp
    old = [json.loads(line) for line in open(path)]
    sb = _sb()
    ids = [r["id"] for r in old]
    cols = "id,source_id,conference_name,start_date,end_date,event_format,source_url,organiser_url,booking_url"
    rows = {r["id"]: r for r in (sb.table("conferences").select(cols).in_("id", ids).execute().data or [])}
    srcs = {s["id"]: s for s in (sb.table("scraper_sources").select("*").execute().data or [])}
    titles = defaultdict(list)
    for r in old:
        titles[r["source_id"]].append(r.get("name"))
    copies = {}
    cp = os.path.join(os.path.dirname(path), "page_copies.jsonl.gz")
    if os.path.exists(cp):
        import gzip
        for line in gzip.open(cp, "rt"):
            d = json.loads(line)
            copies[d["id"]] = d["pages"]
    print(f"saved web-fetch page copies: {len(copies)} events" if copies else
          "no saved web-fetch page copies: pages the runner cannot open are judged without them")
    browser = hp.Browser()
    recs = []
    with open(os.path.join(out, "results.jsonl"), "w") as fh:
        for i, r in enumerate(old, 1):
            last = (r.get("steps") or [{}])[-1]
            none_pub = (not r.get("rows") and last.get("status") == "none_published" and bool(r.get("stored")))
            if (r.get("rows") or none_pub) and r["id"] in rows:
                ev = {**rows[r["id"]], "society": (srcs.get(r["source_id"]) or {}).get("society")}
                stored = [{"tier_label": a, "price_gbp": b, "currency": c} for a, b, c in r.get("stored") or []]
                ans = ({"status": "none_published", "reason": last.get("reason") or ""} if none_pub else
                       {"status": "prices", "complete": last.get("complete"), "tiers": r["rows"]})
                fr = r.get("free_read") or {}
                free = (SimpleNamespace(complete=True, tiers=[{"tier_label": a, "price_gbp": b, "currency": c}
                                                              for a, b, c in fr.get("tiers") or []])
                        if fr.get("complete") else None)
                others = [t for t in titles[r["source_id"]] if t != r.get("name")]
                try:
                    g = hp.gate(ev, ans, browser, stored, free, others, copies.get(r["id"]))
                    r = {**r, "decision_before": r.get("decision"), "decision": g.decision, "notes": g.notes,
                         "rows": g.rows or r.get("rows") or [], "would_save": _fmt(g.tiers) if g.decision in ("would_save", "would_replace") else []}
                except Exception as e:  # noqa: BLE001
                    r = {**r, "decision_before": r.get("decision"), "decision": "error", "notes": [f"{type(e).__name__}"]}
            recs.append(r)
            fh.write(json.dumps(r, default=str) + "\n")
            print(f"[{i}/{len(old)}] {r['id']}: {r.get('decision_before', r.get('decision'))} -> {r.get('decision')}")
    browser.close()
    budget = hp.Budget()
    budget.usd = sum(r.get("usd") or 0 for r in recs)
    summarise(recs, recs, budget, "regate of " + path + " (no new Haiku calls; cost = the original run's)", out)
    return 0


def summarise(recs, cands, budget, stopped, out):
    from extractors import haiku_pricing as hp
    by_dec = Counter(r.get("decision") for r in recs)
    by_reason = defaultdict(Counter)
    for r in recs:
        by_reason[r["reasons"][0]][r.get("decision")] += 1
    cost_mode = defaultdict(list)
    for r in recs:
        if r.get("steps"):
            cost_mode[r["mode"]].append(r["usd"])
    all_modes = Counter(c["mode"] for c in cands)
    proj = sum((sum(v) / len(v)) * all_modes[m] for m, v in cost_mode.items() if v)
    summ = {"date": date.today().isoformat(), "candidates": len(cands),
            "candidates_by_reason": Counter(c["reasons"][0] for c in cands),
            "candidates_by_mode": all_modes, "read": len(recs), "decisions": by_dec,
            "decisions_by_reason": {k: dict(v) for k, v in by_reason.items()},
            "usd": round(budget.usd, 4), "calls": budget.calls, "tokens_in": budget.tokens_in,
            "tokens_out": budget.tokens_out, "searches": budget.searches, "fetches": budget.fetches,
            "avg_usd_by_mode": {m: round(sum(v) / len(v), 5) for m, v in cost_mode.items() if v},
            "projected_usd_all_candidates": round(proj, 2), "stopped": stopped}
    json.dump(summ, open(os.path.join(out, "summary.json"), "w"), indent=1, default=dict)
    lines = [f"# Haiku pricing dry run {summ['date']} (nothing saved)", "",
             f"Candidates: {len(cands)} ({dict(summ['candidates_by_reason'])}); read {len(recs)}; "
             f"cost ${budget.usd:.2f}; {'stopped: ' + stopped if stopped else 'finished'}", "",
             "| decision | events | meaning |", "|---|---|---|"]
    for d, n in by_dec.most_common():
        lines.append(f"| {d} | {n} | {hp.DECISIONS.get(d, 'the free map read is complete now' if d == 'free_read_complete' else '')} |")
    lines += ["", "| first reason | " + " | ".join(sorted(by_dec)) + " |", "|---" * (len(by_dec) + 1) + "|"]
    for k, v in by_reason.items():
        lines.append(f"| {k} | " + " | ".join(str(v.get(d, 0)) for d in sorted(by_dec)) + " |")
    lines += ["", f"Average cost per event: {summ['avg_usd_by_mode']}; projected for all {len(cands)} candidates: "
              f"${summ['projected_usd_all_candidates']}", ""]
    for r in recs:
        if r.get("decision") in ("would_save", "would_replace", "would_remove", "keep_flag"):
            lines.append(f"- {r['id']} [{r['society']}] {r['name']} ({r['start']}): {r['decision']} "
                         f"{'; '.join(r.get('notes') or [])}")
            lines.append(f"  stored {r['stored']}")
            if r.get("would_save"):
                lines.append(f"  haiku  {r['would_save']}")
    open(os.path.join(out, "summary.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines[:30]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--ids", default="")
    ap.add_argument("--sources", default="")
    ap.add_argument("--per-reason", type=int, default=0)
    ap.add_argument("--per-source", type=int, default=0)
    ap.add_argument("--full-sources", default="", help="every candidate of these sources is read (the sample covers the rest)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--regate", default="", help="an earlier results.jsonl: re-run only the save gate (free)")
    a = ap.parse_args()
    from extractors import haiku_pricing as _hp
    if a.apply and not _hp.apply_allowed():
        print(f"saving is switched off: --apply needs {_hp.APPLY_ENV}={_hp.APPLY_OK} (go-live step, after Rai's OK)")
        return 2
    if a.apply and a.regate:
        print("--apply works on a fresh read only (never on a re-check of old answers)")
        return 2
    os.makedirs(a.out, exist_ok=True)
    if a.regate:
        return regate(a.regate, a.out)
    import anthropic
    from extractors import haiku_pricing as hp
    sb = _sb()
    cands = hp.select_candidates(sb, sources=[int(x) for x in a.sources.split(",") if x.strip()] or None)
    if a.ids:
        order = [int(x) for x in a.ids.split(",") if x.strip()]
        pos = {i: n for n, i in enumerate(order)}
        cands = sorted((c for c in cands if c["id"] in pos), key=lambda c: pos[c["id"]])   # read in the given order
    full = {int(x) for x in a.full_sources.split(",") if x.strip()}
    pick = [c for c in cands if c["source_id"] in full] + _sample([c for c in cands if c["source_id"] not in full],
                                                                  a.per_reason, a.per_source)
    print(f"candidates {len(cands)}: {dict(Counter(c['reasons'][0] for c in cands))}; reading {len(pick)}")
    titles = defaultdict(list)
    for c in cands:
        titles[c["source_id"]].append(c.get("conference_name"))
    client = anthropic.Anthropic()
    budget, browser = hp.Budget(), hp.Browser()
    recs, stopped = [], ""
    brake_src, rec_brake = None, []
    if a.apply:
        pick.sort(key=lambda c: c["source_id"])         # one brake session per source
    import gzip
    with open(os.path.join(a.out, "results.jsonl"), "w") as fh, \
            gzip.open(os.path.join(a.out, "page_copies.jsonl.gz"), "wt") as pc:
        for i, ev in enumerate(pick, 1):
            try:
                rec = run_event(client, ev, budget, browser, titles)
            except hp.StopRun as e:
                stopped = str(e)
                print(f"STOP: {e}")
                break
            except Exception as e:  # noqa: BLE001 - one broken event never stops the run
                rec = {"id": ev["id"], "source_id": ev["source_id"], "society": ev.get("society"),
                       "name": ev.get("conference_name"), "start": ev.get("start_date"), "reasons": ev["reasons"],
                       "mode": ev["mode"], "stored": _fmt(ev.get("stored")), "decision": "error",
                       "notes": [f"{type(e).__name__}: {str(e)[:200]}"], "steps": [], "usd": 0.0}
            g = rec.pop("_gate", None)
            if a.apply and g is not None:
                # go-live: one brake session per source (a source's mass change is held for Rai, held_changes.py)
                import database
                if brake_src != ev["source_id"]:
                    if brake_src is not None:
                        rec_brake.append(database.brake_end())
                    database.brake_begin(ev["source_id"], writer="tool:haiku_pricing", include_tools=True)
                    brake_src = ev["source_id"]
                try:
                    rec["saved"] = hp.save(ev, g)
                except Exception as e:  # noqa: BLE001 - a failed write is reported, never retried blindly
                    rec["saved"] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
            seen = rec.pop("_seen", None)
            if seen:
                pc.write(json.dumps({"id": rec["id"], "pages": seen}) + "\n")
            recs.append(rec)
            fh.write(json.dumps(rec, default=str) + "\n")
            fh.flush()
            print(f"[{i}/{len(pick)}] {rec['id']} {rec['reasons'][0]}/{rec['mode']}: {rec.get('decision')} "
                  f"${rec.get('usd', 0):.4f} (total ${budget.usd:.2f})")
    if a.apply and brake_src is not None:
        import database
        rec_brake.append(database.brake_end())
    if rec_brake:
        json.dump(rec_brake, open(os.path.join(a.out, "brake.json"), "w"), indent=1, default=str)
    browser.close()
    summarise(recs, cands, budget, stopped, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
