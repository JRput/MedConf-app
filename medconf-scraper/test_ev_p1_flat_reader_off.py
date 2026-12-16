"""EV-P1 (owner, 2026-12-14): the remediator's flat text price readers are switched off for new prices.

Prices come only from markup fee tables / fee matrices, LABELLED FEE LINES ("Registration fee: £100"), structured data
(JSON-LD offers, Eventbrite ticket data) or fee images; a page that has none of them gets no price. The rule is written in
remediator/fixers/pricing.py above `labelled_fee_tiers`; reports/pricing/ev_p1_flat_reader_20261214.md has the record.
"""
import ast
import re
import os

import pytest

from remediator import explorer
from remediator.explorer import AuditTrail, _external_page_tiers, _tiers_from_document_text, ticketing_host_tiers
from remediator.fixers.pricing import fix_pricing, labelled_fee_tiers

PLAIN = "Course fees Consultant £300 Trainee £200"
TABLE = ("<h2>Registration fees</h2><table><tr><th>Category</th><th>Fee</th></tr>"
         "<tr><td>Consultant</td><td>£300</td></tr><tr><td>Trainee</td><td>£200</td></tr></table>")
ROW = {"id": 1, "conference_name": "Society Annual Meeting 2027", "start_date": "2027-05-10",
       "source_url": "https://www.soc.org/events/2027/annual-meeting"}


def _pairs(tiers):
    return {(t["tier_label"], t["price_gbp"], t["currency"]) for t in tiers or []}


@pytest.fixture(autouse=True)
def _iso(monkeypatch):
    explorer.reset_fetch_state()
    monkeypatch.setattr(explorer, "render_page", lambda url: (None, None, []))
    monkeypatch.setattr(explorer, "fetch_page_text_and_html", lambda url, **kw: (None, None))
    yield
    explorer.reset_fetch_state()


# ------------------------------------------------------------------------------------------- plain text: no tiers

@pytest.mark.parametrize("text", [PLAIN, "Consultant £300 Trainee £200",
                                  "Registration Workshop A - £350 Workshop B - £350",
                                  "The course costs £1400 including lunch."])
def test_plain_page_text_gives_no_tier_on_any_route(text):
    assert labelled_fee_tiers(text) == []
    assert _external_page_tiers(text, None) == ([], "")
    assert _external_page_tiers(text, "<html><body><p>" + text + "</p></body></html>") == ([], "")
    assert fix_pricing({"source_url": ""}, text, lambda p: None) == (None, None)
    assert _tiers_from_document_text(text, AuditTrail()) == []
    res = explorer.explore_for_pricing(row=ROW, page_text=text, page_html=None, base_url=ROW["source_url"],
                                       llm_call=lambda p: None)
    assert not res.found and res.value is None


def test_registration_subpage_walk_reads_no_plain_text():
    class Budget:
        def exhausted(self):
            return False

        def fetch(self, url):
            return (PLAIN, "<html><body>" + PLAIN + "</body></html>")
    landing = '<html><a href="/registration/">Registration</a></html>'
    assert explorer._follow_registration_subpages(landing, "https://congress.example.org/", Budget(), AuditTrail()) is None


# ------------------------------------------------------------------------------------------- kept readers

def test_markup_table_gives_tiers():
    tiers, how = _external_page_tiers(PLAIN, TABLE)
    assert how == "table" and {(t["price_gbp"], t["currency"]) for t in tiers} == {(300.0, "GBP"), (200.0, "GBP")}


def test_labelled_fee_line_gives_a_tier():
    assert _pairs(labelled_fee_tiers("Registration fee: £100")) == {("Registration fee", 100.0, "GBP")}
    tiers, method = fix_pricing({"source_url": ""}, "Event details. Registration fee: £100", lambda p: None)
    assert method == "labelled_line" and _pairs(tiers) == {("Registration fee", 100.0, "GBP")}
    assert _external_page_tiers("Fees. Member: EUR 300. Non-member: EUR 450.", None) == (
        [{"tier_label": "Member", "price_gbp": 300.0, "currency": "EUR", "is_early_bird": False, "early_bird_deadline": None},
         {"tier_label": "Non-member", "price_gbp": 450.0, "currency": "EUR", "is_early_bird": False,
          "early_bird_deadline": None}], "labelled")


