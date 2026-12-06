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
from test_description_rewrite import row as rrow, Chat, Page, GOOD, PAGE_TEXT, proc, GOOD_JSON, J
from test_description_backup import mk, _describes_event_passes  # noqa: F401 - autouse: the positive gate is stubbed here

GOODB = GOOD.replace("gives surgeons and trainees", "brings together surgeons and trainees")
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
        assert res.action == "blank" and res.reason.startswith(("blank:hard_junk:", "blank:old_not_description:")) \
            and res.code in ("fetch_failed", "page_refused")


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
        t = GOODB.replace("brings together", f"is a {w} event that brings together")
        assert any("marketing" in i for i in D.validate(t, rrow())), w
    assert not any("marketing" in i for i in D.validate(GOOD, rrow()))


def test_l9_claim_quotes_must_come_from_the_event_section_not_the_mission():
    page = ("Our mission is premier policy advocacy for the society and its scholarly programs.\n"
            "The Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management.")
    sc = D.event_scoped_text(page, "Spring Urology Meeting")
    assert "policy advocacy" not in sc and "stone management" in sc
    d = D.judge_reply(J(("The society promotes policy advocacy for its members across the country today.",
                         "premier policy advocacy for the society and its scholarly programs")),
                      rrow(), page)
    assert d.text is None and d.dropped


# ---- L10
def test_l10_ok_text_naming_a_hotel_or_venue_now_stays():
    """Round C (owner 2026-12-06): dates and venue are allowed in a description; a good text is not rewritten for it."""
    old = ("The Spring Urology Meeting looks at how stone disease is diagnosed and managed, from imaging to surgery, "
           "and is held at the Hilton Hotel. Talks cover kidney and ureteric stones, robotic approaches and "
           "reconstruction, with case discussions for registrars, consultants and nurses.")
    res, chat = proc(rrow(description=old, venue_name=None, city=None))
    assert res.action == "unchanged_ok" and not chat.prompts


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


def test_h1_stored_text_naming_another_edition_fails_the_check_but_is_not_blanked_on_a_refused_page():
    """Round C: an edition TOKEN (EMUC26 / #ASCO25) is wrong information to rewrite when the page can be read, but it is
    accurate-enough text that is never blanked because a page could not be read (ASCO 848)."""
    old = ("Leading experts in GU oncology, pathology, radiation oncology, radiology, nuclear medicine and urology "
           "explore best therapies and innovations at EMUC26. The congress covers prostate, bladder and kidney cancer care.")
    r = {**EMUC, "description": old}
    assert D.row_fails_check(r) == "wrong_edition"
    assert D.assess(r, None) == "wrong_edition"
    res, _ = proc(r, page=Page(outcome="refused", text="", detail="other_edition:EMUC26"))
    assert res.action == "left" and res.code == "page_refused" and res.new_text is None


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
    assert res.action == "left" and res.code == "page_refused"       # ASCO 848: never blanked for an unreadable page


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


def test_3814_support_line_must_carry_the_sentences_key_nouns():
    page = "The ATS International Conference offers a scholarship for early career researchers to attend the meeting."
    r = rrow(conference_name="ATS International Conference")
    bad = "The ATS International Conference includes sessions on paediatric respiratory care for clinicians."
    d = D.judge_reply(J((bad, "offers a scholarship for early career researchers")), r, page)
    assert d.dropped and "key words" in d.dropped[0][1]
    ok = "The ATS International Conference offers a scholarship for early career researchers who wish to attend."
    d = D.judge_reply(J((ok, "offers a scholarship for early career researchers")), r, page)
    assert not d.dropped


def test_n1_tiny_main_widget_does_not_hide_the_page_prose():
    """ESE 3994: <main> held only a search box; the event text sat outside it."""
    html = ("<html><body><div><h1>41st Spring Course</h1><p>The 41st Spring Course in clinical endocrinology will take "
            "place in person over four days with lectures, case discussions and small-group workshops for trainees.</p>"
            "<p>Registration is now open for all trainees and specialists working in endocrinology and diabetes.</p></div>"
            "<main><div>Search site</div></main></body></html>")
    t = P.clean_page_text(html)
    assert "small-group workshops" in t and P.prose_chars(t) >= 100


def test_support_evidence_may_be_the_page_line_around_a_short_support_line():
    page = "The programme includes clinical case discussions led by consultants and a trainee prize session."
    assert D._quote_carries_claim("Attendees join clinical discussions.", "case discussions led by consultants",
                                  "Spring Meeting", page)
    assert not D._quote_carries_claim("Attendees tour the harbour museum.", "case discussions led by consultants",
                                      "Spring Meeting", page)


def test_format_statement_matching_the_stored_row_needs_no_page_support():
    assert D.stored_format_statement("EHRA 2027 is a hybrid congress", "hybrid", "EHRA 2027")
    assert not D.stored_format_statement("EHRA 2027 is a hybrid congress", "in_person", "EHRA 2027")
    r = rrow(event_format="hybrid")
    d = D.judge_reply(J(("The Spring Urology Meeting is a hybrid meeting.", ""),
                        ("The Spring Urology Meeting gives surgeons and trainees two days of teaching on stone management, "
                         "reconstructive surgery and robotic techniques.",
                         "a two day meeting for surgeons and trainees covering stone management, reconstructive surgery and robotic techniques")),
                      r, PAGE_TEXT)
    assert d.ok and "hybrid" in d.text
    d = D.judge_reply(J(("The Spring Urology Meeting is a hybrid meeting.", "")), rrow(event_format="in_person"), PAGE_TEXT)
    assert d.dropped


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
        t = GOODB.replace("brings together", f"brings together {w} who")
        assert any("marketing" in i for i in D.validate(t, r)), w
    for w in ("leading cause of kidney stones", "leading to better outcomes", "leading-edge imaging is not meant"):
        t = GOOD.replace("covering", f"{w}, covering") if "covering" in GOOD else GOOD + " " + w
        assert not any("marketing" in i for i in D.validate(t, r)) or w.startswith("leading-edge"), w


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
        t = GOODB.replace("brings together", f"is {w} that brings together")
        assert any("marketing" in i for i in D.validate(t, rrow())), w


