"""FOM 34: an empty listing is a verified-empty success, a redesign is still a failure."""
import re
from datetime import date, timedelta
from pathlib import Path

from extractors.fom import FOMExtractor

FIX = Path(__file__).parent / "test_fixtures" / "fom_listing_2026-12-04.html"


def _ex():
    return FOMExtractor.__new__(FOMExtractor)


def _card(title, start, end, slug="x"):
    # Shape documented in fom.py (synthetic: no live card exists while the list is empty).
    return (f'<h2 style="padding-top:10px;"><a href="https://www.fom.ac.uk/event/{slug}">{title}</a></h2>'
            f'<p>blurb</p><strong>Start Date:</strong> {start:%d/%m/%Y} | '
            f'<strong>End Date:</strong> {end:%d/%m/%Y} | <strong>CPD Points:</strong> 4')


def test_live_empty_listing_is_verified_empty():
    html = FIX.read_text()
    assert "Filter Events" in html and "Start Date:" not in html
    ex = _ex()
    assert ex.shells_from_listing_html(html) == []
    assert ex.verified_empty and "no upcoming" in ex.verified_empty


def test_upcoming_card_still_parses():
    d = date.today() + timedelta(days=30)
    ex = _ex()
    shells = ex.shells_from_listing_html("<h1>Events</h1>" + _card("MRO Day", d, d + timedelta(days=1)))
    assert [s["title"] for s in shells] == ["MRO Day"]
    assert shells[0]["start_date"] == d.isoformat()
    assert ex.verified_empty is None


def test_all_lapsed_cards_verified_empty():
    d = date.today() - timedelta(days=30)
    ex = _ex()
    assert ex.shells_from_listing_html(_card("Old", d, d)) == []
    assert "already ended" in ex.verified_empty


def test_unrecognised_page_is_not_called_empty():
    ex = _ex()
    assert ex.shells_from_listing_html("<html><body><h1>Something new</h1></body></html>") == []
    assert ex.verified_empty is None
    # listing template present but event-detail markup we cannot parse -> not empty
    page = "<h1>Events</h1><h2>Filter Events:</h2><div>Start Date: 01/02/2027</div>"
    assert ex.shells_from_listing_html(page) == [] and ex.verified_empty is None
