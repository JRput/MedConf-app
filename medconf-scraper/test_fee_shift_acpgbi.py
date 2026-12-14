"""D4-ACP (2026-12-14): ACPGBI #2880 (Portsmouth Colorectal Congress) showed "1 Day Student £500", "Whole Event Consultant £80".

Cause: the remediator explorer followed the event's organiser link (piers-online.com/pcc-registration-2027, remediator run
40858654015, 2026-10-29 11:05 UTC) and read it with `_external_page_tiers` -> `_flat_text_price_sweep`, which labels every
amount with the words between the PREVIOUS amount and this one. The page wrote a qualifier after its prices, which was glued
onto the next price's label: "for 1 Day Consultant Early Bird", "GBP Early Bird" x4, amounts under the wrong category.

The organiser page is unreachable from the build machine, so its exact layout is unknown. Fix wave 1 put a label rule inside
both text readers; fix wave 2 (test_fee_shift_wave2.py) made it a page-level verdict shared by both readers
(remediator/label_shift.text_readers_refused). What is guaranteed is stated in remediator/label_shift.py.
"""
import pytest

from remediator import label_shift
from remediator.explorer import _external_page_tiers, _flat_text_price_sweep
from remediator.fixers.pricing import _text_pricing_sweep, fix_pricing

# The 17 tiers deleted from #2880 on 2026-12-14 (label, GBP amount), as stored.
STORED_2880 = [
    ("Whole Event Consultant", 80.0), ("Virtual Attendence Consultant/ Fellow/ SPR/ ACP/ Nurse", 80.0),
    ("for 1 Day Consultant Early Bird", 270.0), ("GBP Early Bird", 210.0), ("GBP Early Bird", 100.0),
    ("GBP Early Bird", 20.0), ("for 1 Day Fellow/ SPR", 30.0), ("for 1 Day Student", 500.0),
    ("for 2 Days Consultant Early Bird", 470.0), ("for 2 Days Fellow/ SPR Early Bird", 330.0),
    ("for 2 Days ACP/ Nurse Early Bird", 150.0), ("for 2 Days Student Early Bird", 20.0), ("GBP Early Bird", 550.0),
    ("Whole Event Fellow/ SPR Early Bird", 380.0), ("Whole Event ACP/ Nurse Early Bird", 200.0),
    ("Whole Event Student Early Bird", 20.0), ("Virtual Attendence Student", 20.0),
]

# A synthetic page in the shape the stored labels prove ("<category> £<amount> for <N> Day(s)" in a row).
PCC_DAYS = (
    "Registration fees PCC 2027 "
    "Consultant Early Bird £270 for 1 Day Fellow/ SPR Early Bird £210 for 1 Day ACP/ Nurse Early Bird £100 for 1 Day "
    "Student Early Bird £20 for 1 Day "
    "Consultant Early Bird £470 for 2 Days Fellow/ SPR Early Bird £330 for 2 Days ACP/ Nurse Early Bird £150 for 2 Days "
    "Student Early Bird £20 for 2 Days "
    "Consultant Early Bird £550 for the whole event Fellow/ SPR Early Bird £380 for the whole event "
    "Virtual Attendence Consultant/ Fellow/ SPR/ ACP/ Nurse £80 Virtual Attendence Student £20"
)
PCC_CODES = ("Registration fees Consultant £270 (GBP) Early Bird Fellow/ SPR £210 (GBP) Early Bird ACP/ Nurse £100 (GBP) "
             "Early Bird Student £20 (GBP)")

# Review D4-ACP HIGH-1: layouts whose label builder strips a card break / noise / CTA before the qualifier.
BYPASS = [
    "Registration fees Consultant Early Bird £270 Register Now for 1 Day Fellow Early Bird £210 Register Now for 1 Day Student £20",
    "Registration fees Consultant Early Bird £270 Book now for 1 Day Fellow Early Bird £210 Book now for 1 Day Student £20",
    "Registration fees Consultant Early Bird £270 per person for 1 Day Fellow Early Bird £210 per person for 1 Day Student £20",
    "Registration fees Consultant £270 for 1 Day GBP Early Bird Fellow £210 for 1 Day GBP Early Bird Nurse £100",
    "Registration fees Consultant Early Bird £270 inc VAT GBP Early Bird Fellow £210 inc VAT GBP Early Bird Student £20",
]

# Review D4-ACP MEDIUM-1: correct pages the earlier page-wide gap check refused; they must read as before.
GOOD = {
    "Registration fees Course fee £1,200 for 3 days including lunch. Early bird £1,000 for 3 days":
        {("Registration fees Course fee", 1200.0), ("Early bird", 1000.0)},
    "Tickets: Consultants - £180 for the full course. Trainees - £120 for the full course. Students - £60":
        {("Consultants", 180.0), ("Trainees", 120.0), ("Students", 60.0)},
    "Registration fees: Delegate rate £95 for one day, Student rate £45 for one day":
        {("Delegate rate", 95.0), ("Student rate", 45.0)},
    "Fees (all prices in GBP): Consultant £300 (GBP) inc. VAT; Trainee £150 (GBP) inc. VAT":
        {("Consultant", 300.0), ("Trainee", 150.0)},
}
HOTEL = "Registration fees Member £300 Non-member £400 Hotel room £120 for one night Student £150"


def _pairs(tiers):
    return {(t["tier_label"], t["price_gbp"]) for t in tiers}


def _labels(text):
    """Every label any label-before reader returns for this page (both sweeps + the explorer's pick)."""
    out = [t["tier_label"] for t in _flat_text_price_sweep(text)]
    out += [t["tier_label"] for t in _text_pricing_sweep(text)]
    out += [t["tier_label"] for t in _external_page_tiers(text, None)[0]]
    return out


