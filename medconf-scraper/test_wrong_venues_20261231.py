"""31 Dec 2026: venue names that are not the event's (ESMO "Venue", EURETINA "Copenhagen", SCCM other cards' venues)."""
import json
from pathlib import Path

import location
from tools.repair_wrong_venues_20261231 import is_label_only, is_other_town, plan

ESMO = Path(__file__).parent / "test_fixtures" / "pricing_pilot" / "17"


def _ld(name) -> str:
    ev = {"@context": "https://schema.org", "@type": "Event", "name": "X",
          "location": {"@type": "Place", "name": name,
                       "address": {"@type": "PostalAddress", "addressLocality": "Lugano", "addressCountry": "Switzerland"}}}
    return f'<html><head><script type="application/ld+json">{json.dumps(ev)}</script></head><body></body></html>'


def test_esmo_cms_element_gives_its_value_not_its_label():
    r = location.read_venue(html=(ESMO / "sarc27.html").read_text())
    assert r.venue_name == "Palazzo dei Congressi Lugano" and r.city == "Lugano"
    r = location.read_venue(html=(ESMO / "tat27.html").read_text())
    assert r.venue_name != "Venue"


def test_label_word_is_never_a_venue():
    for n in ("Venue", "Location", "venue:"):
        r = location.read_venue(html=_ld(n))
        assert r is None or r.venue_name is None, n
    assert location.read_venue(html=_ld("Palazzo dei Congressi")).venue_name == "Palazzo dei Congressi"
    el = {"name": "Venue", "type": "rich_text", "value": "<p>Hotel &amp; Spa Lugano</p>"}
    assert location.read_venue(html=_ld(el)).venue_name == "Hotel & Spa Lugano"


def test_repair_rules():
    assert is_label_only("Venue") and is_label_only("Location") and not is_label_only("Venue Cymru")
    assert is_other_town("Copenhagen", "Ljubljana") and is_other_town("Copenhagen", "London")
    assert not is_other_town("Copenhagen", "Copenhagen") and not is_other_town("Bella Center Copenhagen", "Ljubljana")
    assert not is_other_town("Copenhagen", None)
    # real hotels: ASCO/AACR Vail workshop at The Hythe; The Place hotel, Edinburgh
    assert not is_other_town("The Hythe", "Vail") and not is_label_only("The Place")
    assert location._txt("The Place") == "The Place" and location._txt("Place") is None
    base = "https://sccm.org/education-center/conference-calendar#evt-"
    cards = {"a": {"title": "FCCS-University of Hawaii", "location": "Honolulu, HI", "description": "Course."},
             "b": {"title": "Pre-Congress", "location": "San Diego Convention Center", "description": ""}}
    rows = [
        {"id": 1, "source_id": 52, "venue_name": "FCCS-Medsim Simulation Center-Saint Joseph University",
         "city": "Honolulu", "source_url": base + "a"},
        {"id": 2, "source_id": 52, "venue_name": "San Diego Convention Center", "city": "San Diego", "source_url": base + "b"},
        {"id": 3, "source_id": 52, "venue_name": "Something", "city": "X", "source_url": base + "gone"},
        {"id": 4, "source_id": 52, "venue_name": "San Diego Convention Center", "city": "San Diego",
         "source_url": "https://sccm.org/annual-congress/critical-care-conference"},
        {"id": 5, "source_id": 17, "venue_name": "Venue", "city": "Lugano", "source_url": "u"},
        {"id": 6, "source_id": 86, "venue_name": "Copenhagen", "city": "London", "source_url": "v"},
        {"id": 7, "source_id": 86, "venue_name": "Bella Center Copenhagen", "city": "Copenhagen", "source_url": "w"},
        # card gone from the calendar (rule D)
        {"id": 8, "source_id": 52, "venue_name": "FCCS-Medsim Simulation Center-Saint Joseph University",
         "city": "Wilkes-Barre", "source_url": base + "gone2"},
        {"id": 9, "source_id": 52, "venue_name": "San Diego Convention Center", "city": "San Diego",
         "source_url": base + "gone3"},
        {"id": 10, "source_id": 52, "venue_name": "San Diego Convention Center", "city": "Danville",
         "source_url": base + "gone4"},
    ]
    got = {r["id"]: r["_rule"] for r in plan(rows, cards)}
    d = "D SCCM card gone, venue from another town's event"
    assert got == {1: "C not on its own SCCM card", 5: "A label only", 6: "B another town", 8: d, 10: d}
    assert {r["id"] for r in plan(rows, None)} == {5, 6}         # calendar unreadable: SCCM rule skipped
