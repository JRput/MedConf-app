"""Haiku pricing step (extractors/haiku_pricing.py): cost stop, Haiku calls (fake client), save gate (with the live fee
rules and data contract), candidate picking (fake database). No network, no real Haiku."""
from datetime import date
from types import SimpleNamespace as NS

import pytest

from extractors import haiku_pricing as hp

URL = "https://www.example-society.org/events/test-congress-2027"
EV = {"id": 1, "source_id": 9001, "conference_name": "Test Congress 2027", "start_date": "2027-03-10",
      "end_date": "2027-03-11", "source_url": URL, "event_format": "in_person", "society": "TS"}
HTML = ("<html><head><title>Test Congress 2027</title></head><body><main><h1>Test Congress 2027</h1>"
        "<p>10-11 March 2027, London</p><h2>Registration fees</h2><table>"
        "<tr><td>Member</td><td>£295</td></tr><tr><td>Non-member</td><td>£395</td></tr>"
        "<tr><td>Gala dinner</td><td>£60</td></tr></table></main></body></html>")
TEXT = "Test Congress 2027\n10-11 March 2027, London\nRegistration fees\nMember\t£295\nNon-member\t£395\nGala dinner\t£60"


class FakeBrowser:
    def __init__(self, pages=None):
        self.pages = pages if pages is not None else {URL: (URL, HTML, TEXT)}
        self.opened = []

    def open(self, url):
        self.opened.append(url)
        if url in self.pages:
            f, h, t = self.pages[url]
            return f, h, t, ""
        return None, "", "", "could not open: test"

    def tool_text(self, url):
        f, h, t, err = self.open(url)
        return err.upper() if err else f"PAGE: {f}\n\nTEXT:\n{t}"


def row(label, amount, text=None, quote=None, page=URL, **kw):
    return {"label": label, "amount": amount, "amount_text": text or f"£{amount}", "currency": "GBP",
            "quote": quote if quote is not None else f"{label} £{amount}", "page": page, "vat": "not mentioned",
            "range": False, "early_bird_deadline": None, **kw}


def answer(*rows, complete=True, status="prices"):
    return {"status": status, "complete": complete, "reason": "", "tiers": list(rows)}


STORED = [{"tier_label": "Member", "price_gbp": 295, "currency": "GBP"},
          {"tier_label": "Non-member", "price_gbp": 395, "currency": "GBP"}]


# ------------------------------------------------------------------------------------------------------------- cost
def test_budget_adds_usage_and_stops():
    b = hp.Budget(stop_at=0.01)
    u = NS(input_tokens=10_000, output_tokens=2_000, cache_read_input_tokens=0, cache_creation_input_tokens=0,
           server_tool_use=NS(web_search_requests=1, web_fetch_requests=3))
    usd = b.add(u)
    assert usd == pytest.approx(10_000 * 0.10 / 1e6 + 2_000 * 0.50 / 1e6 + 0.01)
    assert b.fetches == 3 and b.searches == 1 and b.exhausted()
    with pytest.raises(hp.StopRun):
        hp._call(object(), b, messages=[])


def test_budget_long_context_rate():
    b = hp.Budget()
    b.add(NS(input_tokens=120_000, output_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0,
             server_tool_use=None))
    assert b.usd == pytest.approx(120_000 * 0.50 / 1e6)


# ------------------------------------------------------------------------------------------------------------- gate
def test_gate_saves_proven_prices_and_drops_dinner():
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395), row("Gala dinner", 60)), FakeBrowser(), [])
    assert g.decision == "would_save", (g.notes, g.rows)
    assert sorted((t["tier_label"], t["price_gbp"]) for t in g.tiers) == [("Member", 295.0), ("Non-member", 395.0)]
    assert all(t["_from_ai"] and t["evidence_url"] == URL for t in g.tiers)
    assert [r["check"] for r in g.rows][2].startswith("non-ticket")


def test_gate_quote_not_on_page_keeps_stored():
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 450, quote="Non-member £450")), FakeBrowser(), STORED)
    assert g.decision == "keep_flag"
    assert g.rows[1]["check"] == "amount not on page"


