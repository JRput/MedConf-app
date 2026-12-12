"""OA2: "the organiser's own page wins on dates and place" for third-party listings of ACEP 59, EANM 51, BTS 126, BSGE 61 and
ISUOG 56 (ACPGBI 37 is covered by test_rd5_*/test_rd6_*). Everything offline: fixtures `oa2_*.html`, fetch / robots / SSRF
check patched. Fail-closed cases: unsafe URL, robots refusal, own host, weak identity, past edition, foreign year."""
import datetime as _dt
from pathlib import Path

import pytest

import robots_gate
import safe_fetch
from extractors import acep, bsge, eanm, isuog
from extractors import organiser_page as op
from extractors.acep import AcepExtractor
from extractors.brit_thoracic import BritThoracicExtractor
from extractors.bsge import BsgeExtractor
from extractors.eanm import EanmExtractor
from extractors.isuog import IsuogExtractor

FX = Path(__file__).parent / "fixtures"
EVENT = (FX / "oa2_organiser_event.html").read_text()
PAST = (FX / "oa2_organiser_past.html").read_text()
OTHER_YEAR = (FX / "oa2_organiser_other_year.html").read_text()
WEAK = (FX / "oa2_organiser_weak.html").read_text()
SAMECITY = (FX / "oa2_organiser_samecity.html").read_text()
BSGE_PAGE = (FX / "oa2_bsge_event_page.html").read_text()
BSGE_OWN = (FX / "oa2_bsge_event_own.html").read_text()
TITLE = "Mediterranean Paediatric Emergency Congress 2027"
ORG = "https://congress.example.org/mpec"


class _FrozenDate(_dt.date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 12)


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(op, "date", _FrozenDate)
    real = safe_fetch.check_url_safe
    monkeypatch.setattr(safe_fetch, "check_url_safe",
                        lambda u: (True, "") if (u or "").startswith("https://congress.example.org") else real(u))
    monkeypatch.setattr(robots_gate, "allowed", lambda u: True)
    monkeypatch.setattr(robots_gate, "pace", lambda u: None)


def shell(start="2026-12-11"):
    return {"title": TITLE, "start_date": start, "end_date": start, "start_time": "09:00"}


def result_dubai():
    return {"start_date": "2026-12-11", "end_date": "2026-12-11", "venue_name": "Hotel Burj", "city": "Dubai",
            "region": "Dubai", "event_format": "in_person"}


# ---- shared helper -----------------------------------------------------------------------------------------------
def test_helper_strong_page_wins_on_dates_place_and_rewrites_the_shell():
    res, sh = result_dubai(), shell()
    info = op.apply_organiser_page(res, ORG, TITLE, own_hosts=("society.org",), fetch=lambda u: EVENT, label="T", shell=sh)
    assert info["identity"] == "strong"
    assert (res["start_date"], res["end_date"], res["city"], res["country"]) == ("2027-05-14", "2027-05-15", "Valencia", "Spain")
    assert res["venue_name"] is None and res["_location_authoritative"] is True
    assert {"start_date", "end_date", "city"} <= set(res["_evidence"])
    assert res["_evidence_texts"][-1]["url"] == ORG
    # llm_agent._merge_shell_and_detail reads shell["start_date"] first: the organiser's range must be on the shell too
    assert (sh["start_date"], sh["end_date"]) == ("2027-05-14", "2027-05-15")


def test_helper_same_city_keeps_the_calendars_venue():
    res = {"start_date": "2027-05-14", "end_date": "2027-05-15", "venue_name": "Palau de Congressos", "city": "València"}
    op.apply_organiser_page(res, ORG, TITLE, own_hosts=("society.org",), fetch=lambda u: SAMECITY, label="T")
    assert res["venue_name"] == "Palau de Congressos" and res["city"] == "Valencia"


@pytest.mark.parametrize("page,why", [(PAST, "past"), (OTHER_YEAR, "year"), (WEAK, "identity")])
def test_helper_fails_closed_on_past_edition_foreign_year_and_weak_identity(page, why):
    res = result_dubai()
    before = dict(res)
    title = TITLE if why != "past" else "Mediterranean Paediatric Emergency Congress"
    assert op.apply_organiser_page(res, ORG, title, own_hosts=("society.org",), fetch=lambda u: page, label="T") is None
    assert res == before


def test_helper_weak_page_is_accepted_only_in_lenient_mode():
    res = result_dubai()
    assert op.apply_organiser_page(res, ORG, TITLE, own_hosts=("society.org",), fetch=lambda u: WEAK, label="T", strict=False)
    assert res["city"] == "Valencia"


@pytest.mark.parametrize("bad", ["http://127.0.0.1/x", "http://localhost/x", "http://10.0.0.5/x",
                                 "http://169.254.169.254/latest", "file:///etc/passwd", "ftp://example.com/x"])
def test_helper_never_fetches_an_unsafe_url(bad):
    fetched = []
    res = result_dubai()
    op.apply_organiser_page(res, bad, TITLE, own_hosts=("society.org",), fetch=lambda u: fetched.append(u), label="T")
    assert fetched == [] and res == result_dubai()


def test_helper_robots_refusal_and_own_host(monkeypatch):
    fetched = []
    res = result_dubai()
    monkeypatch.setattr(robots_gate, "allowed", lambda u: False)
    op.apply_organiser_page(res, ORG, TITLE, own_hosts=("society.org",), fetch=lambda u: fetched.append(u) or EVENT, label="T")
    monkeypatch.setattr(robots_gate, "allowed", lambda u: True)
    op.apply_organiser_page(res, "https://www.society.org/e/1", TITLE, own_hosts=("society.org",),
                            fetch=lambda u: fetched.append(u) or EVENT, label="T")
    assert fetched == [] and res == result_dubai()


