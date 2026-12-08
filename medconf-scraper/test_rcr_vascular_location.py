"""Brief F item 4: the stored place must come from the event's own page.

ATOM 2027 (RCR portal row 1934, Bristol) was stamped with the College's London address taken from the footer of every portal page;
LINC 2027 / ASPIRE (Vascular Society rows 3319 / 3320 / 3325) got city Liverpool from a site-menu item ("ASM Liverpool 2026").
Fixtures: test_fixtures/contract/atom_1934_page.txt, linc_3319_page.txt (rendered text, saved 2026-12-08).
"""
from pathlib import Path

import pytest

from extractors import vascularsociety
from extractors.rcr import RCREventsPortalExtractor, _own_location
from extractors.vascularsociety import (VascularSocietyExtractor, place_from_lead, strip_site_chrome, trim_venue_phrase)

FIX = Path(__file__).parent / "test_fixtures" / "contract"
ATOM = (FIX / "atom_1934_page.txt").read_text()
LINC = (FIX / "linc_3319_page.txt").read_text()


class FakePage:
    def __init__(self, body):
        self.body = body

    def wait_for_timeout(self, ms):
        pass

    def evaluate(self, js):
        return self.body


def _rcr(body, title="Annual Trainee Oncology Meeting (ATOM) 2027"):
    ex = RCREventsPortalExtractor.__new__(RCREventsPortalExtractor)
    return ex.extract_detail(FakePage(body), {"title": title, "booking_url": "https://my.rcr.ac.uk/event/a2GdO0000005ekn"}, lambda p: None)


# ---------------------------------------------------------------- RCR
def test_atom_gets_its_own_location_not_the_footer_address():
    assert "63 Lincoln" in ATOM                                   # the footer address IS on the page (the old trap)
    out = _rcr(ATOM)
    assert out["venue_name"] == "We The Curious"
    assert out["city"] == "Bristol"
    assert out["region"] == "South West"
    assert out["event_format"] == "in_person"
    assert "Lincoln" not in str(out)
    assert out["start_date"] == "2027-06-10"


def test_event_at_the_college_keeps_the_college_address():
    body = ATOM.replace("We The Curious, 1 Millennium Square, One Millennium Square, Anchor Rd, Bristol BS1 5DB",
                        "The Royal College of Radiologists, 63 Lincoln's Inn Fields, London WC2A 3JW")
    out = _rcr(body)
    assert out["venue_name"] == "Royal College of Radiologists, 63 Lincoln's Inn Fields"
    assert out["city"] == "London"


@pytest.mark.parametrize("line,venue,city", [
    ("Mary Ward House, 5-7 Tavistock Place, London WC1H 9SN", "Mary Ward House", "London"),
    ("Cavendish Venues, Duchess Mews, London", "Cavendish Venues", "London"),
    ("Leonardo Royal Hotel London St Paul's, 10 Godliman St, London EC4V 5AJ", "Leonardo Royal Hotel London St Paul's", "London"),
])
def test_other_london_venues_are_not_the_college(line, venue, city):
    got = _own_location(line)
    assert got["venue_name"] == venue and got["city"] == city
    assert "Lincoln" not in str(got)


@pytest.mark.parametrize("block", ["", "TBC", "Online", "   \n  "])
def test_no_usable_location_line_gives_no_place(block):
    assert _own_location(block) is None


def test_page_without_a_location_line_names_no_venue_and_is_evidence_aware():
    body = ATOM.replace("Location of the event\nWe The Curious, 1 Millennium Square, One Millennium Square, Anchor Rd, Bristol BS1 5DB\n", "")
    out = _rcr(body)
    assert "venue_name" not in out and "city" not in out        # the footer address is no longer a venue
    assert out["_evidence"] == []                               # key present -> scraper.py keeps the stored value


def test_online_event_gets_no_place():
    out = _rcr(ATOM.replace("In person", "Zoom webinar"))
    assert out["event_format"] == "online" and "venue_name" not in out


