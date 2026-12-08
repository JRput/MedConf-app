"""R3: a society's per-candidate charge to its course centres is never a pricing tier."""
import os
import random
from types import SimpleNamespace

import pytest

from centre_charge import is_centre_charge_text as is_cc
from test_support_remediator_db import remediator_db_bridge  # noqa: F401  (F4: writes go through database.py)

REAL = [
    "Course fees are decided locally by the Course Centre; Resuscitation Council UK only charges the Course Centre",
    "Course fees are decided locally by the course centre; Resuscitation Council UK only charges the course centre",
    "Course fees are set locally by individual centres. Resuscitation Council UK charges centres",
    "Per candidate fee paid by the centre",
    "Centre registration fee",
]
GENUINE = ["Course fee £35 (incl. VAT)", "£250 per candidate", "Members £120", "Non-member · Early bird",
           "Registration · Centre for Medical Education", "Student", "Standard registration fee",
           "Consultant · Late fee", "Course centre accommodation", "Delegate fee per candidate"]

PAGE_TEXT = ("The first step is to find a course centre near you.\n"
             "Course fees are decided locally by the course centre; Resuscitation Council UK only charges "
             "the course centre £31.57 per candidate registration and £19.80 per NLS manual.\n")
PAGE_HTML = "<html><body><p>" + PAGE_TEXT.replace("\n", "</p><p>") + "</p></body></html>"


def test_positives():
    assert all(is_cc(t) for t in REAL)
    assert is_cc("COURSE FEES ARE SET LOCALLY")
    assert is_cc("£31.57 per candidate registration and £19.80 per NLS manual")


def test_negatives():
    assert not any(is_cc(t) for t in GENUINE)
    assert not is_cc(None) and not is_cc("") and not is_cc(5)


def test_real_tier_labels_do_not_match():
    if not os.path.exists(".env"):
        pytest.skip("no .env")
    from dotenv import load_dotenv
    load_dotenv(".env")
    from supabase import create_client
    try:
        sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
        rows = sb.table("pricing_tiers").select("tier_label").limit(1000).execute().data
    except Exception:  # noqa: BLE001
        pytest.skip("db unreachable")
    labels = [r["tier_label"] for r in rows if "locally" not in r["tier_label"].lower()]
    assert len(labels) >= 30
    for lab in random.Random(7).sample(labels, 30):
        assert not is_cc(lab), lab


# ------------------------------------------------------------ discovery
def test_discovery_sweep_and_fees_from_drop_it():
    from extractors import discovery as D
    assert D._money_sweep(PAGE_TEXT) == []
    tiers, _how = D._fees_from(PAGE_HTML, PAGE_TEXT)
    assert tiers == []


def test_discovery_clean_tiers_drops_it_keeps_real():
    from extractors import discovery as D
    got = D._clean_tiers([
        {"tier_label": REAL[0], "price_gbp": 31.57, "currency": "GBP"},
        {"tier_label": "Members", "price_gbp": 120, "currency": "GBP"}])
    assert [t["tier_label"] for t in got] == ["Members"]


# ------------------------------------------------------------ pricing_tables
def test_pricing_tables_drops_it():
    from extractors import pricing_tables as P
    html = ("<h2>Fees</h2><table><tr><th>Item</th><th>Price</th></tr>"
            f"<tr><td>{REAL[0]}</td><td>£31.57</td></tr>"
            "<tr><td>Members</td><td>£120</td></tr></table>")
    got = P.parse_pricing_tables(html, default_currency="GBP")
    assert not any("locally" in t["tier_label"] for t in got)


# ------------------------------------------------------------ remediator
def test_explorer_non_fee_text_and_llm_schema():
    from remediator import explorer as E
    assert E._is_non_fee_text(REAL[2])
    assert not E._is_non_fee_text("Members")
    got = E._llm_tiers_to_schema([{"tier_label": REAL[0], "price": 31.57, "currency": "GBP"},
                                  {"tier_label": "Members", "price": 120, "currency": "GBP"}])
    assert [t["tier_label"] for t in got] == ["Members"]


def test_remediator_pricing_sweep_drops_it():
    from remediator.fixers import pricing as F
    assert not any("locally" in t["tier_label"] for t in F._text_pricing_sweep(f"{REAL[0]} £31.57\nMembers £120\n"))
    assert not any("locally" in t["tier_label"] for t in F._text_pricing_sweep(PAGE_TEXT))
    assert [t["tier_label"] for t in F._text_pricing_sweep("Members £120\n")] == ["Members"]


def test_runner_write_boundary_drops_it(monkeypatch, remediator_db_bridge):
    from remediator import runner
    calls = []

    class SB:
        def rpc(self, name, params):
            calls.append(params)
            return SimpleNamespace(execute=lambda: SimpleNamespace(data=len(params["p_tiers"])))

    sb = SB()
    monkeypatch.setattr(runner, "_get_supabase", lambda: sb)
    only = [{"tier_label": REAL[0], "price_gbp": 31.57, "currency": "GBP"}]
    assert runner._patch_row(sb, 1, "pricing", only) is False and calls == []
    mixed = only + [{"tier_label": "Members", "price_gbp": 120, "currency": "GBP"}]
    runner._patch_row(sb, 1, "pricing", mixed)
    assert [t["tier_label"] for t in calls[0]["p_tiers"]] == ["Members"]
