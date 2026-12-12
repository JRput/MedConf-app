"""Brief F item 1 (ACEP 59): junk venues, free-text organiser URLs, non-destructive re-reads, organiser name from Sponsor.

Fixtures (saved 2026-12-08 with the default fetcher, robots respected, redacted): test_fixtures/acep_api_2026-12-08.json
(8 rows of the public calendar API, descriptions omitted) and test_fixtures/acep_accelerate_hotel_2026-12-08.html
(the Accelerate hotel page's main block, phone number redacted).
"""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from extractors import acep
from extractors.acep import AcepExtractor, _bad_venue, _find_location, _microsite_venue, _organiser_url, organiser_name_from_sponsor

FIX = Path(__file__).parent / "test_fixtures"
API = json.loads((FIX / "acep_api_2026-12-08.json").read_text())
HOTEL = (FIX / "acep_accelerate_hotel_2026-12-08.html").read_text()
HOTEL_TEXT = acep._flatten(HOTEL)


def _dated():
    d = date.today() + timedelta(days=60)
    return [dict(r, EventStartDate=f"{d}T00:00:00-06:00", EventEndDate=f"{d + timedelta(days=1)}T12:00:00Z") for r in API]


def _row(page_slug):
    return next(r for r in API if r["PageUrl"].endswith(page_slug))


# ---------------------------------------------------------------- venue filter
@pytest.mark.parametrize("v", ["West Buena Vista Drive", "1970 West Broad St.", "Maryland", "OH", "Irving, Texas",
                               "Boston, Massachusetts", "Las Vegas, NV", "Main Street", "Columbus"])
def test_not_a_venue(v):
    assert _bad_venue(v, "Columbus")


@pytest.mark.parametrize("v", ["Disney Coronado Springs Resort", "The Ohio Union. The Blackwell Inn", "Texas MD Anderson Cancer Center",
                               "Spa Boyne Mountain Resort", "Alfaisal University", "McCormick Place Convention Center", "Crowne Plaza"])
def test_real_venues_pass(v):
    assert not _bad_venue(v, "Orlando")


def test_street_is_never_returned_as_venue():
    loc = _find_location(HOTEL_TEXT, "Florida")
    assert loc.get("venue_name") is None            # was "West Buena Vista Drive"
    assert loc["city"] == "Lake Buena Vista"


def test_microsite_venue_is_the_real_name():
    assert _microsite_venue(HOTEL_TEXT) == "Disney's Coronado Springs Resort"


@pytest.mark.parametrize("text,region", [("Meeting in Irving, Texas 2027", "Texas"), ("Held in Boston, Massachusetts", "Massachusetts"),
                                         ("Las Vegas, Nevada", "Nevada")])
def test_city_state_pair_gives_city_only(text, region):
    assert _find_location(text, region).get("venue_name") is None


# ---------------------------------------------------------------- organiser URL
@pytest.mark.parametrize("raw", ["http://OHIO CHAPTER ACEP", "OHIO CHAPTER ACEP", "http://localhost", "https://", "http://a b.org", ""])
def test_free_text_is_not_a_url(raw):
    assert _organiser_url(raw) is None


@pytest.mark.parametrize("raw,out", [
    ("https://hospitalprocedures.org/", "https://hospitalprocedures.org/"),
    ("http://www.ohacep.org/residentsassembly", "http://www.ohacep.org/residentsassembly"),
    ("www.acep.org/lac", "https://www.acep.org/lac"),
    ("/link/561c4fd25bd0483e9de4e7a4cadc2a9f.aspx", "https://www.acep.org/link/561c4fd25bd0483e9de4e7a4cadc2a9f.aspx"),
])
def test_real_urls_kept(raw, out):
    assert _organiser_url(raw) == out


def test_every_fixture_website_is_url_or_none():
    for r in API:
        u = _organiser_url(r["Website"])
        assert u is None or u.startswith(("http://", "https://"))
    assert _organiser_url(_row("basic-emergency-medicine-ultrasound-course")["Website"]) is None


# ---------------------------------------------------------------- organiser name from Sponsor
@pytest.mark.parametrize("sponsor,name", [
    ("Hospital Procedures Consultants", "Hospital Procedures Consultants"),
    ("American College of Emergency Physicians", "American College of Emergency Physicians"),
    ("ACEP", "American College of Emergency Physicians"),
    ("OHIO CHAPTER ACEP", "OHIO CHAPTER ACEP"),
    ("GCEP", "GCEP"),
    ("Dr Jane Smith", None), ("", None), (None, None), ("TBC", None),
])
def test_sponsor_to_organiser_name(sponsor, name):
    assert organiser_name_from_sponsor(sponsor) == name


