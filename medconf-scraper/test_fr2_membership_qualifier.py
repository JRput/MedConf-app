"""FR2 (owner review 2026-12-11): ESICM "Member (2027 membership required)" EUR 350 is a TICKET. Membership words that are
only an eligibility QUALIFIER do not make a label a membership fee; labels that ARE a membership / subscription stay refused."""
import pytest

import fee_rules
from fee_rules import FEE_MEMBERSHIP, label_verdict

TICKETS = [
    "Member (2027 membership required)",
    "Member (membership required)",
    "ESICM Member – valid 2027 membership required",
    "Members (requires current membership)",
    "Member rate*  *membership must be valid at the time of the congress",
    "ESICM Member (2027 membership required)",
    "ESICM Member N&AHP (2027 membership required)",
]
REFUSED = ["2027 Membership", "Membership fee", "Annual membership", "Membership subscription",
           "Join ESICM – membership", "Membership categories",
           "Join as member – membership required", "Become a member: membership is required",
           "Associate member – valid 2027 membership", "Member (valid membership) dues"]

ESICM_TEXT = """Registration Details
Register Now
All prices are per person and include 22% Italian VAT:
ESICM Member (2027 membership required) = 350€
NON-Member = 560€
"""


@pytest.mark.parametrize("label", TICKETS)
def test_qualifier_is_ticket(label):
    ok, code, detail = label_verdict(label)
    assert ok, (code, detail)


@pytest.mark.parametrize("label", REFUSED)
def test_real_membership_still_refused(label):
    ok, code, _ = label_verdict(label)
    assert not ok and code == FEE_MEMBERSHIP


def test_membership_plus_registration_package_outcome_recorded():
    ok, code, _ = label_verdict("Membership + registration package")
    assert (ok, code) == (False, FEE_MEMBERSHIP)   # refused before and after FR2: unchanged


def test_esicm_page_text_stores_member_tier():
    tiers = fee_rules.ticket_tiers_from_text(ESICM_TEXT)
    got = {(t.get("tier_label") or "").lower() for t in tiers}
    assert any("member (2027 membership required)" in g for g in got), got
