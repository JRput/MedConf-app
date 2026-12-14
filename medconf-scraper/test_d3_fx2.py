"""D3-FX2: the fixes for the blind review D3-R1 of wave D3 (5a57e77..950a380). Every test here FAILS on 950a380.

Owner (2026-12-13): "Cancellation notices: a notice banner never archives. The event stays live, is flagged, and is listed in
the nightly report ... Keep the reviewer's sentences as tests: none of them may archive; the genuine ones must be flagged."
"An event whose page went away (or was marked gone) after it ended still counts as attended ... Only an event cancelled
before its date drops out." A false "may be cancelled" on a live event is wrong information; a missed genuine notice is too.

The reviewer's probe cases (scratchpad t1.py ... t6.py) are kept below. No network, no database (FakeSB only); the SQL
behaviour (H3 / M1 / LOW backfill) is asserted by the rolled-back dry run supabase/migrations/dry_run_20261213h_cpd.sql -
here only its text contract is checked."""
import datetime as dt
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

import database
import llm_agent
from llm_agent import CANCEL_KEPT_LIVE_SESSIONS, CANCEL_NOTICE, cancel_reading, page_cancelled
from test_database_contract import conf_row
from test_rd4_brake import conf, held, install  # noqa: F401  (also installs the brake tests' autouse env fixture)
from tools import held_changes as HC
from tools import unarchive_listing_drops as U

NY = date.today().year + 1            # "2027" in the reviewer's cases: kept a future year so no case turns "past edition"
ROOT = Path(__file__).resolve().parent.parent


def page(body, title="Event", h1=None):
    """The reviewer's page shape (t1 / t2 / t3): the h1 comes first, then the body."""
    return f"<html><head><title>{title}</title></head><body><h1>{h1 or title}</h1>{body}<p>About.</p></body></html>"


def main_page(body, title=f"Cardiology Update {NY}"):
    """t5: inside <main>, after the h1 and an intro paragraph."""
    return (f"<html><head><title>{title}</title></head><body><main><h1>{title}</h1><p>Join us for a day of talks.</p>"
            f"{body}</main></body></html>")


def is_notice(html, hub=False):
    v, s = cancel_reading(html, hub=hub)
    return v == CANCEL_NOTICE and bool(s) and not page_cancelled(html, hub=hub)


# ============================================================================ H1: genuine notices that were missed
H1_GENUINE = [
    # (body, page title) - a NAMED subject on its own page, the new lead-ins, a bold status opening its own paragraph
    ('<div class="alert">The BTS Winter Meeting has been cancelled</div>', "BTS Winter Meeting"),
    ('<div class="alert">Winter Meeting cancelled</div>', "Winter Meeting"),
    ('<div class="alert">Sorry, this event has been cancelled</div>', "Some Event"),
    ("<p>The Acute Medicine Update has been cancelled.</p>", "Acute Medicine Update"),
    (f"<p>The BTS Winter Meeting {NY} has been cancelled.</p>", f"BTS Winter Meeting {NY}"),
    (f'<div class="alert alert-warning">The BTS Winter Meeting {NY} has been cancelled.</div>', f"BTS Winter Meeting {NY}"),
    ("<h2>Winter Meeting cancelled</h2>", "Winter Meeting"),
    (f"<p>Update 1 June {NY}: This event has been cancelled.</p>", f"Some Event {NY}"),
    (f"<p>UPDATE 01/06/{NY} - this event has been cancelled</p>", f"Some Event {NY}"),
    (f"<h2>Update 12 March {NY}: this event has been cancelled</h2>", "Winter Meeting"),
    (f"<p>NEW DATE: The conference has been postponed to 14-15 May {NY}.</p>", f"Some Event {NY}"),
    (f"<p>ESMO Congress {NY} has been cancelled.</p>", f"ESMO Congress {NY}"),
    ("<p>Due to the ongoing hurricane, the AAOS Annual Meeting has been postponed.</p>", "AAOS Annual Meeting"),
    ('<div class="alert">Unfortunately the BSG meeting has been cancelled</div>', f"BSG Annual Meeting {NY}"),
    ("<p><strong>CANCELLED</strong></p>", f"Some Event {NY}"),
    ("<p><b>CANCELLED</b> - see below</p>", "Winter Meeting"),
    ("<p><strong>**CANCELLED**</strong></p>", "ALS Course"),
    ("<p><strong>Event cancelled</strong></p>", f"Some Event {NY}"),
]
# D3-FX3 (changed): the acronym-by-initials case ("The BTS Winter Meeting" on "Winter Meeting | British Thoracic Society")
# moved to H1_STAY_NONE - acronym matching is dropped (NEW-M4: "The RCP Conference" / "The UK Meeting" collisions).
_BOLD_BODIES = ("<p><strong>", "<p><b>")


