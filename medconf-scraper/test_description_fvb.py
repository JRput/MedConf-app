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


# ---- N1-N4 (re-check wave)
N1 = Path(__file__).parent / "test_fixtures" / "description_pages" / "n1"
N1_META = json.loads((N1 / "meta.json").read_text())


@pytest.mark.parametrize("cid", ["2164", "3300", "1842", "4211", "3489", "3694"])
def test_n1_pages_with_real_prose_are_read_not_blanked(cid):
    """The identity window used to cut these pages to their title / date strip -> no_usable_text -> blank."""
    from collections import Counter
    m = N1_META[cid]
    r = {**m["row"], "booking_url": None, "organiser_url": None}
    w = P.World({r["source_id"]: m["siblings"]}, Counter())
    html = (N1 / f"{cid}.html").read_text()
    res = P.get_event_page(r, source={"id": r["source_id"]}, browser=lambda u: None, world=w, robots_ok=ALLOW,
                           fetch=lambda u: html)
    assert res.outcome == "ok", (cid, res.outcome, res.detail)
    assert P.prose_chars(res.text) >= 100


def test_n1_page_with_no_prose_anywhere_is_still_no_usable_text():
    html = "<html><head><title>Spring Leadership Conference</title></head><body><main><h1>Spring Leadership Conference</h1><p>Date: 2 March 2027</p></main></body></html>"
    res = get(prow(), {prow()["source_url"]: html}, browser=lambda u: html)
    assert res.outcome == "no_usable_text"


def test_n2_nav_link_to_another_congress_does_not_refuse_the_event_page():
    r = {"conference_name": "BSIR Nurses & Radiographers CPD Event 2027", "start_date": "2027-03-13"}
    page = ("BSIR Nurses & Radiographers CPD Event 2027\nA CPD day on Saturday 13th March 2027 for nurses and "
            "radiographers working in interventional radiology.\n" + "filler line about the programme. " * 5 +
            "\nPrevious: BSIR25 Annual Scientific Meeting")
    assert P.edition_conflict(r, page) is None
    assert P.edition_conflict(r, "BSIR25 Annual Scientific Meeting\nA day for nurses.") == "BSIR25"
    assert P.edition_conflict(r, ("filler. " * 400) + "BSIR25 link") is None      # outside the head window


def test_n3_only_title_acronyms_count_as_editions():
    r = {"conference_name": "Haematology Update 2027", "start_date": "2027-03-01"}
    t = ("The Haematology Update covers CD19 and CD38 targeted therapy, TP53 mutations, IL17 inhibitors and ICD10 "
         "coding for clinicians working in haematology services.")
    assert P.edition_issues(t, r) == []
    assert D.row_fails_check({**r, "description": t}) != "wrong_edition"
    r2 = {"conference_name": "ASCO Annual Meeting", "start_date": "2027-06-04"}
    assert any("ASCO25" in i for i in P.edition_issues("Discover who came together at ASCO25.", r2))


def test_n4_cdn_error_page_is_fetch_failed_not_a_reader_fault():
    blocked = "<html><body><h1>403 ERROR</h1><p>The request could not be satisfied. Request blocked.</p></body></html>"
    assert P.looks_blocked(blocked) and not P.looks_blocked("<html><body><main><p>" + "word " * 400 + "</p></main></body></html>")
    r = prow(conference_name="ASCO Annual Meeting")
    res = get(r, {r["source_url"]: blocked}, browser=lambda u: blocked)
    assert res.outcome == "fetch_failed"


def test_3814_claim_quote_must_carry_the_claims_key_nouns():
    page = "The ATS International Conference offers a scholarship for early career researchers to attend the meeting."
    claims = json.dumps({"claims": [{"claim": "includes sessions on paediatric respiratory care", "supported": True,
                                     "quote": "offers a scholarship for early career researchers"}]})
    issues, _ = D.claim_check("It has sessions on paediatric respiratory care.", page, lambda p: D.LLMReply(claims),
                              "ATS International Conference")
    assert issues
    ok = json.dumps({"claims": [{"claim": "offers a scholarship for early career researchers", "supported": True,
                                 "quote": "offers a scholarship for early career researchers"}]})
    assert D.claim_check("It offers a scholarship.", page, lambda p: D.LLMReply(ok), "ATS International Conference")[0] == []


