"""fetch_fx_rates.py: sanity bands, bounded read, no custom User-Agent. No network."""
from decimal import Decimal

import pytest

import fetch_fx_rates as fx


def _rates(eur_gbp="0.85", usd="1.10"):
    return fx.to_gbp_rates({"EUR": Decimal(1), "GBP": Decimal(eur_gbp), "USD": Decimal(usd)})


def test_good_rates_validate():
    fx.validate(_rates())


@pytest.mark.parametrize("eur_gbp,usd", [("0.50", "0.90"), ("1.30", "1.50")])
def test_eur_outside_the_band_is_rejected(eur_gbp, usd):
    with pytest.raises(ValueError, match="EUR/GBP"):
        fx.validate(_rates(eur_gbp=eur_gbp, usd=usd))


def test_usd_outside_the_band_is_rejected():
    with pytest.raises(ValueError, match="USD/GBP"):
        fx.validate(_rates(usd="0.30"))


def test_fetch_sets_no_custom_user_agent_and_caps_the_read(monkeypatch):
    seen = {}

    class _R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n=-1):
            seen["n"] = n
            return b"<x/>"

    def fake_urlopen(req, timeout=None):
        seen["req"] = req
        return _R()

    monkeypatch.setattr(fx.urllib.request, "urlopen", fake_urlopen)
    assert fx.fetch_xml() == b"<x/>"
    assert isinstance(seen["req"], str)               # a bare URL: no Request object, so no custom headers
    assert seen["n"] == 1_000_000


def test_workflow_is_least_privilege():
    from pathlib import Path
    wf = (Path(__file__).resolve().parent.parent / ".github/workflows/refresh-fx-rates.yml").read_text()
    assert "contents: read" in wf and "timeout-minutes: 10" in wf
