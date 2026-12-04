"""One-off re-tag (UX-B X5): teaching/supervision/exam courses filed under a leadership-management
specialty -> "Medical Education" (parent medical-education, clinical).

Scope: live (non-archived) rows of sources 4 (RCP), 24 (ALSG), 27 (RCPsych) whose raw specialty maps to
leadership-management AND whose title matches extractors.rcp._TEACHING_TITLE (same rule the extractors
now apply at scrape time). The is_non_clinical trigger recomputes on UPDATE OF specialty, so re-tagged
rows leave the hidden set automatically.

Dry run by default (prints id, source, title, old -> new). --apply PATCHes each row compare-and-swap on the
specialty that was read (a row edited since is skipped). Needs the foreman's go: never run --apply from a ticket.

Run from medconf-scraper/:
    ./.venv/bin/python tools/retag_medical_education.py
    ./.venv/bin/python tools/retag_medical_education.py --apply
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import quote

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from extractors.rcp import retag_medical_education, MEDICAL_EDUCATION  # noqa: E402

SOURCES = (4, 24, 27)
PAGE = 1000


def _env():
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_KEY")
    if not url or not key:
        sys.exit("SUPABASE_URL / SUPABASE_KEY missing (medconf-scraper/.env)")
    return url.rstrip("/"), {"apikey": key, "Authorization": f"Bearer {key}"}


def fetch_rows(url: str, hdr: dict) -> list[dict]:
    rows, start = [], 0
    srcs = ",".join(str(s) for s in SOURCES)
    while True:
        q = (f"{url}/rest/v1/conferences?select=id,source_id,conference_name,specialty"
             f"&archived=eq.false&source_id=in.({srcs})&order=id&offset={start}&limit={PAGE}")
        r = httpx.get(q, headers=hdr, timeout=60)
        r.raise_for_status()
        batch = r.json()
        rows += batch
        if len(batch) < PAGE:
            return rows
        start += PAGE


def select(rows: list[dict]) -> list[dict]:
    return [r for r in rows
            if retag_medical_education(r.get("conference_name"), r.get("specialty")) == MEDICAL_EDUCATION
            and r.get("specialty") != MEDICAL_EDUCATION]


def apply_one(client, url: str, hdr: dict, row: dict) -> bool:
    h = {**hdr, "Content-Type": "application/json", "Prefer": "return=representation"}
    target = f"{url}/rest/v1/conferences?id=eq.{row['id']}&specialty=eq.{quote(row['specialty'], safe='')}"
    resp = client.patch(target, headers=h, timeout=60, json={"specialty": MEDICAL_EDUCATION})
    resp.raise_for_status()
    if not resp.json():
        print(f"row {row['id']} changed since read, skipped")
        return False
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    url, hdr = _env()
    cands = select(fetch_rows(url, hdr))
    for r in cands:
        print(f"{r['id']}\t{r['source_id']}\t{r['conference_name']}\t{r['specialty']} -> {MEDICAL_EDUCATION}")
    print(f"\ncandidates={len(cands)}")
    if not a.apply:
        return 0
    if not cands:
        sys.exit("refusing to apply: 0 candidates")
    ok = skipped = 0
    with httpx.Client() as c:
        for r in cands:
            if apply_one(c, url, hdr, r):
                ok += 1
            else:
                skipped += 1
    print(f"applied {ok}, skipped {skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