@pytest.mark.parametrize("body,title", H1_GENUINE)
@pytest.mark.parametrize("hub", [False, True])
def test_h1_genuine_notice_is_flagged_never_archived(body, title, hub):
    if hub and body.startswith(_BOLD_BODIES):
        # D3-FX3 (NEW-H1, changed): a bold status lead never counts on a marked course hub (calendar legend); never archives
        assert cancel_reading(page(body, title), hub=True) == (None, None)
        return
    assert is_notice(page(body, title), hub=hub)


H1_STAY_NONE = [
    # a named subject that is NOT the page's own event: the BSG rule the reviewer asked to keep
    ('<div class="alert">Unfortunately the BSG meeting has been cancelled</div>', "Ev"),
    ('<div class="alert">Unfortunately the BSG meeting has been cancelled</div>', f"Annual Meeting {NY}"),
    # Level 2: the t3 banners on a page titled "Some Event" name another event exactly like the BSG case -> nothing
    ('<div class="alert">The BTS Winter Meeting has been cancelled</div>', "Some Event"),
    ('<div class="alert">Winter Meeting cancelled</div>', "Some Event"),
    ('<div class="alert">ASM cancelled</div>', "Some Event"),
    # D3-FX3 (NEW-M4, changed - was H1_GENUINE): a named acronym must be written in the title / h1
    ('<div class="alert">The BTS Winter Meeting has been cancelled</div>', f"Winter Meeting {NY} | British Thoracic Society"),
    # every word must be in the heading; a year must be the heading's year
    ("<p>The BSG Endoscopy Day has been cancelled.</p>", "BSG Annual Meeting"),
    ("<p>The Annual Meeting Dinner has been cancelled.</p>", f"Annual Meeting {NY}"),
    (f"<p>ESMO Congress {NY - 1} has been cancelled.</p>", f"ESMO Congress {NY}"),
    # a bare / bold status that is not the whole text opening its own paragraph
    ("<p>Winter Meeting cancelled</p>", "Winter Meeting"),
    ("<p><b>Cancelled</b> sessions are refunded.</p>", "Ev"),
    ("<p>Registration for <b>cancelled</b> sessions is closed.</p>", "Ev"),
    ("<p><b>Cancelled</b>: Leeds 12 March</p>", "Ev"),
    ("<p><b>Cancelled</b> - if numbers are low</p>", "Ev"),
    ("<p><span>CANCELLED</span></p>", "Ev"),
]


@pytest.mark.parametrize("body,title", H1_STAY_NONE)
def test_h1_named_subject_of_another_event_and_bold_in_prose_stay_nothing(body, title):
    assert cancel_reading(page(body, title)) == (None, None)


# ============================================================================ H2: chrome banners
@pytest.mark.parametrize("body,title", [
    ('<header><div class="alert-banner">Our Spring Conference has been cancelled</div></header><p>Course details here.</p>',
     "Advanced Life Support Course"),
    ('<aside><div class="notice">This event has been cancelled</div></aside><p>Join us</p>', "Advanced Life Support Course"),
    ('<aside><div class="notice">This event has been cancelled</div></aside><p>Join us</p>', "Cardiology Day"),
    ('<footer><div class="alert">This event has been cancelled</div></footer>', "Course"),
    ('<nav><div class="alert">This event has been cancelled</div></nav>', "Course"),
    ('<div class="sidebar"><div class="alert">This event has been cancelled</div></div>', "Course"),
    ('<div class="related"><div class="alert">This event has been cancelled</div></div>', "Course"),
    ('<header class="site-header"><h1>Site</h1><div class="alert">This event has been cancelled</div></header>', "Course"),
])
def test_h2_banner_in_chrome_is_ignored_like_the_content_scan(body, title):
    assert cancel_reading(page(body, title)) == (None, None)


def test_h2_the_events_own_hero_header_still_counts():
    """Level 2: a <header> that holds the page's FIRST h1 is the event's hero, not site chrome (RSM puts its status
    banner there: fixtures/fx2_rsm_1596_cancelled.html)."""
    html = ("<html><head><title>Ev</title></head><body><header class='o-hero o-hero--event'><h1>Ev</h1>"
            "<div class='m-status m-status--error'>This event has been cancelled</div></header><p>About.</p></body></html>")
    assert cancel_reading(html) == (CANCEL_NOTICE, "This event has been cancelled")
    rsm = (Path(__file__).parent / "fixtures" / "fx2_rsm_1596_cancelled.html").read_text(encoding="utf-8")
    assert cancel_reading(rsm) == (CANCEL_NOTICE, "This event has been cancelled")


