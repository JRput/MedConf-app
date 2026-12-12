"""OB-T2 (owner 2026-12-12): a BSH row whose own page links an external booking page takes its fee from that page."""
from pathlib import Path

from extractors import b_s_h

FX = Path(__file__).parent / "fixtures"
BSH = (FX / "ob2_bsh_uclh_mpn_medical.html").read_text()
BOOK = (FX / "ob2_uclh_mpn_medical_booking.html").read_text()
TITLE = "UCLH: Challenges in MPN - Medical"
URL = "https://b-s-h.org.uk/education/conference-and-events/events/uclh-challenges-in-mpn-medical"
BOOK_URL = "https://www.uclhcharitycourses.com/courses/uclh-challenges-in-mpn-medical"


class _Page:
    def __init__(self, html):
        self._h = html

    def content(self):
        return self._h


def _run(html, fetch, monkeypatch):
    ex = b_s_h.BSHExtractor({"id": 58, "source_name": "BSH"})
    ex._org_fetch = fetch
    monkeypatch.setattr("robots_gate.allowed", lambda u: True)
    monkeypatch.setattr("robots_gate.pace", lambda u: None)
    monkeypatch.setattr("safe_fetch.check_url_safe", lambda u: (True, ""))
    shell = {"title": TITLE, "booking_url": URL, "caption": "March 5, London"}
    return ex, ex.extract_detail(_Page(html), shell, lambda p: None)


def test_booking_link_found():
    assert b_s_h.booking_link(BSH) == BOOK_URL


def test_booking_page_fee_wins(monkeypatch):
    seen = []
    ex, out = _run(BSH, lambda u: seen.append(u) or BOOK, monkeypatch)
    assert seen == [BOOK_URL]
    assert [(t["tier_label"], t["price_gbp"], t["currency"]) for t in out["pricing_tiers"]] == [("Registration fee", 15.0, "GBP")]
    assert out["organiser_url"] == BOOK_URL
    assert ex.DISCOVERY_ENABLED is True


def test_unreadable_booking_page_takes_no_price(monkeypatch):
    ex, out = _run(BSH, lambda u: None, monkeypatch)
    assert out["pricing_tiers"] == []
    assert ex.DISCOVERY_ENABLED is False          # discovery must not sweep the BSH page's out-of-date GBP 25


def test_booking_page_for_another_event_is_not_used(monkeypatch):
    other = BOOK.replace("MPN - Medical", "ITP - Nursing")
    ex, out = _run(BSH, lambda u: other, monkeypatch)
    assert out["pricing_tiers"] == [] and "organiser_url" not in out and ex.DISCOVERY_ENABLED is True


def test_bare_homepage_is_not_a_booking_page():
    html = BSH.replace(BOOK_URL, "https://bshconferences.co.uk/")
    assert b_s_h.booking_link(html) is None


def test_row_without_external_booking_page_unchanged(monkeypatch):
    html = BSH.replace(BOOK_URL, "/education/conference-and-events/events/other")
    called = []
    ex, out = _run(html, lambda u: called.append(u), monkeypatch)
    assert not called and "organiser_url" not in out
    assert out["pricing_tiers"] == [] and ex.DISCOVERY_ENABLED is True


def test_discovery_flag_resets_per_row(monkeypatch):
    ex, _ = _run(BSH, lambda u: None, monkeypatch)
    assert ex.DISCOVERY_ENABLED is False
    ex._org_fetch = lambda u: BOOK
    ex.extract_detail(_Page(BSH.replace(BOOK_URL, "/x")), {"title": TITLE, "booking_url": URL, "caption": ""}, lambda p: None)
    assert ex.DISCOVERY_ENABLED is True