def test_gate_joined_quote_passes_when_label_word_is_next_to_the_amount():
    # Haiku joined two cells and added words: not a verbatim line, but "Non-member" is printed next to £395
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395, quote="Non-member (standard) £395 per delegate")),
                FakeBrowser(), [])
    assert g.decision == "would_save" and g.rows[1]["check"] == "ok"
    bad = hp.gate(EV, answer(row("Member", 295), row("Student", 395, quote="Student £395")), FakeBrowser(), [])
    assert bad.decision == "keep_flag" and bad.rows[1]["check"] == "quote not on page"


def test_gate_reads_hidden_tab_prices_from_the_html():
    html = HTML.replace("</table>", "</table><div style='display:none'><table><tr><td>Retired</td><td>£95</td></tr>"
                                    "</table></div>")
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395), row("Retired", 95)),
                FakeBrowser({URL: (URL, html, TEXT)}), [])            # the browser's visible text has no Retired row
    assert g.decision == "would_save", (g.notes, g.rows)
    assert ("Retired", 95.0) in [(t["tier_label"], t["price_gbp"]) for t in g.tiers]


def test_gate_page_not_readable_keeps_stored():
    g = hp.gate(EV, answer(row("Member", 295, page="https://elsewhere.example/x")), FakeBrowser(), [])
    assert g.decision == "keep_flag" and g.rows[0]["check"] == "page not readable here"


def test_gate_nothing_found_never_deletes():
    g = hp.gate(EV, answer(status="none_published"), FakeBrowser(), STORED)
    assert g.decision == "nothing" and g.tiers == []
    assert hp.gate(EV, None, FakeBrowser(), STORED).decision == "nothing"


def test_gate_incomplete_answer_fills_an_empty_event_but_never_drops_stored_prices():
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395), complete=False), FakeBrowser(), [])
    assert g.decision == "would_save" and "incomplete" in g.notes[0]
    stored = [{"tier_label": "Student", "price_gbp": 95, "currency": "GBP"}]
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395), complete=False), FakeBrowser(), stored)
    assert g.decision == "keep_flag"
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395), complete=False), FakeBrowser(), STORED[:1])
    assert g.decision == "would_replace"                 # every stored amount is still there, one more is added


def test_gate_same_amounts_is_same():
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395)), FakeBrowser(), STORED)
    assert g.decision == "same"


def test_gate_fewer_than_stored_keeps_stored():
    stored = STORED + [{"tier_label": "Student", "price_gbp": 95, "currency": "GBP"}]
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395)), FakeBrowser(), stored)
    assert g.decision == "keep_flag" and "fewer" in g.notes[0]


def test_gate_replaces_wrong_stored_set():
    stored = [{"tier_label": "Delegate", "price_gbp": 3450, "currency": "GBP"}]       # BOA-style page code read as a fee
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395)), FakeBrowser(), stored)
    assert g.decision == "would_replace"


def test_gate_disagreeing_with_complete_free_read_keeps_stored():
    free = NS(complete=True, tiers=[{"tier_label": "Member", "price_gbp": 250, "currency": "GBP"}])
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395)), FakeBrowser(), [], rules_read=free)
    assert g.decision == "keep_flag" and "disagrees" in g.notes[0]


def test_gate_plus_vat_without_total_and_ranges_are_unproven():
    g = hp.gate(EV, answer(row("Member", 295, vat="plus VAT"), row("Non-member", 395, range=True)), FakeBrowser(), [])
    assert g.decision == "keep_flag"
    assert [r["check"] for r in g.rows] == ["'+ VAT' with no inclusive total", "price range (not a single ticket price)"]


def test_gate_line_mentioning_deposit_is_for_a_person():
    page = TEXT.replace("Member\t£295", "Member\t£295 (deposit £50 on booking)")
    g = hp.gate(EV, answer(row("Member", 295, quote="Member £295 (deposit £50 on booking)"), row("Non-member", 395)),
                FakeBrowser({URL: (URL, HTML, page)}), [])
    assert g.decision == "keep_flag" and g.rows[0]["check"].startswith("line mentions a non-ticket charge")


