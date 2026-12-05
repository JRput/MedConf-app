"""FV1 H2 (2026-12-05): an "Available until <date>" headline on RCEM source 6 (live calendar).

Live read 2026-12-05: rcem.ac.uk/virtual-events/clinical-toxicology/ (row 806), .../virtual-events/
leadership-in-the-ed/ (1045), .../face-to-face-events/emsas-conference-2026/ (1067) now 301 to
/on-demand/... pages whose headline is "Available until 1 July 2027 | RCEM accredited for 7-CPD points"
followed by "Please note this is not a live event. It is an on-demand event ...". The access date was
being stored as the event date on a source-6 row, and the un-archive branch of the course-hub nightly
re-read would have republished a past webinar as a live 2027 event.

Rule: an access-deadline headline marks the row is_on_demand (start_date = access deadline, online) ONLY
when the page itself carries the on-demand notice; otherwise the access date is never an event date.
"""
from pathlib import Path

import pytest

from extractors.rcem import RCEMExtractor

FIX = Path(__file__).parent / "test_fixtures"


@pytest.fixture(scope="module")
def pw_page():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as e:
        pw.stop()
        pytest.skip(f"chromium unavailable: {e}")
    page = browser.new_page()
    yield page
    browser.close()
    pw.stop()


def _detail(pw_page, name, source_id=6):
    pw_page.set_content((FIX / name).read_text())
    e = RCEMExtractor.__new__(RCEMExtractor)
    e.source_id = source_id
    return e.extract_detail(pw_page, {"title": "x", "booking_url": "https://rcem.ac.uk/x/"}, lambda p: None)


def test_source6_recording_page_is_never_on_demand_and_has_no_dates(pw_page):
    # D1: source 7 owns recordings; a source-6 row on a recording page would duplicate it
    out = _detail(pw_page, "rcem_on_demand_clinical_toxicology_2026-12-05.html")
    assert not out.get("is_on_demand")
    assert not out.get("start_date") and not out.get("end_date")


def test_source6_final_url_under_on_demand_suppresses_dates(pw_page):
    # no notice text, but the page's final URL (after redirects) is under /on-demand/
    pw_page.route("**/*", lambda r: r.fulfill(status=200, content_type="text/html",
                  body=(FIX / "rcem_live_page_access_wording_2026-12-05.html").read_text()
                       .replace("Available until 1 July 2027", "Friday 19 June 2027")))
    pw_page.goto("https://rcem.ac.uk/on-demand/x/")
    e = RCEMExtractor.__new__(RCEMExtractor)
    e.source_id = 6
    out = e.extract_detail(pw_page, {"title": "x", "booking_url": "https://rcem.ac.uk/virtual-events/x/"}, lambda p: None)
    pw_page.unroute("**/*")
    assert not out.get("is_on_demand") and not out.get("start_date")


def test_source6_access_wording_without_on_demand_notice_gives_no_event_date(pw_page):
    out = _detail(pw_page, "rcem_live_page_access_wording_2026-12-05.html")
    assert not out.get("is_on_demand")
    assert not out.get("start_date") and not out.get("end_date")


def test_source7_unchanged(pw_page):
    out = _detail(pw_page, "rcem_live_page_access_wording_2026-12-05.html", source_id=7)
    assert out["is_on_demand"] is True and out["start_date"] == "2027-07-01"
