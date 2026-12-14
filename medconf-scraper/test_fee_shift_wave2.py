"""D4-ACP fix wave 2 (review ACP-R2): the page-level verdict shared by both text fee readers (remediator/label_shift.py).

Every reproduction from the review is here. H1 / M2 drift pages must yield NO tiers from either text reader on any path
(`_external_page_tiers`, `_flat_text_price_sweep`, `_text_pricing_sweep` - the own-page / sub-page / two-hop / document /
fix_pricing paths all call one of the two); M1 pages must read exactly the stated tiers.
"""
import pytest

from remediator import label_shift
from remediator.explorer import _external_page_tiers, _flat_text_price_sweep, _tiers_from_document_text
from remediator.fixers.pricing import _text_pricing_sweep, fix_pricing


class _Trail:
    notes: list = []


def _pairs(tiers):
    return {(t["tier_label"], t["price_gbp"]) for t in tiers}


def _all_paths(text):
    """What every text-reader path returns for this text."""
    ext, how = _external_page_tiers(text, None)
    tier1, _m = fix_pricing({"source_url": ""}, text, lambda p: None)
    return {"external": _pairs(ext), "flat": _pairs(_flat_text_price_sweep(text)), "text": _pairs(_text_pricing_sweep(text)),
            "fix_pricing": _pairs(tier1 or []), "document": _pairs(_tiers_from_document_text(text, _Trail()))}


# ---------------------------------------------------------------------------------------------- NEW-H1: no tiers at all

H1 = {
    "price_until": "Registration fees Consultant Early Bird £270 Price until March 1, 2027 for 1 Day Fellow/ SPR £30 "
                   "Price until March 1, 2027 for 1 Day Student £500",
    "ends_date": "Registration fees Consultant Early Bird £270 Ends: March 1, 2027 for 1 Day Fellow Early Bird £30 "
                 "Ends: March 1, 2027 for 1 Day Student £500",
    "until_date": "Registration fees Consultant Early Bird £270 until 1 March 2027 for 1 Day Fellow Early Bird £30 "
                  "until 1 March 2027 for 1 Day Student £500",
    "brace": "Registration fees Consultant Early Bird £270 } for 1 Day Fellow Early Bird £30 } for 1 Day Student £500",
    "pipe": "Registration fees Consultant Early Bird £270 | for 1 Day | Fellow Early Bird £30 | for 1 Day | Student £500",
    "ticket_id": "Registration fees Consultant Early Bird £270 Ticket 2 for 1 Day Fellow Early Bird £30 Ticket 3 for 1 Day "
                 "Student £500",
    "qty": "Registration fees Consultant Early Bird £270 Qty 0 for 1 Day Student £500 Qty 0 for 1 Day Fellow Early Bird £30",
    "vat_comma": "Registration fees Consultant Early Bird £270 inc. VAT, for 1 Day Fellow Early Bird £30 inc. VAT, for 1 Day "
                 "Student £500",
    "vat_alone": "Registration fees Consultant Early Bird £270 VAT GBP Fellow Early Bird £210 VAT GBP Student £20",
}

# ---------------------------------------------------------------------------------------------- NEW-M2: vocabulary

