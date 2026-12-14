"""RD6 (N1): a session-level "Cancelled" badge must not make a whole course page an error page (14 days unlisted -> the live
hub would be archived). A banner counts only when it is about the WHOLE event and no future session row is still listed.
D3-T1 (owner 2026-12-13): a whole-event banner is a NOTICE (kept + flagged), never an error page."""
import pytest

from llm_agent import page_cancelled
from test_rd3b_gone_cancelled import _read

HUB = """<html><head><title>ALS Provider Course</title></head><body><h1>ALS Provider Course</h1>
<ul class="course-dates">
  <li class="session"><span class="date">10 March 2030</span> Leeds <span class="status">Cancelled</span></li>
  <li class="session"><span class="date">14 April 2030</span> York <a href="/book">Book now</a></li>
</ul></body></html>"""


@pytest.mark.parametrize("html", [
    HUB,                                                                                  # span badge on one session
    HUB.replace('<span class="status">Cancelled</span>', '<div class="status">Cancelled</div>'),   # div badge inside the row
    "<html><body><h1>Course</h1><div class='course-dates'><div class='session-status'>Cancelled</div>"
    "<p>14 April 2030 York</p></div></body></html>",                                     # inside a dates container
    "<html><body><h1>Course</h1><div class='alert'>The 10 March session has been cancelled</div></body></html>",
    "<html><body><h1>Course</h1><div class='notice'>Session on 12/03/2030 cancelled</div></body></html>",
    "<html><body><h1>Course</h1><div class='alert'>Cancelled: Leeds. Cancelled: York.</div></body></html>",  # a list
    # an event-level banner, but the page still lists bookable future sessions on different dates: a live hub
    # (FX2 B1b: the veto needs >= 2 session rows with different dates and a banner that is not an unambiguous sentence)
    "<html><body><h1>Course</h1><div class='alert'>Event cancelled</div>"
    "<table><tr><td>14 April 2030</td><td>York</td><td>Book</td></tr>"
    "<tr><td>9 June 2030</td><td>Leeds</td><td>Book</td></tr></table></body></html>",
    "<html><body><h1>Course</h1><span class='status'>Cancelled</span></body></html>",   # a span is never read
])
def test_rd6_n1_session_level_cancelled_is_a_normal_read(html):
    assert not page_cancelled(html)
    assert not _read(True, html, 200).get("_detail_error_page")


@pytest.mark.parametrize("html", [
    "<html><body><h1>Course</h1><div class='alert-banner'>This event has been cancelled</div></body></html>",
    "<html><body><h1>Course</h1><div class='status'>Cancelled</div><p>We apologise.</p></body></html>",
    "<html><body><h1>Course</h1><section class='event-banner'><p>Event cancelled</p></section></body></html>",
    # every listed session is cancelled too: nothing live remains
    "<html><body><h1>Course</h1><div class='notice'>Event cancelled</div>"
    "<ul><li>10 March 2030 Leeds - cancelled</li></ul></body></html>",
    # FX2 B1b: an unambiguous whole-event sentence wins over one listed future date row (this case was a "live hub" under
    # the over-wide RD6 veto; one dated row is a single-date event's own date, not a hub)
    "<html><body><h1>Course</h1><div class='alert'>This event has been cancelled</div>"
    "<table><tr><td>14 April 2030</td><td>York</td><td>Book</td></tr></table></body></html>",
    # past session rows do not keep the page alive (D3-FX2 H2, changed: was an <aside class='notice'> banner - an aside is
    # sidebar chrome now, ignored like the content blocks ignore it; see test_rd6_aside_banner_is_chrome_since_d3fx2)
    "<html><body><h1>Course</h1><div class='notice'>This course has been cancelled</div>"
    "<ul><li>10 March 2020 Leeds</li></ul></body></html>",
])
def test_rd6_n1_whole_event_banner_is_a_notice_never_an_error_page(html):
    # D3-T1 (owner 2026-12-13): was `page_cancelled(html)` and `_detail_error_page is True` (the banner archived). A banner
    # never archives now: the row is kept live and its cancel_notice is set (flagged + reported)
    from llm_agent import CANCEL_NOTICE, cancel_verdict
    assert not page_cancelled(html) and cancel_verdict(html) == CANCEL_NOTICE
    merged = _read(True, html, 200)
    assert not merged.get("_detail_error_page") and merged["_cancel_notice"]


def test_rd6_aside_banner_is_chrome_since_d3fx2():
    """D3-FX2 (H2): a banner inside (or being) an <aside> is sidebar chrome - ignored, exactly as the content scan ignores
    it (was a notice under D3-T1)."""
    from llm_agent import cancel_reading
    html = ("<html><body><h1>Course</h1><aside class='notice'>This course has been cancelled</aside>"
            "<ul><li>10 March 2020 Leeds</li></ul></body></html>")
    assert cancel_reading(html) == (None, None)


def test_rd6_n1_title_and_h1_rules_unchanged():
    assert page_cancelled("<html><head><title>Cancelled - Ev</title></head><body><h1>Ev</h1></body></html>")
    assert page_cancelled("<html><body><h1>This event has been cancelled</h1></body></html>")
    assert not page_cancelled("<html><body><h1>Cancellation policy</h1></body></html>")
