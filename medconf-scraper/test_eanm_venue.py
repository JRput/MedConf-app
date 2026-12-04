"""EANM: place carried by the calendar excerpt (UX Brief A 4.4, 2026-12-04).

The Stec API excerpt holds the place: "Vienna" (ESMIT onsite courses), "Val d'Isere (France)",
and "<venue> <street> <postcode> <city> <country>" (Leipzig). Records are real API output.
"""
import json
from pathlib import Path

import pytest

from extractors.eanm import EanmExtractor as E

REC = json.loads((Path(__file__).parent / "test_fixtures" / "eanm_venue_2026-12-04.json").read_text())


def test_fixture_events_get_a_city():
    assert len(REC) >= 8
    for r in REC:
        loc = E._location(r["title"], r["excerpt_raw"], "")
        assert loc.get("city"), r["title"]


def test_leipzig_record():
    r = next(x for x in REC if "Trinational" in x["title"])
    assert E._location(r["title"], r["excerpt_raw"], "") == {
        "city": "Leipzig", "region": "Germany", "venue_name": "Congress Center Leipzig"}


def test_country_in_brackets():
    assert E._excerpt_place("Val d’Isère (France)") == {"city": "Val d’Isère", "region": "France"}


@pytest.mark.parametrize("ex", [
    "", "Online", "Teams meeting", "Germany", "Coming soon", "To be announced",
    "See website for details of the programme and venue", "https://x.org/venue", "Berlin, Germany",
    "Hybrid event: Zoom", "Royal Society of Medicine London United Kingdom",
])
def test_not_a_place(ex):
    assert E._excerpt_place(ex) == {}


def test_comma_form_unchanged():
    assert E._location("t", "Novotel Al Barsha, Dubai", "") == {"city": "Dubai", "venue_name": "Novotel Al Barsha"}


@pytest.mark.parametrize("ex", ["Postponed", "Cancelled", "Sold Out", "Save the date", "Annual Meeting"])
def test_bare_excerpt_must_be_a_gazetteer_place(ex):
    assert E._excerpt_place(ex) == {}


@pytest.mark.parametrize("ex,city", [("Vienna", "Vienna"), ("Barcelona", "Barcelona"), ("Newcastle upon Tyne", "Newcastle upon Tyne")])
def test_bare_gazetteer_city_is_kept(ex, city):
    assert E._excerpt_place(ex) == {"city": city}