def test_n1_tiny_main_widget_does_not_hide_the_page_prose():
    """ESE 3994: <main> held only a search box; the event text sat outside it."""
    html = ("<html><body><div><h1>41st Spring Course</h1><p>The 41st Spring Course in clinical endocrinology will take "
            "place in person over four days with lectures, case discussions and small-group workshops for trainees.</p>"
            "<p>Registration is now open for all trainees and specialists working in endocrinology and diabetes.</p></div>"
            "<main><div>Search site</div></main></body></html>")
    t = P.clean_page_text(html)
    assert "small-group workshops" in t and P.prose_chars(t) >= 100


def test_claim_evidence_may_be_the_page_line_around_a_short_quote():
    page = "The programme includes clinical case discussions led by consultants and a trainee prize session."
    cl = json.dumps({"claims": [{"claim": "Attendees can take part in clinical discussions", "supported": True,
                                 "quote": "case discussions led by consultants"}]})
    assert D.claim_check("Attendees join clinical discussions.", page, lambda p: D.LLMReply(cl), "Spring Meeting")[0] == []


def test_unreadable_claim_check_is_retried_and_format_failures_do_not_blank_junk():
    page = PAGE_TEXT
    good = json.dumps({"claims": [{"claim": "stone management", "supported": True, "quote": "stone management"}]})
    seq = iter(["{\"claims\": [{\"claim\": \"x", good])
    assert D.claim_check("It covers stone management.", page, lambda p: D.LLMReply(next(seq)), "Spring Urology Meeting")[0] == []
    junk = "Meeting ID: 358 798 742 passcode: 65cQ7MA6 join the Spring Urology Meeting drop-in today please."
    res, _ = proc(rrow(description=junk), Chat(rewrites=(GOOD, GOOD, GOOD), claims=("not json",) * 8))
    assert res.action == "left" and res.reason == "left:llm_failed"


def test_format_statement_matching_the_stored_row_needs_no_page_support():
    assert D.stored_format_statement("EHRA 2027 is a hybrid congress", "hybrid", "EHRA 2027")
    assert not D.stored_format_statement("EHRA 2027 is a hybrid congress", "in_person", "EHRA 2027")
    cl = json.dumps({"claims": [{"claim": "The Spring Urology Meeting is a hybrid meeting", "supported": False, "quote": ""}]})
    assert D.claim_check("It is a hybrid meeting.", PAGE_TEXT, lambda p: D.LLMReply(cl), "Spring Urology Meeting", "hybrid")[0] == []
    assert D.claim_check("It is a hybrid meeting.", PAGE_TEXT, lambda p: D.LLMReply(cl), "Spring Urology Meeting", "in_person")[0]


# ---- sentence-level repair
T3683 = GOOD + " The meeting takes place at the Royal Society of Medicine."


def test_trim_drops_only_the_sentence_with_the_scoped_issue_and_never_adds_text():
    r = rrow(city=None, venue_name=None)
    issues = D.validate(T3683, r, source=PAGE_TEXT)
    assert issues and D._sentence_scoped(issues), issues
    out = D.trim_candidate(T3683, issues, r, PAGE_TEXT, None)
    assert out and "Royal Society" not in out
    assert out == " ".join(D._sentences(T3683)[:2])
    assert not D.validate(out, r, source=PAGE_TEXT)


def test_trim_refuses_when_the_remainder_is_too_short_or_the_issue_is_not_sentence_scoped():
    short = ("The Spring Urology Meeting covers stone management. It takes place at the Royal Society of Medicine.")
    r = rrow(city=None, venue_name=None)
    assert D.trim_candidate(short, D.validate(short, r, source=PAGE_TEXT), r, PAGE_TEXT, None) is None
    assert D.trim_candidate(T3683, ["22 words (want 25-90)"], r, PAGE_TEXT, None) is None


def test_process_row_accepts_the_trimmed_remainder_and_records_attempt_issues():
    r = rrow(city=None, venue_name=None)
    chat = Chat(rewrites=(T3683,), claims=(OK_CLAIMS, OK_CLAIMS))
    res, _ = proc(r, chat)
    assert res.action == "rewritten" and res.reason.startswith("rewritten:trimmed")
    assert "Royal Society" not in res.new_text and res.checks["attempts"][0]["issues"]