# ---------------------------------------------------------------- Vascular Society
def test_lead_sentence_names_leipzig():
    assert place_from_lead(LINC) == {"city": "Leipzig", "event_format": "in_person", "region": "Germany"}


@pytest.mark.parametrize("text", [
    "Book online for this event. The course is held online.",
    "Taking place in Atlantis, Narnia.",                       # not a place the gazetteer knows
    "The webinar is held in London on Zoom.",
    "",
])
def test_lead_sentence_is_fail_closed(text):
    assert place_from_lead(text) == {}


def test_junk_venue_phrase_is_trimmed():
    """Row 3318: 'Royal College of Surgeons is now open and details can be found on the SRS website ...'."""
    assert trim_venue_phrase("Royal College of Surgeons is now open and details can be found on the SRS website") == "Royal College of Surgeons"
    assert trim_venue_phrase("Intercity Hotel Zurich Airport") == "Intercity Hotel Zurich Airport"


MENU = ('<nav><ul><li><a href="/annual-meeting/">ASM Liverpool 2026</a></li><li>Useful Information ASM Liverpool 2026</li></ul></nav>')


def _linc_html(with_tab_content=True):
    lead = [l for l in LINC.splitlines() if l.startswith("Provascular") or l.startswith("Organised by")]
    paras = "".join(f"<p>{l}</p>" for l in lead)
    body = (f'<div class="tab-content">{paras}<p>Book online for this event</p>Back to Events</div>' if with_tab_content
            else f"<main>{paras}<p>Book online for this event</p></main>")
    return (f'<html><body><header>{MENU}</header><h1 class="module_article_title">Leipzig Interventional Course (LINC) 2027</h1>'
            f'<p class="module_article_metadata"><strong>26 - 28 Jan 2027</strong></p>'
            f'<p class="module_article_metadata"><strong></strong></p>{body}<footer>Liverpool</footer></body></html>')


@pytest.mark.parametrize("with_tab", [True, False])
def test_linc_extract_detail_takes_leipzig_never_the_menu(monkeypatch, with_tab):
    html = _linc_html(with_tab)
    monkeypatch.setattr(vascularsociety, "fetch_html", lambda *a, **k: html)
    monkeypatch.setattr(vascularsociety, "ext_get", lambda url: None)
    ex = VascularSocietyExtractor.__new__(VascularSocietyExtractor)
    out = ex.extract_detail(None, {"title": "Leipzig Interventional Course (LINC) 2027", "booking_url": "https://www.vascularsociety.org.uk/events/205/linc",
                                   "start_date": "2027-01-26", "event_type": "conference"}, lambda p: None)
    assert out["city"] == "Leipzig" and out["region"] == "Germany"
    assert out["event_format"] == "in_person"
    assert out["_location_authoritative"] is True
    assert "Liverpool" not in str(out)


def test_page_with_no_place_gets_none_even_when_the_menu_has_a_city(monkeypatch):
    html = _linc_html(False).replace("taking place 26–28 January 2027 in Leipzig, Germany", "taking place 26–28 January 2027")
    monkeypatch.setattr(vascularsociety, "fetch_html", lambda *a, **k: html)
    monkeypatch.setattr(vascularsociety, "ext_get", lambda url: None)
    ex = VascularSocietyExtractor.__new__(VascularSocietyExtractor)
    out = ex.extract_detail(None, {"title": "ASPIRE 8", "booking_url": "https://www.vascularsociety.org.uk/events/1/aspire", "start_date": "2027-01-26"}, lambda p: None)
    assert not out.get("city") and not out.get("venue_name") and "_location_authoritative" not in out
    assert "Liverpool" not in str(out)


def test_strip_site_chrome_removes_menus():
    t = strip_site_chrome("<nav>ASM Liverpool 2026</nav><p>body</p><footer>x</footer>")
    assert "Liverpool" not in t and "body" in t
