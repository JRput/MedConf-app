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


# ---- dry-run round 2 (19 Dec 2026) ----

def test_vat_inclusive_bracket_amount_is_the_price():
    from extractors.pricing_step import _vat_inclusive
    page = "standard delegate £295.00 (£354.00) nhs delegate £195.00 (£234.00)"
    assert _vat_inclusive("£295.00", page)[0] == "£354.00"
    assert _vat_inclusive("£295.00 (£354.00)", page)[0] == "£354.00"
    # a bracket that is not price + 20 % VAT is left alone
    assert _vat_inclusive("£100", "member £100 (£150 non-member)")[0] == "£100"


def test_reader_wins_when_it_holds_every_step_amount_and_more(monkeypatch):
    import pricing_switch
    from llm_agent import AgentLoop as LLMAgent
    from extractors.pricing_map import PricingMap
    from extractors.pricing_step import PriceRead
    monkeypatch.setenv("PRICING_MAP_SOURCES", "all")
    monkeypatch.setenv("PRICING_FALLBACK_SOURCES", "all")
    agent = LLMAgent.__new__(LLMAgent)
    agent.source = {"id": 14}
    pmap = PricingMap(location="page")
    t = lambda label, p: {"tier_label": label, "price_gbp": p, "currency": "GBP"}
    res = PriceRead(location="page", tiers=[t("Member", 330.0), t("Non-member", 600.0)], complete=True)
    reader = [t("Member", 330.0), t("Non-member", 600.0), t("Per day charge", 220.0)]
    assert agent._reader_richer(reader, pmap, res) == reader
    # the reader missing one of the step's amounts: the step's read stands
    assert agent._reader_richer([t("Member", 330.0), t("Per day charge", 220.0)], pmap, res) == []
    # same amounts, no more: the step's read stands
    assert agent._reader_richer(reader[:2], pmap, res) == []


def test_reader_only_sources_have_no_map():
    from extractors.pricing_maps import map_for
    assert map_for(3) is None and map_for(49) is None and map_for(116) is None
    assert map_for(14) is not None


class _FakeMessages:
    def __init__(self, text):
        self.text, self.calls = text, []

    def create(self, **kw):
        self.calls.append(kw)
        block = type("B", (), {"type": "text", "text": self.text})()
        return type("R", (), {"content": [block], "stop_reason": "end_turn"})()


class _FakeAnthropic:
    def __init__(self, text):
        self.messages = _FakeMessages(text)

    def with_options(self, **kw):
        return self


def test_haiku_provider_answers_the_pricing_ai_call(monkeypatch):
    import haiku_client
    from extractors import pricing_step as P
    fake = _FakeAnthropic('{"tiers": []}')
    monkeypatch.setenv("PRICING_AI_PROVIDER", "haiku")
    monkeypatch.setattr(haiku_client, "_ADAPTER", [haiku_client.HaikuAsOpenAI(fake)])
    assert P._ai_call("prompt") == '{"tiers": []}'
    sent = fake.messages.calls[0]
    assert sent["model"] == "claude-haiku-5-5" and sent["messages"][0]["content"] == "prompt"


def test_haiku_vision_swap_is_restored(monkeypatch):
    import haiku_client
    import llm_client
    import vision
    fake = _FakeAnthropic("{}")
    monkeypatch.setattr(haiku_client, "_ADAPTER", [haiku_client.HaikuAsOpenAI(fake)])
    before = (vision._client, list(llm_client._CHAINS["vision"]))
    with haiku_client.vision_on_haiku():
        assert llm_client._CHAINS["vision"] == ["claude-haiku-5-5"]
        assert vision._client is haiku_client._ADAPTER[0]
    assert (vision._client, list(llm_client._CHAINS["vision"])) == before
    msgs = haiku_client.HaikuAsOpenAI._content([{"type": "text", "text": "t"},
                                                {"type": "image_url", "image_url": {"url": "data:image/png;base64,QUJD"}}])
    assert msgs[1] == {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}}