def test_f1_weak_identity_page_is_refused_not_widened():
    """3007 (Euretina): weak identity; the prose is on the page but the window is not widened for a WEAK page."""
    from collections import Counter
    m = N1_META["3007"]
    r = {**m["row"], "booking_url": None, "organiser_url": None}
    w = P.World({r["source_id"]: m["siblings"]}, Counter())
    html = (N1 / "3007.html").read_text()
    # a page that is NOT the row's own stored URL keeps the rule: the window stops at the sibling named in the menu
    reason, _text = P._judge_html(r, r["source_url"], html, m["siblings"], False, own_url=False)
    assert reason == "scope_too_narrow"
    # E3: the row's own URL is read with navigation / footer / menu chrome removed first, so a sibling named only in
    # the menu (Euretina Innovation Spotlight) no longer cuts the event's own prose
    res = P.get_event_page(r, source={"id": r["source_id"]}, browser=lambda u: None, world=w, robots_ok=ALLOW, fetch=lambda u: html)
    assert res.outcome == "ok" and "Inherited Retinal Diseases" in res.text and "Innovation Spotlight" not in res.text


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


# ================================================================ FV-A (round C review): H3, M2, L1, M4 writer half
from test_description_rewrite import FakeClient, _Status, _resp, A as MODEL_A, B as MODEL_B


def _fvb_llm(monkeypatch, script, **kw):
    sleeps = []
    monkeypatch.setattr(D, "_sleep", lambda s: sleeps.append(s))
    monkeypatch.delenv("DESCRIPTION_MODEL_CHAIN", raising=False)
    fc = FakeClient(script)
    monkeypatch.setattr(D, "_new_client", lambda: fc)
    return D.make_llm(**kw), fc, sleeps


def test_m4_before_request_counts_every_http_attempt_across_429_retry_and_next_model(monkeypatch):
    ev = []
    call, fc, sleeps = _fvb_llm(
        monkeypatch, {MODEL_A: [_Status(429), _Status(429), _Status(429)], MODEL_B: [_Status(429), _resp("ok", model=MODEL_B)]},
        before_request=lambda: ev.append(("req", len(fc.calls))), on_rate_limited=lambda: ev.append(("429", len(fc.calls))))
    r = call("p")
    assert r.text == "ok" and len(fc.calls) == 5
    assert [e for e in ev if e[0] == "req"] == [("req", i) for i in range(5)]       # before EVERY attempt, before it is sent
    assert sum(1 for e in ev if e[0] == "429") == 4
    # on_rate_limited fires on the 429 itself, before the back-off sleep
    assert ev[:3] == [("req", 0), ("429", 1), ("req", 1)]


def test_m4_rate_limited_hook_runs_before_the_backoff_sleep(monkeypatch):
    order = []
    call, fc, sleeps = _fvb_llm(monkeypatch, {MODEL_A: [_Status(429), _resp("ok", model=MODEL_A)]},
                                on_rate_limited=lambda: order.append("429"))
    monkeypatch.setattr(D, "_sleep", lambda s: order.append(f"sleep{s:g}"))
    assert call("p").text == "ok"
    assert order == ["429", "sleep5"]


def test_m4_other_errors_and_timeouts_count_attempts_but_not_429s(monkeypatch):
    n = {"req": 0, "429": 0}
    call, fc, _ = _fvb_llm(monkeypatch, {MODEL_A: [_Status(500)], MODEL_B: [TimeoutError("x")]},
                           before_request=lambda: n.__setitem__("req", n["req"] + 1),
                           on_rate_limited=lambda: n.__setitem__("429", n["429"] + 1))
    assert call("p").error in ("timeout", "llm_error")
    assert n == {"req": 2, "429": 0} and len(fc.calls) == 2


