"""ACEP: city from the organiser's dated course list (UX Brief A 4.4, 2026-12-04).

ACEP's calendar prints only a state. Hospital Procedures Consultants (14 of the 23 no-city rows)
publish "March 13-14, 2027 / Phoenix, AZ" on their registration page. The city is taken only
when the line opens with the event's own start date AND the state is the event's own state.
"""
from pathlib import Path

import pytest

from extractors import acep
from extractors.acep import AcepExtractor, _find_dated_location, _flatten

FIX = Path(__file__).parent / "test_fixtures"
PAGE = _flatten((FIX / "acep_venue_2026-12-04_hpc_registration.html").read_text())


@pytest.mark.parametrize("start,region,city", [
    ("2027-03-13", "Arizona", "Phoenix"),
    ("2027-01-23", "Florida", "Orlando"),
    ("2027-10-16", "Louisiana", "New Orleans"),
    ("2027-07-10", "Utah", "Salt Lake City"),
    ("2027-06-12", "District of Columbia", "Washington"),
])
def test_dated_city(start, region, city):
    assert _find_dated_location(PAGE, start, region) == {"city": city}


@pytest.mark.parametrize("start,region", [
    ("2027-03-13", "Illinois"),     # right date, wrong state
    ("2027-03-14", "Arizona"),      # a date the page does not list as a start
    ("2028-03-13", "Arizona"),      # wrong year
    (None, "Arizona"), ("2027-03-13", None), ("2027-03-13", "Other"),
])
def test_fail_closed(start, region):
    assert _find_dated_location(PAGE, start, region) == {}


def test_undated_city_list_never_matches():
    assert _find_dated_location("We have visited Phoenix, AZ and Orlando, FL", "2027-03-13", "Arizona") == {}


def test_two_cities_same_date_is_ambiguous():
    t = "March 13-14, 2027 Phoenix, AZ ... March 13-14, 2027 Tucson, AZ"
    assert _find_dated_location(t, "2027-03-13", "Arizona") == {}


def test_organiser_hop(monkeypatch):
    home = '<a href="/course-registration/">Register</a><a href="https://other.org/x">x</a>'
    reg = (FIX / "acep_venue_2026-12-04_hpc_registration.html").read_text()
    calls = []

    def fake_get(url, timeout=25.0):
        calls.append(url)
        return url, reg if "course-registration" in url else home

    import robots_gate
    monkeypatch.setattr(acep, "_get", fake_get)
    monkeypatch.setattr(robots_gate, "allowed", lambda u: True)
    monkeypatch.setattr(robots_gate, "pace", lambda u: None)
    monkeypatch.setattr("time.sleep", lambda s: None)
    res = {"start_date": "2027-03-13", "region": "Arizona"}
    AcepExtractor.__new__(AcepExtractor)._dated_city_from_organiser(res, "https://hospitalprocedures.org/", home, "Arizona")
    assert res["city"] == "Phoenix"
    assert calls == ["https://hospitalprocedures.org/course-registration/"]   # same host only


def test_organiser_hop_respects_robots(monkeypatch):
    import robots_gate
    monkeypatch.setattr(acep, "_get", lambda *a, **k: pytest.fail("fetched a disallowed page"))
    monkeypatch.setattr(robots_gate, "allowed", lambda u: False)
    res = {"start_date": "2027-03-13", "region": "Arizona"}
    AcepExtractor.__new__(AcepExtractor)._dated_city_from_organiser(
        res, "https://hospitalprocedures.org/", '<a href="/course-registration/">r</a>', "Arizona")
    assert "city" not in res


# ---------------------------------------------------------------- FV4: every fetch is robots-gated and size-capped
def test_every_get_is_gated_and_counted(monkeypatch):
    import robots_gate
    monkeypatch.setattr(acep, "_CACHE", {})
    monkeypatch.setattr(acep, "_REFUSED", [])
    monkeypatch.setattr(robots_gate, "allowed", lambda u: "/private" not in u)
    paced = []
    monkeypatch.setattr(robots_gate, "pace", lambda u: paced.append(u))
    monkeypatch.setattr(acep, "_get_uncached", lambda u, t=25.0: (u, "<html>ok</html>"))
    assert acep._get("https://org.test/travel") == ("https://org.test/travel", "<html>ok</html>")
    assert acep._get("https://org.test/private/x") == ("https://org.test/private/x", "")
    assert paced == ["https://org.test/travel"]
    assert acep.refused_count() == 1


def test_body_is_capped(monkeypatch):
    import httpx
    big = b"a" * (acep._MAX_BODY + 500_000)
    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, content=big, headers={"content-type": "text/html"})), **kw))
    _, body = acep._get_uncached("https://org.test/big")
    assert len(body) == acep._MAX_BODY
