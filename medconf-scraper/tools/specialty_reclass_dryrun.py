"""REPORT-ONLY: what the opt-in classifier v2 WOULD change, per source (owner review).

v2 (`classify_specialty(..., v2=True)`) is used only by extractors/resus.py; every other
extractor keeps the default classifier, so NOTHING below changes tonight. This report shows
what adopting v2 elsewhere would do. Reads conferences (read-only, paginated), runs
classify_specialty(title, stored description, v2=True) and writes
reports/specialty_reclass_dryrun.md. Never writes to the database.
A row "changes" when v2 returns a label different from the stored one; a None result leaves
the stored value alone (as the scraper does).
CAVEAT: stored descriptions are short summaries, not the full page bodies the extractors feed
the classifier, so real-run differences can be larger (the title-first rule makes most rows
body-independent).

Run from medconf-scraper/:  ./.venv/bin/python tools/specialty_reclass_dryrun.py
"""
from __future__ import annotations

import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from extractors.specialty_classifier import classify_specialty  # noqa: E402

OUT = ROOT.parent / "reports" / "specialty_reclass_dryrun.md"
PAGE = 1000


def fetch_rows() -> list[dict]:
    url = os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1/conferences"
    key = os.environ["SUPABASE_KEY"]
    h = {"apikey": key, "Authorization": f"Bearer {key}"}
    rows, off = [], 0
    with httpx.Client(timeout=60) as cl:
        while True:
            r = cl.get(url, headers=h, params={
                "select": "id,source_id,conference_name,description,specialty,archived",
                "archived": "eq.false", "order": "id.asc",
                "limit": PAGE, "offset": off})
            r.raise_for_status()
            batch = r.json()
            rows += batch
            if len(batch) < PAGE:
                return rows
            off += PAGE


def main() -> None:
    rows = fetch_rows()
    per = defaultdict(list)
    for r in rows:
        new = classify_specialty(r.get("conference_name"), r.get("description"), v2=True)
        old = r.get("specialty")
        if new and new != old:
            per[r["source_id"]].append((r["id"], r["conference_name"], old, new))
    total_changes = sum(len(v) for v in per.values())
    top = sorted(per.items(), key=lambda kv: -len(kv[1]))
    L = ["# Specialty classifier v2 dry run (REPORT ONLY, nothing written)", "",
         "What `classify_specialty(..., v2=True)` WOULD change if adopted by other sources. "
         "Only the Resus extractor uses v2 today; the default classifier is unchanged. "
         "Uses stored titles and stored descriptions, not full page bodies.", "",
         f"- Live rows read: {len(rows)}",
         f"- Total rows that would change: {total_changes}",
         f"- Sources affected: {len(per)}", "", "## Top 10 sources by changes", ""]
    L += [f"- source {sid}: {len(v)}" for sid, v in top[:10]]
    L += ["", "## Per source", ""]
    for sid, v in top:
        L.append(f"### Source {sid}: {len(v)} changes")
        for (f, t), n in Counter((o, n) for _, _, o, n in v).most_common():
            L.append(f"- {f or 'NULL'} -> {t}: {n}")
        L.append("")
        for i, name, o, n in v[:10]:
            L.append(f"  - {i} | {(name or '')[:90]} | {o or 'NULL'} -> {n}")
        L.append("")
    OUT.write_text("\n".join(L))
    print("\n".join(L[:20]))


if __name__ == "__main__":
    main()
