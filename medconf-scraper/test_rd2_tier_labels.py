"""Wave RD2 rules B and C (owner decisions 2026-12-11, recheck report items W1-W3).

B. A tier LABEL is a short ticket category, never a page sentence - judged per ` · ` segment. Real failures of run
   recheck-20261211: BSH #4060 / #4061 (a study-day blurb as the label of the £25 fee), FPH #4072 ("The case for change is
   strong. Local authorities in England spent a record · member"). Long REAL labels must still pass.
C. An AMOUNT comes from a fee line, never narrative text: "£14.7bn" is no fee (FPH #4072 stored £14.70); "£14.70" on a fee
   line still is. (The suffix-currency reading "130€ 250€" is VP1's, test_vp1_money.py.)
No network, no real database.
"""
from __future__ import annotations

from datetime import date

import data_contract as dc
import fee_rules
import money
from evidence import EvidenceText as E

TODAY = date(2026, 12, 11)
BSH_4060 = ("Join us for a clinically focused and highly interactive study day dedicated to the management of complex MPN "
            "(myeloproliferative neoplasm) cases. The programme will include: Management of challenging")
BSH_4061 = ("This study day has been designed specifically for Clinical Nurse Specialists working with patients living with "
            "myeloproliferative neoplasms and will explore some of the key challenges faced in contemp")
FPH_4072 = "The case for change is strong. Local authorities in England spent a record · member"
REAL_LONG = [
    "Members · Level 1: consultant, allied specialty consultant and pharma representative · ex VAT",
    "Residents in Core Training/Subsided/Retired/Medical Students/FY Doctors",
    "Registration · Middle Income Country ISUOG Non-member · Early Bird",
    "Non-member/allied health professional fee",
    "Industry representative (non-exhibitor) - (pharmaceutical companies or commercial entities which are not sponsoring the "
    "conference)",
    "Student and Foundation Doctor Associate Fee. Allied Healthcare Professional Fee (one day only)",
    "ESC Professional Members and Fellows of the ESC - ESC Professional Member Nurse or Allied Professional",
    "Day Tickets - Saturday, 29 August - Special Track for Nurses and Allied Professionals (ESC Professional Members and ACNAP "
    "members only)",
    "Course fee if registered for the MRCS Part B examination prior to booking this course - please email to book this fee: e",
    "Early bird (until 31 May 2027) · Consultant",
]
FPH_PAGE = ("Public Health and Children, Young People and Families Social Care SIG: Launch Event\n"
            "The case for change is strong. Local authorities in England spent a record £14.7bn on children's services in "
            "2024/25, with 82% of spending now directed at statutory services.\nRegistration\nThis event is free to attend.")
CONF = {"id": 4072, "source_id": 33, "conference_name": "Public Health and Children SIG: Launch Event",
        "start_date": "2027-01-20", "end_date": "2027-01-20", "source_url": "https://www.fph.org.uk/x"}


def ctx(sid=33, corpus=()):
    return dc.ContractContext(sid, "scraper", today=TODAY, corpus=list(corpus))


def tier(label, price, cur="GBP", **kw):
    return {"tier_label": label, "price_gbp": price, "currency": cur, **kw}


# ---------------------------------------------------------------------------------------------------------------- rule B
def test_red_prose_labels_are_refused():
    for lab in (BSH_4060, BSH_4061, FPH_4072):
        ok, code, _ = fee_rules.label_verdict(lab, amount=25.0, in_fee_table=True)
        assert not ok and code == fee_rules.FEE_LABEL_SENTENCE, lab


def test_guard_long_real_labels_still_pass():
    for lab in REAL_LONG:
        assert fee_rules.label_is_sentence(lab) is None, lab
        ok, code, detail = fee_rules.label_verdict(lab, amount=100.0, in_fee_table=True, event_years={"2027"})
        assert code != fee_rules.FEE_LABEL_SENTENCE, (lab, detail)
    ok, _code, _ = fee_rules.label_verdict("Registration · Free (refundable deposit)", amount=0.0)
    assert ok


def test_red_stored_prose_tiers_fail_the_static_rules():
    """the stored-junk clean-up and the nightly stored-tier net (tier_static_reason) remove W1 / W2 / the FPH tier."""
    conf = dict(CONF, source_id=58, conference_name="UCLH: Challenges in MPN - Medical")
    for lab in (BSH_4060, BSH_4061):
        # VP1 (owner answer 2026-12-11): the £25 sits on a real fee line -> the price is KEPT (relabelled on the next read);
        # without such evidence the sentence label still fails
        assert dc.tier_static_reason(tier(lab, 25.0, evidence_text="A £25 registration fee will apply to help cover costs."),
                                     conf, ctx(58)) is None, lab
        why = dc.tier_static_reason(tier(lab, 25.0, evidence_text="Parking is £25 per day at the hospital."), conf, ctx(58))
        assert why and why[0] == fee_rules.FEE_LABEL_SENTENCE, lab
        why = dc.tier_static_reason(tier(lab, 25.0), conf, ctx(58))
        assert why and why[0] == fee_rules.FEE_LABEL_SENTENCE, lab
    for lab in REAL_LONG[:5]:
        assert dc.tier_static_reason(tier(lab, 120.0), conf, ctx(58)) is None, lab


