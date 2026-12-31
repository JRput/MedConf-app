"""BIA event pages: the place on a "date | venue, city | website" line (Dec 2026: the link was stored as the venue)."""
import pytest

from extractors.bia import BiaExtractor, _place_segment


def _read(title, first, second=""):
    ex = BiaExtractor({"id": 73, "society": "BIA", "source_name": "BIA", "url": BiaExtractor.LISTING_URL})
    html = f"<html><body><h1>{title}</h1><p>{first}</p><p>{second}</p></body></html>"
    out = ex.detail_from_html(html, {"title": title, "url": BiaExtractor.LISTING_URL + "/x?occurrenceID=1"}, lambda p: None)
    return out.get("venue_name"), out.get("city")


@pytest.mark.parametrize("title,first,second,want", [
    ("BIA 29th Annual Scientific Meeting", "11-12 May 2027 | Event website: https://fitwise-bia-spring-2027.eventsairsite.com/",
     "This two-day event will be held at voco Sheffield by IHG and aimed at specialists in infection, public health, antimicrobial pharmacists and trainees.",
     ("voco Sheffield", "Sheffield")),
    ("DECON UK 2027", "17th March 2027, Molineux Stadium, Wolverhampton | https://fitwise-decon-uk-2027.eventsairsite.com/", "",
     ("Molineux Stadium", "Wolverhampton")),
    ("14th Annual Oxford Bone Infection Conference", "8-9 April 2027 | Oxford Examination Schools, Oxford, United Kingdom | https://obic.org.uk/", "",
     ("Oxford Examination Schools", "Oxford")),
    ("OneTogether UK Expert Conference 2027",
     "OneTogether UK Expert Conference 2027 | 10th March 2027, National Conference Centre (NCC), Birmingham | Event Website: https://fitwise-one-together-2027.eventsairsite.com/", "",
     ("National Conference Centre", "Birmingham")),
    ("BIA Autumn Day", "BIA Autumn Day | 12th October 2026 | 8:30am - 4:00pm | Holiday Inn, Birmingham Airport - NEC by IHG", "", ("Holiday Inn", "Birmingham")),
    ("BIA Dilemmas Day 2027", "Registration is open.", "Join us at Millennium Point in Birmingham on Tuesday the 26th of January 2027.", ("Millennium Point", "Birmingham")),
])
def test_place(title, first, second, want):
    assert _read(title, first, second) == want


def test_no_place_on_the_line_gives_nothing():
    assert _place_segment("11-12 May 2027 | Event website: https://x.org/", "T") == ""
    assert _read("Some Day", "11-12 May 2027 | Event website: https://x.org/", "For trainees in microbiology, antimicrobial pharmacists and nurses.") == (None, None)
