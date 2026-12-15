"""Pricing fix (Dec 2026): switch, map and shared pricing step. Offline: pages are inline HTML, fetch is a stub."""
import pytest

import pricing_switch
from extractors.pricing_map import PricingMap
from extractors.pricing_step import read_prices

FEES = """<html><body><h1>Annual Congress 2027</h1>
<h2>Accommodation</h2><table><tr><th>Hotel</th><th>Rate</th></tr><tr><td>Single room</td><td>£150</td></tr></table>
<div class="tabs"><button>Programme</button><button>Registration fees</button></div>
<div class="panel"><h2>Registration fees</h2>
<table><tr><th>Category</th><th>Early</th><th>Standard</th></tr>
<tr><td>Member</td><td>£300</td><td>£400</td></tr>
<tr><td>Non-member</td><td>£450</td><td>£550</td></tr>
<tr><td>Cancellation fee</td><td>£50</td><td>£50</td></tr></table></div>
</body></html>"""


def labels(res):
    return sorted((t["tier_label"], t["price_gbp"], t["currency"]) for t in res.tiers)


# ---- switch ----
@pytest.mark.parametrize("on,cmp,sid,exp_on,exp_cmp", [
    ("", "", 5, False, False), ("all", "", 5, True, False), ("5,7", "", 7, True, False),
    ("5", "5", 5, True, False), ("", "5", 5, False, True), ("x,5", "", 5, False, False)])
def test_switch(monkeypatch, on, cmp, sid, exp_on, exp_cmp):
    monkeypatch.setenv("PRICING_MAP_SOURCES", on)
    monkeypatch.setenv("PRICING_COMPARE_SOURCES", cmp)
    assert pricing_switch.pricing_map_on(sid) is exp_on
    assert pricing_switch.pricing_compare_on(sid) is exp_cmp


# ---- map validation ----
def test_map_validation():
    with pytest.raises(ValueError):
        PricingMap(location="somewhere")
    with pytest.raises(ValueError):
        PricingMap(location="tab")
    with pytest.raises(ValueError):
        PricingMap(location="subpage")
    PricingMap(location="none")


# ---- step ----
def test_none_is_complete_and_empty():
    res = read_prices(PricingMap(location="none"), FEES, "https://x.org/c")
    assert res.complete and res.tiers == []


def test_tab_section_and_ignore():
    pm = PricingMap(location="tab", section="Registration fees", ignore=("cancellation",))
    res = read_prices(pm, FEES, "https://x.org/c")
    assert res.complete
    got = labels(res)
    assert all("Single room" not in l for l, _, _ in got)          # hotel table above the section is not read
    assert all("Cancellation" not in l for l, _, _ in got)
    assert {p for _, p, _ in got} == {300, 400, 450, 550}
    assert all(t["evidence_url"] == "https://x.org/c" and t["evidence_identity"] == "own_page" for t in res.tiers)


def test_missing_section_is_incomplete():
    res = read_prices(PricingMap(location="tab", section="Fees 2027"), FEES, "https://x.org/c")
    assert not res.complete and res.tiers == []


def test_subpage_by_link_text():
    page = '<a href="/congress/fees">Fees</a><a href="https://other.org/fees">Fees elsewhere</a>'
    seen = []

    def fetch(u):
        seen.append(u)
        return FEES
    pm = PricingMap(location="subpage", link_texts=("Fees",), section="Registration fees", ignore=("cancellation",))
    res = read_prices(pm, page, "https://www.x.org/congress", fetch=fetch)
    assert seen == ["https://www.x.org/congress/fees"]
    assert res.complete and len(res.tiers) == 4
    assert all(t["evidence_identity"] == "strong" for t in res.tiers)
    assert res.pages and res.pages[0].url == "https://www.x.org/congress/fees"


def test_subpage_other_site_not_followed():
    pm = PricingMap(location="subpage", url_patterns=("https://tickets.example.com/x",))
    res = read_prices(pm, "<p>x</p>", "https://x.org/c", fetch=lambda u: pytest.fail("fetched"))
    assert not res.complete


def test_subpage_fetch_failure_is_incomplete():
    pm = PricingMap(location="subpage", url_patterns=("{url}/fees",))
    res = read_prices(pm, "<p>x</p>", "https://x.org/c/", fetch=lambda u: None)
    assert not res.complete and res.tiers == []


def test_not_yet_read_formats_are_incomplete():
    res = read_prices(PricingMap(location="pdf", link_texts=("Fees PDF",)), FEES, "https://x.org/c")
    assert not res.complete and res.tiers == []


def test_page_data_offers():
    html = ('<script type="application/ld+json">{"@type":"Event","name":"C","offers":['
            '{"name":"Delegate","price":"250","priceCurrency":"EUR"}]}</script>')
    res = read_prices(PricingMap(location="page_data"), html, "https://x.org/c")
    assert res.complete and labels(res) == [("Registration · Delegate", 250.0, "EUR")]


def test_never_raises():
    res = read_prices(PricingMap(location="page"), None, "https://x.org/c")
    assert not res.complete
