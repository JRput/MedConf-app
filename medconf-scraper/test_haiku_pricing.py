"""Haiku pricing step (extractors/haiku_pricing.py): cost stop, Haiku calls (fake client), save gate (with the live fee
rules and data contract), candidate picking (fake database). No network, no real Haiku."""
import json
import os
import re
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


def test_gate_fewer_than_stored_keeps_stored_when_the_extra_amount_is_on_the_page():
    stored = STORED + [{"tier_label": "Student", "price_gbp": 60, "currency": "GBP"}]      # £60 is on the page
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395)), FakeBrowser(), stored)
    assert g.decision == "keep_flag" and "fewer" in g.notes[-1]


def test_gate_fewer_than_stored_replaces_amounts_that_are_on_no_page():
    # 20 Dec (RCOG 1563, EASL 2741): a copied / out-of-date stored set is bigger than the proven complete answer
    stored = STORED + [{"tier_label": "Student", "price_gbp": 95, "currency": "GBP"}]      # £95 is nowhere
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395)), FakeBrowser(), stored)
    assert g.decision == "would_replace" and any("not on the event's pages" in n for n in g.notes)


def test_gate_never_drops_one_of_two_stored_rows_with_the_same_amount():
    # ESHRE 4235 (31 Dec 2026): stored Member standard £350... and Allied standard £250 + Member early £250; the answer
    # kept every amount once, so the old distinct-amount count let a replace lose a £250 row
    stored = STORED + [{"tier_label": "Retired member", "price_gbp": 395, "currency": "GBP"}]   # two £395 rows
    g = hp.gate(EV, answer(row("Member", 295), row("Non-member", 395)), FakeBrowser(), stored)
    assert g.decision == "keep_flag" and "fewer rows" in g.notes[-1]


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
    page = TEXT.replace("Member\t£295", "Member\t£295 deposit payable on booking")
    g = hp.gate(EV, answer(row("Member", 295, quote="Member £295 deposit payable on booking"), row("Non-member", 395)),
                FakeBrowser({URL: (URL, HTML, page)}), [])
    assert g.decision == "keep_flag" and g.rows[0]["check"].startswith("line mentions a non-ticket charge")


def test_gate_deposit_named_beside_a_ticket_price_does_not_block_it():
    # 20 Dec (RCGP 4513 etc.): "Free for RCGP members (£15 no-show deposit)" - the ticket is the free part
    page = TEXT.replace("Member\t£295", "Member\t£295 (£50 deposit on booking)")
    g = hp.gate(EV, answer(row("Member", 295, quote="Member £295 (£50 deposit on booking)"), row("Non-member", 395)),
                FakeBrowser({URL: (URL, HTML, page)}), [])
    assert g.rows[0]["check"] == "ok", g.rows[0]


def test_gate_free_wording_proves_a_zero_price():
    # 20 Dec (RCPSG 1358, Vascular 4627): "free to attend" is the amount 0 even with no "£0" printed
    page = TEXT + "\nThis webinar is free to attend for all delegates."
    g = hp.gate(EV, answer(row("Delegate", 0, quote="This webinar is free to attend for all delegates.")),
                FakeBrowser({URL: (URL, HTML, page)}), [])
    assert g.rows[0]["check"] not in ("amount not on page", "amount not in quote"), g.rows[0]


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