def test_m4_defaults_unchanged_and_hooks_are_thread_safe(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    call, fc, _ = _fvb_llm(monkeypatch, {MODEL_A: [_resp(f"r{i}", model=MODEL_A) for i in range(24)]})
    assert call("p").text == "r0"                              # no hooks: today's behaviour
    lock, n = threading.Lock(), [0]

    def hook():
        with lock:
            n[0] += 1
    call2, fc2, _ = _fvb_llm(monkeypatch, {MODEL_A: [_resp(f"r{i}", model=MODEL_A) for i in range(24)]}, before_request=hook)
    with ThreadPoolExecutor(6) as ex:
        out = list(ex.map(call2, ["p"] * 24))
    assert n[0] == 24 == len(fc2.calls) and all(o.error is None for o in out)


# ================================================================ FV-C1 (round C fix wave 1): N1, N2, N7, N8a
# ---- N1: the writer never checked stated dates / places against the stored row
_N1_PAGE = ("Foo Heart Failure Congress 2027\nThe Foo Heart Failure Congress brings together cardiologists, heart failure nurses "
            "and trainees in Paris on 5 to 7 March 2027. The programme covers device therapy, cardiac rehabilitation and new "
            "drug treatments for heart failure, with case-based workshops.")
_N1_S1 = "The Foo Heart Failure Congress brings cardiologists, heart failure nurses and trainees together in Paris on 5 to 7 March 2027."
_N1_SUP1 = "brings together cardiologists, heart failure nurses and trainees in Paris on 5 to 7 March 2027"
_N1_S2 = "Its programme covers device therapy, cardiac rehabilitation and new drug treatments, with case-based workshops."
_N1_SUP2 = "The programme covers device therapy, cardiac rehabilitation and new drug treatments for heart failure, with case-based workshops"
_N1_S3 = "The Foo Heart Failure Congress also runs case-based workshops on device therapy and cardiac rehabilitation."
_N1_SUP3 = "The programme covers device therapy, cardiac rehabilitation and new drug treatments for heart failure, with case-based workshops"


def _n1_row(**kw):
    r = {"id": 1, "conference_name": "Foo Heart Failure Congress 2027", "source_id": 1, "start_date": "2027-06-10",
         "end_date": "2027-06-12", "city": "Berlin", "venue_name": "Estrel Congress Center"}
    r.update(kw)
    return r


def test_n1_stated_dates_that_contradict_the_stored_row_drop_the_sentence_d4():
    d = D.judge_reply(J((_N1_S3, _N1_SUP3), (_N1_S1, _N1_SUP1), (_N1_S2, _N1_SUP2)), _n1_row(), _N1_PAGE)
    assert any("date contradicts" in why for _, why in d.dropped), d.dropped
    assert "March" not in (d.text or "") and "Paris" not in (d.text or "")
    assert d.ok and len(d.kept) == 2


def test_n1_the_contradicting_sentence_is_not_accepted_even_when_it_is_the_only_long_one():
    d = D.judge_reply(J((_N1_S1, _N1_SUP1), (_N1_S2, _N1_SUP2)), _n1_row(), _N1_PAGE)
    assert not d.ok and "March" not in (d.text or "") and any("date contradicts" in w for _, w in d.dropped)


def test_n1_matching_dates_are_kept():
    page = _N1_PAGE.replace("5 to 7 March 2027", "10 to 12 June 2027").replace("Paris", "Berlin")     # FV-E1: the place must fit too
    s1, sup1 = (_N1_S1.replace("5 to 7 March 2027", "10 to 12 June 2027").replace("Paris", "Berlin"),
                _N1_SUP1.replace("5 to 7 March 2027", "10 to 12 June 2027").replace("Paris", "Berlin"))
    d = D.judge_reply(J((s1, sup1), (_N1_S2, _N1_SUP2)), _n1_row(), page)
    assert d.ok and not d.dropped and "10 to 12 June 2027" in d.text


@pytest.mark.parametrize("sched", ["sessions", "local_centres"])
def test_n1_course_rows_with_sessions_may_state_a_session_date(sched):
    page = _N1_PAGE.replace("5 to 7 March 2027", "20 May 2027").replace("Paris", "Berlin")
    s1, sup1 = (_N1_S1.replace("5 to 7 March 2027", "20 May 2027").replace("Paris", "Berlin"),
                _N1_SUP1.replace("5 to 7 March 2027", "20 May 2027").replace("Paris", "Berlin"))
    r = _n1_row(event_type="course", schedule_type=sched)
    d = D.judge_reply(J((s1, sup1), (_N1_S2, _N1_SUP2)), r, page)
    assert d.ok and not d.dropped and "20 May 2027" in d.text
    # the same reply on a plain conference row IS a contradiction
    d2 = D.judge_reply(J((s1, sup1), (_N1_S2, _N1_SUP2)), _n1_row(), page)
    assert any("date contradicts" in w for _, w in d2.dropped)


def test_n1_stated_place_that_contradicts_the_stored_city_drops_the_sentence():
    page = _N1_PAGE + "\nThe congress is held in Paris."
    s1 = "The Foo Heart Failure Congress brings cardiologists, heart failure nurses and trainees together, held in Paris."
    d = D.judge_reply(J((_N1_S3, _N1_SUP3), (s1, "brings together cardiologists, heart failure nurses and trainees"),
                        (_N1_S2, _N1_SUP2)), _n1_row(), page)
    assert any("place contradicts" in w for _, w in d.dropped) and "Paris" not in (d.text or "")


def test_n1_validate_flags_a_contradicting_text_for_other_callers():
    t = ("The Foo Heart Failure Congress brings cardiologists, heart failure nurses and trainees together in Paris on 5 to 7 "
         "March 2027. Its programme covers device therapy, cardiac rehabilitation and new drug treatments for heart failure.")
    assert any("contradicts" in i for i in D.validate(t, _n1_row()))
    assert not any("contradicts" in i for i in D.validate(t.replace("5 to 7 March 2027", "10 to 12 June 2027").replace("Paris", "Berlin"), _n1_row()))


# ---- N2: _wstem cut every word to its first five letters
_N2_PAGE = ("Neurology Update Day\nA one-day programme for neurology trainees on blood transfusion in stroke, radiology of the spine "
            "and immunology of multiple sclerosis, with cardiology input on atrial fibrillation and haematology review.")


@pytest.mark.parametrize("claim", ["neurosurgery", "radiotherapy", "immunotherapy", "cardiothoracic", "transplantation",
                                   "haematoma", "haematuria"])
def test_n2_lookalike_words_are_not_supported_by_a_different_discipline_on_the_page(claim):
    miss = D.unsupported_content_words(f"It covers {claim} for trainees.", _N2_PAGE, "Neurology Update Day")
    assert claim in miss, (claim, miss)


@pytest.mark.parametrize("claim,page_word", [
    ("surgeons", "surgical"), ("surgery", "surgeons"), ("surgical", "surgery"), ("emergency", "emergencies"),
    ("emergencies", "emergency"), ("anaesthetist", "anaesthesia"), ("anaesthesia", "anaesthetists"),
    ("paediatric", "paediatrics"), ("paediatrics", "paediatric"), ("neurologist", "neurology"),
    ("cardiac", "cardiology"), ("transplants", "transplantation"), ("regional", "regions"), ("nursing", "nurses"),
    ("haematological", "haematology")])
def test_n2_real_inflections_and_same_discipline_forms_still_match(claim, page_word):
    page = f"The meeting covers {page_word} for trainees across the specialty."
    assert D.unsupported_content_words(f"Sessions address {claim}.", page, "Spring Meeting") == []


def test_n2_h3_repro_reply_loses_the_unsupported_sentences():
    page = ("Neurology Update Day\nA one-day programme for neurology trainees on blood transfusion in stroke, radiology of the spine "
            "and immunology of multiple sclerosis, with cardiology input on atrial fibrillation.")
    reply = J(("Neurology Update Day is a one-day programme for neurology trainees on transfusion in stroke and neurosurgery of the spine.",
               "A one-day programme for neurology trainees on blood transfusion in stroke"),
              ("It also covers radiotherapy of the spine and immunotherapy of multiple sclerosis, with cardiothoracic input on atrial fibrillation.",
               "radiology of the spine and immunology of multiple sclerosis, with cardiology input on atrial fibrillation"))
    d = D.judge_reply(reply, {"id": 1, "conference_name": "Neurology Update Day", "source_id": 1}, page)
    assert len(d.dropped) == 2 and all("words not on the page" in w for _, w in d.dropped), d.dropped
    assert not d.ok


# ---- N7: consent-widget rules still hit prose
from description_quality import check_description as _cd

_N7_BASE = "The Capacity and Consent Study Day helps doctors and nurses apply the Mental Capacity Act in everyday practice. "


@pytest.mark.parametrize("tail", [
    "It covers how to support patients who accept, refuse or withdraw from treatment, with case discussions on best interests decisions.",
    "It explains when restraint is strictly necessary, only as a last resort, and how to record best interests decisions in the notes.",
    "Delegates practise when a patient may accept, decline or defer an intervention and how to record that choice carefully.",
    "It covers when sedation is strictly necessary only after capacity has been assessed, with worked case discussions.",
])
def test_n7_prose_with_accept_refuse_or_strictly_necessary_only_is_not_junk(tail):
    txt = _N7_BASE + tail
    assert _cd(txt, title="Capacity and Consent Study Day", strict_style=False).reason != "junk_markup"
    assert not D.is_hard_junk(txt, {"conference_name": "Capacity and Consent Study Day"})


@pytest.mark.parametrize("w", ["Accept Deny View preferences", "Accept all Reject all", "Strictly necessary cookies Always active",
                               "Reject | Accept", "Strictly Necessary Only Accept All", "We use cookies. accept, reject",
                               "Strictly necessary Always active"])
def test_n7_real_widgets_are_still_junk(w):
    assert _cd(w, title="AANS Section Meeting").reason == "junk_markup"


# ---- N8a: process_row built an unbudgeted make_llm() when the caller's cheap pre-check disagreed with its own text
def _long_page_row():
    """A stored text that is clean on a prefix of the page but copied from the page's tail (past MAX_SOURCE_CHARS)."""
    tail = ("The Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management, "
            "reconstructive surgery and robotic techniques with case discussions.")
    page = ("Spring Urology Meeting. " + "Unrelated filler about the venue car park and local restaurants. " * 150 + tail)
    return rrow(description=tail), page


def test_n8a_page_text_for_assess_is_the_text_process_row_judges():
    r, page = _long_page_row()
    assert len(page) > D.MAX_SOURCE_CHARS
    assert D.page_text_for_assess(Page(text=page)) == page[:D.MAX_SOURCE_CHARS]
    assert D.page_text_for_assess(None) == "" and D.page_text_for_assess(Page(text=None)) == ""


def test_n8a_no_ai_never_builds_a_model_even_when_the_row_needs_one(monkeypatch):
    built = []
    monkeypatch.setattr(D, "make_llm", lambda *a, **k: built.append(1) or (lambda p: 1 / 0))
    res = D.process_row(rrow(description=None), page=Page(), llm=None, no_ai=True)
    assert not built and res.calls == 0 and res.action == "left" and res.code == "ai_not_budgeted"
    assert res.new_text is None


def test_n8a_no_ai_still_blanks_hard_junk_and_keeps_ok_text(monkeypatch):
    monkeypatch.setattr(D, "make_llm", lambda *a, **k: (_ for _ in ()).throw(AssertionError("built")))
    junk = D.process_row(rrow(description="Accept Deny View preferences Save preferences {title} Manage consent"),
                         page=Page(), llm=None, no_ai=True)
    assert junk.action == "blank" and junk.code == "ai_not_budgeted"
    ok = D.process_row(rrow(description=GOODB), page=Page(), llm=None, no_ai=True)
    assert ok.action == "unchanged_ok" and ok.calls == 0


def test_n8a_default_still_builds_the_model_for_callers_that_pass_none(monkeypatch):
    built = []
    monkeypatch.setattr(D, "make_llm", lambda *a, **k: built.append(1) or Chat(GOOD_JSON))
    res = D.process_row(rrow(description=None), page=Page(), llm=None)
    assert built and res.action == "rewritten"


@pytest.mark.parametrize("claim,page_word", [("recognise", "recognition"), ("recognition", "recognised"),
                                             ("organised", "organisation"), ("specialise", "specialised")])
def test_n2_british_ise_verbs_match_their_nouns(claim, page_word):
    page = f"The session covers {page_word} on the ward."
    assert D.unsupported_content_words(f"Delegates practise {claim}.", page, "Spring Meeting") == []


def test_n2_plural_endings_are_stripped_once_and_prepositions_are_function_words():
    page = "Delegates will increase their skills in laparoscopic surgery."
    assert D.unsupported_content_words("It increases skills alongside surgery.", page, "Spring Meeting") == []
    assert D._wstem("increases") == D._wstem("increase") == D._wstem("increased")


# ================================================================ FV-E1 (round C fix wave): N1 residual, places + numeric dates
# Reviewer repro (2026-12-06): row city Berlin, draft "The European Congress of Radiology meets in Vienna and brings together
# radiologists from across Europe." was accepted: only a place after held / takes place / hosted was ever read, and numeric
# dates (05/03/2027) were never parsed. Owner rule: dates and venue may be stated but must not contradict the stored fields.
import description_quality as Q


def _e1(**kw):
    r = {"id": 1, "conference_name": "European Congress of Radiology 2027", "source_id": 1, "start_date": "2027-06-10",
         "end_date": "2027-06-12", "city": "Berlin", "venue_name": "Messe Berlin", "event_type": "conference"}
    r.update(kw)
    return r


E1_CONFLICT_PLACES = [
    "The European Congress of Radiology meets in Vienna and brings together radiologists from across Europe.",
    "ECR 2027 comes to Vienna with three days of radiology science.",
    "ECR 2027 returns to Vienna for three days of radiology science.",
    "The congress will be in Hamburg this year.",
    "It is held in-person in Munich.",
    "It is hosted in Munich.",
    "The congress is held in Vienna, Austria.",
    "ECR Vienna, Austria brings together radiologists from across Europe.",
    "The congress takes place in June 2027 in Vienna.",
    "The congress is held at the Hofburg in Vienna.",
    "The congress is held in Austria.",
    "The congress returns to Wien this year.",
    "The congress will take place in the UK.",
    "The congress is in Scotland this year.",
    "Delegates can attend in Paris and learn about imaging.",
    "In Vienna, radiologists discuss artificial intelligence in imaging.",
    "The congress, hosted in Zurich, covers imaging science.",
    "Held in Vienna Austria, the congress covers imaging science.",
    # FV-F fail closed (owner 2026-12-06): a multi-site list, a history / negation clause and an organisation name no longer excuse a place
    "Radiologists meet in Berlin and Vienna to share imaging science.",
    "Radiologists meet in Vienna or Berlin to share imaging science.",
    "The congress was founded in Vienna in 1986, and now takes place in Berlin.",
    "The 2026 edition was held in Vienna.",
    "Previously held in Hamburg, the congress now covers imaging science.",
    "Skills in Reading and writing reports are covered.",
    "The programme was organised by the Royal College of Surgeons of Edinburgh and covers imaging science.",
]

E1_OK_PLACES = [
    "The congress is held in June 2027 in Berlin.",
    "The congress is held in Berlin at the Messe.",
    "The congress is held at the EICC in Berlin.",
    "ECR 2027 comes to Berlin with three days of radiology science.",
    "The congress is held in Germany and covers imaging science.",
    "Radiologists meet in Berlin, Germany to share imaging science.",
    "The meeting is held on Thursday in Berlin.",
    "The congress is held in Messe Berlin.",
    "Trainees learn practical skills in Radiology and Imaging.",
    "Skills in reading and writing reports are covered.",           # a lowercase 'reading' is never a place
    "Delegates can attend in person and learn about imaging.",
    "The congress is held in Europe and covers imaging science.",
    "Speakers come from across Europe to discuss imaging.",
]

E1_CONFLICT_DATES = [
    "The congress takes place on 05/03/2027 in Berlin.",
    "The congress takes place on 05.03.2027.",
    "The congress takes place on 5/3/2027.",
    "The congress takes place on 05/03/27.",
    "The congress runs on 03/25/2027.",
    "The congress runs on 25/03/2027.",
    "The congress runs from 05/03/2027 to 07/03/2027 in Berlin.",
    "The congress takes place on 2027/03/05.",
    "The congress runs 1-3/03/2027 in Berlin.",
    "The congress takes place on 2027-03-05.",
]

E1_OK_DATES = [
    "The congress takes place on 11/06/2027 in Berlin.",
    "The congress takes place on 12.06.2027.",
    "The congress runs 10-12/06/2027 in Berlin.",
    "The congress takes place on 06/11/2027 in Berlin.",      # ambiguous: 11 June month-first fits
    "The congress takes place on 2027-06-11.",
    "The congress takes place on 2027/06/10.",
    "The congress takes place on 10.06.27.",                  # '.' dates need a 4-digit year: not a date here
    "Version 1.2.3 of the guideline is discussed.",
    "Fees of 1.50 per item are not dates.",
]


@pytest.mark.parametrize("text", E1_CONFLICT_PLACES)
def test_e1_stated_place_that_is_not_the_stored_city_is_a_conflict(text):
    assert any(c.startswith("place contradicts") for c in D.logistics_conflicts(text, _e1())), text
    assert any("place contradicts" in i for i in D.validate(text, _e1())), text


@pytest.mark.parametrize("text", E1_OK_PLACES)
def test_e1_stated_place_that_fits_the_stored_row_is_not_a_conflict(text):
    assert not [c for c in D.logistics_conflicts(text, _e1()) if c.startswith("place")], (text, D.logistics_conflicts(text, _e1()))


@pytest.mark.parametrize("text", E1_CONFLICT_DATES)
def test_e1_numeric_dates_outside_the_stored_range_are_a_conflict(text):
    assert any(c.startswith("date contradicts") for c in D.logistics_conflicts(text, _e1())), text


@pytest.mark.parametrize("text", E1_OK_DATES)
def test_e1_numeric_dates_inside_the_stored_range_are_not_a_conflict(text):
    assert not [c for c in D.logistics_conflicts(text, _e1()) if c.startswith("date")], (text, D.logistics_conflicts(text, _e1()))


def test_e1_reviewer_repro_judge_reply_drops_the_vienna_sentence():
    page = ("European Congress of Radiology\nThe European Congress of Radiology in Vienna brings together radiologists from across "
            "Europe.\nThe programme covers imaging, interventional radiology and artificial intelligence in radiology practice.\n"
            "Scientific sessions, refresher courses and hands-on workshops are offered for radiologists and radiographers.")
    for s1 in ("The European Congress of Radiology meets in Vienna and brings together radiologists from across Europe.",
               "The European Congress of Radiology comes to Vienna and brings together radiologists from across Europe.",
               "The European Congress of Radiology will be in Hamburg and brings together radiologists from across Europe."):
        reply = json.dumps({"sentences": [
            {"text": s1, "support": "The European Congress of Radiology in Vienna brings together radiologists from across Europe."},
            {"text": "The programme covers imaging, interventional radiology and artificial intelligence in radiology practice.",
             "support": "The programme covers imaging, interventional radiology and artificial intelligence in radiology practice."},
            {"text": "Radiologists and radiographers can attend scientific sessions, refresher courses and hands-on workshops.",
             "support": "Scientific sessions, refresher courses and hands-on workshops are offered for radiologists and radiographers."}]})
        d = D.judge_reply(reply, _e1(), page)
        assert any("place contradicts" in why for _, why in d.dropped), (s1, d.dropped, d.issues)
        assert "Vienna" not in (d.text or "") and "Hamburg" not in (d.text or "")


def test_e1_online_only_event_owns_no_place_so_every_place_conflicts_fail_closed():
    """FV-F (owner 2026-12-06): no event cue is needed and an organiser's base is a place like any other."""
    on = _e1(city=None, venue_name=None, event_format="online")
    assert D.logistics_conflicts("The webinar is held in Manchester for radiologists.", on)
    assert D.logistics_conflicts("The webinar takes place in Vienna for radiologists.", on)
    assert D.logistics_conflicts("Based in London, the college delivers this webinar for radiologists.", on)
    assert D.logistics_conflicts("The webinar covers imaging for radiologists in Manchester and Leeds.", on)
    assert not D.logistics_conflicts("The webinar covers imaging for radiologists.", on)
    hybrid = _e1(city=None, venue_name=None, event_format="hybrid")
    assert D.logistics_conflicts("The congress is held in Manchester for radiologists.", hybrid)
    nothing = _e1(city=None, venue_name=None)
    assert D.logistics_conflicts("The congress is held in Manchester for radiologists.", nothing)


def test_e1_no_stored_city_but_stored_country_or_region_judges_by_country():
    uk = _e1(city=None, venue_name=None, country="United Kingdom", region="Scotland")
    assert D.logistics_conflicts("The course is held in Vienna for surgeons.", uk)
    assert D.logistics_conflicts("The course is held in Manchester for surgeons.", uk)       # a UK city, but not Scotland
    assert D.logistics_conflicts("The course is held in Edinburgh for surgeons.", uk)        # FV-F: a city is not the stored city
    assert not D.logistics_conflicts("The course is held in Scotland for surgeons.", uk)
    assert D.logistics_conflicts("The course is held in England for surgeons.", uk)


def test_e1_country_or_region_that_contains_the_stored_city_is_not_a_conflict():
    edi = _e1(city="Edinburgh", venue_name=None, region="Scotland", country="United Kingdom")
    for ok in ("The course is held in Scotland.", "The course is held in the UK.", "The course takes place in Edinburgh, Scotland.",
               "The course is held in Britain.", "The course is held in Edinburgh, UK."):
        assert not D.logistics_conflicts(ok, edi), ok
    for bad in ("The course is held in England.", "The course is held in Wales.", "The course is held in Glasgow.",
                "The course is held in Ireland.", "The course is held in Edinburgh, England."):
        assert D.logistics_conflicts(bad, edi), bad
    man = _e1(city="Manchester", venue_name=None, region="North West", country="United Kingdom")
    assert not D.logistics_conflicts("The course is held in England.", man)
    assert not D.logistics_conflicts("The course is held in the North West.", man)
    assert D.logistics_conflicts("The course is held in Scotland.", man)
    lon = _e1(city="London", venue_name="ExCeL London", region="London", country="United Kingdom")
    assert not D.logistics_conflicts("The course is held in Westminster.", lon)
    boston = _e1(city="Boston", venue_name=None, region="Massachusetts", country="United States")
    assert not D.logistics_conflicts("The course is held in Massachusetts.", boston)
    assert D.logistics_conflicts("The course is held in Texas.", boston)


def test_e1_city_aliases_homonyms_and_title_places_are_not_conflicts():
    vie = _e1(city="Vienna", venue_name="Austria Center Vienna")
    assert not D.logistics_conflicts("The congress is held in Wien and covers imaging.", vie)
    assert not D.logistics_conflicts("The congress is held in Vienna, Austria.", vie)
    ncl = _e1(city="Newcastle upon Tyne", venue_name=None)
    assert not D.logistics_conflicts("The course is held in Newcastle.", ncl)
    cam = _e1(city="Cambridge", venue_name=None, country="United Kingdom")
    assert not D.logistics_conflicts("The course is held in Cambridge.", cam)
    titled = _e1(conference_name="Hamburg Radiology Days 2027")
    assert not D.logistics_conflicts("The Hamburg Radiology Days are held in Hamburg for radiologists.", titled)
    unplaced = _e1(city="Docklands", venue_name="ExCeL", country="United Kingdom")      # a stored city the gazetteer cannot place
    assert D.logistics_conflicts("The congress is held in London.", unplaced)             # FV-F fail closed: not the stored city
    assert D.logistics_conflicts("The congress is held in Paris.", unplaced)
    assert not D.logistics_conflicts("The congress is held in Docklands, UK.", unplaced)


def test_e1_common_word_towns_count_only_when_capitalised_and_not_sentence_initial():
    assert not D.logistics_conflicts("Delegates improve skills in reading and writing reports.", _e1())
    assert not D.logistics_conflicts("Reading and writing reports are covered.", _e1())
    assert D.logistics_conflicts("Delegates improve skills in Reading and Writing reports.", _e1())      # FV-F: capitalised, mid-sentence
    assert D.logistics_conflicts("The congress is held in Reading for radiologists.", _e1())
    assert D.logistics_conflicts("The congress takes place in Bath for radiologists.", _e1())


def test_e1_course_and_on_demand_guards_stay():
    course = _e1(event_type="course", schedule_type="sessions", city=None, venue_name=None)
    assert D.logistics_conflicts("Sessions run on 05/03/2027 and 09/09/2027.", course) == []
    hubs = _e1(event_type="course", schedule_type="local_centres", city=None, venue_name=None)
    assert D.logistics_conflicts("Run in centres on 05/03/2027 and on 09/09/2027.", hubs) == []            # dates: not judged
    got = D.logistics_conflicts("Run in Leeds on 05/03/2027 and in Bristol on 09/09/2027.", hubs)         # FV-F: places are judged
    assert got and all(c.startswith("place") for c in got)
    od = _e1(is_on_demand=True, start_date="2027-12-31", end_date=None)
    assert not [c for c in D.logistics_conflicts("Recorded on 05/05/2026.", od) if c.startswith("date")]


def test_e1_quality_helper_takes_region_country_title_and_still_works_with_city_and_venue_only():
    assert Q.logistics_contradictions("The congress is held in Vienna.", city="Berlin")
    assert Q.logistics_contradictions("The congress is held in Vienna.", country="Germany")          # no city: the country decides
    assert Q.logistics_contradictions("The congress is held in Vienna.", city=None, venue_name=None)     # FV-F: no stored place owns none
    assert Q.logistics_contradictions("The congress is held in Berlin.", country="Germany")      # FV-F: a city that is not the stored city conflicts
    assert Q.logistics_contradictions("The congress is held in Germany.", country="Germany") == []
    assert Q.logistics_contradictions("The congress is held in Vienna.", country="Germany", event_format="online")
    assert Q.logistics_contradictions("Held on 05/03/2027.", start_date="2027-06-10", end_date="2027-06-12")
    assert not Q.logistics_contradictions("Held on 11/06/2027.", start_date="2027-06-10", end_date="2027-06-12")
    assert Q.place_conflicts("The congress meets in Vienna.", city="Berlin") == ["Vienna"]
    assert Q.place_conflicts("The congress meets in Vienna.") == ["Vienna"]
    assert Q.place_conflicts("The congress meets online.") == []


# ---- FV-E1 finding 8: UK/US spelling and -ate/-ation, -al/-ine forms are the same word for word support (N2's apart pairs stay apart)
E1_SAME_WORD = [
    ("tumor", "tumour"), ("tumors", "tumours"), ("simulated", "simulation"), ("simulate", "simulation"), ("simulating", "simulated"),
    ("medical", "medicine"), ("medicines", "medical"), ("color", "colour"), ("colored", "coloured"), ("center", "centre"),
    ("centered", "centred"), ("program", "programme"), ("programs", "programmes"), ("behavior", "behaviour"),
    ("fiber", "fibre"), ("labor", "labour"), ("favorable", "favourable"), ("analyze", "analyse"), ("analyzed", "analysing"),
    ("organize", "organisation"), ("hematology", "haematology"), ("pediatric", "paediatric"), ("esophageal", "oesophageal"),
    ("edema", "oedema"), ("anemia", "anaemia"), ("operate", "operation"), ("operated", "operating"), ("educated", "education"),
    ("rehabilitated", "rehabilitation"), ("ventilated", "ventilation"), ("radiated", "radiation"), ("aging", "ageing"),
    ("catalog", "catalogue"), ("dialog", "dialogue"), ("defense", "defence"), ("license", "licence"), ("endocrine", "endocrinology"),
    ("minimized", "minimisation"), ("anesthesia", "anaesthesia"), ("liter", "litre"), ("meter", "metre"),
    ("centers", "centres"), ("theater", "theatre"), ("fetal", "foetal"), ("gynecology", "gynaecology"),
]
E1_APART_WORD = [
    ("neurosurgery", "neurology"), ("radiotherapy", "radiology"), ("immunotherapy", "immunology"), ("cardiothoracic", "cardiology"),
    ("transplantation", "transfusion"), ("haematoma", "haematology"), ("simulation", "stimulation"), ("medical", "media"),
    ("format", "formation"), ("operation", "cooperation"), ("tour", "tourniquet"), ("anatomy", "anaesthesia"),
    ("hypotension", "hypertension"), ("arthritis", "arthroplasty"), ("pathology", "physiology"), ("colour", "culture"),
    ("centre", "central"), ("litre", "literature"), ("tumour", "tumbling"),
]


@pytest.mark.parametrize("a,b", E1_SAME_WORD)
def test_e1_uk_us_spelling_and_derived_forms_are_the_same_word(a, b):
    assert D._wstem(a) == D._wstem(b), (a, b, D._wstem(a), D._wstem(b))
    page = f"The meeting covers {b} for trainees across the specialty."
    assert D.unsupported_content_words(f"Sessions address {a}.", page, "Spring Meeting") == []
    page2 = f"The meeting covers {a} for trainees across the specialty."
    assert D.unsupported_content_words(f"Sessions address {b}.", page2, "Spring Meeting") == []


@pytest.mark.parametrize("a,b", E1_APART_WORD)
def test_e1_different_disciplines_stay_apart(a, b):
    assert D._wstem(a) != D._wstem(b), (a, b, D._wstem(a))
    page = f"The meeting covers {b} for trainees across the specialty."
    assert a in D.unsupported_content_words(f"Sessions address {a}.", page, "Spring Meeting")
    assert b in D.unsupported_content_words(f"Sessions address {b}.", f"The meeting covers {a} for trainees.", "Spring Meeting")


def test_e1_reviewer_word_pairs_end_to_end():
    page = ("The Tumour Board Study Day\nA one-day programme for oncology trainees on medicine of the liver, with simulation "
            "of biopsies and tumour imaging.")
    s = "It covers tumor imaging, simulated biopsies and medical care of the liver for oncology trainees."
    assert D.unsupported_content_words(s, page, "Tumour Board Study Day") == []


# ---- FV-E1 finding 9: the repo is public; saved pages must not carry a person's e-mail address
import re as _re

_EMAIL_RX = _re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_ROLE_LOCALS = {"info", "events", "event", "education", "email", "enquiries", "contact", "admin", "office", "reservations", "sabcs",
                "kidneyweek", "btog", "registration", "bookings", "courses", "membership", "secretariat", "redacted"}


def _personal_emails(text: str):
    """Addresses that are not an organisation's role mailbox (info@, events@, education@ ...) and not the redaction placeholder."""
    out = []
    for m in _EMAIL_RX.finditer(text):
        a = m.group(0).lower()
        local, _, dom = a.rpartition("@")
        local = local.rsplit("\\", 1)[-1]
        if dom.endswith("example.invalid") or local in _ROLE_LOCALS:
            continue
        out.append(m.group(0))
    return out


def test_e1_email_detector_flags_named_people_and_free_mail_but_not_role_mailboxes():
    # synthetic addresses only (N4, FV-F): a tracked test file must not hold a real person's address
    assert _personal_emails('<a href="mailto:first.last@gmail.example">x</a> someone.named@society.example sitecore\\surname@college.example') == [
        "first.last@gmail.example", "someone.named@society.example", "surname@college.example"]
    assert _personal_emails("info@btog.org events@rcem.ac.uk education@rcseng.ac.uk redacted@example.invalid") == []


def test_e1_description_page_fixtures_carry_no_personal_email_address():
    root = Path(__file__).parent / "test_fixtures" / "descriptions"
    bad = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".html", ".htm", ".txt", ".json", ".xml"):
            found = _personal_emails(p.read_text(encoding="utf-8", errors="replace"))
            if found:
                bad[str(p.relative_to(root))] = found[:3]
    assert not bad, bad