# ---------------------------------------------------------------------------------------------- the rule

def test_every_drifted_2880_label_is_recognised_and_the_stored_set_is_refused():
    drifted = [l for l, _ in STORED_2880 if l.startswith(("for ", "GBP "))]
    assert len(drifted) == 11
    assert all(label_shift.shifted_label(l) for l in drifted)
    tiers = [{"tier_label": l, "price_gbp": p, "currency": "GBP"} for l, p in STORED_2880]
    assert label_shift.guard_tiers(tiers) == []            # the 17 as one sweep result: refused whole


@pytest.mark.parametrize("label,q", [
    ("for 1 Day Consultant Early Bird", "for 1 Day"), ("for 2 Days Student Early Bird", "for 2 Days"),
    ("GBP Early Bird", "GBP"), ("(GBP) Early Bird Fellow/ SPR", "(GBP)"), ("Book now for 1 Day Fellow", "Book now for 1 Day"),
    ("for the whole event Fellow/ SPR Early Bird", "for the whole event"),
])
def test_shifted_label(label, q):
    assert label_shift.shifted_label(label) == q


@pytest.mark.parametrize("label", ["Whole Event Consultant", "Two-day pass", "Day delegate rate", "Member rate for 2 days",
                                   "Early bird - GBP", "Full congress registration", "Consultant", "Gbp student"])
def test_clean_labels_pass(label):
    assert label_shift.shifted_label(label) is None


# ---------------------------------------------------------------------------------------------- the readers

def test_flat_sweep_refuses_the_2880_shape():
    assert _flat_text_price_sweep(PCC_DAYS) == []
    assert _flat_text_price_sweep(PCC_CODES) == []


def test_external_page_never_returns_a_drifted_label():
    for text in (PCC_DAYS, PCC_CODES):
        tiers, _how = _external_page_tiers(text, None)
        assert not any(label_shift.shifted_label(t["tier_label"]) for t in tiers), tiers


@pytest.mark.parametrize("text", BYPASS)
def test_bypass_layouts_yield_no_drifted_label(text):
    labels = _labels(text)
    assert not any(label_shift.shifted_label(l) for l in labels), labels


def test_text_sweep_judges_the_text_a_short_label_was_cut_from():
    """Pattern C keeps only the last words before a price ("Day Consultant Early Bird"); the guard reads the clause it was
    cut from ("for 1 Day Consultant Early Bird")."""
    assert _text_pricing_sweep(PCC_DAYS) == []
    assert _text_pricing_sweep(PCC_CODES) == []
    assert _pairs(_text_pricing_sweep("Fees: Delegate rate £95 for one day, Student rate £45 for one day")) == {
        ("Delegate rate", 95.0), ("Student rate", 45.0)}


def test_text_sweep_guarded_for_every_caller():
    """The guard sits inside _text_pricing_sweep: the own-page fixer path (fix_pricing) is covered too."""
    page = "Fees\nConsultant £270\nGBP Early Bird £210\nfor 1 Day Student £500\n"
    assert _text_pricing_sweep(page) == []
    tiers, method = fix_pricing({"source_url": ""}, page, lambda p: None)
    assert not tiers or not any(label_shift.shifted_label(t["tier_label"]) for t in tiers)


def test_markup_table_still_read_on_such_a_page():
    html = ("<h2>Registration fees (GBP)</h2><table><tr><th>Category</th><th>Fee</th></tr>"
            "<tr><td>Consultant</td><td>£270</td></tr><tr><td>Student</td><td>£20</td></tr></table>")
    tiers, how = _external_page_tiers(PCC_DAYS, html)          # both text sweeps refuse -> the markup table is read
    assert how == "table" and {t["price_gbp"] for t in tiers} == {270.0, 20.0}


@pytest.mark.parametrize("text", list(GOOD))
def test_correct_qualifier_after_price_pages_read_as_before(text):
    """The D4-ACP verdict does not refuse these pages and the old text readers (kept for the verdict) still read the stated
    tiers. EV-P1 (2026-12-14): they are running text - no labelled fee line - so the remediator stores nothing from them."""
    assert label_shift.text_readers_refused(text) is None
    assert GOOD[text] in (_pairs(_text_pricing_sweep(text)), _pairs(_flat_text_price_sweep(text)))
    assert _external_page_tiers(text, None) == ([], "")


def test_one_hotel_line_does_not_refuse_the_page():
    """Fix wave 2: a lodging qualifier is not a ticket scope - it is removed from the next label, every price is kept
    (never a strictly smaller subset)."""
    assert label_shift.text_readers_refused(HOTEL) is None
    assert _external_page_tiers(HOTEL, None) == ([], "")          # EV-P1: running text, no labelled fee line
    got = max(_pairs(_text_pricing_sweep(HOTEL)), _pairs(_flat_text_price_sweep(HOTEL)), key=len)   # the old pick
    assert {p for _l, p in got} == {300.0, 400.0, 120.0, 150.0}
    assert ("Student", 150.0) in got
    assert not any(label_shift.shifted_label(l) for l, _ in got)


@pytest.mark.parametrize("text", [
    "Venue: BMA House Pricing: Medical Students - £10 Nurses, Pharmacists, AHPs - £35 NHS Consultants - £125 Accreditation",
    "Registration fees. Member - EUR 300 Student - EUR 170 Nurse - EUR 90",
    "Registration fees. Regular Member $ 799 Price Until June Student Member $ 399 Price Until June",
    "Registration Ends: April 5, 2027 Speaker (In-Person) $699 $799 $899 Poster Presentation (In-Person) $499",
    "Registration fees Member £300 per person Student £150 per person",
    "Registration fees Day pass £100 Two-day pass £180 Whole congress £250",
])
def test_label_before_pages_are_still_read(text):
    assert _flat_text_price_sweep(text)
