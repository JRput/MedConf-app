"""Findings of the 2026-12-06 reviewer (FVB): wrong-edition pages, form-wrapped pages, lookup misses, junk kept,
marketing wording, fail-closed identity. Each test failed on the pre-fix code."""
import json
import sys
from pathlib import Path

import pytest

import description_pages as P
import description_rewrite as D
import description_backup as B
from test_description_pages import row as prow, world, fx, ALLOW, get, _sccm_row, _eanm, _eanm_fetch
from test_description_rewrite import row as rrow, Chat, Page, GOOD, PAGE_TEXT, proc, OK_CLAIMS
from test_description_backup import mk

EMUC = {"id": 4015, "conference_name": "European Multidisciplinary Congress on Urological Cancers (EMUC28)",
        "start_date": "2028-11-09", "end_date": "2028-11-11", "source_id": 7, "city": None, "venue_name": None}


# ---- H1
def test_h1_validate_rejects_output_naming_another_edition():
    t = ("The EMUC26 congress brings urologists, oncologists and radiologists together to discuss multidisciplinary "
         "care of urological cancers. Sessions cover prostate, bladder and kidney cancer management, with case "
         "discussions and expert debates for clinicians across specialties.")
    assert any("another edition" in i for i in D.validate(t, EMUC))
    t2 = t.replace("EMUC26", "EMUC28")
    assert not any("edition" in i for i in D.validate(t2, EMUC))
    t3 = t.replace("The EMUC26 congress", "The 18th EMUC28 congress")
    assert any("18th" in i for i in D.validate(t3, EMUC))


def test_h1_page_about_another_edition_is_refused_generic_and_hook():
    page = ("<html><head><title>EMUC26 - 18th Multidisciplinary Congress</title></head><body><main>"
            "<h1>EMUC26</h1><p>The 18th European Multidisciplinary Congress on Urological Cancers EMUC26 is a meeting "
            "for urologists and oncologists covering prostate, bladder and kidney cancer care with debates and "
            "case discussions for all clinicians involved.</p></main></body></html>")
    r = prow(conference_name=EMUC["conference_name"], start_date="2028-11-09",
             source_url="https://emuc.example/")
    res = get(r, {r["source_url"]: page})
    assert res.outcome != "ok"
    assert P.edition_conflict(r, "EMUC26 the 18th congress") == "EMUC26"
    assert P.edition_conflict(r, "EMUC28 in Vienna") is None


def test_h1_ordinal_edition_conflict_and_day_ordinals_ignored():
    r = {"conference_name": "39th Annual Scientific Meeting", "start_date": "2027-05-01"}
    assert P.edition_conflict(r, "Welcome to the 38th Annual Scientific Meeting") is not None
    assert P.edition_conflict(r, "Welcome to the 39th Annual Scientific Meeting, 5th May") is None
    assert P.ordinal_editions("held on 5th May and May 6th") == set()


def test_h1_hook_text_naming_another_edition_is_refused():
    class Ext:
        @classmethod
        def description_page_text(cls, row, tools):
            return ("EMUC26 is the 18th European Multidisciplinary Congress on Urological Cancers for urologists and "
                    "oncologists, covering prostate, bladder and kidney cancer management in detail across the days.")
    from extractors.base import BaseExtractor
    res = P._try_hook({**EMUC}, Ext, P.PageTools(Ext))
    assert res.outcome == "refused" and "other_edition" in res.detail


# ---- H2
def test_h2_form_wrapped_page_keeps_its_prose():
    html = fx("../bhs_event_trauma_2026-12-02.html") if False else (Path(__file__).parent / "test_fixtures" /
                                                                    "bhs_event_trauma_2026-12-02.html").read_text(encoding="utf-8")
    t = P.clean_page_text(html)
    assert len(t) > 200 and P.prose_chars(t) > 100
    synth = ("<html><body><form method='post' action='/x'><input type='hidden' name='a' value='b'>"
             "<main><h1>Spring Meeting</h1><p>The Spring Meeting is a two day programme for surgeons and trainees "
             "covering stone management, reconstructive surgery and robotic techniques with workshops for all.</p>"
             "<label>Email</label><input type='text'><button>Go</button></main></form></body></html>")
    s = P.clean_page_text(synth)
    assert "two day programme" in s and "Email" not in s and "Go" not in s.split("\n")


