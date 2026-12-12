"""VP1 (owner 2026-12-11, "Prices written with the currency after the number"): money.find_amounts attaches a currency to
a number only by STRUCTURE (cell boundary, touching, a run that ends in a suffix currency) - never a number that belongs to
a label ("Band 5", "FY1", "Day 1", "Workshop 12", a year), and "TBC" never yields an amount. Real lines from the reverted
FR1 attempt's three blind reviews (98cd4d5 / d16899a / 3558dfa) are the red cases. No network, no database.
"""
from __future__ import annotations

import os

import evidence
import money

HERE = os.path.dirname(__file__)


def amounts(text):
    return [(m.amount, m.currency) for m in money.find_amounts(text)]


# ---------------------------------------------------------------- the owner's lines
def test_suffix_currency_row_keeps_both_amounts():
    assert amounts("130€ 250€") == [(130.0, "EUR"), (250.0, "EUR")]
    assert amounts("130€ 250€ 300€") == [(130.0, "EUR"), (250.0, "EUR"), (300.0, "EUR")]
    assert amounts("100 € 200 €") == [(100.0, "EUR"), (200.0, "EUR")]
    assert amounts("Early 130€ Late 250€") == [(130.0, "EUR"), (250.0, "EUR")]
    assert amounts("€ 130 € 250") == [(130.0, "EUR"), (250.0, "EUR")]        # prefix style unchanged


def test_iusti_fixture_rows_keep_every_amount():
    text = evidence.text_from_html(open(os.path.join(HERE, "fixtures", "iusti_2026_fees.html")).read())
    rows = [ln for ln in text.split("\n") if ln.count(" EUR") == 3]
    assert len(rows) == 16
    for ln in rows:
        got = money.find_amounts(ln)
        assert len(got) == 3 and all(m.currency == "EUR" for m in got), ln
    assert amounts("IUSTI Member\t550 EUR\t600 EUR\t700 EUR") == [(550.0, "EUR"), (600.0, "EUR"), (700.0, "EUR")]
    assert amounts("Medical Industry Representative (not sponsoring)\t1200 EUR\t1500 EUR\t2000 EUR") == [
        (1200.0, "EUR"), (1500.0, "EUR"), (2000.0, "EUR")]


def test_band_level_fy_workshop_numbers_are_never_prices():
    assert amounts("Band 5 £ 100 £ TBC") == [(100.0, "GBP")]
    assert amounts("FY1 £ 50 £ TBC") == [(50.0, "GBP")]
    assert amounts("Workshop 12 € 150 € TBC") == [(150.0, "EUR")]
    # the same lines with a currency that may follow its number: the label number still never takes it
    assert amounts("Band 5 € 100 € TBC") == [(100.0, "EUR")]
    assert amounts("FY1 € 50 € TBC") == [(50.0, "EUR")]
    assert amounts("Workshop 12 € 150 €") == [(150.0, "EUR")]
    assert amounts("Level 2 € 80 €") == [(80.0, "EUR")]
    assert amounts("Module 3 € 450 €") == [(450.0, "EUR")]
    assert amounts("Part 2 CHF 300 CHF") == [(300.0, "CHF")]
    assert amounts("Day 1 € 150") == [(150.0, "EUR")]
    assert amounts("Module 3 450 EUR") == [(450.0, "EUR")]
    assert amounts("Day 1 350 € 400 €") == [(350.0, "EUR"), (400.0, "EUR")]


def test_years_are_never_prices():
    assert amounts("Meeting 2027 £220 £240") == [(220.0, "GBP"), (240.0, "GBP")]
    assert amounts("Meeting 2027 € 220 € 240") == [(220.0, "EUR"), (240.0, "EUR")]
    assert amounts("Meeting 2027 220 € 240 €") == [(220.0, "EUR"), (240.0, "EUR")]


def test_placeholders_never_produce_an_amount():
    for t in ("TBC", "to be confirmed", "£ TBC", "€ TBC", "Fees: TBC", "Registration fee to be confirmed", "EUR TBA"):
        assert money.find_amounts(t) == [], t
    # a run whose last currency precedes a placeholder is prefix style: the earlier bare number stays bare (old reading)
    assert amounts("130 € 250 € TBC") == [(250.0, "EUR")]


def test_a_count_after_the_token_does_not_take_it():
    assert amounts("2 days 300 € 3 days 400 €") == [(300.0, "EUR"), (400.0, "EUR")]


def test_attached_forms_read_on_both_sides():
    for t, want in (("£100", (100.0, "GBP")), ("100 €", (100.0, "EUR")), ("130€", (130.0, "EUR")),
                    ("EUR 130", (130.0, "EUR")), ("130 EUR", (130.0, "EUR")), ("250 Euro", (250.0, "EUR")),
                    ("CHF 300", (300.0, "CHF")), ("300 CHF", (300.0, "CHF"))):
        assert amounts(t) == [want], t
    assert amounts("Member of ESHRE 250 Euro 350 Euro") == [(250.0, "EUR"), (350.0, "EUR")]
    assert amounts("130€ 250") == [(130.0, "EUR")]                 # the token touches 130: 250 carries none
    assert amounts("130 €250") == [(250.0, "EUR")]


def test_pound_and_dollar_stay_prefix():
    assert amounts("Members 100 £200") == [(200.0, "GBP")]
    assert amounts("Members 100 $200") == [(200.0, "USD")]
    assert amounts("£250 members, £300 non-members") == [(250.0, "GBP"), (300.0, "GBP")]


def test_dual_currency_cells_pair_correctly():
    line = "Health Care Professionals (Prescribers)\t8 400 SEK / 795 EUR\t10 500 SEK / 990 EUR\t13 000 SEK / 1 230 EUR"
    assert amounts(line) == [(8400.0, "SEK"), (795.0, "EUR"), (10500.0, "SEK"), (990.0, "EUR"), (13000.0, "SEK"),
                             (1230.0, "EUR")]


def test_spans_cover_the_number_and_its_own_token():
    got = money.find_amounts("130€ 250€")
    assert [m.span for m in got] == [(0, 4), (5, 9)]
    got = money.find_amounts("Day 1 350 € 400 €")
    assert [("Day 1 350 € 400 €"[a:b]) for a, b in (m.span for m in got)] == ["350 €", "400 €"]


def test_narrative_magnitude_stays_refused():
    assert money.find_amounts("spent a record £14.7bn on children's services") == []
    assert amounts("a record 130€bn then 250€") == [(250.0, "EUR")]
    assert money.find_amounts("£14.7 billion") == []


def test_explicit_currency():
    assert money.explicit_currency("£50") == "GBP"
    assert money.explicit_currency("550 EUR") == "EUR"
    assert money.explicit_currency("$500") is None                 # bare $ is not unambiguous
    assert money.explicit_currency("500") is None
    assert money.explicit_currency("8 400 SEK / 795 EUR") is None
