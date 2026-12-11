"""FR1: find_amounts keeps EVERY amount on a suffix-currency line ("130€ 250€")."""
import pytest
from money import find_amounts, parse_amount

CASES = [
    ("130€ 250€", [(130, "EUR"), (250, "EUR")]),
    ("130 € 250 €", [(130, "EUR"), (250, "EUR")]),
    ("130 EUR 250 EUR", [(130, "EUR"), (250, "EUR")]),
    ("130 EUR / 250 EUR", [(130, "EUR"), (250, "EUR")]),
    ("1.200€ 950€", [(1200, "EUR"), (950, "EUR")]),
    ("130€ 250€ 300€", [(130, "EUR"), (250, "EUR"), (300, "EUR")]),
    # unchanged behaviour
    ("£100 £200", [(100, "GBP"), (200, "GBP")]),
    ("€130 €250", [(130, "EUR"), (250, "EUR")]),
    ("$765 $525", [(765, "USD"), (525, "USD")]),
    ("EUR 130 EUR 250", [(130, "EUR"), (250, "EUR")]),
]


@pytest.mark.parametrize("text,expected", CASES)
def test_all_amounts_kept(text, expected):
    got = [(m.amount, m.currency) for m in find_amounts(text)]
    assert got == [(float(a), c) for a, c in expected]


def test_parse_amount_first_wins():
    m = parse_amount("130€ 250€")
    assert (m.amount, m.currency) == (130.0, "EUR")