@pytest.mark.parametrize("text,want", [
    ("Member | £300\nNon-member | £400", {("Member", 300.0, "GBP"), ("Non-member", 400.0, "GBP")}),      # table cells
    ("Fees\nEarly bird £200\nStandard £300 + VAT\n", {("Early bird", 200.0, "GBP"), ("Standard", 300.0, "GBP")}),  # lines
    ("Member: £300 £400", set()),                         # two amounts for one label
    ("Registration fee: £100 (£120 after 1 May)", set()),
    ("Cancellation fee: £50", set()),
    ("Registration: £100 cancellation fee applies", set()),
    ("Places are limited. Register now for £300", set()),
    ("Full conference registration, less the $75 cancellation fee, is refundable", set()),
])
def test_labelled_line_rule(text, want):
    assert _pairs(labelled_fee_tiers(text)) == want


def test_json_ld_offers_give_tiers():
    ld = ('<script type="application/ld+json">{"@type":"Event","name":"Society Annual Meeting 2027","offers":['
          '{"@type":"Offer","name":"Delegate","price":"95","priceCurrency":"GBP"},'
          '{"@type":"Offer","name":"Student","price":"45","priceCurrency":"GBP"}]}</script>')
    html = f"<html><body><h1>Society Annual Meeting 2027</h1>{ld}</body></html>"
    tiers = ticketing_host_tiers(ROW, "Society Annual Meeting 2027", html, AuditTrail())
    assert _pairs(tiers) == {("Delegate", 95.0, "GBP"), ("Student", 45.0, "GBP")}


# ------------------------------------------------------------------------------------------- the switch stays off

FLAT_READERS = {"_text_pricing_sweep", "_flat_text_price_sweep"}
RAW_READERS = {"_text_pricing_sweep_raw", "_flat_text_price_sweep_raw"}


def _names_used(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id in FLAT_READERS | RAW_READERS:
            out.append(n.id)
        elif isinstance(n, ast.Attribute) and n.attr in FLAT_READERS | RAW_READERS:
            out.append(n.attr)
        elif isinstance(n, ast.ImportFrom):
            out += [a.name for a in n.names if a.name in FLAT_READERS | RAW_READERS]
    return out


def test_no_remediator_module_uses_a_flat_reader():
    """The flat readers are defined in explorer.py / fixers/pricing.py and read only by label_shift (the D4-ACP verdict,
    raw forms). Any other use inside the remediator would let them feed a stored tier again."""
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "remediator")
    bad = {}
    for d, _sub, files in os.walk(root):
        for f in files:
            if not f.endswith(".py"):
                continue
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root)
            used = _names_used(p)
            if rel == "label_shift.py":
                used = [u for u in used if u not in RAW_READERS]
            elif rel in ("explorer.py", os.path.join("fixers", "pricing.py")):
                # the definitions themselves: the wrapper calls its own raw form
                used = [u for u in used if u not in ("_flat_text_price_sweep_raw", "_text_pricing_sweep_raw")]
            if used:
                bad[rel] = sorted(set(used))
    assert not bad, bad


# ------------------------------------------------------------------------------------------- tools/recheck_flat_prices.py

def _tool():
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
    import recheck_flat_prices
    return recheck_flat_prices