M2 = {
    "bare_1day": "Registration fees Consultant Early Bird £270 1 Day Consultant Early Bird £470 2 Days Consultant Early Bird "
                 "£550 Whole Event Fellow/ SPR Early Bird £210 1 Day Fellow/ SPR Early Bird £330 2 Days",
    "paren_day": "Registration fees Consultant Early Bird £270 (1 Day) Fellow/ SPR Early Bird £210 (1 Day) Student £20 (1 Day)",
    "dash_day": "Registration fees Consultant Early Bird £270 - 1 Day Fellow/ SPR Early Bird £210 - 1 Day Student £20 - 1 Day",
    "slash_day": "Registration fees Consultant Early Bird £270 / 1 Day Fellow/ SPR Early Bird £210 / 1 Day Student £20 / 1 Day",
    "per_day": "Registration fees Consultant Early Bird £270 per day Fellow/ SPR Early Bird £210 per day Student £20 per day",
    "hyphen_day": "Registration fees Consultant Early Bird £270 for 1-day Fellow/ SPR Early Bird £210 for 1-day Student £20",
    "both_days": "Registration fees Consultant Early Bird £470 for both days Fellow/ SPR Early Bird £330 for both days "
                 "Student £20 for both days",
    "all_days": "Registration fees Consultant Early Bird £550 for all 3 days Fellow/ SPR Early Bird £380 for all 3 days "
                "Student £20",
    "day_n": "Registration fees Consultant Early Bird £270 for Day 1 Fellow/ SPR Early Bird £210 for Day 1 Student £20",
    "the_2day": "Registration fees Consultant Early Bird £470 for the 2-day meeting Fellow/ SPR Early Bird £330 for the 2-day "
                "meeting Student £20",
    "full_3day": "Registration fees Consultant Early Bird £550 for the full 3-day congress Fellow/ SPR Early Bird £380 for the "
                 "full 3-day congress",
    "whole_bare": "Registration fees Consultant Early Bird £550 Whole Event Fellow/ SPR Early Bird £380 Whole Event ACP/ Nurse "
                  "Early Bird £200 Whole Event Student Early Bird £20 Whole Event",
    "one_day_only": "Registration fees Consultant Early Bird £270 one day only Fellow/ SPR Early Bird £210 one day only "
                    "Student £20",
    "sterling": "Registration fees Consultant £270 Sterling Early Bird Fellow £210 Sterling Early Bird Nurse £100",
    "gbp_after_vat": "Registration fees Consultant Early Bird £270 + VAT GBP Fellow Early Bird £210 + VAT GBP Student £20",
    "usd_code": "Registration fees Physician $270 USD Early Bird Fellow $210 USD Early Bird Nurse $100 USD",
    "gbp_lower": "Registration fees Consultant £270 gbp Early Bird Fellow £210 gbp Early Bird Nurse £100 gbp",
    "per_course": "Registration fees Consultant £270 per course Fellow £210 per course Student £20",
    "per_module": "Registration fees Consultant £270 per module Fellow £210 per session Student £20",
    "attendance_for": "Registration fees Consultant Early Bird £270 for 1 Day attendance Fellow Early Bird £210 for 1 Day "
                      "attendance Student £20",
    "early_bird_suffix": "Registration fees Consultant £270 Early Bird Fellow £210 Early Bird Nurse £100 Early Bird Student £20",
    "eb_std_suffix": "Registration fees Consultant £300 Early Bird Consultant £350 Standard Trainee £150 Early Bird Trainee £200 "
                     "Standard",
    "eb_std_paren": "Registration fees Consultant £300 (Early Bird) Consultant £350 (Standard) Trainee £150 (Early Bird) "
                    "Trainee £200 (Standard)",
    "in_person": "Registration fees Consultant £270 In-person Consultant £80 Virtual Student £20 In-person Student £10 Virtual",
    "members": "Registration fees Consultant £300 members Consultant £400 non-members Trainee £150 members Trainee £200 "
               "non-members",
    "code_glued": "Registration fees Consultant Early Bird £270GBP Early Bird Fellow £210GBP Early Bird Nurse £100GBP",
    "eb_comma": "Registration fees Consultant £300 Early Bird, Consultant £350 Standard, Trainee £150 Early Bird, Trainee £200 "
                "Standard",
    "hotel_then_day": "Registration fees Consultant Early Bird £270 for one night Fellow Early Bird £210 for 1 Day Student £20",
}


@pytest.mark.parametrize("name", list(H1) + list(M2))
def test_drift_pages_yield_no_tiers_on_any_path(name):
    text = {**H1, **M2}[name]
    assert label_shift.text_readers_refused(text), name
    got = _all_paths(text)
    assert all(not v for v in got.values()), got


# ---------------------------------------------------------------------------------------------- NEW-M1: stated tiers

