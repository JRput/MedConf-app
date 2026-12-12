"""FX1 M2: with no year in the listing title, the organiser's start must sit within 1 month before .. 18 months after the
calendar's start, else the calendar's values stay. Offline (fixtures oa2_*)."""
import datetime as _dt
from datetime import date
from pathlib import Path

import pytest

import robots_gate
import safe_fetch
from extractors import organiser_page as op

FX = Path(__file__).parent / "fixtures"
EVENT = (FX / "oa2_organiser_event.html").read_text()        # organiser range 14 May 2027
ORG = "https://congress.example.org/mpec"
NOYEAR = "Mediterranean Paediatric Emergency Congress"
TODAY = date(2026, 12, 12)


class _FrozenDate(_dt.date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 12)


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(op, "date", _FrozenDate)
    real = safe_fetch.check_url_safe
    monkeypatch.setattr(safe_fetch, "check_url_safe",
                        lambda u: (True, "") if (u or "").startswith("https://congress.example.org") else real(u))
    monkeypatch.setattr(robots_gate, "allowed", lambda u: True)
    monkeypatch.setattr(robots_gate, "pace", lambda u: None)


def test_no_title_year_far_organiser_date_is_refused():
    facts, info = op.judge(EVENT, ORG, NOYEAR, None, today=TODAY, listed_start="2025-06-01")      # +23 months
    assert facts is None and "outside" in info["reason"]
    facts, info = op.judge(EVENT, ORG, NOYEAR, None, today=TODAY, listed_start="2027-07-01")      # 1.5 months before
    assert facts is None and "outside" in info["reason"]


def test_no_title_year_near_organiser_date_wins():
    for ls in ("2026-12-11", "2025-11-14", "2027-06-14", None):          # +5, +18, -1 months; unknown start = no window
        facts, info = op.judge(EVENT, ORG, NOYEAR, None, today=TODAY, listed_start=ls)
        assert facts and facts["start_date"] == "2027-05-14", (ls, info)


def test_title_year_keeps_the_oa2_rule_only():
    facts, _ = op.judge(EVENT, ORG, NOYEAR + " 2027", None, today=TODAY, listed_start="2025-01-01")
    assert facts and facts["start_date"] == "2027-05-14"


def test_apply_uses_the_shell_start_when_no_start_date_is_passed():
    res = {"start_date": "2024-05-01", "end_date": "2024-05-01", "city": "Dubai"}
    sh = {"title": NOYEAR, "start_date": "2024-05-01"}
    assert op.apply_organiser_page(res, ORG, NOYEAR, own_hosts=("society.org",), fetch=lambda u: EVENT, label="T",
                                   strict=False, shell=sh) is None
    assert res["start_date"] == "2024-05-01" and sh["start_date"] == "2024-05-01"      # calendar values kept
    res = {"start_date": "2026-12-11", "end_date": "2026-12-11", "city": "Dubai"}
    sh = {"title": NOYEAR, "start_date": "2026-12-11"}
    assert op.apply_organiser_page(res, ORG, NOYEAR, own_hosts=("society.org",), fetch=lambda u: EVENT, label="T",
                                   strict=False, shell=sh) is not None
    assert res["start_date"] == "2027-05-14"
