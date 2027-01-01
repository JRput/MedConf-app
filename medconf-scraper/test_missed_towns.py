"""Towns that stood only on the event's own page (1 January 2027: seven events without a pin on the Atlas)."""
import os

for k, v in {"SUPABASE_URL": "https://probe.invalid", "SUPABASE_KEY": "x", "KIMI_API_KEY": "x"}.items():
    os.environ.setdefault(k, v)

import pytest

from extractors import event_site
from extractors.approved_societies import ITSExtractor
from extractors.uk_list_3 import SRTExtractor
from extractors.world_list_2 import ASNRExtractor
from extractors.world_list_4 import ACEMExtractor
from extractors.world_list_7 import ASNCExtractor

BIR = "https://www.mybir.org.uk/l/s/community-event?id=x"


@pytest.fixture
def site(monkeypatch):
    pages = {}
    monkeypatch.setattr(event_site, "get", lambda url, browser=None: pages.get(url))
    monkeypatch.setattr(event_site, "shown", lambda url, page, selector, **agent: pages.get(url) or "")
    return pages


def _srt(site, overview):
    site[BIR] = overview
    r, out = SRTExtractor({"id": 325}), {}
    r.read({"title": "SPECT-CT Symposium 2027", "start_date": "2027-01-29", "by": "British Institute of Radiology", "book": BIR, "about": "x"}, "", "u", out)
    return out


def test_bir_meeting_takes_its_place_from_the_birs_page(site):
    out = _srt(site, "<p>Date: Friday 29 January 2027</p><p>Venue: Holland House Hotel &amp; Spa, Cardiff</p>")
    assert (out["venue_name"], out["city"], out["region"], out["event_format"]) == ("Holland House Hotel & Spa", "Cardiff", "United Kingdom", "in_person")


@pytest.mark.parametrize("page", ["", "<p>Date: Friday 29 January 2027</p><p>Venue: TBC</p>", "<p>Date: Friday 29 January 2027</p><p>Venue: Online</p>",
                                  "<p>Date: Friday 30 January 2026</p><p>Venue: NCVO, London</p>"])
def test_bir_page_without_a_place_or_about_another_year_gives_none(site, page):
    assert not {"city", "venue_name", "event_format"} & set(_srt(site, page))


@pytest.mark.parametrize("book", ["http://169.254.169.254/www.mybir.org.uk/", "https://www.mybir.org.uk.example.com/l/s/x", "https://www.mybir.org.uk@example.com/", "http://www.mybir.org.uk/l/s/x"])
def test_only_the_birs_own_site_is_opened(monkeypatch, book):
    monkeypatch.setattr(event_site, "shown", lambda *a, **k: pytest.fail("opened"))
    SRTExtractor({"id": 325}).read({"title": "x", "start_date": "2027-01-29", "by": "British Institute of Radiology", "book": book, "about": "x"}, "", "u", {})


def _its(site, page):
    site[ITSExtractor.SLEEP] = page
    r, out = ITSExtractor({"id": 297}), {}
    r.read({"title": "10th Clinical Update Sleep: International Conference 2027", "start_date": "2027-04-30", "at": "Royal College of Physicians", "own": False, "site": ""}, "", "u", out)
    return out


def test_sleep_conference_town_only_when_the_sleep_society_names_it_for_that_day(site):
    said = "<p>Date: Friday {} April 2027</p><p>Venue: Royal College of Physicians, London</p>"
    assert _its(site, said.format(30))["city"] == "London"
    for page in (said.format(23), "", "<p>Date: Friday 30 April 2027</p><p>Venue: TBC</p>"):
        out = _its(site, page)
        assert out["venue_name"] == "Royal College of Physicians" and "city" not in out


@pytest.mark.parametrize("cls,sid,title,start,url,text,venue,city", [
    (ASNRExtractor, 412, "ASNR 2029 Annual Meeting", "2029-05-19", "https://www.asnr.org/events/asnr-2029-annual-meeting/", "May 19 - 23 2029", "Caesars Palace", "Las Vegas"),
    (ACEMExtractor, 477, "ACEM Annual Scientific Meeting 2027", "2027-11-07", ACEMExtractor.LIB + "42nd-annual-scientific-meeting-2027/", "7 November 2027, 101 Hobson Street, Auckland", "New Zealand Convention Centre", "Auckland"),
])
def test_places_from_the_events_own_page(site, cls, sid, title, start, url, text, venue, city):
    shell = {"title": title, "start_date": start, "hall": "", "city": "", "country": ""}
    site[url] = f"<p>{text}</p>"
    out = {}
    cls({"id": sid}).read(shell, "", "u", out)
    assert (out["venue_name"], out["city"]) == (venue, city)
    site[url] = "<p>7 November 2031</p>"                       # the page has moved on to another edition
    out = {}
    cls({"id": sid}).read(shell, "", "u", out)
    assert "city" not in out and "venue_name" not in out


def test_asnc_workshop_place_only_while_its_page_says_so(site):
    r = ASNCExtractor({"id": 612})
    k = next(i for i, e in enumerate(r.EVENTS) if "Hands-On" in e.title)
    shell = {"title": "x", "start_date": "2027-03-20", "ev": k}
    site[r.EVENTS[k].where] = "<p>Location Address American Society of Nuclear Cardiology Headquarters, 10300 Eaton Place Fairfax, Virginia 2027</p>"
    out = {}
    r.read(shell, "<p>list</p>", "u", out)
    assert (out["venue_name"], out["venue_address"], out["city"]) == ("American Society of Nuclear Cardiology Headquarters", "10300 Eaton Place", "Fairfax")
    site[r.EVENTS[k].where] = "<p>Location to be announced 2027</p>"
    out = {}
    r.read(shell, "<p>list</p>", "u", out)
    assert "city" not in out and "venue_name" not in out