# ============================================================================ M3: other-event blocks, sub-events, partial scope
OTHER_EVENT_CLASSES = ["upcoming-events", "other-events", "more-events", "similar-events", "you-may-also-like",
                       "events-feed", "latest-news", "news", "event-teaser", "related-events", "event-grid",
                       "recommended", "event-listing", "feed", "carousel", "slider", "promo"]


@pytest.mark.parametrize("cls", OTHER_EVENT_CLASSES)
def test_m3_other_events_block_in_main_content_is_ignored(cls):
    body = (f'<section class="{cls}"><div class="event"><h3>Spring Meeting</h3><p>This event has been cancelled.</p>'
            f'</div></section>')
    assert cancel_reading(main_page(body)) == (None, None)
    # and its text never reaches an enclosing block either
    wrapped = f"<div class='content'><p>Join us.</p>{body}</div>"
    assert cancel_reading(main_page(wrapped)) == (None, None)


def test_m3_status_tile_is_ignored():
    body = '<div class="events"><div class="tile"><h3>Spring Meeting</h3><div class="status">Cancelled</div></div></div>'
    assert cancel_reading(main_page(body)) == (None, None)


def test_m3_other_events_container_that_holds_the_h1_is_the_page_itself():
    html = ("<html><head><title>Ev</title></head><body><div class='news-article'><h1>Ev</h1>"
            "<p>This event has been cancelled.</p></div></body></html>")
    assert cancel_reading(html) == (CANCEL_NOTICE, "This event has been cancelled.")


@pytest.mark.parametrize("sentence", ["This workshop has been cancelled.", "Our workshop has been cancelled.",
                                      "That workshop has been cancelled.", "The workshop has been cancelled."])
def test_m3_sub_event_with_any_determiner_on_a_congress_page_is_nothing(sentence):
    assert cancel_reading(page(f"<p>{sentence}</p>", f"Annual Congress {NY}")) == (None, None)
    assert is_notice(page(f"<p>{sentence}</p>", f"Annual Congress {NY} - Imaging Workshop"))   # the page's own workshop


def test_m3_partial_scope_is_nothing():
    html = page("<p>Please note that this event has been cancelled for delegates travelling by train only.</p>")
    assert cancel_reading(html) == (None, None)


# ============================================================================ M2: postponements already showing their new date
@pytest.mark.parametrize("html", [
    page("<p>Join us.</p>", f"Annual Meeting {NY} (postponed from {NY - 1})"),
    page(f"<p>This event has been postponed from {NY - 1} and will now take place on 12 May {NY}.</p>", f"Annual Meeting {NY}"),
    page(f"<p>The conference has been postponed from March to 12 May {NY} and will go ahead in Leeds.</p>",
         f"Annual Meeting {NY}"),
    page("<p>Join us.</p>", f"Annual Meeting {NY} (postponed from 2026)"),
    page(f"<p>This event has been postponed from 2026 and will now take place on 12 May {NY}.</p>", f"Annual Meeting {NY}"),
])
def test_m2_postponed_from_is_nothing(html):
    assert cancel_reading(html) == (None, None)


def test_m2_plain_postponed_to_a_date_stays_a_notice():
    assert is_notice(page(f"<p>This event has been postponed to 12 May {NY}.</p>", f"Annual Meeting {NY}"))
    assert is_notice(page("<p>Join us.</p>", f"Annual Meeting {NY} - postponed to May {NY + 1}"))


# ============================================================================ the reviewer's sentences never archive
def _reviewer_bodies():
    bodies = [b for b, _t in H1_GENUINE + H1_STAY_NONE]
    bodies += [f"<p>{s}</p>" for s in (
        "Unfortunately, this course has been cancelled due to low numbers.", "If this event is cancelled, you will receive a full refund.",
        "The 2020 conference was cancelled due to COVID-19.", "Please note the conference dinner has been cancelled.",
        "This event may be cancelled if numbers are low.", "The 2027 Annual Meeting is canceled.",
        "Contrary to reports, the conference has not been cancelled and will go ahead.",
        "This course has been rescheduled to 12 May 2027.", "The organising committee has decided to cancel the 2027 congress.",
        "This event has been postponed until further notice.", "This event has been cancelled; it will return in 2028.")]
    return bodies