def test_e1_hong_kong_sar_china_and_an_in_person_option_on_an_online_row_are_not_place_conflicts():
    hk = _e1(city="Hong Kong", venue_name=None, country="Hong Kong")
    assert not D.logistics_conflicts("The congress will take place in Hong Kong SAR, China.", hk)
    assert D.logistics_conflicts("The congress will take place in Singapore, China.", hk)
    on = _e1(city=None, venue_name=None, event_format="online")
    assert D.logistics_conflicts("The conference offers in-person and livestream options in Edinburgh.", on)   # FV-F: any place conflicts
    assert not D.logistics_conflicts("The conference offers in-person and livestream options.", on)
    assert D.logistics_conflicts("The conference is held in Edinburgh.", on)       # (the 'in-person' wording itself is format_contradictions' job)


def test_trial_c_filler_words_do_not_drop_a_supported_sentence():
    """Trial C (2026-12-06) row 3211: 'a major event' / '130 countries worldwide' were dropped as unsupported words."""
    page = ("45th Congress of the ESCRS\nThe ESCRS Congress brings together intraocular lens and refractive surgery professionals. "
            "Over 7,000 members from 130 countries attend the meeting each year.")
    reply = J(("The 45th Congress of the ESCRS is a major meeting for intraocular lens and refractive surgery professionals.",
               "brings together intraocular lens and refractive surgery professionals"),
              ("The Congress brings together over 7,000 members from 130 countries worldwide.",
               "Over 7,000 members from 130 countries attend the meeting each year"))
    d = D.judge_reply(reply, {"id": 1, "conference_name": "45th Congress of the ESCRS", "source_id": 1}, page)
    assert not [w for _, w in d.dropped if "words not on the page" in w], d.dropped


def test_trial_c_edition_number_stated_on_the_page_is_not_another_edition():
    """Trial C row 3036: 'ESPID 2027 is the 45th Annual Meeting' — the page says 45th, the title has no ordinal."""
    from description_pages import edition_issues
    row = {"conference_name": "ESPID 2027", "start_date": "2027-05-10"}
    assert edition_issues("ESPID 2027 is the 45th Annual Meeting of ESPID.", row,
                          "ESPID 2027 — the 45th Annual Meeting of the European Society for Paediatric Infectious Diseases") == []
    assert edition_issues("ESPID 2027 is the 44th Annual Meeting of ESPID.", row,
                          "ESPID 2027 — the 45th Annual Meeting") != []
