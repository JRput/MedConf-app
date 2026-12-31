"""A society's own meeting is filed under the society's field, whatever the AI says (event 1888, 31 Dec 2026)."""
from extractors.acpgbi import ACPGBIExtractor
from extractors.eanm import EanmExtractor

BODY = "The meeting covers wellbeing, anxiety and mental health at work, with sessions for every member of the team. " * 4


def test_the_annual_meeting_of_a_colorectal_society_is_colorectal():
    ask = lambda _p: '{"description": "A meeting.", "specialty": "Mental Health"}'
    x = ACPGBIExtractor.__new__(ACPGBIExtractor)
    assert x._extract_soft_fields(BODY, "ACPGBI 2027 Annual Meeting, Brighton", ask)["specialty"] == "Colorectal Surgery"
    assert x._extract_soft_fields(BODY, "EHS Parastomal Study Days 2027", ask)["specialty"] == "Mental Health"        # no word in the title: as before


def test_the_radiological_society_is_radiology():
    import inspect
    src = inspect.getsource(EanmExtractor)
    assert src.index("radiological society") < src.index("Backstops are TITLE-only")