def test_shell_carries_sponsor_and_detail_emits_organiser_name(monkeypatch):
    ex = AcepExtractor.__new__(AcepExtractor)
    monkeypatch.setattr(ex, "_fetch_api", _dated)
    shells = ex.list_shells_override()
    by_title = {s["title"]: s for s in shells}
    assert by_title["Emergency Procedures One-Day Course 2027"]["sponsor"] == "Hospital Procedures Consultants"


# ---------------------------------------------------------------- extract_detail: Accelerate sub-event
def _extract(monkeypatch, row_slug, pages):
    ex = AcepExtractor.__new__(AcepExtractor)
    ex.browser = None
    monkeypatch.setattr(ex, "_fetch_api", _dated)
    shell = next(s for s in ex.list_shells_override() if s["booking_url"].endswith(row_slug))
    monkeypatch.setattr(acep, "fetch_html", lambda url, **k: "<html><div class='mcEvent-description'><p>x</p></div></html>")

    def fake_get(url, timeout=25.0):
        for key, (final, html) in pages.items():
            if url.endswith(key):
                return final, html
        return url, ""
    monkeypatch.setattr(acep, "_get", fake_get)
    monkeypatch.setattr(acep, "_organiser_fetch", lambda u: fake_get(u)[1])   # OA: organiser hop (redirect-safe fetch)
    return shell, ex.extract_detail(None, shell, lambda p: None)


def test_accelerate_sub_event_gets_the_real_venue(monkeypatch):
    home = '<html><body><h1>ACEP Accelerate 2027</h1><a href="/accelerate/hotel--location">Hotel &amp; Travel</a></body></html>'
    pages = {
        "d14ecda133d8409c80a6ceb20969af01.aspx": ("https://www.acep.org/accelerate/coding", home),
        "/accelerate/hotel--location": ("https://www.acep.org/accelerate/hotel--location", HOTEL),
        "/accelerate/coding": ("https://www.acep.org/accelerate/coding", home),
    }
    shell, out = _extract(monkeypatch, "acep-accelerate-coding-conference", pages)
    assert out["venue_name"] == "Disney's Coronado Springs Resort"       # not "West Buena Vista Drive"
    assert out["city"] == "Lake Buena Vista"
    assert out["organiser_name"] == "American College of Emergency Physicians"
    assert set(out["_evidence"]) == {"venue_name", "city", "event_format", "event_type"}


def test_unreadable_organiser_site_declares_no_evidence(monkeypatch):
    """A 403 organiser page yields no venue; the row is evidence-aware so scraper.py keeps the stored venue (it never nulls)."""
    shell, out = _extract(monkeypatch, "ohio-acep-residents-assembly", {})
    assert "venue_name" not in out and out["city"] == "Columbus"
    assert out["_evidence"] == ["city", "event_format", "event_type"]     # the key exists -> evidence-aware; venue not listed
    assert out["organiser_name"] == "Ohio ACEP"


def test_free_text_website_never_becomes_organiser_url(monkeypatch):
    shell, out = _extract(monkeypatch, "basic-emergency-medicine-ultrasound-course", {})
    assert shell["organiser_url"] is None
    assert out.get("organiser_url") is None
    assert out["booking_url"].startswith("https://www.acep.org/master-calendar/")      # falls back to the ACEP page
    assert out["organiser_name"] == "OHIO CHAPTER ACEP"


def test_extractor_user_agent_unchanged():
    assert acep._HEADERS == {"User-Agent": "Mozilla/5.0 (compatible; MedConf/1.0)"}      # pre-existing; an owner question, not touched here


def test_non_destructive_end_to_end():
    """What scraper.py does with the evidence list: a missing venue never erases a stored one, a found one replaces it."""
    import scraper
    existing = {"venue_name": "Real Hotel", "city": "Columbus"}
    assert scraper._non_destructive_changes(existing, {"venue_name": None, "city": "Columbus"}, evidence={"city"}) == {}
    assert scraper._non_destructive_changes({"venue_name": "West Buena Vista Drive"}, {"venue_name": "Disney's Coronado Springs Resort"},
                                            evidence={"venue_name"}) == {"venue_name": "Disney's Coronado Springs Resort"}
