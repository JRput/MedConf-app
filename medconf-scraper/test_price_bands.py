"""Price bands with FIXED rates (never live ECB data)."""
import pytest

from price_bands import band

RATES = {"GBP": 1, "USD": 0.79, "EUR": 0.85, "SGD": 0.59}


def test_sgd_156_is_under_100():          # 0.59 * 156 = 92.04
    assert band(156, "SGD", RATES) == "under-100"


def test_usd_450_is_300_500():            # 355.5
    assert band(450, "USD", RATES) == "300-500"


def test_eur_120_is_100_300():            # 102
    assert band(120, "EUR", RATES) == "100-300"


def test_free_any_currency():
    assert band(0, "GBP", RATES) == "free"
    assert band(0, "HKD", {}) == "free"   # free needs no rate


def test_null_price_unknown():
    assert band(None, "GBP", RATES) == "unknown"


def test_missing_rate_unknown():
    assert band(200, "BRL", RATES) == "unknown"
    assert band(200, None, RATES) == "unknown"


@pytest.mark.parametrize("price,expected", [
    (99.99, "under-100"), (100, "100-300"), (299.99, "100-300"),
    (300, "300-500"), (499.99, "300-500"), (500, "over-500"), (2500, "over-500"),
])
def test_gbp_boundaries(price, expected):
    assert band(price, "GBP", RATES) == expected


def test_boundary_after_conversion():
    assert band(500 / 0.5, "XXX", {"XXX": 0.5}) == "over-500"   # exactly 500 GBP
    assert band(200, "XXX", {"XXX": 0.5}) == "100-300"          # exactly 100 GBP


def test_nonpositive_rate_unknown():
    assert band(200, "USD", {"USD": 0}) == "unknown"
    assert band(200, "USD", {"USD": -0.5}) == "unknown"
    assert band(0, "USD", {"USD": 0}) == "free"