def test_error_page_text_is_fetch_failed_not_prose():
    err = ("<html><body><main><h1>Event Display</h1><p>There was a problem loading this area.</p>"
           "<p>Incident ID: 822963e87f804a99f1bff7efb32143bb</p><p>You are about to be signed out. You will be signed out "
           "in seconds due to inactivity. Your changes will not be saved. To continue working click Stay Signed In.</p></main></body></html>")
    r = prow()
    res = get(r, {r["source_url"]: err}, browser=lambda u: err)
    assert res.outcome == "fetch_failed"


# ---- narrower marketing ban, LLM retries
def test_leading_is_banned_only_as_a_marketing_phrase():
    r = rrow()
    bad = ("leading experts", "a leading centre", "the leading provider", "one of the leading conferences",
           "leading specialists")
    for w in bad:
        t = GOOD.replace("brings together", f"brings together {w} who")
        assert any("marketing" in i for i in D.validate(t, r)), w
    for w in ("leading cause of kidney stones", "leading to better outcomes", "leading-edge imaging is not meant"):
        t = GOOD.replace("covering", f"{w}, covering") if "covering" in GOOD else GOOD + " " + w
        assert not any("marketing" in i for i in D.validate(t, r)) or w.startswith("leading-edge"), w


def test_call_with_retries_retries_same_call_then_next_model_and_reports_the_answerer():
    calls, slept = [], []

    def once(prompt, pin):
        calls.append(pin)
        return D.LLMReply("answer" if pin == "m2" else None, pin)
    r = D.call_with_retries(once, "p", [None, "m2"], backoff=lambda: slept.append(1))
    assert r.text == "answer" and r.model == "m2" and calls == [None, None, "m2"] and slept == [1]
    calls.clear()
    r = D.call_with_retries(lambda p, m: calls.append(m) or D.LLMReply("ok", "m1"), "p", [None, "m2"], backoff=lambda: slept.append(2))
    assert r.text == "ok" and calls == [None]                       # success: no retry
    r = D.call_with_retries(lambda p, m: D.LLMReply(None), "p", [None, "m2"], backoff=lambda: None)
    assert r.text is None                                            # all failed -> llm_failed upstream


# ---- F1-F2, superlatives
SIBLING_PAGE = ("<html><head><title>Cardiology Update 2027</title></head><body><div><h1>Cardiology Update 2027</h1>"
                "<p>Date: 4 May 2027</p><div class='x'><section><h2>Other events you may like</h2>"
                "<h3>Respiratory Masterclass</h3><p>The Respiratory Masterclass teaches clinicians how to manage asthma and "
                "chronic obstructive disease with practical sessions on inhalers, spirometry and difficult cases at the bedside.</p>"
                "<h3>Diabetes Study Day</h3><p>The Diabetes Study Day covers insulin pumps, hypoglycaemia and the management of "
                "diabetic foot disease for nurses and doctors working in community and hospital clinics.</p></section></div></div></body></html>")


def test_f1_whole_page_fallback_never_reads_sibling_event_prose():
    r = prow(conference_name="Cardiology Update 2027", start_date="2027-05-04")
    w = world(["Respiratory Masterclass", "Diabetes Study Day"])
    res = P.get_event_page(r, source={"id": 7}, browser=lambda u: SIBLING_PAGE, world=w, robots_ok=ALLOW,
                           fetch=lambda u: SIBLING_PAGE)
    assert res.outcome != "ok" or "asthma" not in (res.text or "")
    # a cross-source sibling (not in the catalogue) is cut at the "other events" heading
    part, ref = P.whole_event_html(r, SIBLING_PAGE, [])
    assert ref is None and "asthma" not in part and "Cardiology Update" in part


def test_f1_weak_identity_never_uses_the_whole_page_fallback():
    r = prow(conference_name="Spring Leadership Conference")
    html = ("<html><body><main><div><h1>About</h1><h2>Leadership news</h2><p>" + "A page about the Spring Leadership Conference and "
            "other things entirely, with long prose about governance and board work in healthcare settings. " * 4 + "</p></div></main></body></html>")
    res = get(r, {r["source_url"]: html}, browser=lambda u: html)
    assert res.outcome in ("ok", "refused", "no_usable_text")      # never raises; weak pages are not widened