@pytest.mark.parametrize("body", _reviewer_bodies())
@pytest.mark.parametrize("wrap", ["{b}", "<div class='alert'>{b}</div>", "<h2>{b}</h2>", "<header>{b}</header>"])
@pytest.mark.parametrize("hub", [False, True])
def test_no_reviewer_sentence_ever_archives(body, wrap, hub):
    html = page(wrap.format(b=body), "Winter Meeting")
    assert cancel_reading(html, hub=hub)[0] in (None, CANCEL_NOTICE)


# ============================================================================ LOW: the restore tool uses the nightly hub flag
def test_low_hub_flag_is_the_extractors():
    assert llm_agent.source_is_hub(29) is True                 # Resus: ALWAYS_REDETAIL / course_hub
    assert llm_agent.source_is_hub(14) is False
    assert llm_agent.source_is_hub(None) is False


def test_low_restore_tool_keeps_a_marked_hub_with_live_sessions():
    d1, d2 = date.today() + timedelta(days=60), date.today() + timedelta(days=120)
    html = ("<html><head><title>ALS Course</title></head><body><h1>ALS Course - CANCELLED</h1><table>"
            f"<tr><td>{d1.strftime('%d %B %Y')}</td><td>York</td><td>Book</td></tr>"
            f"<tr><td>{d2.strftime('%d %B %Y')}</td><td>Leeds</td><td>Book</td></tr></table>"
            + "<p>About the course.</p>" * 20 + "</body></html>")
    assert cancel_reading(html, hub=True)[0] == CANCEL_KEPT_LIVE_SESSIONS
    row = {"id": 1, "source_id": 29, "archived": True, "start_date": d1.isoformat(), "end_date": d2.isoformat(),
           "conference_name": "ALS Course", "booking_url": "https://x.org/als", "last_detail_outcome": "ok"}
    info = {}
    oc, note = U.classify(row, lambda u: (200, u, html, False), info=info)
    assert oc == U.PAGE_OK and info["notice"] == "ALS Course - CANCELLED"
    # the same page on a source the nightly read does not treat as a hub: its cancelled heading archives
    assert U.classify(dict(row, source_id=14), lambda u: (200, u, html, False))[0] == U.CANCELLED


# ============================================================================ H4: a restore sticks
FUT = (date.today() + timedelta(days=120)).isoformat()
NOW = dt.datetime.utcnow().isoformat()
OLD = (dt.datetime.utcnow() - timedelta(days=30)).isoformat()
NOTICE_HTML = ("<html><head><title>Course</title></head><body><h1>Course</h1>"
               "<div class='alert'>This event has been cancelled</div>"
               + f"<p>Date: {date.fromisoformat(FUT).strftime('%d %B %Y')}</p>" + "<p>Register now.</p>" * 20
               + "</body></html>")


def _arch(i, **kw):
    d = dict(id=i, source_id=14, archived=True, start_date=FUT, end_date=FUT, updated_at=NOW, last_seen_at=OLD,
             last_detail_at=OLD, last_detail_attempt_at=OLD, last_detail_outcome="error_page", gone_on="2026-11-30",
             cancel_notice=None, booking_url=f"https://x.org/e{i}", source_url=f"https://x.org/e{i}",
             conference_name=f"Course {i}")
    d.update(kw)
    return conf_row(**d)


def _world(monkeypatch, archived, live=20):
    rows = [conf_row(id=1000 + i, source_id=14, booking_url=f"https://x.org/l{i}", last_seen_at=NOW) for i in range(live)]
    sb = install(monkeypatch, rows=rows + archived, contract_flags=[],
                 scraper_logs=[{"id": 1, "source_id": 14, "status": "success", "run_started_at": NOW}],
                 scraper_sources=[{"id": 14}])
    monkeypatch.setattr(database, "_GONE_ON_COLUMN", {})
    monkeypatch.setattr(database, "_CANCEL_NOTICE_COLUMN", {})
    database.reset_contract_flags_cache()
    return sb


def _fetch(urls):
    return lambda u: (200, u, NOTICE_HTML, False) if u in urls else (404, u, "<html>nf</html>", False)


def test_h4_restored_row_stays_live_through_the_next_archive_sweep(monkeypatch):
    sb = _world(monkeypatch, [_arch(1)])
    res = U.check_pages(sb, 30, [], True, out=lambda *_: None, fetch=_fetch({"https://x.org/e1"}),
                        plain_fetch=lambda u: 200)
    assert dict(res["results"]) == {1: U.PAGE_OK} and res["stats"][14]["restored"] == 1
    r = conf(sb, 1)
    assert r["archived"] is False and r["last_detail_outcome"] == "ok" and r["gone_on"] is None
    assert r["last_seen_at"] > OLD and r["cancel_notice"] == "This event has been cancelled"
    assert r["last_detail_at"] == OLD                                  # the nightly read still re-reads it first
    database.archive_stale_conferences(14)
    assert conf(sb, 1)["archived"] is False                           # 950a380: re-archived ('gone' verdict / stale)


