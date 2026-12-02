"""Diabetes UK extractor: diary table, own-host event page, and the terms stop on the dukpc subsite (offline fixtures, 2026-12-02)."""
from datetime import date
from pathlib import Path

from extractors import diabetes_uk as du

FIX = Path(__file__).parent / "test_fixtures"
TODAY = date(2026, 12, 2)


def _read(name):
    return (FIX / name).read_text()


def test_diary_keeps_only_upcoming_diabetes_uk_rows():
    res = du.parse_diary(_read("diabetes_uk_diary_2026-12-02.html"), TODAY)
    assert res["table_found"]
    assert [s["title"] for s in res["shells"]] == ["Diabetes UK Professional Conference 2027"]
    s = res["shells"][0]
    assert (s["start_date"], s["end_date"], s["city_hint"], s["event_format"]) == ("2027-04-20", "2027-04-22", "Liverpool", "in_person")
    assert s["diary_only"] and s["booking_url"].startswith(du.DIARY_URL + "#") and "dukpc" not in s["booking_url"]
    reasons = dict(res["dropped"])
    assert not any("diabetes.org.uk" in r for r in reasons.values())          # nothing own-host was dropped
    assert not any(t.startswith("Diabetes in Pregnancy") for t in reasons)    # past (10 Nov 2026): filtered by date, not listed as dropped


def test_diary_before_the_november_events_lists_third_party_rows_as_dropped():
    res = du.parse_diary(_read("diabetes_uk_diary_2026-12-02.html"), date(2026, 9, 1))
    titles = [s["title"] for s in res["shells"]]
    assert "Diabetes in Pregnancy UK Conference" in titles and "Diabetes UK Professional Conference 2027" in titles
    pregnancy = next(s for s in res["shells"] if s["title"].startswith("Diabetes in Pregnancy"))
    assert pregnancy["booking_url"].endswith("/conferences-and-events/pregnancy-conference") and not pregnancy.get("diary_only")
    assert pregnancy["event_format"] == "online"
    dropped = {t for t, _ in res["dropped"]}
    assert "EASD 62nd Annual Meeting" in dropped and any("PCDO" in t for t in dropped)


def test_date_forms():
    assert du.parse_dates("20 - 22 April 2027") == ("2027-04-20", "2027-04-22")
    assert du.parse_dates("9-10 November 2026") == ("2026-11-09", "2026-11-10")
    assert du.parse_dates("28 September - 2 October 2026") == ("2026-09-28", "2026-10-02")
    assert du.parse_dates("26 November 2026") == ("2026-11-26", None)
    assert du.parse_dates("26 - 22 November 2026") == ("2026-11-26", None)      # the diary's own typo: end before start is dropped
    assert du.parse_dates("TBC") == (None, None)


def test_title_city_split():
    assert du.split_title_city("Diabetes UK Professional Conference 2027, Liverpool") == ("Diabetes UK Professional Conference 2027", "Liverpool")
    assert du.split_title_city("CVRM Professional Care, Olympia London") == ("CVRM Professional Care, Olympia London", None)


def test_event_page_fields():
    info = du.parse_event_page(_read("diabetes_uk_pregnancy_2026-12-02.html"), TODAY)
    assert info["title"] == "Diabetes in Pregnancy UK Conference 2026"
    assert (info["start"], info["end"], info["format"]) == ("2026-11-10", None, "online")
    assert (info["start_time"], info["end_time"]) == ("10:00", "16:00")
    assert info["fee"]["price"] == 36.0 and info["cpd"] == 5.0
    assert info["past"] and info["on_demand"]


def test_flagship_row_is_built_without_any_fetch(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no fetch allowed for the terms-restricted flagship")
    monkeypatch.setattr(du, "fetch_html", boom)
    shell = du.parse_diary(_read("diabetes_uk_diary_2026-12-02.html"), TODAY)["shells"][0]
    out = du.DiabetesUkExtractor({"id": 169}).extract_detail(None, shell, lambda p: None)
    assert out["event_type"] == "conference" and out["is_flagship"] and out["specialty"] == "Diabetes & Endocrinology"
    assert (out["start_date"], out["end_date"], out["city"], out["region"], out["event_format"]) == (
        "2027-04-20", "2027-04-22", "Liverpool", "North West England", "in_person")
    assert out["pricing_tiers"] == [] and "venue_name" not in out
    assert out["booking_url"] == out["organiser_url"] == shell["booking_url"] and "dukpc" not in out["booking_url"]


def test_dukpc_is_never_fetched(monkeypatch):
    calls = []
    monkeypatch.setattr(du, "fetch_html", lambda *a, **k: calls.append(a) or "<html></html>")
    ext = du.DiabetesUkExtractor({"id": 169})
    assert ext._fetch("https://dukpc.diabetes.org.uk/tickets") is None and calls == []
    assert du.DiabetesUkExtractor.DISCOVERY_ENABLED is False


def test_own_page_event_gets_gbp_tier_and_cpd(monkeypatch):
    html = _read("diabetes_uk_pregnancy_2026-12-02.html")
    monkeypatch.setattr(du, "fetch_html", lambda *a, **k: html)
    monkeypatch.setattr(du.robots_gate, "allowed", lambda u: True)
    monkeypatch.setattr(du.robots_gate, "pace", lambda u: None)
    shell = {"title": "Diabetes in Pregnancy UK Conference", "booking_url": du.ROOT + "/for-professionals/get-involved/conferences-and-events/pregnancy-conference",
             "start_date": "2026-11-10", "event_format": "online"}
    out = du.DiabetesUkExtractor({"id": 169}).extract_detail(None, shell, lambda p: None)
    assert out["event_format"] == "online" and out["cpd_points"] == 5.0
    assert out["pricing_tiers"] == []                      # past + on-demand recording: its £36 is not a live fee


def test_empty_diary_with_table_is_verified_empty(monkeypatch):
    html = _read("diabetes_uk_diary_2026-12-02.html")
    monkeypatch.setattr(du.DiabetesUkExtractor, "_fetch", lambda self, url: html)
    monkeypatch.setattr(du, "parse_diary", lambda h, today=None: {"table_found": True, "shells": [], "dropped": []})
    ext = du.DiabetesUkExtractor({"id": 169})
    assert ext.list_shells_override() == [] and ext.verified_empty
