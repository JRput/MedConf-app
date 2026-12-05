"""Read-only audit: run the shared description quality check on ALL live conferences.

Writes reports/descriptions/audit_<date>.md and .json: totals per reason, a source x
reason table, 5 example ids per reason and the D4 count (descriptions whose stated
date / fee / place contradicts the stored fields). Style-only failures
(`contains_logistics`) are reported apart from the broken ones.

Run from medconf-scraper/:  ./.venv/bin/python tools/description_audit.py
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT_DIR = ROOT.parent / "reports" / "descriptions"

from description_quality import (  # noqa: E402
    BROKEN_REASONS, REASONS, check_description, logistics_contradictions,
)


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


def fetch_all():
    from dotenv import load_dotenv
    from supabase import create_client
    load_dotenv(ROOT / ".env")
    c = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    rows = _page(c, "conferences",
                 "id,conference_name,description,start_date,end_date,city,venue_name,source_id",
                 lambda q: q.eq("archived", False))
    tiers = _page(c, "pricing_tiers", "id,conference_id,price_gbp")
    soc = {s["id"]: s["society"] for s in c.table("scraper_sources").select("id,society").execute().data}
    prices = defaultdict(list)
    for t in tiers:
        if t.get("price_gbp") is not None:
            prices[t["conference_id"]].append(float(t["price_gbp"]))
    return rows, prices, soc


def audit(rows, prices, soc):
    per_reason, per_src = Counter(), defaultdict(Counter)
    examples = defaultdict(list)
    soft_ok = Counter()          # ok when logistics is not enforced, per reason (style-only bucket)
    d4 = []
    for r in rows:
        kw = dict(title=r["conference_name"] or "", start_date=r.get("start_date"), end_date=r.get("end_date"),
                  city=r.get("city"), venue_name=r.get("venue_name"))
        res = check_description(r.get("description"), prices=prices.get(r["id"]), **kw)
        reason = res.reason or "ok"
        per_reason[reason] += 1
        per_src[soc.get(r["source_id"], str(r["source_id"]))][reason] += 1
        if len(examples[reason]) < 5:
            examples[reason].append({"id": r["id"], "title": (r["conference_name"] or "")[:70], "detail": res.detail,
                                     "text": (r.get("description") or "")[:140]})
        if r.get("description"):
            bad = logistics_contradictions(r["description"], prices=prices.get(r["id"]), **{
                k: v for k, v in kw.items() if k != "title"})
            if bad:
                d4.append({"id": r["id"], "source": soc.get(r["source_id"], r["source_id"]), "why": bad[:3]})
    return per_reason, per_src, examples, d4


def render(rows, per_reason, per_src, examples, d4, today):
    n = len(rows)
    broken = sum(per_reason[k] for k in BROKEN_REASONS)
    style = per_reason["contains_logistics"]
    ok = per_reason["ok"]
    L = [f"# Description quality audit {today}", "",
         f"Live (non-archived) conferences checked: **{n}**. Read-only; nothing was written to production.", "",
         f"- OK (passes every rule incl. owner style): **{ok}**",
         f"- Style-only failures (`contains_logistics`: a date / fee / venue / link is stated, text otherwise sound): **{style}**",
         f"- Broken (any other reason): **{broken}**",
         f"- OK if logistics were NOT enforced: **{ok + style}**",
         f"- D4: descriptions whose stated date / fee / place CONTRADICTS the stored fields: **{len(d4)}**", "",
         "## Totals per reason", "", "| reason | rows |", "|---|---|"]
    for k in ("ok",) + REASONS:
        L.append(f"| {k} | {per_reason[k]} |")
    L += ["", "## Source x reason (rows; zero cells omitted; sources with any failure)", "",
          "| source | rows | ok | " + " | ".join(REASONS) + " |", "|---|---|---|" + "---|" * len(REASONS)]
    for s, c in sorted(per_src.items(), key=lambda kv: -(sum(kv[1].values()) - kv[1]["ok"])):
        if sum(c.values()) == c["ok"]:
            continue
        L.append(f"| {s} | {sum(c.values())} | {c['ok']} | " + " | ".join(str(c[k] or "") for k in REASONS) + " |")
    L += ["", "## Examples (5 ids per reason)", ""]
    for k in REASONS:
        L.append(f"### {k} ({per_reason[k]})")
        for e in examples.get(k, []):
            L.append(f"- {e['id']} {e['title']} - {e['detail'] or ''} - `{e['text'].replace(chr(10), ' ')}`")
        L.append("")
    L += ["## D4 contradictions (first 25)", ""]
    for e in d4[:25]:
        L.append(f"- {e['id']} ({e['source']}): " + "; ".join(e["why"]))
    return "\n".join(L) + "\n"


def main() -> int:
    rows, prices, soc = fetch_all()
    per_reason, per_src, examples, d4 = audit(rows, prices, soc)
    today = date.today().isoformat()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"audit_{today}.md").write_text(render(rows, per_reason, per_src, examples, d4, today), encoding="utf-8")
    (OUT_DIR / f"audit_{today}.json").write_text(json.dumps({
        "date": today, "rows": len(rows), "per_reason": per_reason,
        "per_source": {k: dict(v) for k, v in per_src.items()},
        "examples": examples, "d4": d4}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"rows={len(rows)} " + " ".join(f"{k}={per_reason[k]}" for k in ("ok",) + REASONS) + f" d4={len(d4)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