def test_h4_brake_held_restore_writes_nothing_onto_the_archived_row_and_approval_sticks(monkeypatch):
    ids = list(range(1, 8))                                           # 7 page_ok rows over the limit max(4, 20 // 10)
    sb = _world(monkeypatch, [_arch(i) for i in ids])
    res = U.check_pages(sb, 30, [], True, out=lambda *_: None, fetch=_fetch({f"https://x.org/e{i}" for i in ids}),
                        plain_fetch=lambda u: 200)
    assert res["stats"][14]["held"] == 7 and res["stats"][14]["restored"] == 0
    for i in ids:
        r = conf(sb, i)
        assert r["archived"] is True and r["cancel_notice"] is None   # 950a380: the notice was written onto it
        assert r["last_detail_outcome"] == "error_page" and r["gone_on"] == "2026-11-30"
    assert not [f for f in sb.tables["contract_flags"] if f.get("field") == "cancel_notice"]
    # the owner approves the held un-archives: the rows go live AND survive the next sweep
    assert HC.approve(database, sb, HC.select(sb, source=14, field="archived"), apply=True)["counts"] == {"applied": 7}
    for i in ids:
        r = conf(sb, i)
        assert r["archived"] is False and r["last_detail_outcome"] == "ok" and r["gone_on"] is None
    database.archive_stale_conferences(14)
    assert all(conf(sb, i)["archived"] is False for i in ids)


def test_h4_mark_restored_live_never_touches_an_archived_row(monkeypatch):
    sb = _world(monkeypatch, [_arch(1)])
    assert database.mark_restored_live(1) is False
    r = conf(sb, 1)
    assert r["last_detail_outcome"] == "error_page" and r["last_seen_at"] == OLD and r["gone_on"] == "2026-11-30"


# ============================================================================ H3 / M1 / LOW backfill: the migration text
MIG = (ROOT / "supabase" / "migrations" / "20261213000007_cpd_gone_after_end.sql").read_text()
DRY = (ROOT / "supabase" / "migrations" / "dry_run_20261213h_cpd.sql").read_text()


def _fn(name):
    m = re.search(r"CREATE OR REPLACE FUNCTION public\." + name + r"\(.*?END \$\$;", MIG, re.S)
    assert m, name
    return m.group(0)


def test_h3_archived_rows_are_excluded_only_when_gone_before_the_start():
    assert "gone_on <= COALESCE" not in MIG                            # 950a380: "gone on or before its last day"
    for fn in ("calendar_feed_events", "my_attendable_events"):
        body = _fn(fn)
        assert re.search(r"NOT COALESCE\(public\.cpd_gone_date\(c\.gone_on, c\.last_detail_outcome, "
                         r"c\.last_detail_attempt_at,\s+c\.last_detail_at\) < COALESCE\(c\.start_date, c\.end_date\), "
                         r"FALSE\)", body), fn
    helper = re.search(r"CREATE OR REPLACE FUNCTION public\.cpd_gone_date\(.*?\$\$;", MIG, re.S).group(0)
    assert "'-infinity'::date" in helper and "(p_last_ok AT TIME ZONE 'Europe/London')::date + 1" in helper
    assert "REVOKE ALL ON FUNCTION public.cpd_gone_date(date, text, timestamptz, timestamptz) FROM PUBLIC, anon, " \
           "authenticated;" in MIG


def test_m1_hub_sessions_are_judged_per_session():
    body = _fn("course_sessions_attendable")
    assert "c.gone_on <= " not in body
    # D3-FX3 (LOW, changed): a session starting ON the gone day counts (was "< v_gone")
    assert "AND (v_gone IS NULL OR h.start_date <= v_gone)" in body
    assert "AND (v_gone IS NULL OR cs.start_date <= v_gone)" in body
    assert "sc.saved_at::date <= v_gone" in body


def test_low_backfill_takes_the_earlier_bound():
    assert re.search(r"SET gone_on = LEAST\(\(last_detail_attempt_at AT TIME ZONE 'Europe/London'\)::date,\s+"
                     r"\(last_detail_at AT TIME ZONE 'Europe/London'\)::date \+ 1\)", MIG)


def test_dry_run_carries_the_migration_byte_for_byte_and_the_boundary_cases():
    assert MIG in DRY
    for tag in ("bm1", "bstart", "bmid", "bend", "bafter", "bflo", "nodatelo", "hsplit", "hmid"):
        assert f"('{tag}'," in DRY, tag