def test_gate_contract_refusal_keeps_stored():
    # the price is copied from another site that does not name the event: the contract has no evidence for it
    other = "https://tickets.example.net/buy"
    g = hp.gate(EV, answer(row("Member", 275, page=other), row("Non-member", 395)),
                FakeBrowser({URL: (URL, HTML, TEXT), other: (other, "<p>Member £275</p>", "Member £275")}), [])
    assert g.decision == "keep_flag"
    assert g.rows[0]["check"].startswith("contract:")


# ------------------------------------------------------------------------------------------------------- Haiku calls
class FakeStream:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.msg


class FakeClient:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []
        self.messages = self

    def stream(self, **kw):
        self.calls.append(kw)
        return FakeStream(self.replies.pop(0))


def _usage():
    return NS(input_tokens=1000, output_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=0,
              server_tool_use=None)


def _text(s, stop="end_turn"):
    return NS(content=[NS(type="text", text=s)], stop_reason=stop, usage=_usage())


def test_read_mapped_gives_only_the_pages_and_no_tools():
    import json
    c = FakeClient([_text(json.dumps(answer(row("Member", 295))))])
    out = hp.read_mapped(c, EV, [(URL, TEXT)], hp.Budget())
    assert out["answer"]["tiers"][0]["label"] == "Member"
    assert "tools" not in c.calls[0] and "=== PAGE: " + URL in c.calls[0]["messages"][0]["content"]
    assert c.calls[0]["model"] == "claude-haiku-5-5"


def test_browse_runs_the_browser_tool_and_reads_the_answer():
    import json
    tool = NS(type="tool_use", id="t1", name="open_in_browser", input={"url": URL})
    c = FakeClient([NS(content=[tool], stop_reason="tool_use", usage=_usage()),
                    _text(json.dumps(answer(row("Member", 295))))])
    br = FakeBrowser()
    out = hp.browse(c, EV, hp.Budget(), br)
    assert out["answer"]["status"] == "prices" and out["opened"] == [URL] and set(br.opened) == {URL}
    sent = c.calls[1]["messages"][2]["content"][0]
    assert sent["type"] == "tool_result" and "Member\t£295" in sent["content"]
    assert {t.get("name") for t in c.calls[0]["tools"]} == {"web_fetch", "web_search", "open_in_browser"}


# ----------------------------------------------------------------------------------------------------- candidates
class FakeQ:
    def __init__(self, rows):
        self.rows, self.filters = rows, []

    def select(self, *_a):
        return self

    def eq(self, k, v):
        self.filters.append((k, v))
        return self

    def range(self, a, b):
        self._r = (a, b)
        return self

    def execute(self):
        rows = [r for r in self.rows if all(r.get(k) == v for k, v in self.filters)]
        a, b = self._r
        return NS(data=rows[a:b + 1])


class FakeSB:
    def __init__(self, tables):
        self.tables = tables

    def table(self, name):
        return FakeQ(self.tables.get(name, []))