@pytest.mark.parametrize("method,flat", [
    ("text_regex", True), ("text_regex_fees_page", True), ("explorer:tab_text_regex", True),
    ("explorer:subpage_text:/registration", True), ("explorer:external_flat:www.x.org", True),
    ("explorer:external_text:www.x.org", True), ("explorer:external_subpage_text:x.org", True),
    ("explorer:subpage_rendered_flat:/reg", True), ("explorer:ticketing_text_text:eventbrite.co.uk", True),
    ("explorer:subpage_table:/reg", False), ("explorer:pdf:fees.pdf", False), ("free_event", False),
    ("vision_llm", False), ("explorer:vision_subpage:/x", False), ("explorer:ticketing_jsonld:x", False),
    ("explorer:external_matrix:x.org", False), ("explorer:llm_full_context", False),
    ("explorer:subpage_labelled:/reg", False), ("labelled_line", False),
])
def test_tool_text_sweep_methods(method, flat):
    assert _tool().is_text_sweep_method(method) is flat


def test_tool_judges_amount_currency_and_label():
    R = _tool()
    kept = [{"tier_label": "Consultant", "price_gbp": 300.0, "currency": "GBP"}]
    assert R.judge({"tier_label": "Fees Consultant", "price_gbp": 300, "currency": "GBP"}, kept)
    assert not R.judge({"tier_label": "Fees Consultant", "price_gbp": 300, "currency": "EUR"}, kept)
    assert not R.judge({"tier_label": "Trainee", "price_gbp": 300, "currency": "GBP"}, kept)
    assert not R.judge({"tier_label": "Consultant", "price_gbp": 310, "currency": "GBP"}, kept)


def test_tool_attributes_only_inside_a_run_window():
    from datetime import datetime, timedelta, timezone
    R = _tool()
    end = datetime(2026, 11, 20, 4, 0, tzinfo=timezone.utc)
    patches = [{"conference_id": 7, "method": "explorer:external_flat:x.org", "start": end - timedelta(minutes=30),
                "end": end, "report": "r", "value": ""}]
    tiers = [{"id": 1, "conference_id": 7, "created_at": "2026-11-20T03:50:00+00:00"},
             {"id": 2, "conference_id": 7, "created_at": "2026-11-21T03:50:00+00:00"},
             {"id": 3, "conference_id": 8, "created_at": "2026-11-20T03:50:00+00:00"}]
    assert set(R.attribute(tiers, patches)) == {1}


def test_tool_rebuilds_the_page_from_the_method():
    R = _tool()
    conf = {"source_url": "https://www.soc.org/events/am27", "organiser_url": "https://congress.x.org/am27"}
    assert R.candidate_urls("text_regex", conf)[0] == ["https://www.soc.org/events/am27"]
    assert R.candidate_urls("explorer:subpage_text:/events/am27/fees", conf)[0] == ["https://www.soc.org/events/am27/fees"]
    assert R.candidate_urls("explorer:external_flat:congress.x.org", conf)[0] == ["https://congress.x.org/am27"]
    assert R.candidate_urls("explorer:external_flat:other.org", conf)[0] == []          # no_url -> UNREACHABLE


def test_tool_apply_only_flags_and_keeps_existing_flags(monkeypatch):
    import database
    R = _tool()
    calls = []
    monkeypatch.setattr(database, "record_contract_flag", lambda *a, **k: calls.append((a, k)) or True)
    monkeypatch.setattr(database, "tool_context", lambda name, sid=None, **kw: ("ctx", name, sid))
    t = lambda i, c: {"id": i, "conference_id": c, "tier_label": "A", "currency": "GBP", "price_gbp": 1.0}
    res = [{"tier": t(1, 10), "conf": {"source_id": 5}, "patch": {"method": "text_regex"}, "verdict": "UNCONFIRMED",
            "url": "u", "why": "ok"},
           {"tier": t(2, 11), "conf": {"source_id": 5}, "patch": {"method": "text_regex"}, "verdict": "UNREACHABLE",
            "url": None, "why": "no_url"},
           {"tier": t(3, 12), "conf": {"source_id": 5}, "patch": {"method": "text_regex"}, "verdict": "CONFIRMED",
            "url": "u", "why": "ok"},
           {"tier": t(4, 13), "conf": {"source_id": 5}, "patch": {"method": "text_regex"}, "verdict": "UNCONFIRMED",
            "url": "u", "why": "ok"}]
    assert R.apply_flags(res, {13: "stored_tiers_kept_unconfirmed"}) == (2, 1)
    assert [(a[1], a[2], a[3]) for a, _k in calls] == [(10, "pricing_tiers", R.REASON_UNCONFIRMED),
                                                     (11, "pricing_tiers", R.REASON_UNREACHABLE)]