def _cand_sb(extra_flags=(), memo=None):
    confs = [
        {"id": 1, "source_id": 1, "conference_name": "A course", "start_date": "2027-01-01", "archived": False},   # problem
        {"id": 2, "source_id": 500, "conference_name": "B day", "start_date": "2027-02-01", "archived": False,
         "detail_hash": "h2"},                                                                                      # unproven
        {"id": 3, "source_id": 500, "conference_name": "C day", "start_date": "2027-01-15", "archived": False},    # flagged
        {"id": 4, "source_id": 500, "conference_name": "D day", "start_date": "2027-03-01", "archived": False},    # dinner row
        {"id": 5, "source_id": 18, "conference_name": "E", "start_date": "2027-03-01", "archived": False},        # no-price source
        {"id": 6, "source_id": 500, "conference_name": "Old", "start_date": "2020-01-01", "archived": False},     # past
        {"id": 7, "source_id": 500, "conference_name": "F day", "start_date": "2027-03-02", "archived": False},   # fine
        {"id": 11, "source_id": 500, "conference_name": "G day", "start_date": "2027-03-03", "archived": False},  # failing
        {"id": 12, "source_id": 500, "conference_name": "H day", "start_date": "2027-03-04", "archived": False},  # no price, no flag
        {"id": 13, "source_id": 500, "conference_name": "I day", "start_date": "2027-03-05", "archived": False},  # old flag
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
    flags = [{"conference_id": 2, "field": "pricing_tiers", "reason_code": "pricing_unproven",
              "first_flagged_on": "2026-12-19", "last_flagged_on": "2026-12-19"},
             {"conference_id": 11, "field": "pricing_tiers", "reason_code": "stored_tiers_kept_unconfirmed",
              "first_flagged_on": "2026-12-10", "last_flagged_on": "2026-12-19"},
             {"conference_id": 13, "field": "pricing_tiers", "reason_code": "pricing_unproven",
              "first_flagged_on": "2026-12-01", "last_flagged_on": "2026-12-05"},       # closed out: not raised this week
             {"conference_id": 7, "field": "pricing_tiers", "reason_code": "haiku_unproven",
              "first_flagged_on": "2026-12-13", "last_flagged_on": "2026-12-13"},       # Haiku's own flag: no new signal
             *extra_flags]
    return FakeSB({"scraper_sources": [{"id": s, "active": True, "society": f"S{s}"} for s in (1, 18, 500, 600)],
                   "conferences": confs, "pricing_tiers": tiers, "contract_flags": flags,
                   "event_flags": [{"conference_id": 3, "society": None, "fields": ["pricing"], "status": "open",
                                    "created_at": "2026-12-18T10:00:00"},
                                   {"conference_id": 7, "society": None, "fields": ["venue"], "status": "open"}],
                   "haiku_pricing_checks": memo or []})


def test_select_candidates_comes_from_the_nightly_results():
    out = hp.select_candidates(_cand_sb(), today=date(2026, 12, 20))
    got = {c["id"]: (c["reasons"], c["mode"]) for c in out}
    assert got == {3: (["flagged"], "browse"), 11: (["failing"], "browse"), 2: (["unproven"], "mapped_first"),
                   4: (["non_ticket"], "mapped_first"),
                   8: (["copied"], "mapped_first"), 9: (["copied"], "mapped_first"), 10: (["copied"], "mapped_first"),
                   1: (["problem"], "browse")}
    assert [c["id"] for c in out][:3] == [3, 11, 2]
    # a stored-state "no price" alone (12) no longer puts an event on the list: only the nightly read's flag does


def test_no_price_source_only_when_an_admin_flags_it():
    sb = _cand_sb(extra_flags=[{"conference_id": 5, "field": "pricing_tiers", "reason_code": "pricing_unproven",
                                "first_flagged_on": "2026-12-19", "last_flagged_on": "2026-12-19"}])
    assert 5 not in {c["id"] for c in hp.select_candidates(sb, today=date(2026, 12, 20))}
    sb.tables["event_flags"].append({"conference_id": 5, "society": None, "fields": ["pricing"], "status": "open",
                                     "created_at": "2026-12-19T09:00:00"})
    assert 5 in {c["id"] for c in hp.select_candidates(sb, today=date(2026, 12, 20))}


def test_already_checked_and_page_unchanged_is_left_out():
    memo = {2: {"conference_id": 2, "checked_on": "2026-12-13", "page_hash": "h2", "decision": "nothing"},
            1: {"conference_id": 1, "checked_on": "2026-12-13", "page_hash": None, "decision": "same"},
            3: {"conference_id": 3, "checked_on": "2026-12-13", "page_hash": None, "decision": "keep_flag"}}
    skipped = {}
    out = hp.select_candidates(_cand_sb(), today=date(2026, 12, 20), memo=memo, skipped=skipped)
    ids = {c["id"] for c in out}
    assert 2 not in ids and 1 not in ids and set(skipped) == {1, 2}
    assert 3 in ids          # flagged by an admin AFTER Haiku's check: read again
    # the nightly page read changed since the check: read again
    memo[2]["page_hash"] = "older"
    assert 2 in {c["id"] for c in hp.select_candidates(_cand_sb(), today=date(2026, 12, 20), memo=memo)}
    # an 8-week-old check is renewed even on an unchanged page
    memo[1]["checked_on"] = "2026-10-01"
    assert 1 in {c["id"] for c in hp.select_candidates(_cand_sb(), today=date(2026, 12, 20), memo=memo)}


def test_hand_picked_ids_are_read_whatever_the_signals_and_memo():
    memo = {2: {"conference_id": 2, "checked_on": "2026-12-19", "page_hash": "h2", "decision": "nothing"}}
    out = hp.select_candidates(_cand_sb(), today=date(2026, 12, 20), ids=[2, 12, 6], memo=memo)
    assert {c["id"]: c["reasons"] for c in out} == {2: ["unproven"], 12: ["asked"]}     # 6 is past: never


def test_load_memo_without_the_table_remembers_nothing():
    class NoTable(FakeSB):
        def table(self, name):
            if name == hp.MEMO_TABLE:
                raise RuntimeError("relation does not exist")
            return super().table(name)
    assert hp.load_memo(NoTable({})) == {}
    rows = [{"conference_id": 9, "checked_on": "2026-12-20", "page_hash": "x", "decision": "same", "haiku_status": "prices"}]
    assert hp.load_memo(FakeSB({hp.MEMO_TABLE: rows}))[9]["decision"] == "same"


def test_record_check_writes_the_page_hash_and_answer():
    calls = []

    class Up:
        def upsert(self, row, on_conflict=None):
            calls.append((row, on_conflict))
            return self

        def execute(self):
            return NS(data=[])

    class SB:
        def table(self, name):
            assert name == hp.MEMO_TABLE
            return Up()
    ev = {"id": 2, "source_id": 500, "detail_hash": "h2"}
    rec = {"decision": "nothing", "usd": 0.0123, "steps": [{"status": "none_published"}]}
    assert hp.record_check(SB(), ev, rec, "50560390208", today=date(2026, 12, 20))
    row, key = calls[0]
    assert key == "conference_id" and row["page_hash"] == "h2" and row["haiku_status"] == "none_published"
    assert row["checked_on"] == "2026-12-20" and row["decision"] == "nothing"


def test_memo_from_earlier_results_keeps_only_answers_with_nothing_to_save(tmp_path):
    from tools import haiku_pricing_run as run
    d = tmp_path / "2026-12-19_wide_run1"
    d.mkdir()
    f = d / "results.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in (
        {"id": 1, "decision": "same", "steps": [{"status": "prices"}]},
        {"id": 2, "decision": "would_save", "steps": [{"status": "prices"}]},
        {"id": 3, "decision": "nothing", "steps": [{"status": "none_published"}]},
        {"id": 4, "decision": "keep_flag", "steps": []})) + "\n")
    memo = run._memo_from(str(f))
    assert set(memo) == {1, 3, 4} and memo[3]["checked_on"] == "2026-12-19" and memo[3]["haiku_status"] == "none_published"
    later = tmp_path / "2026-12-20_regate_run2"
    later.mkdir()
    (later / "results.jsonl").write_text(json.dumps({"id": 4, "decision": "would_save", "steps": []}) + "\n")
    assert set(run._memo_from(f"{f},{later / 'results.jsonl'}")) == {1, 3}      # the later answer wins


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


