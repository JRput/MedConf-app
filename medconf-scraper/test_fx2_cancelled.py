"""FX2 B1 / B1b / N2: a whole-event "cancelled" banner on a single-date event page.

RSM #1596 (source 3, fixtures/fx2_rsm_1596_cancelled.html): a "Cancelled" tag and an m-status--error banner "This event has
been cancelled", while the page still shows its own "Date and time Fri 8 Jan 2027" row, its ticket row and "Registrations
will close on 7 January 2027". The RD6 N1 live-session veto read those three rows as live sessions: the nightly read kept the
event live and tools/unarchive_listing_drops.py would have restored it. No network.

D3-T1 (owner 2026-12-13): "a notice banner never archives". The banner-archives assertions of this file were changed to the
new rule: a whole-event banner is a NOTICE (kept live + cancel_notice set + flagged, restorable by the tool as page_ok with
the notice); only a cancelled <title> / first <h1> (or 404 / 410) archives."""
from datetime import date, timedelta
from pathlib import Path

import pytest

from llm_agent import CANCEL_NOTICE, cancel_verdict, page_cancelled
from test_oa1_unarchive import arch, conf, fetch_map, setup  # noqa: F401
from test_rd3b_gone_cancelled import _read
from tools import unarchive_listing_drops as U

RSM = (Path(__file__).parent / "fixtures" / "fx2_rsm_1596_cancelled.html").read_text(encoding="utf-8")
RSM_ROW = {"id": 1596, "source_id": 3, "archived": True, "start_date": "2027-01-08", "end_date": "2027-01-08",
           "conference_name": "RSM Orthopaedics President's Prize and MSK Innovation Forum",
           "booking_url": "https://www.rsm.ac.uk/events/orthopaedics/2026-27/orv01/", "last_detail_outcome": "ok"}

SINGLE = ("<html><head><title>Ev</title></head><body><h1>Ev</h1><div class='m-status'>{banner}</div>"
          "<ul><li>Date and time Fri 8 Jan 2030 from 4:00pm</li>"
          "<li>Tickets Standard pricing available until 07 January 2030. Member £60</li>"
          "<li>Registrations will close on 7 January 2030 at 8:00 am</li></ul></body></html>")
HUB2 = ("<html><body><h1>Course</h1><div class='alert'>{banner}</div><table>"
        "<tr><td>14 April 2030</td><td>York</td><td>Book</td></tr>"
        "<tr><td>9 June 2030</td><td>Leeds</td><td>Book</td></tr></table></body></html>")
HUB1 = ("<html><body><h1>Course</h1><div class='alert'>{banner}</div><table>"
        "<tr><td>14 April 2030</td><td>York</td><td>Book</td></tr></table></body></html>")


# ------------------------------------------------------------------------------------------ B1: the restore tool
def test_b1_rsm_1596_fixture_is_a_notice_in_the_tool():
    # D3-T1: was `oc == "cancelled"` (banner archived). Now the banner is a notice: restorable as page_ok + notice
    fetch = lambda u: (200, u, RSM, False)  # noqa: E731
    info = {}
    oc, note = U.classify(RSM_ROW, fetch, today="2026-12-12", plain_fetch=lambda u: 200, info=info)
    assert oc == "page_ok" and "This event has been cancelled" in note
    assert info["notice"] == "This event has been cancelled"
    # the stored error_page the OLD banner rule wrote is overruled only because the page shows the notice
    oc, note = U.classify(dict(RSM_ROW, last_detail_outcome="error_page"), fetch, today="2026-12-12",
                          plain_fetch=lambda u: 200)
    assert oc == "page_ok" and "old banner rule" in note