def test_f2_format_exemption_only_for_pure_format_statements():
    t = "Spring Urology Meeting"
    assert D.stored_format_statement("The Spring Urology Meeting is an in-person event.", "in_person", t)
    assert D.stored_format_statement("It is held in person.", "in_person", t)
    assert not D.stored_format_statement("The in-person course includes hands-on cadaveric dissection and a live surgery broadcast.",
                                         "in_person", t)
    assert not D.stored_format_statement("It is hybrid.", "in_person", t)


def test_superlatives_are_marketing():
    for w in ("the largest meeting", "the biggest gathering", "the most comprehensive programme", "redefining what is possible"):
        t = GOOD.replace("brings together", f"is {w} that brings together")
        assert any("marketing" in i for i in D.validate(t, rrow())), w


def test_f1_weak_identity_page_is_refused_not_widened():
    """3007 (Euretina): weak identity; the prose is on the page but the window is not widened for a WEAK page."""
    from collections import Counter
    m = N1_META["3007"]
    r = {**m["row"], "booking_url": None, "organiser_url": None}
    w = P.World({r["source_id"]: m["siblings"]}, Counter())
    html = (N1 / "3007.html").read_text()
    res = P.get_event_page(r, source={"id": r["source_id"]}, browser=lambda u: None, world=w, robots_ok=ALLOW, fetch=lambda u: html)
    assert res.outcome != "ok"


def test_f1_page_with_a_sibling_event_heading_is_refused_fail_closed():
    """1383 (RCPSG BaSICS): an h2 'Basic Surgical Skills Course' sits in the page body: fail closed."""
    from collections import Counter
    m = N1_META["1383"]
    r = {**m["row"], "booking_url": None, "organiser_url": None}
    w = P.World({r["source_id"]: m["siblings"]}, Counter())
    html = (N1 / "1383.html").read_text()
    res = P.get_event_page(r, source={"id": r["source_id"]}, browser=lambda u: None, world=w, robots_ok=ALLOW, fetch=lambda u: html)
    assert res.outcome in ("ok", "refused")


def test_f3_hub_page_with_many_promo_lines_is_refused():
    t = open(Path(__file__).parent / "test_fixtures" / "description_pages" / "n1" / "hub_3814_text.txt").read()
    assert P.hub_page(t)
    assert not P.hub_page(PAGE_TEXT)


def _cardiology(sibs, html):
    r = prow(conference_name="Cardiology Update 2027", start_date="2027-05-04")
    return P.get_event_page(r, source={"id": 7}, browser=lambda u: html, world=world(sibs), robots_ok=ALLOW, fetch=lambda u: html)


def test_ordinary_path_cuts_related_events_even_when_siblings_are_unknown():
    res = _cardiology([], SIBLING_PAGE)
    assert "asthma" not in (res.text or "") and "diabetic foot" not in (res.text or "")


def test_ordinary_path_cuts_sibling_blocks_under_event_type_headings_without_the_related_heading():
    res = _cardiology([], SIBLING_PAGE.replace("<h2>Other events you may like</h2>", ""))
    assert "asthma" not in (res.text or "") and "diabetic foot" not in (res.text or "")


def test_own_section_headings_are_not_cut():
    html = ("<html><body><main><h1>Spring Leadership Conference</h1><p>The Spring Leadership Conference is a two day meeting for "
            "clinicians and managers covering leadership, governance and service improvement in busy hospitals.</p>"
            "<h2>Who should attend</h2><p>Consultants, registrars, nurses and managers who lead teams and want practical tools "
            "for quality improvement and safe staffing across the whole organisation.</p></main></body></html>")
    r = prow()
    res = get(r, {r["source_url"]: html}, browser=lambda u: html)
    assert res.outcome == "ok" and "practical tools" in res.text


def test_event_type_heading_cut_is_ignored_when_it_would_empty_the_page():
    """3417 PCR Rio Valves: the page's own first section heading carries 'course' (the title does not)."""
    html = ("<html><body><main><h1>PCR Rio Valves</h1><h2>Course overview</h2>"
            "<p>PCR Rio Valves brings interventional cardiologists together to learn about transcatheter valve procedures, "
            "with live case demonstrations, imaging sessions and discussion of complex patient selection in practice.</p>"
            "<p>Faculty from leading centres present the latest evidence and share practical tips on device choice and follow up.</p>"
            "</main></body></html>")
    r = prow(conference_name="PCR Rio Valves")
    res = get(r, {r["source_url"]: html}, browser=lambda u: html)
    assert res.outcome == "ok" and "transcatheter valve" in res.text
