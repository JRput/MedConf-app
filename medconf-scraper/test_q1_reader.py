"""Ticket R-T2 / Q1 (2026-12-14): non-ticket charges stored as event prices (ACEP 2563-2567, CRF 2943/2944).

Reader cause: remediator/explorer.py `_flat_text_price_sweep_raw` labels each amount with the words BEFORE it, so a
cancellation-policy sentence ("Full conference registration, less the $75 cancellation fee, is refundable ...") and a
card-hold notice ("A preauthorization hold of US $100 ...", "You will be charged a nonrefundable fee of US $100 ...")
become tiers whose deny words sit AFTER the amount or are spelled in a way the deny-list missed. The shared gate every
writer passes (fee_rules.label_verdict / deny_reason, used by data_contract.check_tiers on new tiers and
data_contract.tier_static_reason on stored ones) let those labels through.

Part 1 (fee_rules, fixed here): a label / text ending in a deduction ("less the", "minus") is the charge deducted from a
refund; "nonrefundable" (one word) is a refund / admin charge like "non-refundable"; a card pre-authorisation hold is a
deposit. Ticket labels stay tickets.

Part 2 (reader): closed by EV-P1 (2026-12-14) - the flat sweep no longer stores anything; see the end of this file.
"""
import pytest

import data_contract as dc
import evidence as ev
import fee_rules


# ------------------------------------------------------------------------------------------- part 1: the shared gate

@pytest.mark.parametrize("label", [
    "Full conference registration, less the",                                    # ACEP 2563/2564/2566/2567 (stored)
    "For these instances, the full conference registration fee, less the",       # ACEP (stored)
    "Registration fee minus the",
])
def test_deduction_label_is_a_refund_charge(label):
    ok, code, _ = fee_rules.label_verdict(label)
    assert not ok and code == fee_rules.FEE_REFUND_ADMIN
    # the stored-tier rule (in_fee_table=True) refuses it too: the label itself shows the amount is a deduction
    ok, code, _ = fee_rules.label_verdict(label, in_fee_table=True)
    assert not ok and code == fee_rules.FEE_REFUND_ADMIN


@pytest.mark.parametrize("label", [
    "You will be charged a nonrefundable fee of US",                             # CRF 2943/2944 (stored)
    "Nonrefundable processing",
])
def test_nonrefundable_one_word_is_a_refund_charge(label):
    ok, code, _ = fee_rules.label_verdict(label, in_fee_table=True)
    assert not ok and code == fee_rules.FEE_REFUND_ADMIN


@pytest.mark.parametrize("label", [
    "A preauthorization hold of US",                                             # CRF 2943/2944 (stored)
    "Pre-authorisation hold",
    "Credit card hold",
])
def test_card_hold_is_a_deposit(label):
    ok, code, _ = fee_rules.label_verdict(label, in_fee_table=True)
    assert not ok and code == fee_rules.FEE_DEPOSIT


@pytest.mark.parametrize("label", [
    "Full conference registration", "Full Access", "Hall Only", "ACEP Member", "Non-Member", "Early bird · Member",
    "Members (less than 2 years qualified)", "Delegate rate", "Students - lesson fee", "Placeholder", "Household rate",
    "Registration includes lunch and refreshments",
])
def test_ticket_labels_stay_tickets(label):
    d = fee_rules.deny_reason(label)
    assert d is None or d[0] not in (fee_rules.FEE_REFUND_ADMIN, fee_rules.FEE_DEPOSIT), d


def _ctx(text, sid=59):
    return dc.ContractContext(source_id=sid, writer="remediator",
                              corpus=[ev.EvidenceText("https://www.acep.org/lac/general-info/faq", "strong", "subpage", text)])


ACEP_FAQ = ("What is the cancellation policy for LAC25? Full conference registration, less the $75 cancellation fee, is "
            "refundable only if submitted in writing 30 days prior to the beginning of the conference. Exceptions will be "
            "made for family emergencies. For these instances, the full conference registration fee, less the $75 admin "
            "fee, will be refunded.")