def test_b1_tool_banner_is_a_notice_whatever_session_rows():
    """D3-T1: was `== "cancelled"` (the banner won over any session rows); a banner never archives / blocks a restore now."""
    row = dict(RSM_ROW, start_date="2030-04-14", end_date="2030-04-14", conference_name="Course")
    html = HUB2.format(banner="Cancelled") + "<p>x</p>" * 40
    assert not page_cancelled(html)
    info = {}
    assert U.classify(row, lambda u: (200, u, html, False), today="2026-12-12", info=info)[0] == "page_ok"
    assert info["notice"] == "Cancelled"
    # a session-level badge (a span / a div inside a row) is still no banner
    badge = ("<html><body><h1>Course</h1><ul><li>14 April 2030 York <span class='status'>Cancelled</span></li></ul>"
             + "<p>x</p>" * 40 + "</body></html>")
    assert U.classify(row, lambda u: (200, u, badge, False), today="2026-12-12")[0] == "page_ok"


# ------------------------------------------------------------------------------------------ B1b: the nightly read
def test_b1b_rsm_1596_fixture_is_a_notice_not_an_error_page():
    # D3-T1: was `page_cancelled(RSM)` and `_detail_error_page is True`. Now: kept live, cancel_notice = the banner sentence
    assert not page_cancelled(RSM) and cancel_verdict(RSM) == CANCEL_NOTICE
    merged = _read(True, RSM, 200)
    assert not merged.get("_detail_error_page") and merged["_cancel_notice"] == "This event has been cancelled"


@pytest.mark.parametrize("banner", ["Cancelled", "Event cancelled", "This event has been cancelled"])
def test_b1b_single_date_event_banner_is_a_notice(banner):
    # D3-T1: was `page_cancelled(...)` (the banner archived a single-date event)
    assert not page_cancelled(SINGLE.format(banner=banner))
    assert cancel_verdict(SINGLE.format(banner=banner)) == CANCEL_NOTICE


@pytest.mark.parametrize("banner", ["This event has been cancelled", "This course has been cancelled",
                                    "The conference is cancelled"])
def test_b1b_whole_event_sentence_is_a_notice_on_any_page(banner):
    # D3-T1: was page_cancelled(HUB2) / page_cancelled(past hub, hub=True) / page_cancelled(SINGLE) - the sentence archived.
    # Now a banner sentence never archives, hub or not, sessions or not: it is a notice (kept + flagged)
    past = HUB1.replace("14 April 2030", "14 April 2020")
    for html, hub in ((HUB2, False), (HUB2, True), (HUB1, True), (past, True), (SINGLE, False)):
        assert not page_cancelled(html.format(banner=banner), hub=hub)
        assert cancel_verdict(html.format(banner=banner), hub=hub) == CANCEL_NOTICE


@pytest.mark.parametrize("banner", ["Cancelled", "Event cancelled"])
def test_b1b_hub_with_two_future_sessions_keeps_the_veto(banner):
    assert not page_cancelled(HUB2.format(banner=banner))
    assert not _read(True, HUB2.format(banner=banner), 200).get("_detail_error_page")


def test_b1b_bare_banner_with_one_session_is_a_notice():
    # D3-T1: was `page_cancelled(HUB1 "Cancelled")` (not a hub -> archived); a bare banner is a notice now, hub or not
    assert not page_cancelled(HUB1.format(banner="Cancelled"))
    assert not page_cancelled(HUB1.format(banner="Cancelled"), hub=True)
    assert cancel_verdict(HUB1.format(banner="Cancelled")) == CANCEL_NOTICE


def test_b1b_rd6_protections_unchanged():
    assert not page_cancelled("<html><body><h1>Cancellation policy</h1></body></html>")
    assert not page_cancelled("<html><body><h1>Ev</h1><span class='status'>Cancelled</span></body></html>")
    long = "This event has been cancelled " + "and we are very sorry about it " * 5
    assert not page_cancelled(f"<html><body><h1>Ev</h1><div class='alert'>{long}</div></body></html>")
    assert not page_cancelled("<html><body><h1>Ev</h1><div class='alert'>The 10 March session has been cancelled</div>"
                              "</body></html>")


# ------------------------------------------------------------------------------------------ N2: --conference-id --apply
FUT = (date.today() + timedelta(days=120)).isoformat()


