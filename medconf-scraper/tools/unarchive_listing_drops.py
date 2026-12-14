"""List (dry run, default) and optionally un-archive rows the OLD listing-absence rule archived while their date was
still ahead (owner's standing archive rule R5, 2026-12-11: never archive a future-dated event only because it left the
listing).

Selection: archived = true, updated_at within the last N days (the archive stamp), and the row's last date
(end_date, else start_date) is today or later. A row archived for a date reason has a PAST last date, so a future-dated
archived row was archived by the listing-absence sweep (or by hand - read the outcome column before restoring).

    ./.venv/bin/python tools/unarchive_listing_drops.py                      # dry run, last 30 days
    ./.venv/bin/python tools/unarchive_listing_drops.py --days 60
    ./.venv/bin/python tools/unarchive_listing_drops.py --conference-id 3889 --apply

--apply needs at least one --conference-id and un-archives at most those ids (and only if they are in the selection). FX2
N2: each id goes through the same page check and brake as --check-pages below (only a page_ok id is restored, through
database.unarchive_conference; contract ON: the old value is copied to data_quarantine first). Never run --apply from a
ticket: it is the owner's call.

OA1 - page-checked restore (owner answer 2026-12-12: restore the future-dated events the OLD listing rule archived, source
by source, ONLY where the event's own page still exists and is not cancelled; the rest stay archived and are listed; the
mass-change brake applies):

    ./.venv/bin/python tools/unarchive_listing_drops.py --check-pages [--source N ...] [--run-id ID]          # dry run
    ./.venv/bin/python tools/unarchive_listing_drops.py --check-pages --source N --apply --run-id oa1-...

Each candidate's own page (booking_url, else source_url) is read through the scraper's production browser path
(browser.BrowserController.navigate: same agent, headers and delay; nothing is changed about how the scraper identifies
itself) and classified:
  page_ok       the page answered, neither its title / h1 / status banner says the event is cancelled, AND it supports the
                stored date (FX1 B1): the title names no edition year other than the stored start year (the contract's
                edition_years) and the stored start date - day, month AND year - is on the page (evidence.find_all
                'start_date', the finder the contract uses; a year-less "21 October" does not prove the year)
  date_unproven the page is readable and not cancelled but does not support the stored date (title year differs, or the
                stored start date is not on the page with its year): stays archived, listed for the owner
  gone          HTTP 404 / 410 on EITHER read (the browser read or a plain httpx GET through extractors/http_fetch with the
                same production headers), or the row's stored detail outcome is error_page (FX1: never restore on a single
                disagreeing read) - EXCEPT (D3-T1) a stored error_page whose page now reads fine with a cancellation NOTICE
                and no cancelled title / h1: that archive came from the old banner rule, so the row is judged like any other
  cancelled     llm_agent.page_cancelled: the page's <title> or first <h1> says the event is cancelled (D3-T1, owner
                2026-12-13: the ONLY page wording that archives)
  (notice)      D3-T1: a status banner or body sentence saying the event is cancelled / postponed
                (llm_agent.find_cancel_notice) never makes a row 'cancelled': it is page_ok (when the stored date is
                supported) with the notice in the note; --apply restores it AND sets its cancel_notice (kept live +
                flagged, as the nightly read does). D3-FX2: judged with the nightly read's course-hub flag; after the
                brake, a row that is live again also gets its read bookkeeping reset (database.mark_restored_live:
                last_detail_outcome ok, gone_on NULL, last_seen_at now) so the next archive sweep keeps it; a brake-held
                row is left untouched (no notice written onto an archived row). D3-FX3: the held entry keeps the notice,
                the booking url and the read time (database.brake_note_held); the owner's approval puts the row live
                WITH its notice, and is refused when a read after the hold found the page gone (apply_held_group)
  unreadable    no usable URL, a challenge, a timeout / 5xx / other status, an empty page, or a redirect to the site root
                (a possible soft 404): the row stays archived and is listed for the owner (R5: unreadable = keep + flag)
  date_passed   the row's last date is already behind it
--apply un-archives ONLY page_ok rows, per source inside database.brake_begin / brake_end, through
database.unarchive_conference (compare-and-swap on archived = true; contract ON copies the old value to data_quarantine).
A source whose page_ok rows exceed the brake limit (max(4, live // 10)) has them HELD, not written; the owner approves with
tools/held_changes.py approve --source N --field archived --apply. The write context is database.tool_context(
'unarchive_listing_drops', N) and the brake is opened with writer 'tool:unarchive_listing_drops', include_tools=True (the
brake stages a tool writer only when asked to)."""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

