"""Merge of the two pricing methods (18 Dec 2026, PRICING_FALLBACK_SOURCES): on a switched-on source the pricing step's
proven read wins; when it finds nothing and refused nothing, the source's own reader's fresh result is used (map ignore
words removed, then the usual contract checks); otherwise the stored prices stay and a new event is flagged."""
import os

os.environ.setdefault("SUPABASE_URL", "http://127.0.0.1:9")
os.environ.setdefault("SUPABASE_KEY", "x")
os.environ.setdefault("KIMI_API_KEY", "x")

import pytest  # noqa: E402

import llm_agent  # noqa: E402
from extractors import pricing_step as P  # noqa: E402
from extractors.pricing_maps_test import TEST_MAPS  # noqa: E402
from extractors.pricing_step import PriceRead, read_prices, NOT_FOUND  # noqa: E402

OLD = [{"tier_label": "Delegate", "price_gbp": 250.0, "currency": "GBP"},
       {"tier_label": "Conference dinner", "price_gbp": 85.0, "currency": "GBP"},
       {"tier_label": "Member · Lunch (optional)", "price_gbp": 35.75, "currency": "GBP"}]


def _agent(monkeypatch, res, *, fallback="60", on="60"):
    monkeypatch.setenv("PRICING_MAP_SOURCES", on)
    monkeypatch.setenv("PRICING_FALLBACK_SOURCES", fallback)
    agent = llm_agent.AgentLoop.__new__(llm_agent.AgentLoop)
    agent.source, agent.extractor, agent.browser = {"id": 60}, None, None
    monkeypatch.setattr(agent, "_pricing_map_mode", lambda: "on", raising=False)
    monkeypatch.setattr(P, "read_prices", lambda *a, **k: res)
    merged = {"conference_name": "X", "pricing_tiers": [dict(t) for t in OLD]}
    agent._apply_pricing_map(merged, "https://x.org/e", "<html></html>", "https://x.org/e", [])
    return merged


def test_proven_read_wins(monkeypatch):
    new = [{"tier_label": "Delegate", "price_gbp": 275.0, "currency": "GBP"}]
    m = _agent(monkeypatch, PriceRead("page", tiers=new, complete=True))
    assert m["pricing_tiers"] == new and m["_pricing_map_complete"] is True


def test_nothing_found_uses_the_readers_result_without_ignored_rows(monkeypatch):
    m = _agent(monkeypatch, PriceRead("page", complete=False, notes=["no prices parsed at the mapped page"]))
    assert [t["tier_label"] for t in m["pricing_tiers"]] == ["Delegate"]
    assert m["_pricing_map"]["fallback"] == 1
    assert "_pricing_read_incomplete" not in m and "_pricing_map_complete" not in m


def test_a_refusal_keeps_the_stored_prices(monkeypatch):
    m = _agent(monkeypatch, PriceRead("page", complete=False, refused=True))
    assert "pricing_tiers" not in m and m["_pricing_read_incomplete"] is True and m["_pricing_unproven"] is True


@pytest.mark.parametrize("fallback,on", [("", "60"), ("41", "60")])
def test_without_the_switch_nothing_changes(monkeypatch, fallback, on):
    m = _agent(monkeypatch, PriceRead("page", complete=False), fallback=fallback, on=on)
    assert "pricing_tiers" not in m and m["_pricing_read_incomplete"] is True


def test_fallback_switch_needs_the_map_switch(monkeypatch):
    import pricing_switch
    monkeypatch.setenv("PRICING_FALLBACK_SOURCES", "60")
    monkeypatch.setenv("PRICING_MAP_SOURCES", "")
    assert pricing_switch.pricing_fallback_on(60) is False
    monkeypatch.setenv("PRICING_MAP_SOURCES", "60")
    assert pricing_switch.pricing_fallback_on(60) is True


def test_hidden_tab_refusal_marks_the_read_refused(monkeypatch):
    """RSM: the non-member tab is hidden; the plain-table reader refuses, so the old reader may not fill in"""
    page = ("<main><section class='o-tabs__tab'><h3>Member</h3><table>"
            "<tr><td>RSM Fellow</td><td>£0</td></tr></table></section>"
            "<section class='o-tabs__tab' hidden='hidden'><h3>Non - Member</h3><table>"
            "<tr><td>Resident Doctor</td><td>£55</td></tr></table></section></main>")
    monkeypatch.setattr(P, "_AI", [lambda prompt: '{"tiers": []}'])
    res = read_prices(TEST_MAPS[3], page, "https://www.rsm.ac.uk/events/x/", fetch=lambda u: NOT_FOUND)
    assert not res.complete and res.refused, res.notes


def test_bot_check_page_is_a_refusal():
    from extractors.pricing_map import PricingMap
    page = "<html><title>Just a moment...</title><body>Checking your browser before accessing. cf-challenge</body></html>"
    res = read_prices(PricingMap(location="page"), page, "https://x.org/e", fetch=lambda u: NOT_FOUND)
    assert P._is_challenge(page) and not res.complete and res.refused


def test_plain_nothing_is_not_a_refusal():
    from extractors.pricing_map import PricingMap
    res = read_prices(PricingMap(location="page"), "<html><body><p>Programme to follow.</p></body></html>",
                      "https://x.org/e", fetch=lambda u: NOT_FOUND)
    assert not res.complete and not res.refused


# ---- the shared parser (society readers) gets the new table reader: captions on clashes, plain tables as fallback ----

def test_shared_parser_puts_captions_only_on_clashing_labels():
    from extractors.pricing_tables import parse_pricing_tables
    html = """<h3>Registration fees</h3><p>Early bird registration: until 1 March</p><table>
<tr><td>Member</td><td>£100</td></tr><tr><td>Student</td><td>£40</td></tr></table>
<p>Standard registration</p><table><tr><td>Member</td><td>£150</td></tr><tr><td>Student</td><td>£40</td></tr></table>"""
    got = {(t["tier_label"], t["price_gbp"]) for t in parse_pricing_tables(html)}
    assert ("Early bird registration · Registration fees · Member", 100.0) in got
    assert ("Standard registration · Registration fees · Member", 150.0) in got
    assert ("Registration fees · Student", 40.0) in got   # same price in both tables: label untouched


def test_shared_parser_reads_a_plain_price_table_with_no_fee_heading():
    from extractors.pricing_tables import parse_pricing_tables
    html = "<h2>About the day</h2><table><tr><td>Non-member all grades</td><td>£240</td></tr></table>"
    got = parse_pricing_tables(html)
    assert [(t["price_gbp"], t["currency"]) for t in got] == [(240.0, "GBP")]
    assert parse_pricing_tables(html, plain_fallback=False) == []
