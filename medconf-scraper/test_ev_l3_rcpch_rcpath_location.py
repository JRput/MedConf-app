"""EV-L3 (owner 2026-12-14): online events whose LOCATION FIELD says "Online", and RCPath's external-event Address line.

RCPCH (31): the AAC Training Day pages render the Drupal location field as a bare "Online" item (label "Location"). The
reader treated any text in that field as an address -> in_person (rows 3128/3131/3133; the city "London" came from the
remediator's old bare known-city heuristic reading the site footer "Registered office: 5-11 Theobalds Road London").
RCPath (26): external-event pages carry the place in `.event-panel li` "Address:" (and a banner "To be held in London");
the reader read neither (rows 5984-5987 stored with no format / place).

Fixtures: test_fixtures/ev_l3/ - reduced live copies fetched 2026-12-14, contact e-mails removed.
"""
from pathlib import Path

import pytest

import location
from extractors.rcpath import RCPathExtractor
from extractors.rcpch import LISTING_URL, RCPCHExtractor

FIX = Path(__file__).parent / "test_fixtures" / "ev_l3"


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


def _rcpch(pw_page, name):
    pw_page.set_content((FIX / name).read_text())
    ext = RCPCHExtractor.__new__(RCPCHExtractor)
    fields = ext._read_fields(pw_page)
    return fields, ext._extract_venue(fields.get("location_text"), fields.get("body_text", ""))


def _rcpath(pw_page, name, drop_panel=False):
    html = (FIX / name).read_text()
    if drop_panel:
        html = html.replace('class="event-panel"', 'class="x-removed"')
    pw_page.set_content(html)
    ext = RCPathExtractor.__new__(RCPathExtractor)
    banner = ext._extract_banner(pw_page)
    return ext._extract_venue(pw_page, banner.get("location_hint"))


# ---------------------------------------------------------------- shared vocabulary (location.py)
@pytest.mark.parametrize("text", ["Online", "Location Online", "Location: Online", "Virtual", "Webinar", "Zoom",
                                  "Microsoft Teams", "Online event", "Live stream", "Online via Zoom",
                                  "Virtual event, United Kingdom"])
def test_online_location_values(text):
    assert location.is_online_location(text)


@pytest.mark.parametrize("text", ["", None, "London, Online", "Teams Valley Conference Centre", "Online and in person",
                                  "Hybrid", "Virtual event, United Kingdom Also of Interest",
                                  "Holiday Inn - Bloomsbury Coram Street London WC1N 1HT United Kingdom"])
def test_not_online_location_values(text):
    assert not location.is_online_location(text)


# ---------------------------------------------------------------- RCPCH
def test_rcpch_listing_reads_the_news_events_url():
    assert LISTING_URL == "https://www.rcpch.ac.uk/news-events/events"


def test_rcpch_online_location_field_is_online_no_place(pw_page):
    fields, out = _rcpch(pw_page, "rcpch_aac_online_2026-12-14.html")
    assert fields["location_text"] == "Online"           # the item, never the "Location" label or the footer
    assert out == {"event_format": "online", "venue_name": None, "city": None, "region": None, "country": None}


def test_rcpch_footer_registered_office_never_gives_a_city(pw_page):
    """The page footer carries 'Registered office: 5-11 Theobalds Road London WC1X 8SH'; the location field says Online."""
    html = (FIX / "rcpch_aac_online_2026-12-14.html").read_text()
    assert "Theobalds Road London" in html
    _, out = _rcpch(pw_page, "rcpch_aac_online_2026-12-14.html")
    assert out["city"] is None and out["event_format"] == "online"


def test_rcpch_address_field_still_in_person(pw_page):
    fields, out = _rcpch(pw_page, "rcpch_npda_inperson_2026-12-14.html")
    assert "Coram Street" in fields["location_text"]
    assert out["event_format"] == "in_person" and out["city"] == "London"
    assert out["venue_name"].startswith("Holiday Inn - Bloomsbury")


def test_rcpch_no_location_field_keeps_body_rule():
    ext = RCPCHExtractor.__new__(RCPCHExtractor)
    assert ext._extract_venue(None, "Join us on Zoom for this webinar")["event_format"] == "online"
    assert ext._extract_venue(None, "A day of talks.")["event_format"] is None


# ---------------------------------------------------------------- RCPath
def test_rcpath_virtual_address_is_online(pw_page):
    out = _rcpath(pw_page, "rcpath_baup_virtual_2026-12-14.html")
    assert out["event_format"] == "online" and out["venue_name"] is None and out["city"] is None


def test_rcpath_event_panel_address_gives_venue_and_city(pw_page):
    out = _rcpath(pw_page, "rcpath_topics_infection_2026-12-14.html")
    assert out["event_format"] == "in_person" and out["city"] == "London" and out["region"] == "London"
    assert out["venue_name"].startswith("Cavendish Venues, 44")
    assert "Also of Interest" not in out["venue_name"]


def test_rcpath_banner_hint_city_when_no_address(pw_page):
    out = _rcpath(pw_page, "rcpath_topics_infection_2026-12-14.html", drop_panel=True)
    assert out == {"event_format": "in_person", "venue_name": None, "city": "London", "region": "London"}


def test_rcpath_banner_hint_unknown_place_stays_empty():
    class _P:
        def evaluate(self, js):
            return None if "tab-pane" in js else ""
    ext = RCPathExtractor.__new__(RCPathExtractor)
    assert ext._extract_venue(_P(), "To be held in Ruritania") == {}
    assert ext._extract_venue(_P(), "To be held in Northern Ireland")["region"] == "Northern Ireland"