def test_sunday_list_preview_reads_nothing_and_projects_cost(tmp_path):
    from tools import haiku_pricing_run as run
    cands = hp.select_candidates(_cand_sb(), today=date(2026, 12, 20))
    assert run._write_list(cands, {5: "checked"}, str(tmp_path)) == 0
    md = (tmp_path / "SUNDAY_LIST.md").read_text()
    assert "would read: 8 events" in md and "already checked and page unchanged: 1" in md
    assert len((tmp_path / "sunday_list.jsonl").read_text().splitlines()) == 8


def test_page_copies_of_a_stopped_run_are_still_read(tmp_path):
    import gzip
    from tools import haiku_pricing_run as run
    p = tmp_path / "page_copies.jsonl.gz"
    raw = open(p, "wb")
    gz = gzip.GzipFile(fileobj=raw, mode="wb")
    for i in (1, 2):
        gz.write((json.dumps({"id": i, "pages": {"u": f"page {i}"}}) + "\n").encode())
        gz.flush()
    raw.close()                  # stopped: no gzip ending written
    assert run._read_copies(str(p)) == {1: {"u": "page 1"}, 2: {"u": "page 2"}}



def test_ai_reader_off_reads_no_prices_with_an_ai(monkeypatch):
    from extractors import pricing_step as ps
    import pricing_switch
    monkeypatch.setenv("PRICING_AI_READER", "off")
    assert pricing_switch.ai_reader_off()
    with pytest.raises(ps.ImageReadFailed):
        ps._vision_read(["https://example.org/fees.png"])
    called = []
    res = NS(notes=[], event={})
    pmap = NS(ai=True)
    assert ps._ai_tiers("<p>Member £295</p>", pmap, res, ai_call=lambda p: called.append(p) or "{}") == []
    assert not called and "weekly Haiku" in res.notes[0]
    import vision
    assert vision.extract_pricing_from_images(["https://example.org/fees.png"]) == []
    monkeypatch.delenv("PRICING_AI_READER")
    assert not pricing_switch.ai_reader_off()


