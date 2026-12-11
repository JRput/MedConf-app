"""Before/after snapshot + change report for a data-accuracy run (FR4, owner 2026-12-11). READ-ONLY, runs locally.

    cd medconf-scraper
    ./.venv/bin/python -m tools.accuracy_snapshot snapshot --scope live --out /path/before.json
    ... run the recheck ...
    ./.venv/bin/python -m tools.accuracy_snapshot snapshot --scope live --out /path/after.json
    ./.venv/bin/python -m tools.accuracy_snapshot diff before.json after.json --run-id recheck-20261211 \
        --out-md report.md --out-json report.json [--sources 1,17,18]

`snapshot` records per conference row the fields in CONF_FIELDS, its pricing tiers and its course_sessions count, plus the
scope (live | all) and a UTC timestamp. `diff` refuses two snapshots of different scope (HQ LESSON #98: before and after
must share one row scope), compares like-for-like ids, lists rows new in `after` separately, and reports EVERY changed value
(field, before -> after) joined with its reason from `data_quarantine` (matched on run id + conference id + field; tiers on
conference id). A change with no recorded reason is marked '▲ no recorded reason'; quarantine rows with no visible diff are
listed too.

The repo is PUBLIC: never upload the snapshot / report files as workflow artifacts or commit them (they hold event data
only, but keep them local). Never prints keys. Writes nothing to the database.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PAGE = 1000   # PostgREST row cap

CONF_FIELDS = ["id", "source_id", "conference_name", "archived", "start_date", "end_date", "venue_name", "city", "country",
               "region", "event_format", "cpd_accredited", "cpd_points", "abstract_deadline", "abstract_open", "booking_url",
               "organiser_url", "schedule_type"]
TIER_FIELDS = ["id", "conference_id", "session_id", "tier_label", "price_gbp", "currency", "is_early_bird",
               "early_bird_deadline"]
# fields compared in a diff (id and the name are identity / display)
DIFF_FIELDS = [f for f in CONF_FIELDS if f not in ("id", "conference_name")] + ["conference_name"]

NO_REASON = "▲ no recorded reason"
FILLED = "filled (no prior value)"


# ------------------------------------------------------------------ snapshot (database access, lazy import)
def _page_all(query_factory):
    """Page until an EMPTY page: a server cap below PAGE (a short page that is not the last) can never truncate silently."""
    out, off = [], 0
    while True:
        rows = query_factory().range(off, off + PAGE - 1).execute().data or []
        if not rows:
            return out
        out.extend(rows)
        off += len(rows)


def take_snapshot(scope: str) -> dict:
    from database import supabase   # lazy: tests and `diff` never touch the database
    sb = supabase

    def confs():
        q = sb.table("conferences").select(",".join(CONF_FIELDS)).order("id")
        return q.eq("archived", False) if scope == "live" else q
    rows = _page_all(confs)
    ids = {r["id"] for r in rows}
    tiers = _page_all(lambda: sb.table("pricing_tiers").select(",".join(TIER_FIELDS)).order("id"))
    tiers_by = defaultdict(list)
    for t in tiers:
        if t["conference_id"] in ids:
            tiers_by[t["conference_id"]].append({k: t.get(k) for k in TIER_FIELDS if k != "conference_id"})
    sess = _page_all(lambda: sb.table("course_sessions").select("id,course_id").order("id"))
    sess_n = defaultdict(int)
    for s in sess:
        sess_n[s["course_id"]] += 1
    names = {}
    try:
        for s in _page_all(lambda: sb.table("scraper_sources").select("id,source_name").order("id")):
            names[str(s["id"])] = s["source_name"]
    except Exception:  # noqa: BLE001 - names are cosmetic
        pass
    for r in rows:
        r["tiers"] = tiers_by.get(r["id"], [])
        r["sessions"] = sess_n.get(r["id"], 0)
    return {"scope": scope, "taken_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source_names": names, "rows": rows}


def fetch_quarantine(run_id: str) -> list:
    from database import supabase
    return _page_all(lambda: supabase.table("data_quarantine").select(
        "id,run_id,source_id,table_name,row_id,conference_id,field,old_value,new_value,reason_code,writer,removed_at")
        .eq("run_id", run_id).order("id"))


# ------------------------------------------------------------------ diff (pure)
class ScopeMismatch(Exception):
    pass


def _reason_text(q: dict) -> str:
    w = f" [{q['writer']}]" if q.get("writer") else ""
    return f"{q['reason_code']}{w}"


def _conf_id(q: dict):
    cid = q.get("conference_id")
    if cid is None and q.get("table_name") == "conferences" and q.get("row_id") not in (None, ""):
        try:
            cid = int(q["row_id"])
        except (TypeError, ValueError):
            cid = None
    return cid


def tier_key(t: dict) -> tuple:
    return (t.get("session_id") or "", (t.get("tier_label") or "").strip(), (t.get("currency") or "").strip())


def tier_state(t: dict) -> tuple:
    p = t.get("price_gbp")
    return (None if p is None else round(float(p), 2), t.get("early_bird_deadline"), bool(t.get("is_early_bird")))


def _fmt(v) -> str:
    if isinstance(v, dict) and "written" in v:      # quarantine new_value = {'written': ..., 'proposed': ...}
        v = v["written"]
    return "∅" if v is None or v == "" else str(v)


def diff_snapshots(before: dict, after: dict, quarantine: list, sources: set | None = None) -> dict:
    if before.get("scope") != after.get("scope"):
        raise ScopeMismatch(f"snapshot scopes differ: before={before.get('scope')!r} after={after.get('scope')!r} "
                            f"(LESSON #98: one row scope for both)")
    b = {r["id"]: r for r in before["rows"]}
    a = {r["id"]: r for r in after["rows"]}
    keep = (lambda r: True) if not sources else (lambda r: r.get("source_id") in sources)
    like = sorted(i for i in b if i in a and keep(b[i]))
    gone = sorted(i for i in b if i not in a and keep(b[i]))
    new = sorted(i for i in a if i not in b and not a[i].get("archived") and keep(a[i]))

    q_conf = defaultdict(list)     # (cid, field) -> [q]
    q_tier = defaultdict(list)     # cid -> [q]
    q_sess = defaultdict(list)
    for q in quarantine:
        if sources and q.get("source_id") not in sources:
            continue
        cid = _conf_id(q)
        if q.get("table_name") == "conferences":
            q_conf[(cid, q.get("field"))].append(q)
        elif q.get("table_name") == "pricing_tiers":
            q_tier[cid].append(q)
        else:
            q_sess[cid].append(q)

    changes, used_conf, used_tier = [], set(), set()
    for i in like:
        rb, ra = b[i], a[i]
        for f in DIFF_FIELDS:
            vb, va = rb.get(f), ra.get(f)
            if vb == va:
                continue
            qs = q_conf.get((i, f), [])
            if qs:
                used_conf.add((i, f))
                reason = "; ".join(sorted({_reason_text(q) for q in qs}))
                if vb in (None, ""):
                    reason = f"{FILLED}; {reason}"
            else:
                reason = FILLED if vb in (None, "") else NO_REASON
            changes.append({"id": i, "source_id": rb.get("source_id"), "name": ra.get("conference_name"), "kind": "field",
                            "field": f, "before": vb, "after": va, "reason": reason})
        tb = {tier_key(t): t for t in rb.get("tiers", [])}
        ta = {tier_key(t): t for t in ra.get("tiers", [])}
        tq = q_tier.get(i, [])
        tq_reason = "; ".join(sorted({_reason_text(q) for q in tq}))
        for k in sorted(set(tb) | set(ta)):
            if k in tb and k in ta:
                if tier_state(tb[k]) == tier_state(ta[k]):
                    continue
                kind, bv, av = "tier changed", tier_state(tb[k]), tier_state(ta[k])
            elif k in ta:
                kind, bv, av = "tier added", None, tier_state(ta[k])
            else:
                kind, bv, av = "tier removed", tier_state(tb[k]), None
            if tq:
                used_tier.add(i)
                reason = tq_reason
                if kind == "tier added" and not rb.get("tiers"):
                    reason = f"{FILLED}; {reason}"
            else:
                reason = FILLED if (kind == "tier added" and not rb.get("tiers")) else NO_REASON
            changes.append({"id": i, "source_id": rb.get("source_id"), "name": ra.get("conference_name"), "kind": kind,
                            "field": f"tier {k[1]} [{k[2]}]" + (f" session {k[0][:8]}" if k[0] else ""),
                            "before": bv, "after": av, "reason": reason})

    unmatched = []
    for (cid, f), qs in q_conf.items():
        if (cid, f) not in used_conf:
            for q in qs:
                unmatched.append({"table": "conferences", "conference_id": cid, "source_id": q.get("source_id"), "field": f,
                                  "old": q.get("old_value"), "new": q.get("new_value"), "reason": _reason_text(q)})
    for cid, qs in q_tier.items():
        if cid not in used_tier:
            for q in qs:
                unmatched.append({"table": "pricing_tiers", "conference_id": cid, "source_id": q.get("source_id"),
                                  "field": q.get("field"), "old": q.get("old_value"), "new": q.get("new_value"),
                                  "reason": _reason_text(q)})
    for cid, qs in q_sess.items():
        for q in qs:
            unmatched.append({"table": q.get("table_name"), "conference_id": cid, "source_id": q.get("source_id"),
                              "field": q.get("field"), "old": q.get("old_value"), "new": q.get("new_value"),
                              "reason": _reason_text(q)})

    cov = _coverage(b, a, like, new)
    return {"scope": before["scope"], "before_taken_at": before.get("taken_at"), "after_taken_at": after.get("taken_at"),
            "like_for_like": len(like), "new_rows": [{"id": i, "source_id": a[i].get("source_id"),
                                                      "name": a[i].get("conference_name")} for i in new],
            "left_scope": [{"id": i, "source_id": b[i].get("source_id"), "name": b[i].get("conference_name")} for i in gone],
            "coverage": cov, "swings": [s for s, c in cov.items() if _swing(c)],
            "changes": changes, "unmatched_quarantine": unmatched,
            "source_names": {**before.get("source_names", {}), **after.get("source_names", {})}}


METRICS = [("prices", lambda r: bool(r.get("tiers"))), ("cpd", lambda r: bool(r.get("cpd_accredited"))),
           ("city", lambda r: bool(r.get("city"))), ("venue", lambda r: bool(r.get("venue_name"))),
           ("abstract_dl", lambda r: bool(r.get("abstract_deadline"))),
           ("early_bird_dl", lambda r: any(t.get("early_bird_deadline") for t in r.get("tiers", [])))]


def _coverage(b: dict, a: dict, like: list, new: list) -> dict:
    out = {}
    for i in like:
        s = str(b[i].get("source_id"))
        c = out.setdefault(s, {"live_before": 0, "live_after": 0, "new": 0,
                               **{f"{m}_before": 0 for m, _ in METRICS}, **{f"{m}_after": 0 for m, _ in METRICS}})
        c["live_before"] += 1
        c["live_after"] += 1
        for m, fn in METRICS:
            c[f"{m}_before"] += int(fn(b[i]))
            c[f"{m}_after"] += int(fn(a[i]))
    for i in new:
        s = str(a[i].get("source_id"))
        c = out.setdefault(s, {"live_before": 0, "live_after": 0, "new": 0,
                               **{f"{m}_before": 0 for m, _ in METRICS}, **{f"{m}_after": 0 for m, _ in METRICS}})
        c["new"] += 1
    return dict(sorted(out.items(), key=lambda kv: int(kv[0]) if kv[0].lstrip("-").isdigit() else 10**9))


def _swing(c: dict) -> bool:
    """LESSON #98 sanity: the price count moved by more than 2x (up or down) on a source with a real number of prices."""
    pb, pa = c["prices_before"], c["prices_after"]
    hi, lo = max(pb, pa), min(pb, pa)
    return hi >= 5 and (lo == 0 or hi / lo > 2)


