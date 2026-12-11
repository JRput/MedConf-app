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


LABEL_CASES = [
    ("Day 1 € 150 € 200", [(150, "EUR"), (200, "EUR")]),
    ("Option 1 EUR 300 EUR 400", [(300, "EUR"), (400, "EUR")]),
    ("2027 € 350 € 450", [(350, "EUR"), (450, "EUR")]),
    ("Lecture 4 $ 20 $ 40", [(20, "USD"), (40, "USD")]),
    ("Group 5 USD 100 USD 200", [(100, "USD"), (200, "USD")]),
    ("Dinner ticket 18th March 2027 £49 £49", [(49, "GBP"), (49, "GBP")]),
]


@pytest.mark.parametrize("text,expected", LABEL_CASES)
def test_label_number_is_not_a_price(text, expected):
    got = [(m.amount, m.currency) for m in find_amounts(text)]
    assert got == [(float(a), c) for a, c in expected]


def test_bso_row_from_fixture():
    import re, pathlib
    html = (pathlib.Path(__file__).parent / "test_fixtures" / "ent_uk_event_bso.html").read_text(errors="ignore")
    rows = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r)).strip() for r in re.findall(r"<tr.*?</tr>", html, re.S | re.I)]
    row = next(r for r in rows if "Allied Professional Member Delegate fee" in r and "220.00" in r)
    assert [m.amount for m in find_amounts(row)][-2:] == [220.0, 240.0]
    assert 2027.0 not in [m.amount for m in find_amounts(row)]
    # the exact tab-separated one-line form the reviewer used
    line = "Allied Professional Member Delegate fee, BSO Annual Meeting 2027\t£220.00\t£240.00"
    assert [(m.amount, m.currency) for m in find_amounts(line)] == [(220.0, "GBP"), (240.0, "GBP")]


PLACEHOLDER_CASES = [
    ("Day 1 € 150 € TBC", [150]),
    ("Workshop 2\t€ 50\t€ -", [50]),
    ("Module 3 £ 120 £ n/a", [120]),
    ("Session 2 $ 75 $ —", [75]),
    ("IUSTI Member\t550 EUR\t600 EUR\t700 EUR", [550, 600, 700]),
    ("130€ 1 250€", [130, 1250]),
]


@pytest.mark.parametrize("text,expected", PLACEHOLDER_CASES)
def test_placeholder_trailing_cell(text, expected):
    assert [m.amount for m in find_amounts(text)] == [float(a) for a in expected]


def test_fee_rules_sweep_workshop_12():
    import fee_rules
    out = fee_rules.scan_ticket_amounts("Registration fees\nDelegate\tEarly\tLate\nWorkshop 12\t€ 150\t€ TBC\n")
    flat = repr(out)
    assert "150" in flat and "12.0" not in flat.replace("150.0", "")
