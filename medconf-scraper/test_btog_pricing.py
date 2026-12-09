"""Brief F item 3: BTOG fees come from the 'Registration Rates' section only, through the contract's ticket rule.

Fixture: test_fixtures/contract/btog_1628_page.txt (btog.org/25th-btog-annual-conference-2027/, rendered text, saved 2026-12-08).
The old regex stored 12 tiers for row 1628: 3 delegate prices and 9 others (per-day add-on, dinner, industry rates, the
refund administration charge, three hotels, 'the annual conference' 25).
"""
from pathlib import Path

import pytest

from extractors.btog import _extract_pricing, _html_to_lines_text, _registration_slice

TEXT = (Path(__file__).parent / "test_fixtures" / "contract" / "btog_1628_page.txt").read_text()
CONF = {"conference_name": "25th BTOG Annual Conference 2027", "start_date": "2027-03-03", "end_date": "2027-03-05"}


def test_exactly_the_owners_five_ticket_prices():
    """Owner ruling 2026-12-09: £600 full, £330 concession, £330 non-profit / patient group, £220 per day (a day
    registration is a ticket) and £360 +VAT per day industry (non-sponsor)."""
    tiers = _extract_pricing(TEXT, CONF)
    got = sorted((t["price_gbp"], t["tier_label"].split()[0]) for t in tiers)
    assert got == [(220.0, "Per"), (330.0, "Concessionary"), (330.0, "Non-profit"), (360.0, "Non-sponsors"), (600.0, "Full")]
    assert {t["currency"] for t in tiers} == {"GBP"}
    labels = " | ".join(t["tier_label"] for t in tiers)
    assert "Medical Students" in labels                                  # the concessionary row keeps its audience


def test_non_sponsor_industry_ticket_is_read_by_the_extractor():
    """Owner ruling 2026-12-09: the £360 +VAT per day non-sponsor industry rate sits below the sponsor rows of the same
    'Registration Rates' table; the slice must reach it (was: cut at the 'Sponsor industry rate' row)."""
    by = {t["price_gbp"]: t for t in _extract_pricing(TEXT, CONF)}
    assert 360.0 in by and by[360.0]["tier_label"] == "Non-sponsors industry rate"
    assert "£360 +VAT per day" in by[360.0]["evidence_text"]
    assert "Non-sponsors industry rate" in _registration_slice(TEXT)


@pytest.mark.parametrize("price", [85.0, 770.0, 275.0, 25.0, 120.0, 123.0, 105.0, 300.0])
def test_non_ticket_amounts_are_not_stored(price):
    """Owner ruling 2026-12-09: dinner 85, sponsor / agency 770 / 275, refund admin 25, hotels 120 / 123 / 105, scholarship
    300 (the £220 per-day registration and the £360 non-sponsor industry rate are tickets, above)."""
    assert price not in [t["price_gbp"] for t in _extract_pricing(TEXT, CONF)]


def test_no_tier_label_is_a_fragment():
    for t in _extract_pricing(TEXT, CONF):
        assert "minute walk" not in t["tier_label"] and t["tier_label"] != "the annual conference"
        assert "administration" not in t["tier_label"].lower()


def test_slice_is_the_registration_section_only():
    s = _registration_slice(TEXT)
    assert s.startswith("Registration Rates") and "Concessionary" in s
    assert "Cancellation" not in s and "Leonardo" not in s and "Scholarship" not in s
    assert "Sponsor industry rate" in s and "Non-sponsors industry rate" in s   # same table; the fee rules refuse the sponsor rows


def test_page_without_a_registration_section_stores_nothing():
    assert _extract_pricing("Webinar tonight. A charge of £20 applies to guests.\nHotels\n£99 single", CONF) == []


def test_html_route_gives_the_same_tiers():
    """The extractor passes the page HTML: block ends become lines and table cells become tab-separated cells."""
    html = ("<html><body><h2>Registration Rates</h2><table>"
            "<tr><td>Registration Rate</td><td>BTOG 2027 - 3 days</td></tr>"
            "<tr><td>Full rate for Drs with CCT</td><td>&pound;600</td></tr>"
            "<tr><td>Conference Dinner (all)</td><td>&pound;85</td></tr>"
            "<tr><td>Non-profit and patient group rate</td><td>&pound;330</td></tr></table>"
            "<h2>Registration Cancellation Policy</h2><p>minus a &pound;25 administration charge.</p></body></html>")
    assert "\t" in _html_to_lines_text(html)
    got = sorted((t["tier_label"], t["price_gbp"]) for t in _extract_pricing(html, CONF))
    assert got == [("Full rate for Drs with CCT", 600.0), ("Non-profit and patient group rate", 330.0)]


def test_contract_accepts_the_stored_set():
    import fee_rules
    tiers = _extract_pricing(TEXT, CONF)
    assert fee_rules.check_grid(tiers) == []
    for t in tiers:
        ok, code, detail = fee_rules.label_verdict(t["tier_label"], event_years={"2027"})
        assert ok, (t["tier_label"], code, detail)
