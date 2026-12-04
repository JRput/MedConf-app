"""Report descriptions shared verbatim by >= 5 events of different titles.

Read-only. Writes reports/ux/A/duplicate_descriptions.md (top 20 groups).
Run from medconf-scraper/:  ./.venv/bin/python tools/scan_duplicate_descriptions.py
"""
from __future__ import annotations

import os
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT.parent / "reports" / "ux" / "A" / "duplicate_descriptions.md"


def norm_key(d: str) -> str:
    return re.sub(r"\s+", " ", d.strip()).lower()[:300]


def fetch_all():
    from dotenv import load_dotenv
    from supabase import create_client
    load_dotenv(ROOT / ".env")
    c = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    rows, o = [], 0
    while True:
        b = (c.table("conferences").select("id,conference_name,description,source_id")
             .order("id").range(o, o + 999).execute().data)
        rows += b
        if len(b) < 1000:
            break
        o += 1000
    soc = {s["id"]: s["society"] for s in
           c.table("scraper_sources").select("id,society").execute().data}
    return rows, soc


def groups(rows, min_count=5):
    g = defaultdict(list)
    for r in rows:
        if r.get("description"):
            g[norm_key(r["description"])].append(r)
    out = [(k, v) for k, v in g.items()
           if len(v) >= min_count and len({x["conference_name"] for x in v}) > 1]
    out.sort(key=lambda kv: -len(kv[1]))
    return out


def main() -> int:
    from description_boilerplate import is_boilerplate
    rows, soc = fetch_all()
    gs = groups(rows)
    lines = ["# Duplicate descriptions (UX Brief A, A7.2)", "",
             f"Rows read: {len(rows)}. Groups shared verbatim (first 300 chars, "
             f"normalised) by >= 5 events with different titles: **{len(gs)}**. "
             "Top 20 below. Nothing was edited.", "",
             "| # | Events | Rejected by boilerplate list | Societies | Excerpt | Example titles |",
             "|---|---|---|---|---|---|"]
    for i, (k, v) in enumerate(gs[:20], 1):
        socs = sorted({soc.get(x["source_id"]) or "?" for x in v})
        titles = "; ".join(sorted({x["conference_name"] for x in v})[:3])
        ex = v[0]["description"].strip().replace("|", "\\|").replace("\n", " ")[:160]
        flag = "yes" if is_boilerplate(v[0]["description"]) else "no"
        lines.append(f"| {i} | {len(v)} | {flag} | {', '.join(socs)} | {ex} | "
                     f"{titles.replace('|', '/')} |")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n")
    print(f"{len(gs)} groups; wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
