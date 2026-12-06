"""RCSEd (source 28): a dead detail URL must never become an event title.

services.rcsed.ac.uk answers a removed course URL with a redirect to /errors/page-not-found that returns HTTP 200
(title "Page Not Found | RCSEd", h1 "Sorry, we couldn't perform that operation..."). Six live rows (1460, 1472, 1476,
1480, 1530, 1533) were stored under that h1 on 2026-12-06 because extract_detail took the page's h1 as the title.
"""
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from extractors.rcsed import RCSEdExtractor, RCSEdErrorPage, is_error_page
from llm_agent import AgentLoop

FIX = Path(__file__).parent / "test_fixtures"
ERROR_HTML = (FIX / "rcsed_error_page_2026-12-06.html").read_text()

SHELL = {
    "title": "Core Skills in Vascular Surgery",
    "booking_url": "https://services.rcsed.ac.uk/events-courses/core-skills-in-vascular-surgery/",
    "location_hint": None,
    "description_hint": None,
    "is_sold_out": False,
    "start_date": None,
}

GOOD_HTML = """<!DOCTYPE html><html><head><title>Core Skills in Vascular Surgery | RCSEd</title></head><body>
<section class="main-section"><h1>Core Skills in Vascular Surgery</h1>
<div class="panel keyFacts"><ul class="no-bullet">
<li><strong>When is this course held?</strong> To be confirmed</li>
</ul></div>
<h3>Overview</h3><p>A hands-on course covering the core open and endovascular skills for surgical trainees.</p>
</section></body></html>"""


@pytest.fixture(scope="module")
def pw_page():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as e:  # browser binary missing
        pw.stop()
        pytest.skip(f"chromium unavailable: {e}")
    page = browser.new_page()
    yield page
    browser.close()
    pw.stop()


def _ext():
    return RCSEdExtractor.__new__(RCSEdExtractor)


# --- recogniser ---------------------------------------------------------------------------------------------

def test_recognises_error_h1():
    assert is_error_page(h1="Sorry, we couldn't perform that operation...")
    assert is_error_page(h1="Sorry, we couldn’t perform that operation...")   # curly apostrophe


def test_recognises_each_other_signal_of_the_template():
    assert is_error_page(title="Page Not Found | RCSEd")
    assert is_error_page(path="/errors/page-not-found")
    assert is_error_page(body="The page or file you requested could not be found. If you typed the address")


def test_real_pages_are_not_error_pages():
    assert not is_error_page(h1="Core Skills in Vascular Surgery", title="Core Skills in Vascular Surgery | RCSEd",
                             path="/events-courses/core-skills-in-vascular-surgery",
                             body="Overview A hands-on course. How much does this course cost? From £450")
    assert not is_error_page()


# --- extractor on the saved error page ----------------------------------------------------------------------

def test_error_page_fails_the_detail(pw_page):
    pw_page.set_content(ERROR_HTML)
    with pytest.raises(RCSEdErrorPage):
        _ext().extract_detail(pw_page, dict(SHELL), lambda prompt: None)


def test_real_page_keeps_its_h1_title(pw_page):
    pw_page.set_content(GOOD_HTML)
    out = _ext().extract_detail(pw_page, dict(SHELL), lambda prompt: None)
    assert out["conference_name"] == "Core Skills in Vascular Surgery"


# --- through the agent: what scraper.py receives -------------------------------------------------------------

class _Browser:
    def __init__(self, page, html):
        self.page, self._html = page, html

    def navigate(self, url):
        self.page.set_content(self._html)


def _agent(pw_page, html):
    agent = AgentLoop.__new__(AgentLoop)
    agent.browser = _Browser(pw_page, html)
    agent.extractor = _ext()
    agent._llm_call = lambda prompt: None
    agent.source = {"id": 28}
    return agent


def test_agent_flags_error_page_as_failed_and_keeps_the_shell_title(pw_page):
    merged = _agent(pw_page, ERROR_HTML).extract_detail_for_shell(dict(SHELL))
    assert merged["_detail_failed"] is True                  # scraper.py: course hub keeps its stored row
    assert merged["conference_name"] == SHELL["title"]
    assert "Sorry" not in merged["conference_name"]


def test_agent_real_page_is_not_flagged(pw_page):
    agent = _agent(pw_page, GOOD_HTML)
    agent._merge_shell_and_detail = MagicMock(wraps=agent._merge_shell_and_detail)
    merged = agent.extract_detail_for_shell(dict(SHELL))
    assert not merged.get("_detail_failed")
    assert merged["conference_name"] == "Core Skills in Vascular Surgery"


# --- repair tool decisions (pure) -----------------------------------------------------------------------------

def _tool():
    from tools import repair_rcsed_error_titles as t
    return t


ROW = {"id": 1476, "source_url": SHELL["booking_url"], "conference_name": "Sorry, we couldn't perform that operation..."}
LIVE = [{"id": 1473, "conference_name": "Core Skills in Orthopaedic Surgery", "source_url": "https://x/orthopaedic/"}]


def test_tool_archives_when_page_is_the_error_template():
    d = _tool().decide(ROW, ERROR_HTML, LIVE)
    assert (d["action"], d["page_ok"], d["real_title"]) == ("archive", False, None)


def test_tool_renames_when_page_reads_and_is_not_a_duplicate():
    d = _tool().decide(ROW, GOOD_HTML, LIVE)
    assert (d["action"], d["real_title"], d["duplicate_of"]) == ("rename", "Core Skills in Vascular Surgery", None)


def test_tool_archives_a_duplicate_of_a_live_row():
    live = LIVE + [{"id": 2000, "conference_name": "Core Skills in  Vascular Surgery", "source_url": "https://x/other/"}]
    d = _tool().decide(ROW, GOOD_HTML, live)
    assert (d["action"], d["duplicate_of"]) == ("archive", 2000)


def test_tool_skips_when_nothing_could_be_fetched():
    assert _tool().decide(ROW, None, LIVE)["action"] == "skip"


# --- scrape_source: an error-page detail never creates a row ---------------------------------------------------

def _scrape_with_detail(monkeypatch, existing, detail):
    import test_course_hub_sync as h
    return h._run(monkeypatch, existing, lambda shell: detail(shell))


def _failed_detail(error_page):
    def f(shell):
        d = {"_detail_failed": True, "conference_name": shell["title"], "booking_url": shell["booking_url"]}
        if error_page:
            d["_detail_error_page"] = True
        return d
    return f


def test_error_page_with_no_stored_row_is_not_inserted(monkeypatch, caplog):
    import logging
    with caplog.at_level(logging.WARNING):
        rec = _scrape_with_detail(monkeypatch, None, _failed_detail(True))
    assert rec.updates == [] and rec.bumped == []
    assert any("skipped: event page is an error page" in r.message for r in caplog.records)


def test_transient_failure_with_no_stored_row_keeps_todays_behaviour(monkeypatch):
    rec = _scrape_with_detail(monkeypatch, None, _failed_detail(False))
    assert rec.updates and rec.updates[0][0] == "new"            # shell-only row inserted, as before


def test_error_page_with_a_stored_row_only_bumps_last_seen(monkeypatch):
    import test_course_hub_sync as h
    rec = _scrape_with_detail(monkeypatch, h._row(), _failed_detail(True))
    assert rec.updates == [] and rec.bumped == [5]


def test_agent_marks_error_page_detail_as_such(pw_page):
    merged = _agent(pw_page, ERROR_HTML).extract_detail_for_shell(dict(SHELL))
    assert merged["_detail_error_page"] is True
    assert merged["_detail_failed"] is True
