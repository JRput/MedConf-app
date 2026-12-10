"""OR-TC (owner Q10, 2026-12-10): the accuracy checker's false reds from the trial's after-run report.

  1. ACEP (59) rows 3080 / 4037: stored dates are right, but the checker read a "Related Events" sidebar date in the stored
     month (and read ACEP's month-first 3/9/2027 as 3 September).
  2. Resus (29) / Advance HE (53) descriptions flagged by the audit's "shares no word with the title" heuristic on genuine
     programme text.
Fixtures are the pages as fetched on 2026-12-10 (public event pages; no keys).
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

import accuracy_report as ar

FIX = Path(__file__).parent / "test_fixtures"
D = date


def _load(name: str):
    page = (FIX / f"or_tc_{name}_page_2026-12-10.txt").read_text()
    meta = json.loads((FIX / f"or_tc_{name}_row_2026-12-10.json").read_text())
    return meta["row"], meta["source"], page


def _verdicts(row, page, source, audit_fn=None):
    return {r.field: r for r in ar.check_row(row, [], page, None, source, audit_fn=audit_fn or (lambda *a, **k: {}))}


def _real_audit(row, tiers, text, html, source):
    from remediator import audit
    return {"description": audit.check_description(row, text, html, source)}


# ----------------------------------------------------------------------------------- 1. dates: own content only

# the 2026-12-10 report saw a sidebar event dated in the stored month (page value 2027-03-03); the sidebar changes daily, so
# the fixture page gets such an entry appended to its own Related Events list
SIDEBAR_SAME_MONTH = "Spring Simulation Course 3/3/2027 - 3/4/2027 Austin, Texas "


def _with_sidebar_event(page: str) -> str:
    return page.replace("Independent EM Group Master Class", SIDEBAR_SAME_MONTH + "Independent EM Group Master Class", 1)


def test_acep_3080_sidebar_date_in_the_stored_month_is_not_a_mismatch():
    row, source, page = _load("acep_3080")
    page = _with_sidebar_event(page)
    assert SIDEBAR_SAME_MONTH in page
    v = _verdicts(row, page, source)
    assert v["start_date"].verdict == "match", v["start_date"]
    assert v["end_date"].verdict == "match", v["end_date"]


def test_acep_4037_range_reads_month_first():
    row, source, page = _load("acep_4037")
    v = _verdicts(row, _with_sidebar_event(page), source)
    assert v["start_date"].verdict == "match" and v["end_date"].verdict == "match"


def test_wrong_stored_date_still_goes_red_when_the_event_page_says_otherwise():
    row, source, page = _load("acep_3080")
    page = _with_sidebar_event(page)
    for wrong in ("2027-03-20", "2027-03-03"):       # 03-03 is the SIDEBAR date: it must not rescue a wrong value
        v = _verdicts(dict(row, start_date=wrong, end_date=wrong), page, source)
        assert v["start_date"].verdict == "mismatch", (wrong, v["start_date"])
        assert "2027-03-09" in v["start_date"].page
    # ... and a date that is wrong but sits only in the sidebar is not read as the event's own date at all
    v = _verdicts(dict(row, start_date="2027-03-04", end_date="2027-03-04"), page, source)
    assert v["start_date"].verdict == "mismatch" and "2027-03-04" not in v["start_date"].page


def test_main_content_cuts_related_blocks_but_not_navigation():
    body = "Annual Congress 2027. " + "The meeting takes place on 9 March 2027 in Leeds. " * 8
    assert ar.main_content(body + "Related Events Spring Course 3 April 2027").endswith("Leeds. ")
    assert ar.main_content(body + "You may also like Autumn Course 4 May 2027").endswith("Leeds. ")
    assert ar.main_content(body + "Upcoming events Winter Course 5 June 2027").endswith("Leeds. ")
    # a menu entry with no dates after it is navigation, not a block; neither is a marker in the first 300 characters
    nav = body + "Upcoming events | News | Contact us | About"
    assert ar.main_content(nav) == nav
    menu = body + "Related Events Contact Us ESP Website Log In Congress Welcome Address Committees & Organiser " * 3
    assert ar.main_content(menu) == menu                       # a menu entry (ESP 64 shape): no date follows it, nothing to cut
    early = "Related Events " + body
    assert ar.main_content(early) == early
    assert ar.main_content("") == ""


def test_numeric_convention_is_read_from_the_page():
    assert ar.numeric_convention("4/22/2029 and 3/9/2027") == "mdy"
    assert ar.numeric_convention("22/4/2029 and 3/9/2027") == "dmy"
    assert ar.numeric_convention("3/9/2027") is None
    assert ar.numeric_convention("4/22/2029 and 22/4/2029") is None
    d_us, _ = ar.extract_dates("3/9/2027", "mdy")
    assert d_us == {D(2027, 3, 9)}
    d_uk, _ = ar.extract_dates("3/9/2027", "dmy")
    assert d_uk == {D(2027, 9, 3)}
    d_none, _ = ar.extract_dates("3/9/2027")                 # unchanged default: day first
    assert d_none == {D(2027, 9, 3)}


def test_a_list_of_session_dates_is_not_a_range():
    dates, ranges = ar.extract_dates("The next sessions take place 3 February and 28 April 2027.")
    assert D(2027, 4, 28) in dates and ranges == []
    dates, ranges = ar.extract_dates("Held 12 & 14 March 2027.")
    assert {D(2027, 3, 12), D(2027, 3, 14)} <= dates and ranges == []
    _, ranges = ar.extract_dates("Held 12 - 14 March 2027 and 28 February - 2 March 2028.")
    assert (D(2027, 3, 12), D(2027, 3, 14)) in ranges and (D(2028, 2, 28), D(2028, 3, 2)) in ranges


def test_advance_he_series_page_end_date_is_not_a_mismatch():
    # "next sessions taking place 3 February and 28 April 2027" was read as a range 3 Feb .. 28 Apr
    row, source, page = _load("advance_he_2292")
    v = _verdicts(row, page, source)
    assert v["end_date"].verdict != "mismatch", v["end_date"]


# ----------------------------------------------------------------------------------- 2. descriptions

@pytest.mark.parametrize("name", ["resus_1537", "advance_he_2281", "advance_he_2292"])
def test_genuine_description_with_no_title_word_is_not_red(name):
    row, source, page = _load(name)
    v = _verdicts(row, page, source, audit_fn=_real_audit)
    assert v["description"].verdict != "mismatch", v["description"]
    assert v["description"].verdict == "match", v["description"]       # every content word is on the event's page


def test_audit_title_word_overlap_alone_is_unverifiable_not_mismatch():
    class FV:
        status = "SUSPECT"
        reason = "Description shares no distinctive token with event title (tokens sought: ['board'])"
        db_value, page_evidence = "x", None
    assert ar.map_audit("description", FV).verdict == "unverifiable"

    class Leak(FV):
        reason = "Contains nav-leak phrases"
    assert ar.map_audit("description", Leak).verdict == "mismatch"


def test_description_about_something_else_still_goes_red():
    row, source, page = _load("resus_1537")
    wrong = ("Join our gala dinner and awards ceremony celebrating pharmaceutical sponsors with wine tasting, orchestral "
             "performances, networking receptions and golf tournament prizes for every attendee.")
    v = _verdicts(dict(row, description=wrong), page, source, audit_fn=_real_audit)
    assert v["description"].verdict == "mismatch", v["description"]
    # a nav-leak description is still red through the audit, whatever the page says
    leak = "Login to register now. Menu: courses, shop, cookie policy and contact details for the resuscitation council."
    v = _verdicts(dict(row, description=leak), page, source, audit_fn=_real_audit)
    assert v["description"].verdict == "mismatch"


def test_thin_page_never_turns_a_description_red():
    row, source, page = _load("resus_1537")
    wrong = ("Join our gala dinner and awards ceremony celebrating pharmaceutical sponsors with wine tasting, orchestral "
             "performances, networking receptions and golf tournament prizes for every attendee.")
    r = ar.check_description(dict(row, description=wrong), ar._norm(page[:900]), page[:900])
    assert r.verdict == "unverifiable"
