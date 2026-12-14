"""EV-F2: check the own page of live rows that were not re-read for > FRESHNESS_RED_DAYS (coverage_report's freshness
definition: last_detail_at, else created_at) and archive ONLY those whose page is GONE or CANCELLED.

  python tools/check_offlisting_rows.py --source 52 [--ids 1,2]          # dry run (default): fetches, prints, writes nothing
  python tools/check_offlisting_rows.py --source 52 --ids 1,2 --apply    # only the REVIEWED ids: GONE / CANCELLED -> archived;
                                                                         # LIVE -> read recorded

The page judged is the event's OWN page = its source_url (EV-FX1 MEDIUM-2). Only when the row has no http(s) source_url
is its booking / organiser URL read, and then only to report: a booking / organiser page (or a source_url that is a #fragment of
a calendar page) that is gone is NEVER grounds to archive (verdict NOT_OWN_GONE, kept).
Verdicts (Wave D3 archive rule: only 404/410, a cancelled <title>/first <h1>, or the date passing ever archives):
  GONE       HTTP 404 / 410, or a redirect to the site's root (a generic home page), on the event's own page
  CANCELLED  llm_agent.cancel_reading -> 'cancelled' (cancelled <title> / first <h1>), on the event's own page
  LIVE       HTTP 200, no cancelled heading AND the event's title is on the page. A notice-only banner (CANCEL_NOTICE) stays
             LIVE, noted.
  LIVE_UNCONFIRMED  HTTP 200 but the event's title is not found on the page: kept, NOT recorded as a read (stays stale).
  NOT_OWN_GONE  the page read is not the event's own page and it is gone / cancelled: kept.
  LIVE_SHARED  as LIVE but the URL is a calendar page shared by several rows (or the row has no page of its own): the event
             itself cannot be seen on it. Kept, NOT recorded as a read.
  BLOCKED    403/429/503/challenge: unknown, kept.   ERROR  transport failure / 5xx: unknown, kept.

--apply needs --ids (the reviewed ids from a dry run; refused without them, exit 2): GONE / CANCELLED -> database.patch_conference({'archived': True}) under compare-and-swap (archived = false; the
contract copies the old value to data_quarantine when it is on for the source); LIVE -> database.mark_detail_read(id, 'ok')
(bookkeeping only; counts for freshness). Everything else is untouched. One request per distinct URL, >= 2 s apart, robots.txt
honoured (robots_gate.allowed). Exit 0 always except on an unreadable database (2).
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

GONE, CANCELLED, LIVE, LIVE_SHARED, BLOCKED, ERROR = "GONE", "CANCELLED", "LIVE", "LIVE_SHARED", "BLOCKED", "ERROR"
LIVE_UNCONFIRMED, NOT_OWN_GONE = "LIVE_UNCONFIRMED", "NOT_OWN_GONE"
MIN_GAP_S = 2.0


def page_to_read(row: Dict[str, Any]) -> tuple:
    """(url, is_own): the event's own page is its source_url; a source_url with a #fragment names a place on a shared
    (calendar) page, not a page of its own. Without an http(s) source_url the booking / organiser URL is read, not own."""
    u = row.get("source_url")
    if isinstance(u, str) and u.startswith("http"):
        return u.split("#", 1)[0], "#" not in u
    for k in ("booking_url", "organiser_url"):
        u = row.get(k)
        if isinstance(u, str) and u.startswith("http"):
            return u.split("#", 1)[0], False
    return None, False


def own_page(row: Dict[str, Any]) -> Optional[str]:
    """The URL read for the row (see page_to_read)."""
    return page_to_read(row)[0]


def title_on_page(title: Any, body: Optional[str]) -> bool:
    """True when the event's title (dedupe title key: case / accents / punctuation ignored) appears in the page text."""
    import html as _html
    import re as _re
    import database
    tk = database.dedupe_title_key(title)
    if not tk or not body:
        return False
    text = _re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", body)
    text = _html.unescape(_re.sub(r"(?s)<[^>]+>", " ", text))
    return f" {tk} " in f" {database.dedupe_title_key(text)} "


def parse_ids(text: Optional[str]) -> Optional[set]:
    if text is None:
        return None
    out = set()
    for part in str(text).split(","):
        part = part.strip()
        if part:
            out.add(int(part))
    return out


def classify(status: Optional[int], requested: str, final_url: Optional[str], body: Optional[str], blocked: Optional[str],
             unreachable: Optional[str], shared: bool, cancel: Optional[tuple], title_seen: bool = False,
             own: bool = True) -> tuple:
    """Pure verdict: (verdict, note). `cancel` = llm_agent.cancel_reading(body) result (verdict, sentence); `title_seen` =
    the event's title is on the page; `own` = the URL is the event's own page (source_url without a #fragment)."""
    v, note = _classify(status, requested, final_url, blocked, unreachable, shared, cancel)
    if v in (GONE, CANCELLED) and not own:
        return NOT_OWN_GONE, f"{note}; not the event's own page - never grounds to archive"
    if v == LIVE and not title_seen:
        return LIVE_UNCONFIRMED, ((note + " ") if note else "") + "the event's title is not on the page"
    return v, note


def _classify(status, requested, final_url, blocked, unreachable, shared, cancel) -> tuple:
    if status is None:
        return ERROR, "transport failure (no HTTP answer)"
    if status in (404, 410):
        return GONE, f"HTTP {status}"
    if blocked:
        return BLOCKED, blocked
    if unreachable:
        return ERROR, unreachable
    if status >= 400:
        return ERROR, f"HTTP {status}"
    if final_url:
        a, b = urlparse(requested), urlparse(final_url)
        if (b.path or "/") == "/" and (a.path or "/") != "/" and not b.query:
            return GONE, f"redirected to the site root {final_url}"
    verdict, sentence = cancel or (None, None)
    if verdict == "cancelled":
        return CANCELLED, sentence or "cancelled heading"
    note = f"notice only (kept): {sentence}" if verdict else ""
    if shared:
        return LIVE_SHARED, (note + " " if note else "") + "shared calendar page; the event is not individually visible"
    return LIVE, note


