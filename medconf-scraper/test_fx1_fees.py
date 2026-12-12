"""FX1 M1 (surcharges / hire / part payments are not ticket prices in a fee sentence or a multi-price qualifier) and L1 (a
dangling prose fragment label is relabelled from its fee line on the read path; a stored one is not made static junk)."""
from datetime import date

import data_contract as dc
import fee_rules
from evidence import EvidenceText as E
from test_vp1_fees import CONF_4028, LABEL_4028, PAGE_4028, PAGE_WADE, RCPSYCH_PAGE, CONF_1752

TODAY = date(2026, 12, 12)
stl = fee_rules.sentence_ticket_label


def ctx(sid, page, url):
    return dc.ContractContext(sid, "scraper", today=TODAY, corpus=[E(url, "own_page", "page", page)])


def tier(label, price, cur="GBP", **kw):
    return {"tier_label": label, "price_gbp": price, "currency": cur, **kw}


# ---------------------------------------------------------------- M1
def test_surcharges_and_hire_are_not_ticket_labels():
    assert stl("A late booking fee of £20 will apply.", 20) is None
    assert stl("A late fee of £20 applies to bookings after 1 May.", 20) is None
    assert stl("Room hire rate £300", 300) is None
    assert stl("Day delegate rate £45 includes venue hire and lunch.", 45) is None
    assert stl("A card payment surcharge of £3 applies.", 3) is None
    assert stl("The balance of £300 is due on arrival.", 300) is None


def test_genuine_fee_sentences_still_read():
    assert stl("To attend this course, there is a registration fee of £100. Register here", 100) == "Registration fee"
    assert stl(PAGE_WADE, 85) == "Full WADE Series booking · Discounted rate"
    assert stl("... to arrange the £70 second-day rate.", 70) == "Second-day rate"     # BAETS
    assert stl("Late registration fee £50", 50) == "Late registration fee"              # a registration window
    assert stl("Day delegate rate £45", 45) == "Day delegate rate"


def test_split_multi_price_refuses_part_payments():
    assert fee_rules.split_multi_price("Fee £100 (refundable deposit), £300 (balance)") is None
    assert fee_rules.split_multi_price("£100 (deposit), £300 (balance)") is None
    assert fee_rules.split_multi_price("£150 (first instalment), £150 (second instalment)") is None
    kept, _rej = fee_rules.scan_ticket_amounts("Fees\nFee £100 (refundable deposit), £300 (balance)")
    assert kept == []
    # RCPsych #1752 split unchanged
    sp = fee_rules.split_multi_price("£175 (1-day), £350 (2-day), £395 (whole event)")
    assert [(m.amount, q) for m, q in sp] == [(175.0, "1 day"), (350.0, "2 days"), (395.0, "Whole event")]
    got = [(t["tier_label"], t["price_gbp"]) for t in fee_rules.scan_ticket_amounts(RCPSYCH_PAGE, conf=CONF_1752)[0]
           if t["tier_label"].startswith("Consultant member fee")]
    assert got == [("Consultant member fee · 1 day", 175.0), ("Consultant member fee · 2 days", 350.0),
                   ("Consultant member fee · Whole event", 395.0)]


# ---------------------------------------------------------------- L1
def test_dangling_fragment_is_flagged_on_the_read_path():
    for lab in ("There is a registration fee of", "The course fee is", "The early bird registration fee of",
                "Places are available at"):
        assert fee_rules.label_is_fragment(lab) == lab
        assert fee_rules.label_verdict(lab, amount=100.0)[:2] == (False, fee_rules.FEE_LABEL_SENTENCE), lab
    for lab in ("Registration fee", "Members rate", "Fee of", "Friends of the Society", "Early bird · Member"):
        assert fee_rules.label_is_fragment(lab) is None, lab


def test_fragment_label_relabelled_from_its_fee_line():
    page = "Course fees\nThere is a registration fee of £100 to attend.\nProgramme"
    conf = dict(CONF_4028)
    out = dc.check_tiers([tier("There is a registration fee of", 100.0)], conf, ctx(116, page, conf["source_url"]))
    assert [(t["tier_label"], t["price_gbp"]) for t in out.kept] == [("Registration fee", 100.0)], out.rejected
    kept, _rej = fee_rules.scan_ticket_amounts(page)
    assert [(t["tier_label"], t["price_gbp"]) for t in kept] == [("Registration fee", 100.0)]
    # #4028 unchanged
    out = dc.check_tiers([tier(LABEL_4028, 100.0)], CONF_4028, ctx(116, PAGE_4028, CONF_4028["source_url"]))
    assert [(t["tier_label"], t["price_gbp"]) for t in out.kept] == [("Registration fee", 100.0)]


def test_stored_fragment_tier_without_evidence_is_not_static_junk():
    # Level 3 guard: a fragment label does not show the AMOUNT wrong (ISUOG #2525, BOA #4277 have no evidence_text)
    conf = {"id": 2525, "source_id": 56, "conference_name": "Course", "start_date": "2027-03-10", "end_date": "2027-03-10"}
    for lab, p in (("The early bird registration fee of", 870.0), ("The course fee is", 400.0)):
        assert dc.tier_static_reason(tier(lab, p, "EUR"), conf, ctx(56, "", "x")) is None