COLS = ("id,source_id,conference_name,start_date,end_date,last_seen_at,last_detail_outcome,"
        "is_on_demand,updated_at")
PAGE = 1000


def select_rows(client, days: int = 30, today: str = None) -> list:
    """Archived rows (archived within `days`) whose last date is today or later, oldest id first."""
    today = today or date.today().isoformat()
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()
    out, offset = [], 0
    while True:
        batch = (client.table("conferences").select(COLS).eq("archived", True).gte("updated_at", since)
                 .order("id").range(offset, offset + PAGE - 1).execute().data or [])
        out.extend(batch)
        if len(batch) < PAGE:
            break
        offset += PAGE
    return [r for r in out if str(r.get("end_date") or r.get("start_date") or "")[:10] >= today
            and (r.get("end_date") or r.get("start_date"))]


def format_row(r: dict) -> str:
    return (f"id={r['id']} src={r.get('source_id')} {str(r.get('conference_name'))[:60]!r} "
            f"{r.get('start_date')}..{r.get('end_date')} last_seen={str(r.get('last_seen_at'))[:10]} "
            f"detail={r.get('last_detail_outcome') or 'never'} archived~{str(r.get('updated_at'))[:10]}")


PAGE_OK, GONE, CANCELLED, UNREADABLE, DATE_PASSED = "page_ok", "gone", "cancelled", "unreadable", "date_passed"
DATE_UNPROVEN = "date_unproven"
OUTCOMES = (PAGE_OK, GONE, CANCELLED, UNREADABLE, DATE_PASSED, DATE_UNPROVEN)
PAGE_COLS = COLS + ",booking_url,source_url"


def own_url(r: dict) -> str:
    """The event's own page: booking_url, else source_url (a synthetic hash key is not a URL -> '')."""
    for k in ("booking_url", "source_url"):
        u = str(r.get(k) or "").strip()
        if u.lower().startswith(("http://", "https://")):
            return u
    return ""


def _root_redirect(stored: str, final: str) -> bool:
    from urllib.parse import urlparse
    try:
        a, b = urlparse(stored), urlparse(final or "")
    except ValueError:
        return False
    return bool((a.path or "").strip("/")) and not (b.path or "").strip("/") and bool(b.hostname)


_LD_JSON_RX = re.compile(r"(?is)<script[^>]*type\s*=\s*[\"']application/ld\+json[\"'][^>]*>(.*?)</script\s*>")


def _structured_text(html: str) -> str:
    """The page's JSON-LD blocks as raw text (the scraper reads them as a 'structured' evidence text too)."""
    return "\n".join(m.group(1) for m in _LD_JSON_RX.finditer(html or ""))


def date_support(row: dict, html: str, url: str = "") -> tuple:
    """(ok, note): FX1 B1 - does the own page SUPPORT the stored date? (a) the title names no edition year other than the
    stored start year (data_contract.edition_years, the DATE_TITLE_YEAR_MISMATCH check); (b) the stored start date with its
    day, month AND year is on the page (evidence.find_all('start_date') - the contract's finder - keeping only hits written
    with a year)."""
    import evidence
    from data_contract import edition_years
    start = str(row.get("start_date") or "")[:10]
    d = evidence._as_date(start)
    if d is None:
        return False, "no stored start date"
    ys = edition_years(row.get("conference_name") or "")
    if ys and d.year not in ys:
        return False, f"title year(s) {sorted(ys)} vs stored start {start} (date_title_year_mismatch)"
    corpus = [evidence.EvidenceText(url, "own_page", "page", evidence.text_from_html(html))]
    st = _structured_text(html)
    if st.strip():
        corpus.append(evidence.EvidenceText(url, "own_page", "structured", st))
    for ev in evidence.find_all("start_date", start, corpus):
        if any(h[0] == d.year and h[3] == ev.pos for h in evidence.scan_dates(ev.source_text)):
            return True, f"start {start} on the page ({ev.snippet[:60]!r})"
    return False, f"stored start {start} (day, month and year) not found on the own page"


def page_notice(html: str) -> str:
    """D3-T1: the page's cancellation notice (llm_agent.find_cancel_notice: status banners, then main content sentences, then
    a plain "postponed" title / h1), '' when none. A notice never makes a row 'cancelled'."""
    from llm_agent import find_cancel_notice
    try:
        return find_cancel_notice(html or "") or ""
    except Exception:  # noqa: BLE001
        return ""


