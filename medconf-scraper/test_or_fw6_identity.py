"""Ticket OR-FW6 (Brief F switch-on pre-flight, 2026-12-11): ACPGBI #1888 'ACPGBI 2027 Annual Meeting, Brighton' lost its
stored abstract deadline 2027-02-01 because the date is printed only on the meeting's own call-for-abstracts page
(/acpgbi_2027_annual_meeting_call_for_abstracts.aspx), and that page never reached #1888's evidence corpus:

  a. llm_agent._discover_missing skipped the call-for-papers link as "already followed by _ensure_submission_info" even
     when that step had NOT followed it (the rendered page text did not advertise a programme: ACPGBI's link sits in a
     hidden nav drop-down), so discovery never fetched the page for #1888;
  b. extractors/discovery.page_identity rated the page WEAK (no_strong_identity) for #1888: no <h1>, its <title> names the
     meeting without the city, and it does not sit under the event's own URL path.

Fix: (a) the link is skipped unless _ensure_submission_info classified THIS row's page and did not follow it; (b) a
same-host page whose file name is the event's own slug run (>= 3 tokens with a row year and >= 2 words) plus section words
only is STRONG 'own_slug' - only for the row whose title and the page heading carry that run, and never when another shell
of the source carries it. Every existing rejection (other shell, other year / archive path, other event heading) still
comes first. Tests marked "red on 6eb0cca" fail on the code before OR-FW6. Synthetic fixtures shaped on the live pages;
no network, no database.
"""
from __future__ import annotations

import types

import pytest

from extractors import discovery
from extractors import abstract_classifier as ac

HOST = "https://www.acpgbi.org.uk"
MEETING_URL = HOST + "/events/1829/acpgbi_2027_annual_meeting_brighton"
TRIPARTITE_URL = HOST + "/events/1894/2027_tripartite_colorectal_meeting"
GASTRO_URL = HOST + "/events/1813/16th_world_gastroenterology_ibd_hepatology_conference_exhibition"
COURSE_URL = HOST + "/events/1880/acpgbi_2027_advanced_coloproctology_course"
CFA_URL = HOST + "/acpgbi_2027_annual_meeting_call_for_abstracts.aspx"

MEETING = dict(id=1888, source_id=37, conference_name="ACPGBI 2027 Annual Meeting, Brighton", booking_url=MEETING_URL,
               source_url=MEETING_URL, start_date="2027-06-28", end_date="2027-06-30")
TRIPARTITE = dict(id=2631, source_id=37, conference_name="2027 Tripartite Colorectal Meeting", booking_url=TRIPARTITE_URL,
                  source_url=TRIPARTITE_URL, start_date="2027-05-22", end_date="2027-05-25")
GASTRO = dict(id=1968, source_id=37, conference_name="16th World Gastroenterology, IBD, Hepatology Conference & Exhibition",
              booking_url=GASTRO_URL, source_url=GASTRO_URL, start_date="2026-12-10", end_date="2026-12-11")
COURSE = dict(id=1886, source_id=37, conference_name="ACPGBI 2027  Advanced Coloproctology Course", booking_url=COURSE_URL,
              source_url=COURSE_URL, start_date="2027-04-21", end_date="2027-04-23")
ROWS = (MEETING, TRIPARTITE, GASTRO, COURSE)
TITLES = [r["conference_name"] for r in ROWS] + ["Spotlight course", "Portsmouth Colorectal Congress"]

# The site-wide nav: every page carries the meeting's drop-down with its call-for-abstracts child (hidden until hovered).
NAV = ('<nav><ul><li><a href="/events">Courses, Events and Webinars</a></li>'
       '<li><a href="/events_code_of_conduct.aspx">Code of Conduct</a></li>'
       '<li class="dropdown"><a href="/events/1829/acpgbi_2027_annual_meeting_brighton">ACPGBI 2027 Annual Meeting</a>'
       '<ul class="dropdown-menu sub-menu" style="display:none">'
       '<li><a href="/acpgbi_2027_annual_meeting_call_for_abstracts.aspx">Call for Abstracts</a></li>'
       '<li><a href="/saddle_up_for_brighton_2027.aspx">Saddle Up for Brighton 2027</a></li></ul></li></ul></nav>')


def event_page(title, body):
    return (f"<html><head><title>{title} | ACPGBI</title></head><body>{NAV}<main><h1>{title}</h1>"
            f"<div id=\"event\">{body}</div></main></body></html>")


