"""Repair RCSEd rows stored under the CMS error-page title ("Sorry, we couldn't perform that operation...").

Background (2026-12-06): services.rcsed.ac.uk answers a removed course URL with a redirect to /errors/page-not-found
that returns HTTP 200; the extractor took that page's h1 as the event title. Six live rows carry it:
1460, 1472, 1476, 1480, 1530, 1533 (source 28). The extractor now fails such a detail
(extractors/rcsed.py `is_error_page`), so a re-scrape never writes the title again.

For every candidate row (source 28, not archived, conference_name exactly the error title) the tool reads the row's
source_url once (default fetch path, robots.txt respected, no custom User-Agent) and decides:
  * page reads correctly AND no other live RCSEd row is the same course -> RENAME to the page's h1;
  * page is the error template, or the course is a duplicate of a live row -> ARCHIVE;
  * page could not be fetched at all (transport failure, robots refusal) -> SKIP: that says nothing about the page,
    so nothing is changed and the tool is simply run again later.
The RCSEd listing card's title is printed beside each row for the reader; it is never written.

Writes touch ONE column of ONE row each and are compare-and-swap: rename sets conference_name WHERE id = N AND
conference_name = <error title>; archive sets archived = true WHERE id = N AND conference_name = <error title> AND
archived = false. A row changed since it was read is left alone (0 rows updated, logged). Nothing else is written.

Dry-run (default) never writes. --apply is for the foreman.

Run from medconf-scraper/:  ./.venv/bin/python tools/repair_rcsed_error_titles.py [--apply]
"""
from __future__ import annotations

import argparse
import html as _html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SOURCE_ID = 28
ERROR_TITLE = "Sorry, we couldn't perform that operation..."
DEFAULT_IDS = (1460, 1472, 1476, 1480, 1530, 1533)
ROW_COLS = "id,source_id,conference_name,source_url,archived"

_H1_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.I | re.S)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


# ---------------------------------------------------------------- pure helpers
def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))).strip()


def read_page(page_html: str) -> dict:
    """{'ok': bool, 'h1': str|None, 'title': str|None}: ok = a real page with a real h1 (not the error template)."""
    from extractors.rcsed import is_error_page
    m = _H1_RE.search(page_html or "")
    t = _TITLE_RE.search(page_html or "")
    h1 = _text(m.group(1)) if m else None
    title = _text(t.group(1)) if t else None
    body = _text(page_html or "")[:4000]
    ok = bool(h1) and not is_error_page(h1=h1, title=title or "", body=body)
    return {"ok": ok, "h1": h1, "title": title}