# ---- ACEP 59 -----------------------------------------------------------------------------------------------------
def test_acep_third_party_organiser_wins_and_acep_run_event_is_untouched(monkeypatch):
    monkeypatch.setattr(acep, "_organiser_fetch", lambda u: EVENT)
    ex = AcepExtractor({"id": 59, "source_name": "ACEP"})
    res, sh = {**result_dubai(), "organiser_url": ORG}, shell()
    sh["organiser_url"] = ORG
    ex._organiser_wins(res, sh)
    assert (res["start_date"], res["city"], res["country"], res["region"]) == ("2027-05-14", "Valencia", "Spain", "Spain")
    assert sh["start_date"] == "2027-05-14"
    own, sh2 = {**result_dubai(), "organiser_url": "https://www.acep.org/accelerate"}, shell()
    ex._organiser_wins(own, sh2)
    assert own == {**result_dubai(), "organiser_url": "https://www.acep.org/accelerate"} and sh2["start_date"] == "2026-12-11"


# ---- EANM 51 -----------------------------------------------------------------------------------------------------
def test_eanm_third_party_wins_but_esmit_and_eanm_hosts_do_not(monkeypatch):
    ex = EanmExtractor({"id": 51, "source_name": "EANM"})
    import extractors.eanm as eanm_mod
    monkeypatch.setattr(eanm_mod, "_organiser_fetch", lambda u: EVENT)
    res, sh = result_dubai(), shell()
    ex._organiser_wins(res, sh, ORG)
    assert (res["start_date"], res["city"], res["region"]) == ("2027-05-14", "Valencia", "Spain")
    esmit = result_dubai()
    ex._organiser_wins(esmit, shell(), "https://esmit.eanm.org/")
    assert esmit == result_dubai()


# ---- BTS 126 -----------------------------------------------------------------------------------------------------
def test_bts_external_row_page_wins_and_static_or_own_rows_do_not():
    res, sh = result_dubai(), {**shell(), "booking_url": ORG, "bts_kind": "external", "third_party": True}
    BritThoracicExtractor._organiser_wins(res, EVENT, sh)
    assert (res["start_date"], res["end_date"], res["city"]) == ("2027-05-14", "2027-05-15", "Valencia")
    assert sh["start_date"] == "2027-05-14"
    own = result_dubai()
    BritThoracicExtractor._organiser_wins(own, EVENT, {**shell(), "booking_url": "https://www.brit-thoracic.org.uk/x/"})
    assert own == result_dubai()
    # a UK organiser city gets the BTS home-nation region
    uk = result_dubai()
    BritThoracicExtractor._organiser_wins(
        uk, EVENT.replace("Valencia, Spain", "Cardiff, United Kingdom"), {**shell(), "booking_url": ORG})
    assert uk["region"] == "Wales"


# ---- BSGE 61 -----------------------------------------------------------------------------------------------------
def test_bsge_website_link_page_wins_and_bsge_own_events_do_not(monkeypatch):
    fetched = []
    monkeypatch.setattr(bsge, "_organiser_fetch", lambda u: fetched.append(u) or EVENT)
    res, sh = result_dubai(), shell()
    BsgeExtractor._organiser_wins(res, BSGE_PAGE, sh)
    assert fetched == [ORG]
    assert (res["start_date"], res["city"], res["country"]) == ("2027-05-14", "Valencia", "Spain")
    own = result_dubai()
    BsgeExtractor._organiser_wins(own, BSGE_OWN, shell())
    assert fetched == [ORG] and own == result_dubai()


# ---- ISUOG 56 ----------------------------------------------------------------------------------------------------
def test_isuog_third_party_registration_page_wins_but_cvent_and_isuog_do_not(monkeypatch):
    fetched = []
    monkeypatch.setattr(isuog, "_organiser_fetch", lambda u: fetched.append(u) or EVENT)
    res, sh = result_dubai(), shell()
    IsuogExtractor._organiser_wins(res, sh, ORG)
    assert (res["start_date"], res["end_date"], res["city"], res["region"]) == ("2027-05-14", "2027-05-15", "Valencia", "Spain")
    own = result_dubai()
    for url in ("https://eur.cvent.me/n8K44v", "https://www.isuog.org/event/x.html"):
        IsuogExtractor._organiser_wins(own, shell(), url)
    assert fetched == [ORG] and own == result_dubai()


# ---- OA security fix (2026-12-12): the organiser hop never follows a redirect unchecked ----------------------------
def test_safe_get_fetches_hop_by_hop_without_auto_redirects(monkeypatch):
    seen = {}

    def fake_validated(url, client=None, **k):
        seen["follow"] = client.follow_redirects
        seen["ua"] = client.headers.get("User-Agent")
        return "rejected", "http://169.254.169.254/latest", b"", "utf-8", 0   # a redirect hop failed the address check
    monkeypatch.setattr(safe_fetch, "fetch_validated", fake_validated)
    assert op.safe_get()("https://organiser.example/event") is None
    from extractors import http_fetch
    assert seen == {"follow": False, "ua": http_fetch.DEFAULT_USER_AGENT}     # same identity as the static fetch


def test_safe_get_returns_the_page_and_records_it_under_the_final_url(monkeypatch):
    monkeypatch.setattr(safe_fetch, "fetch_validated",
                        lambda url, client=None, **k: ("ok", "https://organiser.example/final", EVENT.encode(), "utf-8", 200))
    got = []
    import evidence
    monkeypatch.setattr(evidence, "record_page", lambda u, b: got.append(u))
    assert op.safe_get()("https://organiser.example/event") == EVENT
    assert got == ["https://organiser.example/final"]