M1 = {
    # (a) line-form: one amount ending its own line cannot drift
    "Fees\nFor 1 Day £150\nFor 2 Days £250\nWhole event £300\n":
        {("For 1 Day", 150.0), ("For 2 Days", 250.0), ("Whole event", 300.0)},
    # (b) a qualifier with nothing after it IS the next label
    "Ticket prices: One day £120 The whole event £300": {("One day", 120.0), ("The whole event", 300.0)},
    # (c) both or none - never a strict subset
    "Registration fees: The whole congress £500, Day ticket £200": {("The whole congress", 500.0), ("Day ticket", 200.0)},
    "Registration fees Day pass £100 Two-day pass £180 Whole congress £250":
        {("Registration fees Day pass", 100.0), ("Two-day pass", 180.0), ("Whole congress", 250.0)},
    "Course fees The full course £300 Half day £150": {("Course fees The full course", 300.0), ("Half day", 150.0)},
    "Registration fees For 1 day attendance £150 For 2 days attendance £250":
        {("Registration fees For 1 day attendance", 150.0), ("For 2 days attendance", 250.0)},
    "Registration fees Early bird Member £300 Early bird Non-member £400 Standard Member £350 Standard Non-member £450":
        {("fees Early bird Member", 300.0), ("Early bird Non-member", 400.0), ("Standard Member", 350.0),
         ("Standard Non-member", 450.0)},
    "Ticket Fee Whole conference member £795 Whole conference non-member £995 One day member £450":
        {("Fee Whole conference member", 795.0), ("Whole conference non-member", 995.0), ("One day member", 450.0)},
    "Registration fees In-person Member £300 In-person Non-member £400 Virtual Member £100":
        {("Registration fees In-person Member", 300.0), ("In-person Non-member", 400.0), ("Virtual Member", 100.0)},
}


@pytest.mark.parametrize("text", list(M1))
def test_stated_tiers(text):
    """The verdict lets these pages through and the old text readers (kept for the verdict) read exactly the stated tiers.
    EV-P1 (2026-12-14): only the line-form page is LABELLED FEE LINES; the running-text pages store nothing."""
    assert label_shift.text_readers_refused(text) is None, label_shift.text_readers_refused(text)
    assert M1[text] in (_pairs(_text_pricing_sweep(text)), _pairs(_flat_text_price_sweep(text)))
    tiers, _how = _external_page_tiers(text, None)
    assert _pairs(tiers) == (M1[text] if "\n" in text else set())


def test_line_form_page_reads_whole_and_without_fragment_duplicates():
    text = "Fees\nConsultant £270\n1 Day Student £500\n2 Days Consultant Early Bird £470\n"
    assert _pairs(_text_pricing_sweep(text)) == {("Consultant", 270.0), ("1 Day Student", 500.0),
                                                 ("2 Days Consultant Early Bird", 470.0)}


def test_never_a_strict_subset_of_a_text_reader():
    """When a page trips the verdict, BOTH readers return nothing - not the half that happened to look clean."""
    text = H1["vat_comma"]
    assert _text_pricing_sweep(text) == [] and _flat_text_price_sweep(text) == []
    refused: list = []
    assert _text_pricing_sweep(text, refused=refused) == [] and refused


# ---------------------------------------------------------------------------------------------- the one rule

def test_one_rule_for_readers_and_repair_tool():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
    import repair_fee_shift as R
    for label in ("for 1 Day Student", "GBP Early Bird", "(GBP) Early Bird Fellow", "per day Consultant", "Sterling Early Bird",
                  "Whole Event Consultant", "Two-day pass", "For 2 days attendance", "1 Day Consultant"):
        assert R.shifted_label(label) == label_shift.shifted_label(label), label


@pytest.mark.parametrize("label", ["1 Day Consultant", "Whole Event Consultant", "Early Bird Member", "Two-day pass",
                                   "For 2 days attendance", "One day only", "In-person Member"])
def test_labels_a_genuine_page_starts_with_are_not_flagged_on_their_own(label):
    """BARE forms ("1 Day ...", "Whole Event ...") count only between two prices, never on a stored label alone."""
    assert label_shift.shifted_label(label) is None


def test_clean_label():
    assert label_shift.clean_label("for one night Student") == "Student"
    assert label_shift.clean_label("for one day, Student rate") == "Student rate"
    assert label_shift.clean_label("Member rate for 2 days") == "Member rate for 2 days"


def test_lodging_qualifier_keeps_every_price():
    text = "Registration fees Consultant £270 for 2 nights Fellow £210 for 3 nights Student £20"
    assert label_shift.text_readers_refused(text) is None
    got = max(_pairs(_text_pricing_sweep(text)), _pairs(_flat_text_price_sweep(text)), key=len)   # the old pick
    assert {p for _l, p in got} == {270.0, 210.0, 20.0}
    assert _external_page_tiers(text, None) == ([], "")          # EV-P1: running text, no labelled fee line
