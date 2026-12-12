"""RD5 (c): ACPGBI 37 lists third-party events; for those the organiser's own page wins on dates and place (row 1969: calendar
11 Dec 2026 Dubai, organiser 17-18 Jun 2027 Valencia). Fail-closed: no match / unreadable / robots refusal keeps the calendar."""
from pathlib import Path

import pytest

import robots_gate
from extractors import acpgbi
from extractors.acpgbi import ACPGBIExtractor, _external_organiser_url, _organiser_facts

FX = Path(__file__).parent / "fixtures"
DETAIL = (FX / "rd5_acpgbi_detail.html").read_text()
DETAIL_OWN = (FX / "rd5_acpgbi_detail_own.html").read_text()
ORG = (FX / "rd5_acpgbi_organiser.html").read_text()
TITLE = "4th International Conference on Advances in Gastroenterology and Hepatology"
ORG_URL = "https://gastroconferences.example.org"


@pytest.fixture(autouse=True)
def _offline_safe_check(monkeypatch):
    """The fixture organiser host is not resolvable offline: treat *.example.org as public, everything else is judged
    by the real check."""
    import safe_fetch
    real = safe_fetch.check_url_safe
    monkeypatch.setattr(safe_fetch, "check_url_safe",
                        lambda u: (True, "") if (u or "").startswith("https://gastroconferences.example.org") else real(u))


@pytest.mark.parametrize("bad", ["http://127.0.0.1/x", "http://localhost/x", "http://10.0.0.5/x",
                                 "http://169.254.169.254/latest", "file:///etc/passwd", "ftp://example.com/x"])
def test_rd5_unsafe_organiser_url_is_never_fetched(monkeypatch, bad):
    fetched = []
    monkeypatch.setattr(acpgbi, "_organiser_fetch", lambda url: fetched.append(url))
    monkeypatch.setattr(acpgbi, "_external_organiser_url", lambda html: bad)
    monkeypatch.setattr(robots_gate, "allowed", lambda u: True)
    monkeypatch.setattr(robots_gate, "pace", lambda u: None)
    ex = ACPGBIExtractor({"id": 37, "source_name": "ACPGBI"})
    result = {"start_date": "2026-12-11"}
    ex._apply_organiser_page(result, "<html></html>", {"title": TITLE}, "https://www.acpgbi.org.uk/events/1/x")
    assert fetched == [] and result == {"start_date": "2026-12-11"}


def _run(monkeypatch, detail, organiser, allowed=True, title=TITLE):
    fetched = []

    def fake_fetch(url, browser=None, loaded_page=None):
        fetched.append(url)
        return detail if "acpgbi" in url else organiser

    monkeypatch.setattr(acpgbi, "fetch_html", fake_fetch)
    monkeypatch.setattr(acpgbi, "_organiser_fetch", lambda url: fake_fetch(url))
    monkeypatch.setattr(robots_gate, "allowed", lambda u: allowed)
    monkeypatch.setattr(robots_gate, "pace", lambda u: None)
    ex = ACPGBIExtractor({"id": 37, "source_name": "ACPGBI"})
    shell = {"title": title, "booking_url": "https://www.acpgbi.org.uk/events/1654/x", "start_date": "2026-12-11"}
    return ex.extract_detail(None, shell, None), fetched


def test_organiser_link_is_found_and_own_host_is_not():
    assert _external_organiser_url(DETAIL) == ORG_URL
    assert _external_organiser_url(DETAIL_OWN) is None


def test_organiser_facts_title_dates_place():
    f = _organiser_facts(ORG, TITLE)
    assert (f["start_date"], f["end_date"], f["city"], f["country"]) == ("2027-06-17", "2027-06-18", "Valencia", "Spain")
    assert _organiser_facts(ORG, "A Completely Different Conference Name") is None


def test_organiser_wins_on_dates_and_place(monkeypatch):
    res, fetched = _run(monkeypatch, DETAIL, ORG)
    assert ORG_URL in fetched
    assert (res["start_date"], res["end_date"]) == ("2027-06-17", "2027-06-18")
    assert res["city"] == "Valencia" and res["country"] == "Spain" and res["venue_name"] is None
    assert res["_location_authoritative"] is True
    assert {"start_date", "end_date", "city"} <= set(res["_evidence"])
    assert res["_evidence_texts"][-1]["url"] == ORG_URL and "17" in res["_evidence_texts"][-1]["text"]


@pytest.mark.parametrize("organiser,allowed,title", [
    (None, True, TITLE),                                   # unreadable
    (ORG, True, "Another Event Entirely On This Calendar"),  # title does not match the organiser page
    (ORG, False, TITLE),                                   # robots refusal
])
def test_calendar_values_kept_when_organiser_cannot_be_used(monkeypatch, organiser, allowed, title):
    res, _ = _run(monkeypatch, DETAIL, organiser, allowed=allowed, title=title)
    assert (res["start_date"], res["end_date"]) == ("2026-12-11", "2026-12-11")
    assert res["city"] == "Dubai" and not res.get("_location_authoritative")


def test_own_host_link_is_never_followed(monkeypatch):
    res, fetched = _run(monkeypatch, DETAIL_OWN, ORG)
    assert all("acpgbi" in u for u in fetched)
    assert res["start_date"] == "2026-12-11"
