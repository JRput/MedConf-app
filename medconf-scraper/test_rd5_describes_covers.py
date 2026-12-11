"""RD5 (a): under the data contract's row-1654 rule a 'takes place ...' sentence is not an event kind, but a covers clause
joined to it ("It takes place from 7 - 8pm on Monday and covers what trainees can do ...") still says what the event is."""
import pytest

from description_quality import describes_event

ROW_ENT = {"conference_name": "SFO Webinar: Building a portfolio for a career in ENT", "source_id": 171, "city": None,
           "venue_name": None, "event_type": "workshop"}
TEXT_ENT = ("It takes place from 7 - 8pm on Monday 1st February and covers what medical students and Foundation doctors "
            "can do to prepare for ENT training.")


@pytest.fixture(autouse=True)
def _contract_on(monkeypatch):
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "all")


def test_takes_place_and_covers_describes_the_event():
    assert describes_event(TEXT_ENT, ROW_ENT).ok


@pytest.mark.parametrize("text,row", [
    ("The event takes place from 13 to 15 May 2027 in Edinburgh and is organised by the ESHRE Special Interest Groups "
     "Fertility Preservation and Psychology and Counselling.",
     {"conference_name": "The limits of fertility preservation: dealing with clinical uncertainty", "source_id": 137,
      "city": "Edinburgh", "venue_name": "Surgeons Quarter"}),
    ("The PLS course is held at the ALSG Centre for Training & Development in Manchester.",
     {"conference_name": "Paediatric Life Support (PLS)", "source_id": 24, "city": "Manchester", "venue_name": None}),
    ("The event is hosted at the Cité des Sciences et de l'Industrie in Paris.",
     {"conference_name": "ECIM 2027, 31 March – 3 April 2027, Paris", "source_id": 74, "city": "Paris",
      "venue_name": "Cité des Sciences et de l’Industrie"}),
])
def test_only_when_and_where_still_fails(text, row):
    assert not describes_event(text, row).ok