def classify(row: dict, fetch, today: str = None, plain_fetch=None, info: dict = None, hub=None) -> tuple:
    """(outcome, note). `fetch(url) -> (status, final_url, html, challenged)`; an exception from it is `unreadable`.
    `plain_fetch(url) -> status` (optional): a second, plain read; a 404 / 410 there makes the row `gone` too. `info`
    (optional dict) receives {"notice": <sentence or ''>} when the page was read. D3-FX2 (LOW): the page is judged by
    llm_agent.cancel_reading with the SAME course-hub flag as the nightly read (`hub`; None = the row's source extractor,
    llm_agent.source_is_hub): a marked hub whose cancelled heading still lists an upcoming session is kept (with the
    heading as its notice), exactly as the scraper keeps it."""
    today = today or date.today().isoformat()
    last = str(row.get("end_date") or row.get("start_date") or "")[:10]
    if last and last < today:
        return DATE_PASSED, f"last date {last}"
    url = own_url(row)
    if not url:
        return UNREADABLE, "no usable own-page URL"
    stored_error = str(row.get("last_detail_outcome") or "") == "error_page"
    stored_gone = (GONE, "stored detail outcome error_page (the scraper's own read found an error page)")
    try:
        status, final, html, challenged = fetch(url)
    except Exception as e:  # noqa: BLE001
        return stored_gone if stored_error else (UNREADABLE, f"fetch failed ({type(e).__name__})")
    if status in (404, 410):
        return GONE, f"HTTP {status}"
    if plain_fetch is not None:
        try:
            pstatus = plain_fetch(url)
        except Exception:  # noqa: BLE001
            pstatus = None
        if pstatus in (404, 410):
            return GONE, f"plain read HTTP {pstatus} (browser read HTTP {status})"
    if challenged:
        return stored_gone if stored_error else (UNREADABLE, "bot challenge")
    if status is None or status >= 400:
        return stored_gone if stored_error else (UNREADABLE, f"HTTP {status}")
    if not html or len(html) < 200:
        return stored_gone if stored_error else (UNREADABLE, "empty page")
    import llm_agent
    if hub is None:
        hub = llm_agent.source_is_hub(row.get("source_id")) if row.get("source_id") is not None else False
    try:
        verdict, sentence = llm_agent.cancel_reading(html, hub=bool(hub))
    except Exception:  # noqa: BLE001
        verdict, sentence = None, None
    if verdict == "cancelled":
        return CANCELLED, "page title / heading says the event is cancelled"
    # a notice (banner / body) or a kept hub's cancelled heading: the nightly read stores it as the row's cancel_notice
    notice = (sentence or "") if verdict is not None else ""
    if info is not None:
        info["notice"] = notice
    if stored_error and not notice:
        # FX1: the stored error_page is not overruled by one read that shows no reason for it
        return stored_gone
    if _root_redirect(url, final):
        return stored_gone if stored_error else (UNREADABLE, "redirected to the site root (possible soft 404)")
    ok, why = date_support(row, html, final or url)
    extra = ""
    if notice:
        extra = f"; cancellation notice {notice[:80]!r} (kept live + flagged on restore)"
        if stored_error:
            extra += "; stored error_page came from the old banner rule"
    if not ok:
        return DATE_UNPROVEN, why + extra
    return PAGE_OK, f"HTTP {status}; {why}{extra}"


def browser_fetch():
    """(fetch, close): the production browser path, one session for the run."""
    from browser import BrowserController, looks_like_challenge
    b = BrowserController()
    b.launch()

    def fetch(url):
        b.navigate(url)
        html = b.page.content()
        return b.last_status, getattr(b.page, "url", url), html, (b.last_status is None and looks_like_challenge(html))
    return fetch, b.close


def plain_status_fetch():
    """A plain httpx GET through the scraper's production http path (extractors/http_fetch: same headers / agent) ->
    status (None on a transport failure)."""
    from extractors import http_fetch

    def fetch(url):
        status, _body = http_fetch._fetch_httpx(url, dict(http_fetch.DEFAULT_HEADERS), 30.0)
        return status
    return fetch


def deliberate_archives(client, ids) -> set:
    """OA apply 2026-12-12 (APM #2774): ids whose archive was a DELIBERATE, recorded decision - a data_quarantine copy of
    field 'archived' with old value false (an owner / tool / error-page archive records one; the old listing rule never did).
    Such a row is never a listing-drop candidate."""
    out = set()
    ids = list(ids)
    for i in range(0, len(ids), 100):
        for q in (client.table("data_quarantine").select("conference_id,old_value").eq("field", "archived")
                  .in_("conference_id", ids[i:i + 100]).execute().data or []):
            if q.get("old_value") in (False, "false", "False", 0):
                out.add(q.get("conference_id"))
    return out