def test_ers_and_no_price_decisions_never_go_to_haiku():
    """ERS (60) robots.txt disallows AI crawlers; 6 ERS academy events show no price by Rai's choice (22 Dec 2026)."""
    sb = _cand_sb()
    sb.tables["scraper_sources"].append({"id": 60, "active": True, "society": "ERS"})
    sb.tables["conferences"] += [
        {"id": 4314, "source_id": 60, "conference_name": "ERS webinar", "start_date": "2027-01-28", "archived": False},
        {"id": 3617, "source_id": 500, "conference_name": "Academy", "start_date": "2027-02-01", "archived": False}]
    for cid in (4314, 3617):
        sb.tables["event_flags"].append({"conference_id": cid, "society": None, "fields": ["pricing"],
                                         "status": "open", "created_at": "2026-12-19T09:00:00"})
    skipped = {}
    out = hp.select_candidates(sb, today=date(2026, 12, 20), skipped=skipped)
    ids = {c["id"] for c in out}
    assert 4314 not in ids and 3617 not in ids and 3 in ids
    assert skipped[4314] == skipped[3617] == "haiku_skip"
    assert not {c["id"] for c in hp.select_candidates(sb, today=date(2026, 12, 20), ids=[4314, 3617])}


def test_every_restricted_source_is_kept_from_haiku():
    """Sites on the owner's "Not allowed" list never go to Haiku, which browses as an AI reader."""
    ts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "medconf-website", "src", "lib", "admin",
                      "restricted-sources.ts")
    listed = {int(n) for n in re.findall(r"sourceId: (\d+)", open(ts, encoding="utf-8").read())}
    assert listed and listed <= hp.HAIKU_SKIP_SOURCES


# 27 Dec (SCCM 4669): the stored tickets were on the event's declared booking page, which Haiku never opened
BOOK = "https://registration.example-tickets.com/e/test-congress-2027"


def test_stored_amounts_on_the_declared_booking_page_are_kept():
    ev = dict(EV, booking_url=BOOK)
    page = "Test Congress 2027 tickets\n" + "Onsite member €715 Onsite trainee €220\n" * 20
    b = FakeBrowser({URL: (URL, NOFEE_HTML, NOFEE_TEXT), BOOK: (BOOK, f"<p>{page}</p>", page)})
    g = hp.gate(ev, answer(status="none_published"), b, COPIED)
    assert g.decision == "nothing" and "booking page" in g.notes[-1], g.notes
    assert BOOK in b.opened


def test_unreadable_declared_booking_page_never_removes():
    ev = dict(EV, booking_url=BOOK)
    g = hp.gate(ev, answer(status="none_published"), FakeBrowser({URL: (URL, NOFEE_HTML, NOFEE_TEXT)}), COPIED)
    assert g.decision == "nothing" and "not readable" in g.notes[-1], g.notes


def test_readable_booking_page_without_the_stored_amounts_still_removes():
    ev = dict(EV, booking_url=BOOK)
    page = "Test Congress 2027 registration opens in spring. " * 20
    b = FakeBrowser({URL: (URL, NOFEE_HTML, NOFEE_TEXT), BOOK: (BOOK, f"<p>{page}</p>", page)})
    g = hp.gate(ev, answer(status="none_published"), b, COPIED)
    assert g.decision == "would_remove", g.notes