# ---- M3
def test_m3_sccm_card_missing_is_fetch_failed_not_blank():
    r = _sccm_row("Airway Skills Course", 0)
    r["source_url"] = r["source_url"].split("#")[0] + "#evt-doesnotexist"
    res = P.get_event_page(r, source={"id": 52}, browser=None, world=world(source_id=52), robots_ok=ALLOW,
                           fetch=lambda u: fx("shared_calendar_cards.html"))
    assert res.outcome == "fetch_failed" and "no longer listed" in res.detail


def test_m3_eanm_organiser_page_robots_refused_is_refused():
    r = _eanm("symposium", name="Neuro Oncology Symposium 2027", organiser_url="https://symposium.example.org/")
    res = P.get_event_page(r, source={"id": 51}, browser=None, world=world(source_id=51),
                           robots_ok=lambda u: "symposium.example.org" not in u, fetch=_eanm_fetch)
    assert res.outcome == "refused" and "robots" in res.detail


def test_m3_eanm_record_missing_is_fetch_failed():
    r = _eanm("not-in-listing", name="Ghost Event")
    res = P.get_event_page(r, source={"id": 51}, browser=None, world=world(source_id=51), robots_ok=ALLOW,
                           fetch=_eanm_fetch)
    assert res.outcome == "fetch_failed"


# ---- M6
def test_m6_maintenance_notice_is_junk_markup():
    import description_quality as Q
    t = ("The ARRS website is undergoing a system upgrade. Members will need a password update before they "
         "can sign in again to view the annual meeting pages and registration area.")
    assert Q.check_description(t, title="ARRS Annual Meeting").reason == "junk_markup"


def test_m6_junk_old_text_on_refused_or_failed_page_is_blanked():
    junk = "Our site is undergoing a system upgrade; a password update is needed for the annual meeting pages today."
    for outcome in ("refused", "fetch_failed"):
        res, _ = proc(rrow(description=junk), page=Page(outcome=outcome, text="", detail="x"))
        assert res.action == "blank" and res.reason == "blank:junk_on_unreadable_page"


# ---- L7
def test_l7_update_exception_after_commit_keeps_backup_and_reports_written():
    c = mk()
    real = c.table

    def table(t):
        q = real(t)
        if t == "conferences":
            ex = q.execute
            def boom():
                if q.op == "update":
                    ex()
                    raise RuntimeError("timeout after commit")
                return ex()
            q.execute = boom
        return q
    c.table = table
    assert B.write_with_backup(c, 1, old_text="old text", new_text="New text.", new_quality="ok", run_id="r", reason="x")
    assert len(c.tables["description_backups"]) == 1


def test_l7_update_exception_without_commit_drops_backup():
    c = mk()
    real = c.table

    def table(t):
        q = real(t)
        if t == "conferences" :
            ex = q.execute
            def boom():
                if q.op == "update":
                    raise RuntimeError("down")
                return ex()
            q.execute = boom
        return q
    c.table = table
    assert not B.write_with_backup(c, 1, old_text="old text", new_text="New text.", new_quality="ok", run_id="r", reason="x")
    assert c.tables["description_backups"] == []


# ---- L8
def test_l8_trial_passes_row_prices_to_process_row():
    sys.path.insert(0, str(Path(__file__).parent / "tools"))
    from tools import description_trial as T
    seen = {}
    pr = lambda r, **k: seen.update(k) or "x"            # noqa: E731
    T.make_process("client", {5: [120.0]}, pr)({"id": 5}, "ESMO")
    assert seen["prices"] == [120.0]


