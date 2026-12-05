"""Read-only: compare our stored future course_sessions with resus.org.uk's own pagers.

For source 29 (Resuscitation Council UK courses) every course page lists its availability
table five rows per page (?page=0..N). The site's session count for a course is
    (last_page) * 5 + rows on the last page
so two requests per course (dated pages only; other page kinds are classified from page 0 and not counted) (page 0 for the pager, then the last page). Fetches are
robots-gated, use the default fetch agent and wait >= 1 s between requests. Compared with
our stored course_sessions (start_date >= today) per course; verdict OK when
ours >= site - TOLERANCE (sessions added since the scrape), else MISMATCH.

Never writes to the database. --write saves the Markdown table to
reports/resus_session_comparison.md.

Run from medconf-scraper/:  ./.venv/bin/python -m tools.compare_course_sessions [--write]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # medconf-scraper/
sys.path.insert(0, str(ROOT))

SOURCE_ID = 29
ROWS_PER_PAGE = 5
TOLERANCE = 5
MIN_INTERVAL = 1.0
REPORT = ROOT.parent / "reports" / "resus_session_comparison.md"

try:  # page-walking helpers live in extractors.resus (never edited here)
    from extractors.resus import _AVAIL_TABLE_RE, _LAST_PAGE_RE, _ROW_RE
except Exception:  # noqa: BLE001 - keep the tool usable if the private names move
    _AVAIL_TABLE_RE = re.compile(r'<table class="table table-hover[^"]*">.*?</table>', re.S)
    _LAST_PAGE_RE = re.compile(r'pager__item--last.*?href="\?page=(\d+)"', re.S)
    _ROW_RE = re.compile(r'<tr class="([^"]*)">(.*?)</tr>', re.S)


def count_rows(html: str | None) -> int:
    """Availability-table rows on one page (0 when there is no table: pure e-learning)."""
    if not html:
        return 0
    m = _AVAIL_TABLE_RE.search(html)
    return len(_ROW_RE.findall(m.group(0))) if m else 0


def last_page_index(html: str | None) -> int:
    """Zero-based index of the last pager page (0 = no pager = a single page)."""
    m = _LAST_PAGE_RE.search(html or "")
    return int(m.group(1)) if m else 0


def site_count(first_html: str | None, last_html: str | None = None) -> int:
    """Site session count from page 0 and the last page. Without a pager page 0 is all."""
    last = last_page_index(first_html)
    if last == 0:
        return count_rows(first_html)
    return last * ROWS_PER_PAGE + count_rows(last_html)


KIND_VERDICT = {"centre-directory": "centre directory — no dated sessions published",
                "explicit-empty": "site says none",
                "no-widget": "no schedule widget"}


def classify_page(html: str | None) -> str:
    """dated | centre-directory | explicit-empty | no-widget | unknown (html is None)."""
    if html is None:
        return "unknown"
    m = _AVAIL_TABLE_RE.search(html)
    if m:
        return "dated" if "view-field-start-date-1-table-column" in m.group(0) else "centre-directory"
    if re.search(r"could not find any courses matching", html, re.I):
        return "explicit-empty"
    return "no-widget"


def verdict(site: int, ours: int) -> str:
    return "OK" if ours >= site - TOLERANCE else "MISMATCH"


def render(rows: list[dict], day: str) -> str:
    lines = [f"# Resus session comparison {day}", "",
             f"Source {SOURCE_ID}. Site = pager pages x {ROWS_PER_PAGE} + rows on the last page; "
             f"ours = stored `course_sessions` with start_date >= {day}. "
             f"OK when ours >= site - {TOLERANCE}.", "",
             "| course id | title | archived | page kind | site sessions | our sessions | difference | verdict |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        site = "n/a" if r["site"] is None else r["site"]
        diff = "n/a" if r["site"] is None else r["ours"] - r["site"]
        lines.append(f"| {r['id']} | {r['title']} | {'yes' if r['archived'] else 'no'} | "
                     f"{r.get('kind', 'dated')} | {site} | "
                     f"{r['ours']} | {diff} | {r['verdict']} |")
    dated = [r for r in rows if r.get("kind", "dated") == "dated"]
    bad = [r for r in dated if r["verdict"] != "OK"]
    lines += ["", f"{len(rows)} courses; {len(dated)} dated pages compared, {len(dated) - len(bad)} OK, "
                  f"{len(bad)} MISMATCH/UNKNOWN; {len(rows) - len(dated)} not comparable."]
    return "\n".join(lines) + "\n"


def _fetch(url: str, state: dict) -> str | None:
    import robots_gate
    from extractors.http_fetch import fetch_html
    if not robots_gate.allowed(url):
        print(f"robots disallows {url}", file=sys.stderr)
        return None
    wait = MIN_INTERVAL - (time.monotonic() - state.get("t", 0.0))
    if wait > 0:
        time.sleep(wait)
    robots_gate.pace(url)
    state["t"] = time.monotonic()
    return fetch_html(url, browser=None, timeout=30.0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true", help=f"write {REPORT.name} under reports/")
    args = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from supabase import create_client
    cl = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    today = date.today().isoformat()
    courses = (cl.table("conferences").select("id,conference_name,source_url,booking_url,archived")
               .eq("source_id", SOURCE_ID).order("id").execute().data or [])
    ours: dict = {}
    start = 0
    while True:
        batch = (cl.table("course_sessions").select("id,course_id").gte("start_date", today)
                 .in_("course_id", [c["id"] for c in courses]).order("id")
                 .range(start, start + 999).execute().data or [])
        for r in batch:
            ours[r["course_id"]] = ours.get(r["course_id"], 0) + 1
        if len(batch) < 1000:
            break
        start += 1000
    state: dict = {}
    rows = []
    for c in courses:
        url = c.get("booking_url") or c.get("source_url")
        site, kind = None, "unknown"
        if url:
            first = _fetch(f"{url}?page=0", state)
            kind = classify_page(first)
            if kind == "dated":
                last = last_page_index(first)
                site = site_count(first, _fetch(f"{url}?page={last}", state) if last else None)
        n = ours.get(c["id"], 0)
        rows.append({"id": c["id"], "title": (c.get("conference_name") or "")[:60].replace("|", "/"),
                     "archived": bool(c.get("archived")), "kind": kind, "site": site, "ours": n,
                     "verdict": KIND_VERDICT.get(kind) or ("UNKNOWN" if site is None else verdict(site, n))})
    md = render(rows, today)
    print(md)
    if args.write:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(md)
        print(f"written {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