def test_select_candidates_reasons_modes_and_order():
    confs = [
        {"id": 1, "source_id": 1, "conference_name": "A course", "start_date": "2027-01-01", "archived": False},   # problem
        {"id": 2, "source_id": 500, "conference_name": "B day", "start_date": "2027-02-01", "archived": False},    # unpriced
        {"id": 3, "source_id": 500, "conference_name": "C day", "start_date": "2027-01-15", "archived": False},    # flagged
        {"id": 4, "source_id": 500, "conference_name": "D day", "start_date": "2027-03-01", "archived": False},    # dinner row
        {"id": 5, "source_id": 18, "conference_name": "E", "start_date": "2027-03-01", "archived": False},        # no-price source
        {"id": 6, "source_id": 500, "conference_name": "Old", "start_date": "2020-01-01", "archived": False},     # past
        {"id": 7, "source_id": 500, "conference_name": "F day", "start_date": "2027-03-02", "archived": False},   # fine
    ]
    for i in (8, 9, 10):        # one fee table on three differently named events: copied
        confs.append({"id": i, "source_id": 600, "conference_name": f"Event {i}", "start_date": "2027-05-01",
                      "archived": False})
    tiers = [{"conference_id": 1, "tier_label": "Delegate", "price_gbp": 100, "currency": "GBP"},
             {"conference_id": 3, "tier_label": "Delegate", "price_gbp": 100, "currency": "GBP"},
             {"conference_id": 4, "tier_label": "Gala dinner", "price_gbp": 60, "currency": "GBP"},
             {"conference_id": 7, "tier_label": "Delegate", "price_gbp": 120, "currency": "GBP"}]
    for i in (8, 9, 10):
        tiers += [{"conference_id": i, "tier_label": "Member", "price_gbp": 200, "currency": "EUR"},
                  {"conference_id": i, "tier_label": "Non-member", "price_gbp": 300, "currency": "EUR"}]
    sb = FakeSB({"scraper_sources": [{"id": s, "active": True, "society": f"S{s}"} for s in (1, 18, 500, 600)],
                 "conferences": confs, "pricing_tiers": tiers,
                 "event_flags": [{"conference_id": 3, "society": None, "fields": ["pricing"], "status": "open"},
                                 {"conference_id": 7, "society": None, "fields": ["venue"], "status": "open"}]})
    out = hp.select_candidates(sb, today=date(2026, 12, 20))
    got = {c["id"]: (c["reasons"], c["mode"]) for c in out}
    assert got == {3: (["flagged"], "browse"), 4: (["non_ticket"], "mapped_first"),
                   8: (["copied"], "mapped_first"), 9: (["copied"], "mapped_first"), 10: (["copied"], "mapped_first"),
                   1: (["problem"], "browse"), 2: (["unpriced"], "mapped_first")}
    assert [c["id"] for c in out][:2] == [3, 4]


def test_runner_refuses_to_save(monkeypatch, capsys):
    monkeypatch.delenv(hp.APPLY_ENV, raising=False)
    from tools import haiku_pricing_run
    monkeypatch.setattr("sys.argv", ["x", "--out", "/tmp/hp_test", "--apply"])
    assert haiku_pricing_run.main() == 2
    assert "switched off" in capsys.readouterr().out


def test_gate_uses_the_web_fetch_copy_when_the_page_will_not_open_here():
    # the runner is blocked (bot check page); Anthropic's web fetch gave Haiku the real page
    blocked = FakeBrowser({URL: (URL, "<html><body>Just a moment...</body></html>", "Just a moment...")})
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395)), blocked, [], seen={hp._key(URL): TEXT})
    assert g.decision == "would_save", (g.notes, g.rows)
    assert g.rows[0].get("page_copy") == "web fetch"
    assert hp.gate(EV, answer(row("Member", 295)), blocked, []).decision == "keep_flag"


def test_tidy_label_drops_haiku_filler_parts():
    assert hp.tidy_label("Fee · all categories · not stated") == "Fee"
    assert hp.tidy_label("Member · no rate period shown") == "Member"
    assert hp.tidy_label("not stated") == "not stated"


# ---------------------------------------------------------------------------------------------- one-hop outside pages
OUT = "https://www.testcongress-reg.example.com/2027/registration"
OUT_HTML = ("<html><head><title>Registration</title></head><body><main><h1>Registration fees</h1>"
            "<table><tr><td>Delegate</td><td>£275</td></tr></table></main></body></html>")
OUT_TEXT = "Registration fees\nDelegate\t£275"


def _own_page(link):
    h = HTML.replace("</main>", f'<p><a href="{link}">Book your place</a></p></main>')
    return (URL, h, TEXT)


def test_outside_fee_page_linked_from_the_event_page_counts():
    b = FakeBrowser({URL: _own_page(OUT), OUT: (OUT, OUT_HTML, OUT_TEXT)})
    g = hp.gate(EV, answer(row("Delegate", 275, page=OUT, quote="Delegate £275")), b, [])
    assert g.decision == "would_save", (g.notes, g.rows)