# ---- L9
def test_l9_marketing_wording_rejected():
    for w in ("premier", "leading", "world-class", "renowned", "unique", "policy advocacy", "scholarly programs"):
        t = GOOD.replace("brings together", f"is a {w} event that brings together")
        assert any("marketing" in i for i in D.validate(t, rrow())), w
    assert not any("marketing" in i for i in D.validate(GOOD, rrow()))


def test_l9_claim_quotes_must_come_from_the_event_section_not_the_mission():
    page = ("Our mission is premier policy advocacy for the society and its scholarly programs.\n"
            "The Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management.")
    sc = D.event_scoped_text(page, "Spring Urology Meeting")
    assert "policy advocacy" not in sc and "stone management" in sc
    claims = json.dumps({"claims": [{"claim": "policy advocacy", "supported": True,
                                     "quote": "premier policy advocacy for the society"}]})
    issues, _ = D.claim_check("It promotes policy advocacy.", sc, lambda p: D.LLMReply(claims))
    assert issues


# ---- L10
def test_l10_ok_text_naming_a_hotel_is_rewritten_not_kept():
    old = ("The Spring Urology Meeting looks at how stone disease is diagnosed and managed, from imaging to surgery, "
           "and is held at the Hilton Hotel. Talks cover kidney and ureteric stones, robotic approaches and "
           "reconstruction, with case discussions for registrars, consultants and nurses.")
    res, _ = proc(rrow(description=old, venue_name=None, city=None))
    assert res.action == "rewritten"


# ---- L12
def test_l12_world_unavailable_fails_closed(monkeypatch):
    r = prow()
    res = P.get_event_page(r, source={"id": 7}, browser=None, world=P.World(ok=False), robots_ok=ALLOW,
                           fetch=lambda u: fx("event_with_related_events.html"))
    assert res.outcome == "refused" and res.detail == "world_unavailable"


def test_l12_partial_heading_must_cover_60_percent_of_title():
    r = prow(conference_name="Acute Medicine Update 2027", start_date="2027-05-01")
    html = ("<html><body><main><h1>Medicine Update</h1><p>" + "A long page about something else entirely. " * 20 +
            "</p></main></body></html>")
    assert P._anchored_window(r, html, ["Another Event"]) is None


def test_h1_stored_text_naming_another_edition_fails_the_check_and_is_blanked_on_a_refused_page():
    old = ("Leading experts in GU oncology, pathology, radiation oncology, radiology, nuclear medicine and urology "
           "explore best therapies and innovations at EMUC26. The congress covers prostate, bladder and kidney cancer care.")
    r = {**EMUC, "description": old}
    assert D.row_fails_check(r) == "wrong_edition"
    res, _ = proc(r, page=Page(outcome="refused", text="", detail="other_edition:EMUC26"))
    assert res.action == "blank"


def test_venue_and_date_mention_alone_is_not_junk_on_an_unreadable_page():
    t = ("The BSIR Nurses & Radiographers (BSIRNR) are delighted to invite you to participate in our Spring CPD Event on "
         "Saturday 13th March 2027 at the Medway Campus. The day will bring together nurses and radiographers working in "
         "interventional radiology to share practice and learn from colleagues.")
    r = rrow(conference_name="BSIR Nurses and Radiographers Spring CPD Event", description=t)
    assert not D._is_junk_text(t, r)
    for outcome in ("refused", "fetch_failed"):
        res, _ = proc(r, page=Page(outcome=outcome, text="", detail="x"))
        assert res.action != "blank", outcome
    asco = ("The ASCO Annual Meeting is The Place to Be. With a tradition of inspiring the oncology field, this event "
            "promises an experience found nowhere else. Discover who came together at #ASCO25.")
    res, _ = proc({**EMUC, "conference_name": "ASCO Annual Meeting", "start_date": "2027-05-28", "description": asco},
                  page=Page(outcome="refused", text="", detail="x"))
    assert res.action == "blank"
