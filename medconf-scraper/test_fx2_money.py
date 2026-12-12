"""FX2 N1: money.py's FX1 hand-back cut truncated a LABELLED space-grouped thousand ("Members 1 150 € 750 €" -> 150). The cut
now applies only in a counter / date context (a counter word, "of", "ticket(s)", "night(s)", "x", a trailing "/", a date
token) - never after any word."""
import pytest

import money


def amounts(s):
    return [(float(m.amount), m.currency) for m in money.find_amounts(s)]


@pytest.mark.parametrize("text,want", [
    ("Members 1 150 € 750 €", [(1150.0, "EUR"), (750.0, "EUR")]),
    ("Physicians\t1 450 €\t600 €", [(1450.0, "EUR"), (600.0, "EUR")]),
    ("Physicians 1 150,00 € 750,00 €", [(1150.0, "EUR"), (750.0, "EUR")]),
    ("Members 1 200 CHF 600 CHF", [(1200.0, "CHF"), (600.0, "CHF")]),
    ("Delegate 2 950 € 950 €", [(2950.0, "EUR"), (950.0, "EUR")]),
])
def test_labelled_space_grouped_thousand_is_kept(text, want):
    assert amounts(text) == want


@pytest.mark.parametrize("text,want", [
    ("Up to 31/01 450 € 500 €", [(450.0, "EUR"), (500.0, "EUR")]),
    ("Group of 10 450 € 400 €", [(450.0, "EUR"), (400.0, "EUR")]),
    ("Ticket 2 300 € 400 €", [(300.0, "EUR"), (400.0, "EUR")]),
    ("Nights 3 450 € 500 €", [(450.0, "EUR"), (500.0, "EUR")]),
    ("2 x 450 € 500 €", [(450.0, "EUR"), (500.0, "EUR")]),
    ("until 31 Jan 450 € 500 €", [(450.0, "EUR"), (500.0, "EUR")]),
    ("130€ 250€", [(130.0, "EUR"), (250.0, "EUR")]),                                  # IUSTI
    ("250 Euro 350 Euro", [(250.0, "EUR"), (350.0, "EUR")]),                          # ESHRE
    ("675 € 750 €", [(675.0, "EUR"), (750.0, "EUR")]),                                # PCR
    ("1 450 €", [(1450.0, "EUR")]),
    ("Fee 1 450 € 1 600 €", [(1450.0, "EUR"), (1600.0, "EUR")]),
    ("Meeting 2027 £220 £240", [(220.0, "GBP"), (240.0, "GBP")]),                     # BSO
    ("Band 5 £ 100 £ TBC", [(100.0, "GBP")]),
    ("FY1 £ 50 £ TBC", [(50.0, "GBP")]),
    ("Workshop 12 € 150 € TBC", [(150.0, "EUR")]),
])
def test_counter_and_date_contexts_still_cut(text, want):
    assert amounts(text) == want