def select_page_rows(client, days: int, sources=None, ids=None) -> list:
    rows = select_rows(client, days)
    if sources:
        rows = [r for r in rows if r.get("source_id") in set(sources)]
    if ids is not None:
        rows = [r for r in rows if r.get("id") in set(ids)]
    try:
        skip = deliberate_archives(client, [r["id"] for r in rows])
    except Exception:  # noqa: BLE001 - fail closed: no holding table read -> nothing is a candidate
        skip = {r["id"] for r in rows}
    rows = [r for r in rows if r["id"] not in skip]
    ids = [r["id"] for r in rows]
    extra = {}
    for i in range(0, len(ids), 100):
        for x in client.table("conferences").select("id,booking_url,source_url").in_("id", ids[i:i + 100]).execute().data or []:
            extra[x["id"]] = x
    return [dict(r, **{k: extra.get(r["id"], {}).get(k) for k in ("booking_url", "source_url")}) for r in rows]


def check_pages(client, days: int, sources, apply: bool, out=print, fetch=None, unarchive=None, db=None,
                plain_fetch=None, ids=None) -> dict:
    """Classify every candidate (only `ids` when given); with `apply` restore the page_ok rows source by source through the
    brake."""
    rows = select_page_rows(client, days, sources, ids)
    out(f"{len(rows)} candidate(s): archived in the last {days} day(s), last date today or later"
        + (f", sources {sorted(sources)}" if sources else ""))
    close = None
    if fetch is None:
        fetch, close = browser_fetch()
        plain_fetch = plain_fetch or plain_status_fetch()
    stats, results, notices, read_at = {}, [], {}, {}
    try:
        for r in rows:
            info = {}
            read_at[r["id"]] = datetime.now(timezone.utc).isoformat()
            oc, note = classify(r, fetch, plain_fetch=plain_fetch, info=info)
            if info.get("notice"):
                notices[r["id"]] = info["notice"]
            results.append((r, oc, note))
            out(f"  [{oc}] {format_row(r)} :: {note}")
    finally:
        if close:
            try:
                close()
            except Exception:  # noqa: BLE001
                pass
    for r, oc, _ in results:
        s = stats.setdefault(r.get("source_id"), {"candidates": 0, **{o: 0 for o in OUTCOMES}, "restored": 0, "held": 0, "failed": 0})
        s["candidates"] += 1
        s[oc] += 1
    if apply:
        import database as db_mod
        db = db or db_mod
        unarchive = unarchive or (lambda r, ctx: db.unarchive_conference(
            r["id"], "R5/OA1: archived only because it left the listing; date ahead, own page exists (owner restore)", ctx=ctx))
        import data_contract
        for sid in sorted({r.get("source_id") for r, oc, _ in results if oc == PAGE_OK}, key=str):
            todo = [r for r, oc, _ in results if oc == PAGE_OK and r.get("source_id") == sid]
            ctx = db.tool_context("unarchive_listing_drops", sid)
            db.brake_begin(sid, writer="tool:unarchive_listing_drops", include_tools=True)
            staged = []
            try:
                for r in todo:
                    # D3-FX3 (NEW-H2): when the brake HOLDS this restore, the held entry keeps the page's notice, its
                    # booking url and the read time: the owner's approval (database.apply_held_group) then puts the row
                    # live WITH its notice, and refuses it when a later read found the page gone (NEW-M5)
                    note_held = getattr(db, "brake_note_held", None)
                    if note_held is not None:
                        note_held(r["id"], "archived", {"cancel_notice": notices.get(r["id"]) or None,
                                                        "booking_url": own_url(r) or None, "read_at": read_at.get(r["id"])})
                    if unarchive(r, ctx):
                        staged.append(r)
                    else:
                        stats[sid]["failed"] += 1
                        out(f"  id={r['id']}: row changed / not archived, skipped")
            finally:
                rep = db.brake_end() or {}
            held_ids = {b["field"]: b["held"] for b in rep.get("braked") or [] if b.get("held")}
            held = held_ids.get("archived", 0)
            # D3-FX2 (H4): AFTER the brake decided, only rows that are live again get their read bookkeeping reset
            # (database.mark_restored_live: outcome ok, gone_on NULL, last_seen_at now - the next archive sweep keeps them)
            # and their notice (D3-T1: restored live WITH it, flagged, shown as "may have been cancelled"). A brake-held
            # row is still archived: nothing is written onto it (the owner's approval resets it, apply_held_group).
            live_again = 0
            labels = []
            for r in staged:
                if not db.mark_restored_live(r["id"]):
                    continue
                live_again += 1
                if notices.get(r["id"]):
                    labels.append({"ctx": ctx, "conference_id": r["id"], "notice": notices[r["id"]],
                                   "booking_url": own_url(r), "stored": "unknown", "name": r.get("conference_name")})
            # D4-BRK FIX1 (M2): the restored rows' labels go through the same per-source decision as the nightly read
            # (database.decide_cancel_notices: more than 3 / 20 % of live, counting same-sentence labels already shown or
            # held) - the restores themselves are unchanged; only the labels may be held
            decide = getattr(db, "decide_cancel_notices", None)
            if labels and decide is not None:
                h = (decide(sid, labels, writer="tool:unarchive_listing_drops") or {}).get("hold")
                if h:
                    out(f"  CANCEL NOTICE HELD — possible site-wide notice: source {sid}, {h.get('n')} events (of "
                        f"{h.get('live')} live; {h.get('proposed')} proposed now, {h.get('standing')} already shown with the "
                        f"same sentence): labels not shown; approve with tools/held_changes.py --field cancel_notice")
            else:
                for x in labels:
                    db.set_cancel_notice(ctx, x["conference_id"], x["notice"], source_id=sid, booking_url=x["booking_url"])
            stats[sid]["held"], stats[sid]["restored"] = held, live_again
            for line in rep.get("lines") or []:
                out("  " + line)
    out("")
    cols = ("candidates", PAGE_OK, "restored", "held", GONE, CANCELLED, UNREADABLE, DATE_UNPROVEN, DATE_PASSED)
    out("source | " + " | ".join(cols))
    for sid in sorted(stats, key=str):
        out(f"{sid} | " + " | ".join(str(stats[sid].get(c, 0)) for c in cols))
    tot = {c: sum(s.get(c, 0) for s in stats.values()) for c in cols}
    out("TOTAL | " + " | ".join(str(tot[c]) for c in cols))
    if apply:
        out("held rows: approve per source with tools/held_changes.py approve --source N --field archived --apply")
    else:
        out("dry run: nothing changed. Add --apply to restore the page_ok rows (brake applies).")
    for r, oc, note in results:
        if oc != PAGE_OK:
            out(f"  stays archived [{oc}] id={r['id']} src={r.get('source_id')} {str(r.get('conference_name'))[:50]!r} :: {note}")
    return {"stats": stats, "results": [(r["id"], oc) for r, oc, _ in results]}


