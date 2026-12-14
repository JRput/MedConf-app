"""D4-ACP (2026-12-14): ACPGBI #2880 (Portsmouth Colorectal Congress) showed "1 Day Student £500", "Whole Event Consultant £80".

Cause: the remediator explorer followed the event's organiser link (piers-online.com/pcc-registration-2027, remediator run
40858654015, 2026-10-29 11:05 UTC) and read it with `_external_page_tiers` -> `_flat_text_price_sweep`, which pairs every amount
with the words between the PREVIOUS amount and this one. The page writes a qualifier AFTER each price (what the price buys -
"for 1 Day" / "for 2 Days" - and its currency code), so each qualifier was glued to the NEXT price's label: "for 1 Day
Consultant Early Bird", "GBP Early Bird" x4, and amounts landed under the wrong category / day count.

The organiser page itself could not be saved (piers-online.com is unreachable from the build machine: the ISP answers with its
block page / times out), so the page shape is rebuilt here from the 17 stored labels; no page text is copied.
"""
import pytest

from remediator import explorer as ex
from remediator.explorer import _external_page_tiers, _flat_text_price_sweep, _price_tail_layout

# The shape the stored labels prove: "<category> <timeframe> £<amount> for <N> Day(s)" cards in a row.
PCC_DAYS = (
    "Registration fees PCC 2027 "
    "Consultant Early Bird £270 for 1 Day Fellow/ SPR Early Bird £210 for 1 Day ACP/ Nurse Early Bird £100 for 1 Day "
    "Student Early Bird £20 for 1 Day "
    "Consultant Early Bird £470 for 2 Days Fellow/ SPR Early Bird £330 for 2 Days ACP/ Nurse Early Bird £150 for 2 Days "
    "Student Early Bird £20 for 2 Days "
    "Consultant Early Bird £550 for the whole event Fellow/ SPR Early Bird £380 for the whole event "
    "Virtual Attendence Consultant/ Fellow/ SPR/ ACP/ Nurse £80 Virtual Attendence Student £20"
)
# ... and the currency-code tail: "£210 (GBP) Early Bird ..." -> the next label starts "GBP Early Bird".
PCC_CODES = (
    "Registration fees Consultant £270 (GBP) Early Bird Fellow/ SPR £210 (GBP) Early Bird ACP/ Nurse £100 (GBP) "
    "Early Bird Student £20 (GBP)"
)


def _pairs(tiers):
    return [(t["tier_label"], t["price_gbp"]) for t in tiers]


def test_mechanism_label_before_reader_glues_the_previous_qualifier(monkeypatch):
    """Without the D4-ACP guard the flat sweep reproduces the stored defect: a 2-day price under a "for 1 Day" label, the
    whole-event price under "for 2 Days", and labels that start with the previous price's currency code."""
    monkeypatch.setattr(ex, "_price_tail_layout", lambda text: None)
    got = _pairs(_flat_text_price_sweep(PCC_DAYS))
    assert ("for 1 Day Consultant Early Bird", 470.0) in got          # 470 is the 2-day price
    assert ("for 2 Days Consultant Early Bird", 550.0) in got         # 550 is the whole-event price
    codes = _pairs(_flat_text_price_sweep(PCC_CODES))
    assert any(label.startswith("(GBP) Early Bird") or label.startswith("GBP) Early Bird") for label, _ in codes), codes


def test_flat_sweep_refuses_prices_followed_by_a_day_count():
    assert _price_tail_layout(PCC_DAYS) == "for 1 Day"
    assert _flat_text_price_sweep(PCC_DAYS) == []


def test_flat_sweep_refuses_prices_followed_by_a_currency_code():
    assert _price_tail_layout(PCC_CODES) == "(GBP)"
    assert _flat_text_price_sweep(PCC_CODES) == []


def test_external_page_refuses_both_text_sweeps():
    """The inline text sweep reads the same label-before window ("GBP Early Bird £210", "Whole Event Consultant £80"): it
    must not take over when the flat sweep refuses."""
    assert _external_page_tiers(PCC_DAYS, None) == ([], "")
    assert _external_page_tiers(PCC_CODES, None) == ([], "")


def test_external_page_still_reads_a_markup_table_on_such_a_page():
    html = ("<h2>Registration fees (GBP)</h2><table><tr><th>Category</th><th>Fee</th></tr>"
            "<tr><td>Consultant</td><td>£270</td></tr><tr><td>Student</td><td>£20</td></tr></table>")
    tiers, how = _external_page_tiers(PCC_DAYS, html)
    assert how == "table" and {t["price_gbp"] for t in tiers} == {270.0, 20.0}


@pytest.mark.parametrize("text", [
    "Venue: BMA House Pricing: Medical Students - £10 Nurses, Pharmacists, AHPs - £35 NHS Consultants - £125 Accreditation",
    "Registration fees. Member - EUR 300 Student - EUR 170 Nurse - EUR 90",
    "Registration fees. Regular Member $ 799 Price Until June Student Member $ 399 Price Until June",
    "Registration Ends: April 5, 2027 Speaker (In-Person) $699 $799 $899 Poster Presentation (In-Person) $499",
    "Registration fees Member £300 per person Student £150 per person",
    "Registration fees Day pass £100 Two-day pass £180 Whole congress £250",
])
def test_label_before_pages_are_still_read(text):
    assert _price_tail_layout(text) is None
    assert _flat_text_price_sweep(text)


def test_qualifier_far_from_the_next_price_is_not_glued():
    filler = "x " * 80
    text = f"Registration fees Member £300 for 1 day {filler} Student £150 Trainee £120"
    assert _price_tail_layout(text) is None


def test_qualifier_after_the_last_price_is_harmless():
    assert _price_tail_layout("Registration fees Member £300 Student £150 for 1 day") is None
