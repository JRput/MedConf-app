"""One side-by-side summary of the per-source sign-off sheets (pricing test of the 48 shortlisted sources, 16 Dec 2026).
READ-ONLY: reads the sheets' .json files (tools/pricing_signoff.py --out DIR) and, when SUPABASE_URL is set, the
source names. Writes DIR/SUMMARY.md. No verdicts: it counts, per source, what the new way read next to what MedConf
stores now, and lists a few examples.

    cd medconf-scraper && python tools/pricing_test_summary.py ../reports/pricing_pilot/test48
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def summarise(events: list) -> dict:
    s = {"events": len(events), "complete": 0, "incomplete": 0, "same_set": 0, "new_on_empty": 0, "differ": 0,
         "both_none": 0, "same": 0, "new": 0, "changed": 0, "gone": 0, "examples": []}
    for e in events:
        rows = [tuple(r) for r in e.get("rows") or []]
        if not str(e.get("outcome", "")).startswith("read complete"):
            s["incomplete"] += 1
            continue
        s["complete"] += 1
        verdicts = [r[3] for r in rows]
        for v in verdicts:
            if v in s:
                s[v] += 1
        if not rows:
            s["both_none"] += 1
        elif all(v == "same" for v in verdicts):
            s["same_set"] += 1
        elif all(v == "new" for v in verdicts):
            s["new_on_empty"] += 1
            s["examples"].append((e, rows))
        else:
            s["differ"] += 1
            s["examples"].append((e, rows))
    return s


def _names() -> dict:
    if not os.environ.get("SUPABASE_URL"):
        return {}
    try:
        from database import supabase
        return {r["id"]: r["source_name"] for r in supabase.table("scraper_sources").select("id,source_name").execute().data or []}
    except Exception:  # noqa: BLE001 - names are a nicety
        return {}


def main(folder: str) -> int:
    d = Path(folder)
    from extractors.pricing_maps_test import TEST_SOURCES
    names = _names()
    sums = {}
    for sid in TEST_SOURCES:
        f = d / f"source_{sid}.json"
        if f.exists():
            sums[sid] = summarise(json.loads(f.read_text(encoding="utf-8")))
    md = ["# Pricing test: 48 shortlisted sources (read-only)", "",
          "New way = the pricing step with each source's test map (extractors/pricing_maps_test.py). Stored = what "
          "MedConf holds now (the old way). Nothing was saved.", "",
          "Columns: events opened; read complete; same prices; new way found prices where MedConf has none; "
          "the two differ; neither has prices; new way could not finish (MedConf would keep its prices).", "",
          "| id | source | events | complete | same | new on empty | differ | none either | not finished |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    missing = [sid for sid in TEST_SOURCES if sid not in sums]
    for sid, s in sums.items():
        md.append(f"| {sid} | {str(names.get(sid, ''))[:40]} | {s['events']} | {s['complete']} | {s['same_set']} | "
                  f"{s['new_on_empty']} | {s['differ']} | {s['both_none']} | {s['incomplete']} |")
    tot = {k: sum(s[k] for s in sums.values()) for k in
           ("events", "complete", "same_set", "new_on_empty", "differ", "both_none", "incomplete")}
    md.append(f"| | **total** | {tot['events']} | {tot['complete']} | {tot['same_set']} | {tot['new_on_empty']} | "
              f"{tot['differ']} | {tot['both_none']} | {tot['incomplete']} |")
    if missing:
        md += ["", "No sheet (not run here, or failed): " + ", ".join(str(m) for m in missing)]
    md += ["", "## Examples (up to 3 per source where the two differ or the new way found new prices)"]
    for sid, s in sums.items():
        if not s["examples"]:
            continue
        md += ["", f"### {sid} {names.get(sid, '')}"]
        for e, rows in s["examples"][:3]:
            md += ["", f"**{e.get('name')}** ({e.get('start')}) [page]({e.get('url')})", "",
                   "| Price | Stored now | New way | |", "| --- | --- | --- | --- |"]
            md += [f"| {str(r[0]).replace('|', '/')[:80]} | {r[1]} | {r[2]} | {r[3]} |" for r in rows[:12]]
            if len(rows) > 12:
                md.append(f"| ... {len(rows) - 12} more | | | |")
    (d / "SUMMARY.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"wrote {d / 'SUMMARY.md'} ({len(sums)} sources)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "../reports/pricing_pilot/test48"))
