"""EV-F2: check the own page of live rows that were not re-read for > FRESHNESS_RED_DAYS (coverage_report's freshness
definition: last_detail_at, else created_at) and archive ONLY those whose page is GONE or CANCELLED.

  python tools/check_offlisting_rows.py --source 52            # dry run (default): fetches, prints verdicts, writes nothing
  python tools/check_offlisting_rows.py --source 52 --apply    # GONE / CANCELLED -> archived; LIVE -> read recorded

Verdicts (Wave D3 archive rule: only 404/410, a cancelled <title>/first <h1>, or the date passing ever archives):
  GONE       HTTP 404 / 410, or a redirect to the site's root (a generic home page)
  CANCELLED  llm_agent.cancel_reading -> 'cancelled' (cancelled <title> / first <h1>)
  LIVE       HTTP 200, no cancelled heading. A notice-only banner (CANCEL_NOTICE) stays LIVE, noted.
  LIVE_SHARED  as LIVE but the URL is a calendar page shared by several rows (or the row has no page of its own): the event
             itself cannot be seen on it. Kept, NOT recorded as a read.
  BLOCKED    403/429/503/challenge: unknown, kept.   ERROR  transport failure / 5xx: unknown, kept.

--apply: GONE / CANCELLED -> database.patch_conference({'archived': True}) under compare-and-swap (archived = false; the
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
MIN_GAP_S = 2.0


def own_page(row: Dict[str, Any]) -> Optional[str]:
    """The event's own page: its booking / organiser URL, else the source URL (fragment dropped)."""
    for k in ("booking_url", "organiser_url", "source_url"):
        u = row.get(k)
        if isinstance(u, str) and u.startswith("http"):
            return u.split("#", 1)[0]
    return None


def classify(status: Optional[int], requested: str, final_url: Optional[str], body: Optional[str], blocked: Optional[str],
             unreachable: Optional[str], shared: bool, cancel: Optional[tuple]) -> tuple:
    """Pure verdict: (verdict, note). `cancel` = llm_agent.cancel_reading(body) result (verdict, sentence)."""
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


def fetch_verdict(url: str, shared: bool) -> tuple:
    """One production-path request (extractors.http_fetch httpx primitive: same headers, status kept) -> (verdict, note, status)."""
    import robots_gate
    from extractors import http_fetch as hf
    import llm_agent
    if not robots_gate.allowed(url):
        return BLOCKED, "robots.txt disallows", None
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
    v, note = classify(status, url, final, body, blocked, unreach, shared, cancel)
    return v, note, status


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
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    import coverage_report as cr
    import database
    try:
        rows = stale_rows(database.supabase, args.source, cr.FRESHNESS_RED_DAYS)
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: could not read the database ({type(e).__name__}: {str(e)[:200]})", file=sys.stderr)
        return 2
    urls = {r["id"]: own_page(r) for r in rows}
    counts: Dict[str, int] = {}
    for u in urls.values():
        counts[u] = counts.get(u, 0) + 1
    cache: Dict[str, tuple] = {}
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
                cache[u] = fetch_verdict(u, counts[u] > 1)
                last = time.monotonic()
            v, note, st = cache[u]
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