# ------------------------------------------------------------------ report rendering
def render_md(d: dict, run_id: str) -> str:
    names = d["source_names"]
    L = [f"# Before / after — run `{run_id}` — scope: {d['scope']}", "",
         f"Scope: **{d['scope']}**"
         + (" (live rows only: rows the run un-archived show as new rows and rows it archived as left the scope — use scope all to see those moves as `archived` changes)" if d['scope'] == 'live' else "")
         + f" · before {d['before_taken_at']} · after {d['after_taken_at']} · "
         f"{d['like_for_like']} like-for-like rows · {len(d['new_rows'])} new live rows · {len(d['left_scope'])} rows left the scope", "",
         "| source | live | prices | CPD | city | venue | abstract dl | early-bird dl |", "|---|---|---|---|---|---|---|---|"]
    for s, c in d["coverage"].items():
        nm = names.get(s, "")
        L.append(f"| {s} {nm} | {c['live_before']}→{c['live_after']} (+{c['new']} new) | "
                 + " | ".join(f"{c[m + '_before']}→{c[m + '_after']}" for m, _ in METRICS) + " |")
    L.append("")
    if d["swings"]:
        L += ["**Sanity (LESSON #98): price count swung > 2× on source(s) " + ", ".join(d["swings"]) + " — check the scope / the run before trusting this.**", ""]
    else:
        L += ["Sanity (LESSON #98): no source's price count swung more than 2×.", ""]
    ch = d["changes"]
    unexplained = [c for c in ch if c["reason"] == NO_REASON]
    L += [f"## Changes ({len(ch)}; {len(unexplained)} without a recorded reason)", ""]
    by_src = defaultdict(list)
    for c in ch:
        by_src[c["source_id"]].append(c)
    for s in sorted(by_src, key=lambda x: (x is None, x)):
        L += [f"### Source {s} {names.get(str(s), '')} ({len(by_src[s])})", ""]
        for c in by_src[s]:
            L.append(f"- #{c['id']} {c['name']} · **{c['field']}**: {_fmt(c['before'])} → {_fmt(c['after'])} — {c['reason']}")
        L.append("")
    if d["new_rows"]:
        L += [f"## New rows ({len(d['new_rows'])})", ""] + [f"- #{r['id']} (source {r['source_id']}) {r['name']}" for r in d["new_rows"]] + [""]
    if d["left_scope"]:
        L += [f"## Rows that left the scope ({len(d['left_scope'])}; archived or deleted)", ""] + \
             [f"- #{r['id']} (source {r['source_id']}) {r['name']}" for r in d["left_scope"]] + [""]
    um = d["unmatched_quarantine"]
    L += [f"## Quarantine rows with no visible diff ({len(um)})", ""]
    for u in um:
        L.append(f"- {u['table']} conf {u['conference_id']} (source {u['source_id']}) {u['field']}: "
                 f"{_fmt(u['old'])} → {_fmt(u['new'])} — {u['reason']}")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ CLI