def test_stored_amount_only_in_the_booking_pages_structured_data_is_kept():
    # 27 Dec (BTS 6006): Eventbrite's ticket panel had not drawn; its schema.org offers still said £150
    ev = dict(EV, booking_url=BOOK)
    page = "Test Congress 2027 on Eventbrite. About this event. " * 20
    ld = ('<script type="application/ld+json">{"@type": "Event", "name": "Test Congress 2027", "offers": '
          '{"@type": "AggregateOffer", "lowPrice": 715.0, "highPrice": 220.0, "priceCurrency": "EUR"}}</script>')
    b = FakeBrowser({URL: (URL, NOFEE_HTML, NOFEE_TEXT), BOOK: (BOOK, f"<html>{ld}<p>{page}</p></html>", page)})
    g = hp.gate(ev, answer(status="none_published"), b, COPIED)
    assert g.decision == "nothing" and "booking page" in g.notes[-1], g.notes


# 27 Dec: a removal needs proof, not only "Haiku saw no price" (SCCM 4669, BTS 6006 were real prices)
PLAIN_HTML = ("<html><body><main><h1>Test Congress 2027</h1><p>10-11 March 2027, London. Join us for two days of "
              "talks.</p>" + "<p>About the congress.</p>" * 40 + "</main></body></html>")
PLAIN_TEXT = "Test Congress 2027\n10-11 March 2027, London. Join us for two days of talks."


def test_no_proof_keeps_stored_prices_and_flags():
    g = hp.gate(EV, answer(status="none_published"), FakeBrowser({URL: (URL, PLAIN_HTML, PLAIN_TEXT)}), COPIED)
    assert g.decision == "keep_flag" and "nothing proves them wrong" in g.notes[-1], g.notes


def test_copied_set_is_proof_for_a_removal():
    ev = dict(EV, reasons=["copied"])
    g = hp.gate(ev, answer(status="none_published"), FakeBrowser({URL: (URL, PLAIN_HTML, PLAIN_TEXT)}), COPIED)
    assert g.decision == "would_remove" and "copied" in g.notes[-1], g.notes


def test_fees_to_be_announced_wording_is_proof_for_a_removal():
    html = PLAIN_HTML.replace("Join us", "Registration Fees To Be Announced. Join us")
    g = hp.gate(EV, answer(status="none_published"), FakeBrowser({URL: (URL, html, PLAIN_TEXT)}), COPIED)
    assert g.decision == "would_remove" and "To Be Announced" in g.notes[-1], g.notes


def test_one_sold_out_rate_is_not_proof():
    html = PLAIN_HTML.replace("Join us", "Early rate: sold out. Join us")
    g = hp.gate(EV, answer(status="none_published"), FakeBrowser({URL: (URL, html, PLAIN_TEXT)}), COPIED)
    assert g.decision == "keep_flag", g.notes


def test_free_read_with_prices_blocks_a_removal():
    # 27 Dec (BTS 6006): the free read found £150 in the same run; Haiku's "none published" must not remove it
    ev = dict(EV, reasons=["copied"])
    free = NS(tiers=[{"tier_label": "Standard", "price_gbp": 150.0, "currency": "GBP"}], complete=True)
    g = hp.gate(ev, answer(status="none_published"), FakeBrowser({URL: (URL, PLAIN_HTML, PLAIN_TEXT)}), COPIED, free)
    assert g.decision == "keep_flag" and "free map read" in g.notes[-1], g.notes


def test_runner_refuses_to_start_without_beautifulsoup(monkeypatch, tmp_path, capsys):
    """Weekly runs 21-27 Dec 2026 ran without beautifulsoup4: table rows, hidden tabs and page links read as empty with
    no error. The runner now stops before any database read or Haiku call."""
    from extractors import haiku_pricing as hp
    from tools import haiku_pricing_run as run
    monkeypatch.setattr(hp, "BeautifulSoup", None)
    monkeypatch.setattr("sys.argv", ["haiku_pricing_run", "--out", str(tmp_path / "out"), "--list-only"])
    assert run.main() == 2
    assert "beautifulsoup4 is not installed" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


def test_rows_text_reads_hidden_tab_tables():
    from extractors import haiku_pricing as hp
    html = ('<div style="display:none"><table><tr><th>Ticket</th><th>Fee</th></tr>'
            '<tr><td>Non-member</td><td>£250</td></tr></table></div>')
    assert "Non-member\t£250" in hp.rows_text(html)