def cfa_page(slug_title="ACPGBI 2027 Annual Meeting: Call for abstracts", crumb="ACPGBI 2027 Annual Meeting Brighton",
             deadline="Monday 1st February 2027"):
    # no <h1> (as on the live page): the main heading comes from <title>; the breadcrumb names the meeting with its city
    return (f"<html><head><title>{slug_title} | ACPGBI</title></head><body>{NAV}<main>"
            f"<ol class=\"breadcrumb\"><li>Home</li><li>ACPGBI Events</li><li>{crumb}</li><li>{slug_title}</li></ol>"
            "<h3>We are delighted to announce that the Call for Abstracts, Posters and Videos for the ACPGBI 2027 Annual "
            "Meeting is open</h3>"
            f"<h3>Abstract Submission Deadline is {deadline} at 11:59pm</h3>"
            "<p>This presents an exceptional opportunity to highlight your research through short paper presentations in "
            "front of colorectal professionals. Successful submissions will be published in the journal.</p></main>"
            "</body></html>")


CFA = cfa_page()


def identity(r, url=CFA_URL, html=CFA, titles=TITLES):
    others = [t for t in titles if t != r["conference_name"]]
    return discovery.page_identity(r, url, html, discovery._to_text(html), own=discovery.own_paths(r), shell_titles=others)


# ===================================================================================== b. page_identity: own slug
def test_own_slug_subpage_is_strong_for_the_meeting():
    """red on 6eb0cca: ('weak', 'no_strong_identity')."""
    assert identity(MEETING) == (discovery.STRONG, "own_slug")
    assert identity(MEETING, titles=[]) == (discovery.STRONG, "own_slug")       # no shell list (remediator / tests)


def test_own_slug_subpage_is_not_strong_for_other_rows_of_the_site():
    assert identity(TRIPARTITE) == (discovery.REJECTED, "heading_names_other_event")
    assert identity(GASTRO)[0] == discovery.REJECTED                          # third-party 2026 event: other_year_path
    assert identity(COURSE)[0] != discovery.STRONG                           # shares only 'acpgbi 2027'
    assert identity(COURSE, titles=[])[0] != discovery.STRONG


def test_foreign_year_slug_stays_rejected():
    old = CFA_URL.replace("_2027_", "_2026_")
    html = cfa_page("ACPGBI 2026 Annual Meeting: Call for abstracts", "ACPGBI 2026 Annual Meeting Belfast", "Monday 2nd February 2026")
    assert identity(MEETING, url=old, html=html) == (discovery.REJECTED, "other_year_path")
    assert identity(MEETING, url=old, html=CFA) == (discovery.REJECTED, "other_year_path")


def test_own_slug_rule_fails_closed():
    # the page's own remainder is not section words only (a sibling page of the meeting, not one of its sections)
    assert identity(MEETING, url=HOST + "/acpgbi_2027_annual_meeting_gala_dinner.aspx",
                    html=cfa_page("ACPGBI 2027 Annual Meeting: Gala dinner"))[0] != discovery.STRONG
    # another shell of the source carries the same run -> neither row gets it
    assert identity(MEETING, titles=TITLES + ["ACPGBI 2027 Annual Meeting Dinner"])[0] != discovery.STRONG
    # the event slug continues with an event-type word: a section page of the meeting is not the meeting's workshop
    workshop = dict(MEETING, conference_name="ACPGBI 2027 Annual Meeting Workshop",
                    booking_url=HOST + "/events/1999/acpgbi_2027_annual_meeting_workshop",
                    source_url=HOST + "/events/1999/acpgbi_2027_annual_meeting_workshop")
    assert identity(workshop, titles=[])[0] != discovery.STRONG
    # another host with the same file name
    assert identity(MEETING, url="https://elsewhere.example/acpgbi_2027_annual_meeting_call_for_abstracts.aspx")[0] \
        != discovery.STRONG
    # the page heading does not carry the run (a slug alone never identifies)
    assert identity(MEETING, html=cfa_page("Call for abstracts", crumb="Events"))[0] != discovery.STRONG
    # organiser acronym + year alone
    short = dict(MEETING, booking_url=HOST + "/events/1829/acpgbi_2027_brighton",
                 source_url=HOST + "/events/1829/acpgbi_2027_brighton", conference_name="ACPGBI 2027, Brighton")
    assert identity(short, url=HOST + "/acpgbi_2027_call_for_abstracts.aspx",
                    html=cfa_page("ACPGBI 2027: Call for abstracts"), titles=[])[0] != discovery.STRONG