def run(client, days: int, ids: list, apply: bool, out=print, unarchive=None, fetch=None, plain_fetch=None,
        db=None) -> int:
    """Dry run: list the selection. --apply with --conference-id N: FX2 N2 - the ids go through the SAME page check and
    brake as --check-pages (classify: own page readable, not cancelled, stored date supported; restored per source inside
    brake_begin(writer='tool:unarchive_listing_drops', include_tools=True)); an id whose page does not support it stays
    archived. 0 only when every id was restored (not held)."""
    rows = select_rows(client, days)
    out(f"{len(rows)} archived row(s) with a future date, archived in the last {days} day(s):")
    for r in rows:
        out("  " + format_row(r))
    if not apply:
        out("dry run: nothing changed. Re-run with --conference-id N [--conference-id M] --apply to restore.")
        return 0
    if not ids:
        out("--apply needs at least one --conference-id; nothing changed.")
        return 2
    sel = {r["id"] for r in rows}
    for i in ids:
        if i not in sel:
            out(f"  id={i}: not in the selection above, skipped")
    todo = [i for i in ids if i in sel]
    if not todo:
        return 1
    res = check_pages(client, days, None, True, out=out, fetch=fetch, unarchive=unarchive, db=db,
                      plain_fetch=plain_fetch, ids=todo)
    restored = sum(s.get("restored", 0) for s in res["stats"].values())
    return 0 if restored == len(ids) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--conference-id", type=int, action="append", default=[], dest="ids")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check-pages", action="store_true", dest="check_pages")
    ap.add_argument("--source", type=int, action="append", default=[], dest="sources")
    ap.add_argument("--run-id", dest="run_id")
    a = ap.parse_args(argv)
    from database import supabase
    if a.run_id:
        import database
        database.set_run_id(a.run_id)
    if a.check_pages:
        check_pages(supabase, a.days, a.sources, a.apply)
        return 0
    return run(supabase, a.days, a.ids, a.apply)


if __name__ == "__main__":
    sys.exit(main())