def test_outside_fee_page_under_a_linked_event_site_counts():
    b = FakeBrowser({URL: _own_page("https://www.testcongress-reg.example.com/2027"), OUT: (OUT, OUT_HTML, OUT_TEXT)})
    g = hp.gate(EV, answer(row("Delegate", 275, page=OUT, quote="Delegate £275")), b, [])
    assert g.decision == "would_save", (g.notes, g.rows)


def test_outside_fee_page_not_linked_from_the_event_page_is_not_proof():
    b = FakeBrowser({URL: (URL, HTML, TEXT), OUT: (OUT, OUT_HTML, OUT_TEXT)})
    g = hp.gate(EV, answer(row("Delegate", 275, page=OUT, quote="Delegate £275")), b, [])
    assert g.decision == "keep_flag" and g.rows[0]["check"].startswith("contract:"), (g.notes, g.rows)


def test_a_linked_homepage_roots_nothing():
    b = FakeBrowser({URL: _own_page("https://www.testcongress-reg.example.com/"), OUT: (OUT, OUT_HTML, OUT_TEXT)})
    g = hp.gate(EV, answer(row("Delegate", 275, page=OUT, quote="Delegate £275")), b, [])
    assert g.decision == "keep_flag", (g.notes, g.rows)


def test_linked_outside_page_about_another_edition_is_not_proof():
    other = OUT_HTML.replace("<h1>Registration fees</h1>", "<h1>Test Congress 2025 registration fees</h1>")
    b = FakeBrowser({URL: _own_page(OUT), OUT: (OUT, other, "Test Congress 2025 registration fees\nDelegate\t£275")})
    g = hp.gate(EV, answer(row("Delegate", 275, page=OUT, quote="Delegate £275")), b, [])
    assert g.decision == "keep_flag", (g.notes, g.rows)


# ------------------------------------------------------------------------------- copied / wrong stored prices (free)
COPIED = [{"tier_label": "Onsite member", "price_gbp": 715, "currency": "EUR"},
          {"tier_label": "Onsite trainee", "price_gbp": 220, "currency": "EUR"}]
NOFEE_HTML = ("<html><body><main><h1>Test Congress 2027</h1><p>10-11 March 2027, London. Registration opens soon; "
              "the programme covers 12 sessions.</p>" + "<p>About the congress.</p>" * 40 + "</main></body></html>")
NOFEE_TEXT = "Test Congress 2027\n10-11 March 2027, London. Registration opens soon; the programme covers 12 sessions."


def test_none_published_and_stored_amounts_not_on_page_would_remove():
    g = hp.gate(EV, answer(status="none_published"), FakeBrowser({URL: (URL, NOFEE_HTML, NOFEE_TEXT)}), COPIED)
    assert g.decision == "would_remove", g.notes


def test_stored_amount_still_on_the_page_is_kept():
    html = NOFEE_HTML.replace("About the congress.", "Onsite member EUR 715", 1)
    g = hp.gate(EV, answer(status="none_published"), FakeBrowser({URL: (URL, html, NOFEE_TEXT)}), COPIED)
    assert g.decision == "nothing", g.notes


def test_unreadable_own_page_never_removes():
    g = hp.gate(EV, answer(status="none_published"), FakeBrowser({}), COPIED)
    assert g.decision == "nothing", g.notes


def test_could_not_open_never_removes():
    g = hp.gate(EV, answer(status="could_not_open"), FakeBrowser({URL: (URL, NOFEE_HTML, NOFEE_TEXT)}), COPIED)
    assert g.decision == "nothing"


def test_page_about_another_event_never_removes():
    html = NOFEE_HTML.replace("Test Congress 2027", "Spring Liver Workshop")
    g = hp.gate(EV, answer(status="none_published"), FakeBrowser({URL: (URL, html, "Spring Liver Workshop")}), COPIED)
    assert g.decision == "nothing", g.notes