def test_check_tiers_refuses_the_acep_cancellation_fee_on_a_strong_page():
    tiers = [{"tier_label": "Full conference registration, less the", "price_gbp": 75, "currency": "USD"},
             {"tier_label": "For these instances, the full conference registration fee, less the", "price_gbp": 75,
              "currency": "USD"}]
    v = dc.check_tiers(tiers, {"conference_name": "ACEP Leadership & Advocacy Conference", "start_date": "2027-05-10"},
                       _ctx(ACEP_FAQ))
    assert v.kept == []
    assert {code for _t, code, _d in v.rejected} == {fee_rules.FEE_REFUND_ADMIN}


def test_check_tiers_refuses_the_crf_card_hold_and_nonrefundable_fee():
    text = ("Registration\nFull Access $1,899\nHall Only $800\nA preauthorization hold of US $100 will be placed on your "
            "card.\nYou will be charged a nonrefundable fee of US $100 for each cancellation.\n")
    tiers = [{"tier_label": "A preauthorization hold of US", "price_gbp": 100, "currency": "USD"},
             {"tier_label": "You will be charged a nonrefundable fee of US", "price_gbp": 100, "currency": "USD"}]
    v = dc.check_tiers(tiers, {"conference_name": "TCT 2027", "start_date": "2027-10-18"}, _ctx(text, 80))
    assert v.kept == []
    assert {code for _t, code, _d in v.rejected} == {fee_rules.FEE_DEPOSIT, fee_rules.FEE_REFUND_ADMIN}


def test_stored_tier_static_reason_flags_the_stored_labels():
    ctx = dc.ContractContext(source_id=59, writer="tool:test")
    conf = {"conference_name": "ACEP27 Scientific Assembly", "start_date": "2027-10-25"}
    for label, price in (("Full conference registration, less the", 200),
                         ("You will be charged a nonrefundable fee of US", 100),
                         ("A preauthorization hold of US", 100)):
        r = dc.tier_static_reason({"tier_label": label, "price_gbp": price, "currency": "USD"}, conf, ctx)
        assert r is not None and r[0] in (fee_rules.FEE_REFUND_ADMIN, fee_rules.FEE_DEPOSIT), (label, r)
    assert dc.tier_static_reason({"tier_label": "Full Access", "price_gbp": 1899, "currency": "USD"}, conf, ctx) is None


# ------------------------------------------------------------------------------------------- part 2: the reader itself

# EV-P1 (2026-12-14): the two strict-xfail tests that waited for a `_flat_text_price_sweep` deny-list fix are moot - that
# sweep no longer feeds any stored tier (it stays callable only for the label_shift verdict and the repair / recheck tools,
# test_ev_p1_flat_reader_off.py). What matters is that no STORING path reads these sentences; asserted below on every
# remediator text route (external / registration / nav pages, fix_pricing, documents).

CARD_HOLD = ("Registration pricing Full Access $1,899 Hall Only $800 Cancellations: A preauthorization hold of US $100 "
             "will be placed on your card. You will be charged a nonrefundable fee of US $100 per cancellation.")


@pytest.mark.parametrize("text", ["Registration fees and cancellation. " + ACEP_FAQ, CARD_HOLD])
def test_no_storing_text_path_reads_a_cancellation_or_card_hold_sentence(text):
    from remediator.explorer import AuditTrail, _external_page_tiers, _tiers_from_document_text
    from remediator.fixers.pricing import fix_pricing, labelled_fee_tiers
    assert labelled_fee_tiers(text) == []
    assert _external_page_tiers(text, None) == ([], "")
    assert fix_pricing({"source_url": ""}, text, lambda p: None) == (None, None)
    assert _tiers_from_document_text(text, AuditTrail()) == []
