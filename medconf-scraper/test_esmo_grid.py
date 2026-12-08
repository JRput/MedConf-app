"""Brief F item 2: ESMO registration grid read from the Nuxt payload by the table-driven parser (no browser),
the legacy flattened-text parser is gone, and every tier carries the grid metadata fee_rules.check_grid verifies.

Fixture: test_fixtures/esmo_io_2026_registration_payload_2026-12-08.html (the four <table> strings of the live
/registration page payload, saved 2026-12-08, public organiser page, nothing personal).
Contract text fixture: test_fixtures/contract/esmo_io_2026_registration.txt (rendered innerText of the same page).
"""
import re
from pathlib import Path

import fee_rules
from extractors import esmo
from extractors.esmo import (
    _pricing_from_registration_payload,
    _pricing_from_registration_text,
    _unescape_json_html,
    registration_tables_text,
)

FIX = Path(__file__).parent / "test_fixtures"
PAYLOAD = (FIX / "esmo_io_2026_registration_payload_2026-12-08.html").read_text()
TEXT = (FIX / "contract" / "esmo_io_2026_registration.txt").read_text()

# ESMO IO 2026 (row 883): the nine rows of the page, in order, with their Early / Late / Full prices.
GRID = {
    "ESMO Member": (495, 585, 745),
    "ESMO Member Industry": (780, 860, 950),
    "ESMO Member Developing Countries": (240, 270, 375),
    "ESMO Member in Training": (240, 270, 310),
    "ESMO Member Undergraduate Student": (205, 235, 275),
    "ESMO Member Nurse": (220, 250, 290),
    "ESMO Member Patient Advocate": (205, 235, 275),
    "Non-Member Academia & Other (non-Industry)": (750, 865, 970),
    "Non-Member Industry": (1040, 1150, 1270),
}
COLS = ("Early registration", "Late registration", "Full registration")


def _payload_tiers():
    return _pricing_from_registration_payload(_unescape_json_html(PAYLOAD))


def test_row_883_is_27_correct_tiers_from_the_payload():
    tiers = _payload_tiers()
    assert len(tiers) == 27
    got = {t["tier_label"]: t["price_gbp"] for t in tiers}
    for row, prices in GRID.items():
        for col, price in zip(COLS, prices):
            assert got[f"{col} · {row}"] == float(price), (col, row)
    assert {t["currency"] for t in tiers} == {"EUR"}
    assert not any(t["tier_label"].endswith("Registration fee") or t["tier_label"].lower().startswith("registration fee") for t in tiers)


def test_the_label_shift_is_gone():
    """The stored bug: 'ESMO Member Industry' was stored as 'ESMO Member' (780/860/950) and a header cell 'Registration fee' took row 1."""
    got = {t["tier_label"]: t["price_gbp"] for t in _payload_tiers()}
    assert got["Early registration · ESMO Member Industry"] == 780.0
    assert got["Full registration · Non-Member Industry"] == 1270.0          # never found by the legacy parser
    assert got["Early registration · ESMO Member"] == 495.0
    assert len({k for k in got if k.endswith("· ESMO Member")}) == 3          # one price per timeframe, no duplicates


def test_payload_and_rendered_text_agree_exactly():
    a = [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in _payload_tiers()]
    b = [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in _pricing_from_registration_text(TEXT)]
    assert a == b
    assert {d for _, _, d in a if d} == {"2026-10-14"}


def test_other_fees_and_press_tables_yield_nothing():
    texts = registration_tables_text(_unescape_json_html(PAYLOAD))
    assert len(texts) == 4
    assert _pricing_from_registration_text(texts[0]) == []                    # the day schedule
    assert _pricing_from_registration_text(texts[2]) == []                    # "Other registration fees"
    assert _pricing_from_registration_text(texts[3]) == []                    # press accreditation, free of charge


def test_grid_metadata_is_complete_and_the_contract_accepts_it():
    tiers = _payload_tiers()
    for t in tiers:
        assert t["_grid_id"] == "esmo-registration"
        assert t["_grid_rows"] == 9 and t["_grid_cols"] == 3
        assert 0 <= t["_grid_row"] < 9
        assert t["_grid_col_label"] in COLS
        assert t["_grid_row_label"] in GRID
    assert [t["_grid_row"] for t in tiers[:6]] == [0, 0, 0, 1, 1, 1]
    assert fee_rules.check_grid(tiers) == []


def test_check_grid_rejects_the_legacy_shifted_set():
    """The stored row-883 shape: labels one row behind their prices."""
    shifted = [
        {"tier_label": "Registration fee · Early", "price_gbp": 495.0, "currency": "EUR", "_grid_id": "g", "_grid_rows": 2,
         "_grid_cols": 1, "_grid_row": 0, "_grid_row_label": "ESMO Member Industry", "_grid_col_label": "Early"},
        {"tier_label": "ESMO Member · Early", "price_gbp": 780.0, "currency": "EUR", "_grid_id": "g", "_grid_rows": 2,
         "_grid_cols": 1, "_grid_row": 1, "_grid_row_label": "Non-Member Industry", "_grid_col_label": "Early"},
    ]
    assert {r for _, r, _ in fee_rules.check_grid(shifted)} == {fee_rules.GRID_LABEL_NOT_OWN_ROW}


def test_legacy_parser_is_deleted():
    assert not hasattr(esmo, "_pricing_from_esmo_fee_table")


def test_extract_detail_prefers_the_payload_over_the_browser(monkeypatch):
    """The registration page answers 200 with its payload: tiers come from it, the browser's registration step is skipped."""
    calls = []

    class Resp:
        def __init__(self, text, code=200):
            self.text, self.status_code = text, code

        def raise_for_status(self):
            pass

    class Client:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False

        def get(self, url, *a, **k):
            calls.append(url)
            return Resp(PAYLOAD if url.endswith("/registration") else "<html></html>")

    monkeypatch.setattr(esmo.httpx, "Client", Client)
    monkeypatch.setattr(esmo, "_fetch_kontent_by_slugs", lambda slugs: {})
    ex = esmo.ESMOExtractor({"id": 17, "source_name": "ESMO"})
    ex.browser = None
    out = ex.extract_detail(None, {"title": "ESMO Immuno-Oncology & Advanced Therapies Congress 2026",
                                   "source_url": "https://www.esmo.org/meeting-calendar/esmo-immuno-oncology-advanced-therapies-congress-2026"},
                            lambda p: None)
    assert any(c.endswith("/registration") for c in calls)
    assert len(out["pricing_tiers"]) == 27
    assert all(t["_grid_id"] for t in out["pricing_tiers"])
