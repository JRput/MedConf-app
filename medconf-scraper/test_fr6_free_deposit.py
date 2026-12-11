"""FR6 (owner review 2026-12-11, Vascular Society #3325 ASPIRE EYC): "The course is free to attend but a deposit will be
required to secure a place. This will be refunded on attendance." -> the visitor sees 'Free (refundable deposit)', not
'no price'. Narrow, per-source: fee_rules accepts the exact parenthetical only on a free ticket label with a 0 amount."""
import re
from pathlib import Path

import pytest

import data_contract as dc
import fee_rules
from evidence import EvidenceText as E
from extractors.vascularsociety import VascularSocietyExtractor

FIXTURE = Path(__file__).parent / "fixtures" / "vascularsociety_aspire_eyc_deposit_2026-12-11.html"
LABEL = "Registration · Free (refundable deposit)"
PAGE_TEXT = (
    "The course is free to attend but a deposit will be required to secure a place. This will be refunded on attendance.\n"
    "Prices\nPlease find a list of refundable deposits for this event below. Fees paid for this event are refundable once "
    "attendance has been confirmed.\nDeposit Refundable deposit\nRegistration - Deposit £50.00\n")
ROW = {"id": 3325, "conference_name": "ASPIRE Early Years Consultant (EYC) Course", "start_date": "2027-03-04",
       "end_date": "2027-03-04", "event_type": "course"}


def _text(html):
    import re
    return re.sub(r"\s+", " ", re.sub(r"(?s)<[^>]+>", " ", html))


def test_label_verdict_accepts_free_deposit_label_at_zero():
    assert fee_rules.label_verdict(LABEL, amount=0)[0]


def test_unknown_amount_is_refused():
    ok, code, _ = fee_rules.label_verdict(LABEL)             # FR6-b M1: no amount = not proven free
    assert not ok and code == fee_rules.FEE_REFUND_ADMIN
    assert fee_rules.deny_reason(LABEL) is not None


def test_sweep_refuses_the_label_at_a_price():
    kept, rej = fee_rules.scan_ticket_amounts("Registration fees\nFree (refundable deposit) £50\n", conf=ROW)
    assert not kept and rej


def test_contradiction_scan_flags_the_label_at_a_price():
    import contradiction_scan as cs
    assert cs.fee_label_denied(LABEL, None, 50.0)
    assert not cs.fee_label_denied(LABEL, None, 0.0)


@pytest.mark.parametrize("label", ["Refundable deposit", "Deposit", "Registration - Deposit", "Refundable deposit £50",
                                   "Free (fully refundable deposit required)"])
def test_bare_deposit_labels_stay_refused(label):
    ok, code, _ = fee_rules.label_verdict(label, amount=0)
    assert not ok and code in (fee_rules.FEE_REFUND_ADMIN, fee_rules.FEE_DEPOSIT)


def test_nonzero_amount_with_the_label_stays_refused():
    ok, code, _ = fee_rules.label_verdict(LABEL, amount=50)
    assert not ok and code == fee_rules.FEE_REFUND_ADMIN


def test_extractor_emits_one_free_tier_when_page_says_free():
    html = FIXTURE.read_text()
    tiers = VascularSocietyExtractor({'id': 117, 'name': 'Vascular Society', 'url': 'https://vascularsociety.org.uk/events'})._extract_pricing(html, _text(html))
    assert [(t["tier_label"], t["price_gbp"], t["currency"]) for t in tiers] == [(LABEL, 0.0, "GBP")]


def test_priced_course_with_a_deposit_is_unchanged():
    html = re.sub(r"free\s+to\s+attend", "open to registrants", FIXTURE.read_text())
    tiers = VascularSocietyExtractor({'id': 117, 'name': 'Vascular Society', 'url': 'https://vascularsociety.org.uk/events'})._extract_pricing(html, _text(html))
    assert [(t["tier_label"], t["price_gbp"]) for t in tiers] == [("Refundable deposit · Registration - Deposit", 50.0)]


def test_tier_passes_the_contract_write_path():
    page = E("https://vascularsociety.org.uk/events/198/aspire-early-years-consultant-eyc-course", "own_page", "page", PAGE_TEXT)
    t = {"tier_label": LABEL, "price_gbp": 0.0, "currency": "GBP"}
    v = dc.check_tiers([t], ROW, dc.ContractContext(117, "tool:test", today="2026-12-11", corpus=[page]))
    assert [k["tier_label"] for k in v.kept] == [LABEL], v.rejected


def test_generic_free_beside_paid_rule_still_refuses_a_plain_free_tier():
    page = E("https://example.org/e", "own_page", "page", "Registration\nFree to attend\nFree £0\nDelegate £100\n")
    tiers = [{"tier_label": "Registration · Free", "price_gbp": 0.0, "currency": "GBP"},
             {"tier_label": "Registration · Delegate", "price_gbp": 100.0, "currency": "GBP"}]
    v = dc.check_tiers(tiers, ROW, dc.ContractContext(117, "tool:test", today="2026-12-11", corpus=[page]))
    assert not any(k["tier_label"] == "Registration · Free" for k in v.kept)


def test_check_tiers_passes_the_amount_to_the_label_rule():
    # FR6 follow-up (data_contract call sites): 'Free (refundable deposit)' is a free ticket only at £0 - a £50 tier under
    # that label is the deposit itself and is refused end to end through check_tiers; the £0 tier is still kept
    text = PAGE_TEXT + f"{LABEL} £50.00\n{LABEL} £0\n"
    page = E("https://vascularsociety.org.uk/events/198/aspire-early-years-consultant-eyc-course", "own_page", "page", text)
    ctx = dc.ContractContext(117, "tool:test", today="2026-12-11", corpus=[page])
    paid = {"tier_label": LABEL, "price_gbp": 50.0, "currency": "GBP"}
    v = dc.check_tiers([paid], ROW, ctx)
    assert v.kept == [] and [code for _t, code, _d in v.rejected] == [fee_rules.FEE_REFUND_ADMIN], v.rejected
    free = {"tier_label": LABEL, "price_gbp": 0.0, "currency": "GBP"}
    v0 = dc.check_tiers([free], ROW, ctx)
    assert [k["tier_label"] for k in v0.kept] == [LABEL], v0.rejected


def test_loose_no_charge_elsewhere_does_not_make_a_paid_course_free():
    html = FIXTURE.read_text()
    html = re.sub(r"free\s+to\s+attend", "open to registrants", html)
    html = html.replace("<h1>", "<p>Parking is available at no charge.</p><h1>")
    tiers = VascularSocietyExtractor({'id': 117, 'name': 'Vascular Society', 'url': 'https://vascularsociety.org.uk/events'})._extract_pricing(html, _text(html))
    assert not any(t["price_gbp"] == 0 for t in tiers)


def test_free_phrase_far_from_the_deposit_table_does_not_count():
    html = FIXTURE.read_text()
    html = re.sub(r"free\s+to\s+attend", "open to registrants", html)
    html = html.replace("<h1>", "<p>Exhibition entry is free of charge.</p>" + "<p>" + "filler words " * 300 + "</p><h1>", 1)
    html = html.replace("<p>The course", "<p>" + "padding " * 400 + "</p><p>The course", 1)
    tiers = VascularSocietyExtractor({'id': 117, 'name': 'Vascular Society', 'url': 'https://vascularsociety.org.uk/events'})._extract_pricing(html, _text(html))
    assert not any(t["price_gbp"] == 0 for t in tiers)