# ============================================== a. the call-for-papers page reaches THIS row's corpus, judged for it
@pytest.fixture
def net(monkeypatch):
    fetched = []

    def html_fetch(url, timeout):
        fetched.append(url)
        return CFA if url == CFA_URL else None
    monkeypatch.setattr(discovery, "_fetch_html", html_fetch)
    monkeypatch.setattr(discovery, "_fetch_bytes", lambda *a, **k: pytest.fail("unexpected pdf fetch"))
    monkeypatch.setattr(discovery, "_vision_pricing", lambda *a, **k: pytest.fail("unexpected vision"))
    monkeypatch.setattr(ac, "_default_fetcher", lambda u: (fetched.append(u), ("html", CFA))[1])
    return fetched


class _Page:
    def __init__(self):
        self.html, self.url = "", ""

    def content(self):
        return self.html


def _agent():
    from llm_agent import AgentLoop
    a = AgentLoop.__new__(AgentLoop)
    a.extractor = types.SimpleNamespace()
    a.contract = True
    a.shells = [{"title": r["conference_name"], "booking_url": r["booking_url"]} for r in ROWS]
    page = _Page()
    a._text = ""
    a.browser = types.SimpleNamespace(page=page, get_page_text=lambda: a._text)
    return a


def _detail(a, r, text, body):
    """The tail of extract_detail_for_shell for one row: the held page, then the two pipeline steps in order."""
    a.browser.page.html, a.browser.page.url, a._text = event_page(r["conference_name"], body), r["booking_url"], text
    merged = dict(r, pricing_tiers=[{"tier_label": "Delegate", "price_gbp": 100.0, "currency": "GBP"}],
                  venue_name="Brighton Centre", city="Brighton", abstract_open=False, abstract_deadline=None,
                  abstract_deadline_note=None)
    a._ensure_submission_info(merged, r["booking_url"])
    a._discover_missing(merged, r["booking_url"])
    return merged


def test_call_for_papers_page_followed_for_one_row_is_judged_for_the_next(net):
    """red on 6eb0cca: #1888's discovery skipped the link (as if followed) -> no corpus text, no deadline."""
    a = _agent()
    # row 1: its rendered text advertises a call -> _ensure_submission_info follows the nav link (as on the live run)
    g = _detail(a, GASTRO, "16th World Gastroenterology. Call for abstracts.", "Dubai")
    assert net == [CFA_URL] and g["abstract_deadline"] == "2027-02-01"
    assert not g.get("_discovery_texts")                    # never STRONG for this row (other_year_path)
    # row 2 (#1888): its rendered text names no programme -> nothing followed; discovery fetches the page for THIS row
    m = _detail(a, MEETING, "ACPGBI 2027 Annual Meeting, Brighton. 28 - 30 Jun 2027. Brighton Centre.", "Brighton Centre")
    assert net == [CFA_URL, CFA_URL]
    texts = m.get("_discovery_texts") or []
    assert [(t["url"], t["identity"]) for t in texts] == [(CFA_URL, discovery.STRONG)]
    assert m["abstract_deadline"] == "2027-02-01" and m["abstract_open"] is True
    # row 3 (#2631): the same page fetched for it is rejected for it - nothing from it is kept
    t = _detail(a, TRIPARTITE, "2027 Tripartite Colorectal Meeting. New Orleans.", "New Orleans")
    assert not t.get("_discovery_texts") and t["abstract_deadline"] is None
    ev = t["_discovery_evidence"]["evidence"]
    assert any(e.get("url") == CFA_URL and e.get("reason") == "identity_mismatch" for e in ev)


def test_followed_link_is_still_skipped_for_the_row_that_followed_it(net):
    a = _agent()
    _detail(a, GASTRO, "Call for abstracts: see the abstract guidelines.", "Dubai")
    assert net == [CFA_URL]                                 # followed once, never refetched by discovery


def test_forbidden_host_link_is_never_unskipped(net):
    a = _agent()
    a.extractor = types.SimpleNamespace(FORBIDDEN_HOSTS=("acpgbi.org.uk",))
    _detail(a, MEETING, "ACPGBI 2027 Annual Meeting, Brighton.", "Brighton Centre")
    assert net == []


def test_captured_page_is_judged_for_each_row():
    """The capture path (a page the extractor / submission follow fetched): STRONG for #1888, dropped for the others.
    red on 6eb0cca for the meeting row."""
    import evidence
    import scraper
    cap = [evidence.CapturedPage(CFA_URL, discovery._to_text(CFA), CFA)]
    for r, want in ((MEETING, [(CFA_URL, "strong")]), (TRIPARTITE, []), (GASTRO, []), (COURSE, [])):
        others = [t for t in TITLES if t != r["conference_name"]]
        got = scraper._captured_corpus(cap, r, own_urls=[r["booking_url"]], shell_titles=others)
        assert [(e.url, e.identity) for e in got] == want, r["conference_name"]
