"""RCGP engage "Primary venue" block (UX Brief A 4.4, 2026-12-04).

The portal renders the block as label / venue name / address line in separate elements.
textContent glued them ("ZoomZoom", "...VenueNew Road"), so online Zoom courses kept
event_format in_person and the East Malling address never gave a city. innerText keeps the
lines. Fixtures are reduced copies of the live block structure (no third-party keys).
"""
from pathlib import Path

import pytest

from extractors.rcgp import RCGPExtractor

FIX = Path(__file__).parent / "test_fixtures"


def _ext():
    return RCGPExtractor.__new__(RCGPExtractor)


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


def _run(pw_page, name):
    pw_page.set_content((FIX / name).read_text())
    return _ext()._extract_primary_venue(pw_page)


def test_zoom_block_is_online(pw_page):
    r = _run(pw_page, "rcgp_venue_2026-12-04_zoom.html")
    assert r["event_format"] == "online" and r["venue_name"] is None and r["city"] is None


def test_address_line_gives_city(pw_page):
    r = _run(pw_page, "rcgp_venue_2026-12-04_orchard.html")
    assert r == {"event_format": "in_person", "venue_name": "The Orchard Events Venue",
                 "city": "East Malling", "region": None}


def test_college_only_has_no_city(pw_page):
    r = _run(pw_page, "rcgp_venue_2026-12-04_college.html")
    # the college's name with no address is the organiser, not a place (2026-12-31)
    assert r == {"event_format": "in_person", "venue_name": None, "city": None, "region": None}


def test_empty_block_is_none(pw_page):
    assert _run(pw_page, "rcgp_venue_2026-12-04_empty.html") is None


@pytest.mark.parametrize("text,fmt,venue,city", [
    ("Primary venue\n\nZoom\n\nZoom", "online", None, None),
    ("Primary venue\n\nOnline\n\nZoom", "online", None, None),
    ("Primary venue\n\nArdoe House Hotel, Aberdeen", "in_person", "Ardoe House Hotel", "Aberdeen"),
    ("Primary venue\n\nPortishead Marina, Portishead, Bristol, GB", "in_person", "Portishead Marina", "Bristol"),
    ("Primary venue\n\nHotel X\n\n1 High Street, Leeds, LS1 4AB, GB", "in_person", "Hotel X", "Leeds"),
    ("Primary venue\n\nHall\n\nPark Lane", "in_person", "Hall", None),   # a street, not the town "Lane"
    ("Primary venue\n\nHall\n\n12 high street", "in_person", "Hall", None),
    # RCGP's own building with its postcode is a venue (no town printed -> no city, AKT 1160/4304);
    # the college's name alone is the organiser, not a place (4300)
    ("Primary venue\n\nRoyal College of General Practitioners , NW1 2FB", "in_person",
     "Royal College of General Practitioners", None),
    ("Primary venue\n\nRoyal College of General Practitioners\n\n30 Euston Square, London, NW1 2FB, GB", "in_person",
     "Royal College of General Practitioners", "London"),
    ("Primary venue\n\nRoyal College of General Practitioners", "in_person", None, None),
    ("Primary venue\n\nRoyal College of General Practitioners, Leeds", "in_person",
     "Royal College of General Practitioners", "Leeds"),   # an address given: read as usual
])
def test_parse_primary_venue(text, fmt, venue, city):
    r = _ext()._parse_primary_venue(text)
    assert (r["event_format"], r["venue_name"], r["city"]) == (fmt, venue, city)


@pytest.mark.parametrize("text", [None, "", "Primary venue"])
def test_parse_nothing(text):
    assert _ext()._parse_primary_venue(text) is None


@pytest.mark.parametrize("text,fmt,venue,city", [
    ("Primary venue\n\nTeams Valley Conference Centre", "in_person", "Teams Valley Conference Centre", None),
    ("Primary venue\n\nVirtual Reality Suite, Bristol", "in_person", "Virtual Reality Suite", "Bristol"),
    ("Primary venue\n\nArdoe House Hotel, Aberdeen\n\nAlso streamed online", "hybrid", "Ardoe House Hotel", "Aberdeen"),
    ("Primary venue\n\nMicrosoft Teams", "online", None, None),
    ("Primary venue\n\nOnline event", "online", None, None),
    ("Primary venue\n\nDelivered online via Zoom", "online", None, None),
    ("Primary venue\n\nVirtual", "online", None, None),
])
def test_online_check_only_on_delivery_markers(text, fmt, venue, city):
    r = _ext()._parse_primary_venue(text)
    assert (r["event_format"], r["venue_name"], r["city"]) == (fmt, venue, city)


def test_invitation_only_courses_not_listed():
    ex = _ext()
    assert not ex.keep_shell({"title": "RCGP south-west 1-Day AKT SPEX preparation course"})
    assert not ex.keep_shell({"title": "Course", "description_hint": "Attendance is by invitation only."})
    assert not ex.keep_shell({"title": "Genetic Haemochromatosis test event"})
    assert ex.keep_shell({"title": "Point of care testing events in primary care"})
    assert ex.keep_shell({"title": "AKT preparation course", "description_hint": "Book now"})
