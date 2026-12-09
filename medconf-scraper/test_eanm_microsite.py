"""EANM'27 congress microsite: 'will take place from <dates>, at the <venue> in <city>, <country>.'

Fixture = congress.eanm.org EANM'27 page saved 2026-12-09 (test_fixtures/brief_f_fw3/eanm27_microsite.html). The old
regex only knew 'take place in <City> (<Country>)' so the congress row had no venue/city."""
from pathlib import Path

from extractors import eanm
from extractors.eanm import EanmExtractor as E

FIX = Path(__file__).parent / "test_fixtures" / "brief_f_fw3" / "eanm27_microsite.html"
URL = "https://www.eanm.org/congresses-events/eanm27/"          # any eanm.org sub-host / path other than the excluded ones


def _ext(monkeypatch, html):
    ext = object.__new__(E)
    monkeypatch.setattr(E, "_page", lambda self, url: html)
    return ext


def test_fixture_wording_gives_venue_and_city(monkeypatch):
    out = _ext(monkeypatch, FIX.read_text())._microsite_location("https://congress.eanm.org/eanm27")
    assert out == {"city": "Hamburg", "region": "Germany", "venue_name": "Congress Center Hamburg"}


def test_text_helper_on_fixture():
    out = E._location_from_microsite_text(eanm._flat(eanm._strip_html(FIX.read_text())))
    assert out["city"] == "Hamburg" and out["venue_name"] == "Congress Center Hamburg"


def test_old_wording_still_read():
    assert E._location_from_microsite_text("It will take place in Vienna (Austria) on 5 May 2027.") == {
        "city": "Vienna", "region": "Austria"}


def test_city_must_be_a_gazetteer_place():
    assert E._location_from_microsite_text("The meeting will take place at the Home Office in Narnia, Germany.") == {}
    assert E._location_from_microsite_text("Reading Mask. Reading Line. will take place in Reading Mask.") == {}


def test_no_wording_no_city_even_if_menus_name_places():
    page = "<nav><a>Hamburg</a><a>Reading Line</a><a>London office</a></nav><footer>Brussels, Belgium</footer><p>Welcome.</p>"
    assert E._location_from_microsite_text(eanm._flat(eanm._strip_html(page))) == {}


def test_other_hosts_are_not_read(monkeypatch):
    ext = _ext(monkeypatch, FIX.read_text())
    assert ext._microsite_location("https://esmit.eanm.org/x") == {}
    assert ext._microsite_location("https://example.org/eanm27") == {}


def test_city_only_sentence_has_no_venue():
    assert E._location_from_microsite_text("The course will take place from May 5 to 7, 2027 in Hamburg, Germany.") == {
        "city": "Hamburg", "region": "Germany"}
