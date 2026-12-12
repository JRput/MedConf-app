"""FX1 H1: a suffix currency handed back to the earlier number does not turn a label number + price into thousands."""
import pytest

import money


def amts(t):
    return [(m.amount, m.currency) for m in money.find_amounts(t)]


@pytest.mark.parametrize("text,expected", [
    ("Up to 31/01 450 € 500 €", [(450.0, "EUR"), (500.0, "EUR")]),
    ("Group of 10 450 € 400 €", [(450.0, "EUR"), (400.0, "EUR")]),
    ("Ticket 2 300 € 400 €", [(300.0, "EUR"), (400.0, "EUR")]),
    ("Nights 3 450 € 500 €", [(450.0, "EUR"), (500.0, "EUR")]),
])
def test_label_number_before_a_handed_back_suffix_is_not_a_thousands_group(text, expected):
    assert amts(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("130€ 250€", [(130.0, "EUR"), (250.0, "EUR")]),                 # IUSTI
    ("250 Euro 350 Euro", [(250.0, "EUR"), (350.0, "EUR")]),         # ESHRE
    ("675 € 750 €", [(675.0, "EUR"), (750.0, "EUR")]),               # PCR
    ("Meeting 2027 £220 £240", [(220.0, "GBP"), (240.0, "GBP")]),    # BSO (old failure)
    ("Band 5 £ 100 £ TBC", [(100.0, "GBP")]),
    ("FY1 £ 50 £ TBC", [(50.0, "GBP")]),
    ("Workshop 12 € 150 € TBC", [(150.0, "EUR")]),
    ("1 450 €", [(1450.0, "EUR")]),                                  # real thousands, no label word
    ("1 450 € 500 €", [(1450.0, "EUR"), (500.0, "EUR")]),
    ("Fee 1 450 € 1 600 €", [(1450.0, "EUR"), (1600.0, "EUR")]),     # both space-grouped: thousands kept
    ("EUR 1 200", [(1200.0, "EUR")]),
])
def test_vp1_and_old_failure_readings_unchanged(text, expected):
    assert amts(text) == expected