def norm_title(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def find_duplicate(real_title: str | None, row_id: int, source_url: str | None, live_rows: list[dict]) -> int | None:
    """id of another LIVE RCSEd row that is the same course: same normalised title, or same URL ignoring the slash."""
    want = norm_title(real_title)
    url = (source_url or "").rstrip("/").lower()
    for r in live_rows:
        if r["id"] == row_id:
            continue
        if url and (r.get("source_url") or "").rstrip("/").lower() == url:
            return r["id"]
        if want and norm_title(r.get("conference_name")) == want:
            return r["id"]
    return None


def decide(row: dict, fetched_html: str | None, live_rows: list[dict]) -> dict:
    """Pure decision for one row: {'action': 'rename'|'archive'|'skip', 'real_title', 'page_ok', 'duplicate_of', 'why'}."""
    if fetched_html is None:
        return {"action": "skip", "real_title": None, "page_ok": None, "duplicate_of": None,
                "why": "page could not be fetched (transport failure or robots refusal) - run again later"}
    page = read_page(fetched_html)
    if not page["ok"]:
        return {"action": "archive", "real_title": None, "page_ok": False, "duplicate_of": None,
                "why": f"page is RCSEd's error template (title {page['title']!r}, h1 {page['h1']!r})"}
    dup = find_duplicate(page["h1"], row["id"], row.get("source_url"), live_rows)
    if dup is not None:
        return {"action": "archive", "real_title": page["h1"], "page_ok": True, "duplicate_of": dup,
                "why": f"page reads correctly but live row {dup} is the same course"}
    return {"action": "rename", "real_title": page["h1"], "page_ok": True, "duplicate_of": None,
            "why": "page reads correctly and no live row is the same course"}


# ---------------------------------------------------------------- io
def _fetch(url: str) -> str | None:
    import robots_gate
    from extractors.http_fetch import fetch_html
    if not robots_gate.allowed(url):
        return None
    robots_gate.pace(url)
    return fetch_html(url)


def _listing_titles() -> dict[str, str]:
    """source_url -> listing card title (informational only; empty when the listing cannot be read)."""
    import robots_gate
    from extractors.rcsed import LISTING_URL, RCSEdExtractor
    try:
        if not robots_gate.allowed(LISTING_URL):
            return {}
        shells = RCSEdExtractor.__new__(RCSEdExtractor).list_shells_override() or []
    except Exception:
        return {}
    return {s["booking_url"]: s["title"] for s in shells}


def _live_rows(db) -> list[dict]:
    out, off = [], 0
    while True:
        chunk = (db.table("conferences").select("id,conference_name,source_url")
                 .eq("source_id", SOURCE_ID).eq("archived", False).range(off, off + 999).execute().data)
        out += chunk
        if len(chunk) < 1000:
            return out
        off += 1000


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ids", type=int, nargs="*", default=list(DEFAULT_IDS), help="row ids (default: the six known rows)")
    ap.add_argument("--apply", action="store_true", help="write (compare-and-swap); default is a dry run")
    args = ap.parse_args(argv)

    from database import supabase as db

    rows = db.table("conferences").select(ROW_COLS).in_("id", args.ids).execute().data
    live = _live_rows(db)
    listing = _listing_titles()
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {len(args.ids)} ids requested, {len(rows)} rows read, "
          f"{len(live)} live RCSEd rows, {len(listing)} listing cards\n")

    counts = {"rename": 0, "archive": 0, "skip": 0, "written": 0, "lost_cas": 0}
    for row in sorted(rows, key=lambda r: r["id"]):
        rid = row["id"]
        if row.get("source_id") != SOURCE_ID or row.get("archived") or row.get("conference_name") != ERROR_TITLE:
            print(f"[{rid}] SKIP not a live source-{SOURCE_ID} row with the error title "
                  f"(source={row.get('source_id')}, archived={row.get('archived')}, name={row.get('conference_name')!r})")
            counts["skip"] += 1
            continue
        url = row.get("source_url") or ""
        d = decide(row, _fetch(url) if url else None, live)
        counts[d["action"]] += 1
        print(f"[{rid}] {d['action'].upper():7s} page_ok={d['page_ok']} real_title={d['real_title']!r} "
              f"listing_title={listing.get(url)!r} duplicate_of={d['duplicate_of']}\n"
              f"        {url}\n        {d['why']}")
        if not args.apply or d["action"] == "skip":
            continue
        # database.py is the one writer; the compare-and-swap conditions are the ones the tool always used
        if d["action"] == "rename":
            patch, expected = {"conference_name": d["real_title"]}, {"conference_name": ERROR_TITLE}
        else:
            patch, expected = {"archived": True}, {"conference_name": ERROR_TITLE, "archived": False}
        import database
        landed = database.patch_conference(rid, patch, expected=expected,
                                           ctx=database.tool_context("repair_rcsed_error_titles", SOURCE_ID))
        if landed:
            counts["written"] += 1
            print(f"        WROTE {patch} on 1 row(s)")
        else:
            counts["lost_cas"] += 1
            print("        NOT WRITTEN: row changed since it was read (compare-and-swap)")

    print(f"\nsummary: rename={counts['rename']} archive={counts['archive']} skip={counts['skip']} "
          f"written={counts['written']} lost_cas={counts['lost_cas']}" + ("" if args.apply else "  (dry run, nothing written)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
