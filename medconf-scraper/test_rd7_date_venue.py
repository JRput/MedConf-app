"""RD7 (pre-flight of wave RD, 2026-12-11): BMFMS #3611 would have stored the venue "December 2026". A date is never a place
(owner rule 2026-12-11: notice words and fragments are never venues)."""
import pytest

import location


@pytest.mark.parametrize("value", ["December 2026", "10-12 March 2027", "Monday 1st February 2027", "13 to 15 May 2027",
                                   "Dec 2026", "2027"])
def test_rd7_a_date_is_never_a_venue(value):
    assert location.is_date_only(value)
    assert location.is_notice_value(value)


@pytest.mark.parametrize("value", ["March", "Royal College of Physicians", "ExCeL London", "Hall 2, NEC Birmingham",
                                   "1001 West Buena Vista Drive", "Mary Ward House", "Room 3.05, 2 Tavistock Square",
                                   "Central London - to be confirmed"])
def test_rd7_real_places_are_not_dates(value):
    assert not location.is_date_only(value)


def test_rd7_contract_refuses_a_date_as_new_venue():
    import data_contract as dc
    from test_database_contract import ctx
    old = {"id": 3611, "source_id": 125, "conference_name": "Recognising & Responding to Maternal Deterioration",
           "source_url": "https://example.org/e/3611", "start_date": "2026-12-11", "end_date": "2026-12-13",
           "venue_name": None, "city": None, "event_format": "online"}
    v = dc.check_conference({"venue_name": "December 2026"}, old, ctx(125))
    assert v.row.get("venue_name") in (None,) and "venue_name" not in {k for k, val in v.row.items() if val}