def test_stored_amount_on_a_linked_fee_page_is_kept():
    fees = "https://www.example-society.org/events/test-congress-2027/fees-and-how-to-book"
    html = NOFEE_HTML.replace("</main>", f'<a href="{fees}">Course fees</a></main>')
    b = FakeBrowser({URL: (URL, html, NOFEE_TEXT), fees: (fees, "<p>Onsite member €715</p>", "Onsite member €715")})
    g = hp.gate(EV, answer(status="none_published"), b, COPIED)
    assert g.decision == "nothing" and "linked page" in g.notes[-1], g.notes


def test_only_non_ticket_rows_never_removes():
    # Haiku found prices but the checks called them non-ticket (RCOG BPS 'other edition' false alarm): keep stored
    g = hp.gate(EV, answer(row("Gala dinner", 60)), FakeBrowser(), COPIED)
    assert g.decision == "nothing", g.notes


def test_two_small_numbers_on_a_linked_page_do_not_save_a_copied_table():
    copied = COPIED + [{"tier_label": "Onsite student", "price_gbp": 100, "currency": "EUR"},
                       {"tier_label": "Onsite nurse", "price_gbp": 407, "currency": "EUR"}]
    mem = "https://www.example-society.org/membership-fees"
    html = NOFEE_HTML.replace("</main>", f'<a href="{mem}">Membership fees</a></main>')
    b = FakeBrowser({URL: (URL, html, NOFEE_TEXT), mem: (mem, "<p>Junior €100</p>", "Junior €100")})
    g = hp.gate(EV, answer(status="none_published"), b, copied)
    assert g.decision == "would_remove", g.notes


# ------------------------------------------------------------------------------------------------------- save (go-live)
class FakeDB:
    PRICING_FLAG_FIELD = "pricing_tiers"

    def __init__(self):
        self.calls = []

    def tool_context(self, name, source_id=None, **kw):
        return NS(writer=f"tool:{name}", source_id=source_id, **kw)

    def replace_pricing_tiers(self, cid, tiers, **kw):
        self.calls.append(("replace", cid, tiers, kw))
        return {"kept": len(tiers)}

    def record_contract_flag(self, ctx, cid, field, code, detail, stored, sid):
        self.calls.append(("flag", cid, code))
        return True


def _db(monkeypatch):
    import sys
    db = FakeDB()
    monkeypatch.setitem(sys.modules, "database", db)
    return db


def test_save_is_refused_unless_switched_on(monkeypatch):
    monkeypatch.delenv(hp.APPLY_ENV, raising=False)
    with pytest.raises(RuntimeError):
        hp.save(EV, hp.GateResult("would_save"))


def test_save_writes_through_database_with_the_gate_evidence(monkeypatch):
    monkeypatch.setenv(hp.APPLY_ENV, hp.APPLY_OK)
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395)), FakeBrowser(), [])
    assert g.decision == "would_save" and g.corpus
    db = _db(monkeypatch)
    hp.save(EV, g)
    kind, cid, tiers, kw = db.calls[0]
    assert kind == "replace" and cid == 1 and len(tiers) == 2 and kw["map_owned"] and kw["map_ai"]
    assert kw["ctx"].corpus and kw["ctx"].writer == "tool:haiku_pricing"


def test_save_removal_empties_through_database_and_flag_keeps_stored(monkeypatch):
    monkeypatch.setenv(hp.APPLY_ENV, hp.APPLY_OK)
    g = hp.gate(EV, answer(status="none_published"), FakeBrowser({URL: (URL, NOFEE_HTML, NOFEE_TEXT)}), COPIED)
    assert g.decision == "would_remove"
    db = _db(monkeypatch)
    hp.save(EV, g)
    assert db.calls[0][0] == "replace" and db.calls[0][2] == [] and db.calls[0][3]["map_none"]
    hp.save(EV, hp.GateResult("keep_flag", notes=["1 price(s) not proven"]))
    assert db.calls[1] == ("flag", 1, "haiku_unproven")
    assert hp.save(EV, hp.GateResult("same")) == {} and len(db.calls) == 2