def test_n2_conference_id_apply_runs_the_page_check_and_the_brake(monkeypatch):
    sb = setup(monkeypatch, [arch(1), arch(2), arch(3)])
    ok_html = (f"<html><head><title>Course</title></head><body><h1>Course</h1><p>Date: "
               f"{date.fromisoformat(FUT).strftime('%d %B %Y')}</p>" + "<p>x</p>" * 40 + "</body></html>")
    # D3-T1: id 2 was cancelled by a banner (m-status div); only a cancelled title / h1 archives now
    cancelled = ok_html.replace("<h1>Course</h1>", "<h1>Course - CANCELLED</h1>")
    m = {"https://x.org/e1": (200, ok_html), "https://x.org/e2": (200, cancelled), "https://x.org/e3": (200, "<p>TBC</p>" * 50)}
    calls = []
    import database
    real_begin = database.brake_begin
    monkeypatch.setattr(database, "brake_begin", lambda *a, **k: calls.append((a, k)) or real_begin(*a, **k))
    lines = []
    rc = U.run(sb, 30, [1, 2, 3], True, out=lines.append, fetch=fetch_map(m), plain_fetch=lambda u: 200)
    assert rc == 1                                                       # not every id was restored
    assert conf(sb, 1)["archived"] is False                              # page_ok: restored
    assert conf(sb, 2)["archived"] is True and conf(sb, 3)["archived"] is True     # cancelled / date_unproven: kept
    assert any("stays archived [cancelled] id=2" in l for l in lines)
    assert any("stays archived [date_unproven] id=3" in l for l in lines)
    assert calls and calls[0][1] == {"writer": "tool:unarchive_listing_drops", "include_tools": True}


def test_n2_conference_id_apply_over_the_limit_is_held(monkeypatch):
    ids = list(range(1, 8))                                              # 7 page_ok > limit 4 (20 live)
    sb = setup(monkeypatch, [arch(i) for i in ids], live=20)
    ok_html = (f"<html><head><title>Course</title></head><body><h1>Course</h1><p>Date: "
               f"{date.fromisoformat(FUT).strftime('%d %B %Y')}</p>" + "<p>x</p>" * 40 + "</body></html>")
    m = {f"https://x.org/e{i}": (200, ok_html) for i in ids}
    assert U.run(sb, 30, ids, True, out=lambda *_: None, fetch=fetch_map(m), plain_fetch=lambda u: 200) == 1
    assert all(conf(sb, i)["archived"] is True for i in ids)


# ------------------------------------------------------------------------------------------ OB-R1 B1 (review of wave OB)
SIDEBAR = ("<html><body><h1>{h1}</h1>{banner}<p>Our annual meeting.</p><aside><h3>Upcoming events</h3><ul>"
           "<li>12 March 2030 Spring course</li><li>9 June 2030 Summer school</li></ul></aside></body></html>")
TWO_DAY = ("<html><body><h1>{h1}</h1>{banner}<table><tr><td>Day 1</td><td>5 Feb 2030</td></tr>"
           "<tr><td>Day 2</td><td>6 Feb 2030</td></tr></table></body></html>")


@pytest.mark.parametrize("page", [SIDEBAR, TWO_DAY])
def test_obr1_cancelled_single_event_with_dated_rows_is_cancelled(page):
    assert page_cancelled(page.format(h1="CANCELLED: Annual Meeting 2030", banner=""))
    # D3-T1: the banner variant was `page_cancelled(...)`; a banner is a notice now (never archived)
    html = page.format(h1="Annual Meeting 2030", banner="<div class='alert'>This event has been cancelled</div>")
    assert not page_cancelled(html) and cancel_verdict(html) == CANCEL_NOTICE


def test_obr1_ambiguous_banner_on_a_page_with_sessions_is_a_notice():
    # D3-T1: was `== CANCEL_KEPT_LIVE_SESSIONS`; a banner gives the notice verdict (kept + flagged) on any page
    assert cancel_verdict(HUB2.format(banner="Cancelled")) == CANCEL_NOTICE
