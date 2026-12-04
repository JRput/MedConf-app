"""MDU 45: courses with no scheduled session are a verified-empty success, not a failure."""
import html as html_lib
import json
import re
from datetime import date, timedelta
from pathlib import Path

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