def test_guard_a_vat_scope_note_keeps_its_or_fw9_treatment():
    lab = ("including VAT. This covers all programme fees, learning materials and day-delegate hospitality. It does not "
           "cover travel")
    assert fee_rules.label_is_sentence(lab) is None
    assert dc.tier_static_reason(tier(lab, 4260.0), {"source_id": 28}, ctx(28)) is None


def test_check_tiers_relabels_a_new_prose_label_on_a_fee_line():
    """VP1 (owner answer 2026-12-11) replaces RD2's refusal: the genuine £25 is kept under the short label of its own fee
    line; a prose label whose amount sits on no fee line is still refused."""
    page = E("https://bsh.example/mpn", "own_page", "page",
             "UCLH: Challenges in MPN\nRegistration\nA £25 registration fee will apply to help cover costs.")
    out = dc.check_tiers([tier(BSH_4060, 25.0)], dict(CONF, conference_name="UCLH: Challenges in MPN"), ctx(58, [page]))
    assert [(k["tier_label"], k["price_gbp"]) for k in out.kept] == [("Registration fee", 25.0)]
    page = E("https://bsh.example/mpn", "own_page", "page",
             "UCLH: Challenges in MPN\nRegistration\nOver £25 million has been invested in the unit this year.")
    out = dc.check_tiers([tier(BSH_4060, 25.0)], dict(CONF, conference_name="UCLH: Challenges in MPN"), ctx(58, [page]))
    assert not out.kept and out.rejected[0][1] == fee_rules.FEE_LABEL_SENTENCE


# ---------------------------------------------------------------------------------------------------------------- rule C
def test_red_a_narrative_magnitude_is_no_amount():
    assert money.find_amounts("spent a record £14.7bn on children's services") == []
    assert [m.amount for m in money.magnitude_amounts("spent a record £14.7bn on children's services")] == [14.7]
    for t in ("£14.7 billion", "€2 million", "$50k", "£5m", "£2-3bn", "£1.2 trillion", "£30 thousand"):
        assert money.find_amounts(t) == [], t


def test_guard_a_fee_line_amount_still_reads():
    assert [m.amount for m in money.find_amounts("Registration fee: £14.70 per delegate")] == [14.7]
    assert [m.amount for m in money.find_amounts("£250 members, £300 non-members")] == [250.0, 300.0]
    assert [m.amount for m in money.find_amounts("Members £45 K")] == [45.0]


def test_suffix_currency_reading_keeps_both_amounts():
    """VP1 (owner 2026-12-11, test_vp1_money.py) replaces the held-back state: "130€ 250€" keeps BOTH amounts."""
    assert [m.amount for m in money.find_amounts("130€ 250€")] == [130.0, 250.0]


def test_red_the_fph_page_gives_no_fee_from_the_bn_figure():
    out = fee_rules.ticket_tiers_from_text(FPH_PAGE, conf=CONF)
    assert not [t for t in out if abs(float(t["price_gbp"]) - 14.7) < 0.01]
    out = dc.check_tiers([tier("member", 14.7)], CONF, ctx(33, [E(CONF["source_url"], "own_page", "page", FPH_PAGE)]))
    assert not out.kept


def test_guard_a_real_14_70_on_a_fee_line_still_kept():
    page = E(CONF["source_url"], "own_page", "page", "Launch Event\nRegistration fees\nMember: £14.70\nNon-member: £20")
    out = dc.check_tiers([tier("Member", 14.7)], CONF, ctx(33, [page]))
    assert [k["price_gbp"] for k in out.kept] == [14.7]


def test_red_a_stored_tier_read_from_a_narrative_figure_fails_the_static_rules():
    ev = ("shape how public health and social care work together. The case for change is strong. Local authorities in "
          "England spent a record £14.7bn on children's services in 2024/25, with 82% of spending now di")
    why = dc.tier_static_reason(tier("member", 14.7, evidence_text=ev), CONF, ctx())
    assert why and why[0] in (fee_rules.FEE_NARRATIVE_AMOUNT, fee_rules.FEE_LABEL_SENTENCE)
    why = dc.tier_static_reason(tier("Member", 14.7, evidence_text=ev), CONF, ctx())
    assert why and why[0] == fee_rules.FEE_NARRATIVE_AMOUNT
    assert dc.tier_static_reason(tier("Member", 14.7, evidence_text="Member £14.70 · Non-member £20"), CONF, ctx()) is None
    assert dc.tier_static_reason(tier("Member", 14.7), CONF, ctx()) is None          # no evidence text: nothing shows it wrong


def test_new_codes_are_registered():
    for c in (fee_rules.FEE_LABEL_SENTENCE, fee_rules.FEE_NARRATIVE_AMOUNT):
        assert c in fee_rules.FEE_REASON_CODES and c in dc.ALL_REASON_CODES