def test_tool_never_writes_tiers():
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "recheck_flat_prices.py")).read()
    # table writes are caught by test_single_writer.py (AST scan of every module, tools included)
    assert not re.search(r"\.table\([^)]*\)\s*\.(insert|update|upsert|delete)\(", src)
    assert "delete_pricing_tiers" not in src and "insert_pricing_tiers" not in src


# ------------------------------------------------------------------------------------------- NT-1 (owner night 2026-12-14)
# The clear-source rule also covers the AI pricing pass (llm_full_context) and the plain-number fallback for documents:
# neither produces a tier that could be stored. Labelled lines still read in documents; £0 from explicit free wording kept.

def test_nt1_llm_full_context_never_yields_tiers(monkeypatch):
    from test_provenance import SB as PSB, fake_pages
    reg = PSB + "/registration"
    main = f'<html><body><h1>Society Annual Meeting 2027</h1><nav><a href="{reg}">Registration</a></nav></body></html>'
    sub = ("<html><body><h1>Society Annual Meeting 2027 registration</h1>"
           "<p>Delegates pay one hundred and twenty pounds, that is 120 GBP in total.</p></body></html>")
    fake_pages(monkeypatch, {PSB: main, reg: sub})
    seen = '{"tiers":[{"tier_label":"Delegate","price":120,"currency":"GBP"}],"reasoning":"registration page"}'
    asked = []
    res = explorer.explore_for_pricing(row={**ROW, "source_url": PSB}, page_text="x", page_html=main, base_url=PSB,
                                       llm_call=lambda p: asked.append(p) or seen)
    assert not res.found and res.value is None and res.method != "llm_full_context"
    # Rai 16 Dec 2026: the AI pricing pass is off - the AI is never asked for registration fees
    assert not any("REGISTRATION FEES" in p for p in asked)


def test_nt1_no_code_path_returns_llm_full_context_tiers():
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "remediator", "explorer.py"),
               encoding="utf-8").read()
    assert not re.search(r'method\s*=\s*"llm_full_context"', src)


@pytest.mark.parametrize("text", [
    "Registration fees (EUR)\nMember  450\nStudent  1.200,50\nIndustry delegate  2.500\n",
    "Delegate type Fee (EUR)\nMember 300\nStudent 120\n",
    "Fees (USD)\nMember 450\nNon-member 650\nTrainee 250\n",
])
def test_nt1_document_plain_number_fallback_stores_nothing(text):
    assert _tiers_from_document_text(text, AuditTrail()) == []


def test_nt1_document_labelled_lines_still_read():
    text = ("Registration fees for healthcare professionals working within the NHS\n"
            "Consultant: £40 + VAT\nResident Doctor, Nurse, AHP: £30 + VAT\n")
    assert {(t["tier_label"], t["price_gbp"]) for t in _tiers_from_document_text(text, AuditTrail())} == {
        ("Consultant", 40.0), ("Resident Doctor, Nurse, AHP", 30.0)}


def test_nt1_free_wording_still_gives_zero_standard():
    tiers, method = fix_pricing({"source_url": ""}, "This study day is free to attend for all NHS staff.", lambda p: None)
    assert method == "free_event" and [(t["tier_label"], t["price_gbp"]) for t in tiers] == [("Standard", 0.0)]