def _src(v: str | None):
    return {int(x) for x in v.split(",") if x.strip()} if v else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot", help="read-only snapshot of conferences + tiers + session counts")
    s.add_argument("--scope", choices=["live", "all"], required=True)
    s.add_argument("--out", required=True)
    d = sub.add_parser("diff", help="before/after report joined with data_quarantine reasons")
    d.add_argument("before")
    d.add_argument("after")
    d.add_argument("--run-id", required=True)
    d.add_argument("--out-md", required=True)
    d.add_argument("--out-json", required=True)
    d.add_argument("--sources", help="comma list of source ids to report on")
    args = ap.parse_args(argv)
    if args.cmd == "snapshot":
        snap = take_snapshot(args.scope)
        Path(args.out).write_text(json.dumps(snap))
        print(f"snapshot scope={args.scope} rows={len(snap['rows'])} "
              f"tiers={sum(len(r['tiers']) for r in snap['rows'])} -> {args.out}")
        return 0
    before = json.loads(Path(args.before).read_text())
    after = json.loads(Path(args.after).read_text())
    try:
        rep = diff_snapshots(before, after, fetch_quarantine(args.run_id), _src(args.sources))
    except ScopeMismatch as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    Path(args.out_md).write_text(render_md(rep, args.run_id))
    Path(args.out_json).write_text(json.dumps(rep, indent=1, default=str))
    print(f"changes={len(rep['changes'])} unexplained={sum(c['reason'] == NO_REASON for c in rep['changes'])} "
          f"quarantine_unmatched={len(rep['unmatched_quarantine'])} new={len(rep['new_rows'])} swings={rep['swings']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
