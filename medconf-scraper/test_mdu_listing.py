"""MDU 45: courses with no scheduled session are a verified-empty success, not a failure."""
import html as html_lib
import json
import re
from datetime import date, timedelta
from pathlib import Path

from data_contract import session_evidence
from extractors.themdu import MDUExtractor

FIX = Path(__file__).parent / "test_fixtures" / "mdu_search_api_2026-12-04.html"


def _ex():
    return MDUExtractor.__new__(MDUExtractor)


def _results():
    raw = re.search(r'<pre id="api">(.*)</pre>', FIX.read_text(), re.S).group(1)
    return json.loads(html_lib.unescape(raw))["results"]


def test_live_api_all_courses_undated_is_verified_empty():
    results = _results()
    assert len(results) == 8 and all(r["parent"] == "Course" and not r["dates"] for r in results)
    ex = _ex()
    assert ex.shells_from_results(results) is None
    assert "8 courses" in ex.verified_empty


def test_dated_course_still_listed():
    d = date.today() + timedelta(days=20)
    r = dict(_results()[0], dates=f"{d:%d/%m/%Y}")
    ex = _ex()
    shells = ex.shells_from_results([r])
    assert shells and shells[0]["start_date"] == d.isoformat()
    assert ex.verified_empty is None


def test_past_only_dates_verified_empty():
    r = dict(_results()[0], dates=f"{date.today() - timedelta(days=5):%d/%m/%Y}")
    ex = _ex()
    assert ex.shells_from_results([r]) is None and ex.verified_empty


def test_unreadable_dates_or_no_courses_not_called_empty():
    ex = _ex()
    assert ex.shells_from_results([dict(_results()[0], dates="Autumn 2027")]) is None
    assert ex.verified_empty is None
    assert ex.shells_from_results([]) is None and ex.verified_empty is None


def test_missing_dates_key_is_not_verified_empty():
    # finding 11: a renamed/dropped `dates` key must not read as "No dates available"
    results = [{k: v for k, v in r.items() if k != "dates"} for r in _results()]
    ex = _ex()
    assert ex.shells_from_results(results) is None
    assert ex.verified_empty is None


def test_written_out_dates_are_read():
    # 2026-12: the feed moved from 24/11/2026 to "15 Apr 2027", so all 11 courses went unread.
    from extractors.themdu import _parse_date
    assert _parse_date("15 Apr 2027") == _parse_date("15 April 2027") == _parse_date("15/04/2027") == "2027-04-15"
    assert _parse_date("23 Sept 2027") == "2027-09-23"
    assert _parse_date("31 Feb 2027") is _parse_date("Autumn 2027") is _parse_date("5 Foo 2027") is None


def test_written_out_dates_are_listed_next_session_first():
    soon, later = date.today() + timedelta(days=20), date.today() + timedelta(days=200)
    r = dict(_results()[0], dates=f"{later:%-d %b %Y},{soon:%-d %b %Y}")
    ex = _ex()
    assert ex.shells_from_results([r])[0]["start_date"] == soon.isoformat()


def test_in_person_is_the_format_not_the_venue():
    from extractors.themdu import _location_to_format
    assert _location_to_format("In-person") == {"event_format": "in_person", "venue_name": None}
    assert _location_to_format("In-person MDU Services Limited, London")["venue_name"] == "MDU Services Limited, London"
    assert _location_to_format("Virtual") == {"event_format": "online", "venue_name": None}


class _Page:
    def __init__(self, data):
        self.data = data

    def wait_for_selector(self, *a, **k):
        pass

    def wait_for_timeout(self, *a):
        pass

    def evaluate(self, js):
        return self.data


def test_in_person_course_takes_the_address_its_sessions_share():
    day = date.today() + timedelta(days=30)
    addr = "MDU Services Limited, Level 32, One Canada Square, Canary Wharf, London, E14 5GS"

    def detail(*addresses):
        return _ex().extract_detail(_Page({
            "title": "Essential communication skills", "locationText": "In-person",
            "sessions": [{"dateText": f"{day + timedelta(days=i):%-d %B %Y}", "timeText": "09:00 to 15:30",
                          "locationText": f"In-person {a}", "ctaText": "Book now"} for i, a in enumerate(addresses)],
        }), {"booking_url": "x"}, lambda p: None)

    one = detail(addr, addr)
    assert (one["event_format"], one["venue_name"], len(one["sessions"])) == ("in_person", addr, 2)
    # The town in the address is on each session: the data contract keeps a course's city only when its sessions name it.
    assert [s["city"] for s in one["sessions"]] == ["London", "London"]
    assert session_evidence("city", "London", one["sessions"], date.today())
    assert detail(addr, "Leeds")["venue_name"] is None
