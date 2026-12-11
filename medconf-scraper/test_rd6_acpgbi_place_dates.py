"""RD6 (N2): ACPGBI's organiser hop. "Venue: Palau de Congressos, Valencia" gave city "Palau de Congressos" and country
"Valencia"; a deadline / early-bird / registration date near the title could be taken as the event date."""
import pytest

import data_contract as dc
from extractors.acpgbi import _organiser_facts, _place_from_label
from test_rd5_acpgbi_third_party import TITLE

HEAD = ("<html><head><title>Gastro 2027</title></head><body>"
        "<h2>4th International Conference on Advances in Gastroenterology and Hepatology</h2>")


def page(*lines):
    return HEAD + "".join(f"<div>{x}</div>" for x in lines) + "</body></html>"


def test_rd6_n2_venue_line_sets_venue_and_known_city_never_venue_as_city():
    f = _organiser_facts(page("17-18 June 2027", "Venue: Palau de Congressos, Valencia"), TITLE)
    assert f["city"] == "Valencia" and f["venue_name"] == "Palau de Congressos" and "country" not in f


def test_rd6_n2_venue_line_without_a_known_city_sets_no_place():
    f = _organiser_facts(page("17-18 June 2027", "Venue: Palau de Congressos"), TITLE)
    assert f["start_date"] == "2027-06-17" and "city" not in f and "venue_name" not in f and "country" not in f
    assert _place_from_label("Venue", "Palau de Congressos, Somewhere Unknown") is None


def test_rd6_n2_country_only_when_a_real_country_that_fits_the_city():
    assert _place_from_label("Location", "Valencia, Spain") == (None, "Valencia", "Spain")
    assert _place_from_label("Location", "Palau de Congressos, Valencia") == ("Palau de Congressos", "Valencia", None)
    assert _place_from_label("Location", "London, Belgium") is None              # the ISUOG class: contradiction, no place
    assert _place_from_label("Where", "Valencia, Narnia") == (None, "Valencia", None)             # not a country: not stored
    assert _place_from_label("City", "Valencia") == (None, "Valencia", None)
    assert _place_from_label("Location", "Palau de Congressos") is None          # not a known city


def test_rd6_n2_the_old_bug_through_check_conference():
    """what the reviewer saw: the hop's output judged by the contract no longer carries a venue as city / a city as country"""
    f = _organiser_facts(page("17-18 June 2027", "Venue: Palau de Congressos, Valencia"), TITLE)
    v = dc.check_conference({"city": f["city"], "venue_name": f["venue_name"]},
                            {"id": 1, "source_id": 37, "conference_name": TITLE, "city": "Dubai", "country": None},
                            dc.ContractContext(37, "scraper", corpus=[]))
    assert v.row.get("city") != "Palau de Congressos" and v.row.get("country") != "Valencia"


@pytest.mark.parametrize("noise", [
    "Abstract submission deadline: 15 March 2027",
    "Early-bird registration until 1 May 2027",
    "Registration closes 30 May 2027",
    "Booking: 2 - 3 April 2027",
])
def test_rd6_n2_deadline_and_booking_dates_are_not_the_event_date(noise):
    f = _organiser_facts(page(noise, "17-18 June 2027", "Location: Valencia, Spain"), TITLE)
    assert (f["start_date"], f["end_date"]) == ("2027-06-17", "2027-06-18")


def test_rd6_n2_a_label_line_above_a_deadline_date_counts():
    f = _organiser_facts(page("Abstract deadline", "15 March 2027", "17-18 June 2027", "Location: Valencia, Spain"), TITLE)
    assert (f["start_date"], f["end_date"]) == ("2027-06-17", "2027-06-18")


def test_rd6_n2_only_a_deadline_date_means_no_event_date():
    f = _organiser_facts(page("Early bird registration ends 1 May 2027", "Location: Valencia, Spain"), TITLE)
    assert "start_date" not in f and f["city"] == "Valencia"