def fetch_page(url: str) -> Dict[str, Any]:
    """One production-path request (extractors.http_fetch httpx primitive: same headers, status kept), robots honoured."""
    import robots_gate
    from extractors import http_fetch as hf
    import llm_agent
    if not robots_gate.allowed(url):
        return {"robots": True}
    hf._attempt.update(nav_error=False, saw_body=False, final_url=None, landed_url=None, server_error=None)
    status, body = hf._fetch_httpx(url, dict(hf.DEFAULT_HEADERS), 30.0)
    final = hf._attempt.get("final_url")
    blocked = hf._looks_blocked(status, body) if status is not None else None
    unreach = hf.unreachable_answer(status, url, final) if status is not None else None
    cancel = None
    if status == 200 and not blocked and body:
        try:
            cancel = llm_agent.cancel_reading(body)
        except Exception:  # noqa: BLE001
            cancel = None
    return {"status": status, "final": final, "body": body, "blocked": blocked, "unreach": unreach, "cancel": cancel}


def verdict_for(page: Dict[str, Any], url: str, shared: bool, title: Any, own: bool) -> tuple:
    """(verdict, note, status) of one row from its (cached) page fetch."""
    if page.get("robots"):
        return BLOCKED, "robots.txt disallows", None
    st = page.get("status")
    v, note = classify(st, url, page.get("final"), page.get("body"), page.get("blocked"), page.get("unreach"), shared,
                       page.get("cancel"), title_seen=(st == 200 and title_on_page(title, page.get("body"))), own=own)
    return v, note, st


def fetch_verdict(url: str, shared: bool, title: Any = None, own: bool = True) -> tuple:
    return verdict_for(fetch_page(url), url, shared, title, own)


def stale_rows(client, source_id: int, days: float, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Live rows of the source whose last successful read (last_detail_at, else created_at) is older than `days`."""
    import coverage_report as cr
    now = now or datetime.now(timezone.utc)
    cols = ("id,conference_name,start_date,end_date,source_url,booking_url,organiser_url,archived,last_detail_at,created_at,"
            "last_detail_outcome")
    rows = client.table("conferences").select(cols).eq("source_id", source_id).eq("archived", False).order("id").execute().data or []
    out = []
    for r in rows:
        ref = cr._parse_ts(r.get("last_detail_at")) or cr._parse_ts(r.get("created_at"))
        if ref is not None and (now - ref).total_seconds() / 86400.0 > days:
            r["age_days"] = round((now - ref).total_seconds() / 86400.0, 1)
            out.append(r)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", type=int, required=True)
    ap.add_argument("--ids", default=None, help="comma-separated row ids (the reviewed ones); required with --apply")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    try:
        ids = parse_ids(args.ids)
    except ValueError:
        print("ERROR: --ids must be comma-separated integers", file=sys.stderr)
        return 2
    if args.apply and not ids:
        print("REFUSED: --apply needs an explicit --ids list (the ids you reviewed in a dry run)", file=sys.stderr)
        return 2
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    import coverage_report as cr
    import database
    try:
        rows = stale_rows(database.supabase, args.source, cr.FRESHNESS_RED_DAYS)
        if ids is not None:
            missing = sorted(ids - {r["id"] for r in rows})
            if missing:
                print(f"note: id(s) {missing} are not stale live rows of source {args.source}: skipped")
            rows = [r for r in rows if r["id"] in ids]
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: could not read the database ({type(e).__name__}: {str(e)[:200]})", file=sys.stderr)
        return 2
    pages = {r["id"]: page_to_read(r) for r in rows}
    urls = {k: v[0] for k, v in pages.items()}
    counts: Dict[str, int] = {}
    for u in urls.values():
        counts[u] = counts.get(u, 0) + 1
    cache: Dict[str, Dict[str, Any]] = {}
    last = 0.0
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: source {args.source}, {len(rows)} live row(s) not re-read for > {cr.FRESHNESS_RED_DAYS} days")
    print("id | title | start | age d | own page | HTTP | verdict | note")
    tally: Dict[str, int] = {}
    for r in rows:
        u = urls[r["id"]]
        if not u:
            v, note, st = LIVE_SHARED, "no page of its own", None
        else:
            if u not in cache:
                wait = MIN_GAP_S - (time.monotonic() - last)
                if wait > 0:
                    time.sleep(wait)
                cache[u] = fetch_page(u)
                last = time.monotonic()
            v, note, st = verdict_for(cache[u], u, counts[u] > 1, r.get("conference_name"), pages[r["id"]][1])
            if counts[u] > 1 and v == LIVE:
                v = LIVE_SHARED
        tally[v] = tally.get(v, 0) + 1
        done = ""
        if args.apply and v in (GONE, CANCELLED):
            ctx = database.tool_context("check_offlisting_rows", args.source)
            ok = database.patch_conference(r["id"], {"archived": True}, expected={"archived": False}, ctx=ctx)
            done = " -> archived" if ok else " -> row changed, skipped"
        elif args.apply and v == LIVE:
            database.mark_detail_read(r["id"], "ok", seen=False)
            done = " -> read recorded"
        print(f"{r['id']} | {r['conference_name']} | {r['start_date']} | {r['age_days']} | {u} | {st} | {v} | {note}{done}")
    print("verdicts: " + ", ".join(f"{k}={n}" for k, n in sorted(tally.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
