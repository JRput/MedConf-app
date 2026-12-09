"""FW8-T2 (owner rule 2026-12-09, UX_ROADMAP/BRIEF_F_DATA_ACCURACY.md "NEW values vs STORED values"): fix the READING, never
a deletion rule. Genuine ticket prices are found and evidenced on the real page they came from.

  1. provenance - a tier's evidence_url is the page its evidence was FOUND on (own page, fee sub-page, discovery page),
     never the booking URL pre-stamped by llm_agent (V5 HIGH-1). Contract OFF keeps the old own-page stamp.
  2. RCSEng courses - each session price under the label the page prints next to it ("Full price: £760.00", ATLS #501);
     the summary price, not a discount note (Influencing #523: "40% discount worth £40" -> £49).
  3. ACEP Accelerate - only the event's own programme pricing page(s), each tier carrying that page (#4429, #2561).
  4. Resus - the centre-set-fee policy covers centre-run courses only: Anaphylaxis Essentials £35 and BLSi £80 kept, an
     ILS centre course still has no candidate fee, the £31.57 centre charge still refused.
  5. MEDIUM-1 - a fee page that loads (200) without a fee table marks the fee walk incomplete (ESMO, AACR, discovery).
  6. LOW-1 + foreman - sponsor packages bundling passes / benefits refused; "non-sponsor" industry rates kept.
Live pages saved 2026-12-09 with the production fetch path (extractors/http_fetch.fetch_html, default agent, robots.txt
allowed), scripts / contacts / e-mail addresses removed: test_fixtures/fw8/. Each test failed on 4cc59e7 except the guards
marked "guard". Nothing here touches the network or a database.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import data_contract as dc
import evidence
import fee_rules
import scraper
from evidence import EvidenceText as E

FIX = Path(__file__).parent / "test_fixtures"
FW8 = FIX / "fw8"


def fx8(name: str) -> str:
    return (FW8 / name).read_text(encoding="utf-8")


def ctx(sid, corpus=(), **kw):
    return dc.ContractContext(sid, "scraper", today="2026-12-09", corpus=list(corpus), **kw)


def test_contract_version_bumped():
    assert dc.CONTRACT_VERSION >= "2026-12-09.6"          # FW9 (FW10 bumped it to .7; test_fw10_reading.py pins it)


# ============================================================================================ 1. provenance
BOOK = "https://conf.example.org/annual-2027"
SUB = BOOK + "/registration-fees"
OWN_TEXT = "Annual Conference 2027\nA two-day meeting for clinicians.\nRegister now"
SUB_TEXT = "Annual Conference 2027 registration\nRegistration fees\nMember: £120\nNon-member: £180"
ROW = {"conference_name": "Annual Conference 2027", "source_url": BOOK, "start_date": "2027-03-10"}


def _tier(label, price, **kw):
    return dict({"tier_label": label, "price_gbp": price, "currency": "GBP", "is_early_bird": False}, **kw)


def test_a_tier_evidenced_only_on_a_sub_page_is_recorded_with_that_page_not_the_booking_url():
    """V5 HIGH-1: the tier arrives pre-stamped with the booking URL; its amount is only on the fee sub-page. 4cc59e7 kept the
    stamp (data_contract.py:1122), so FW7b's page-key test later counted the sub-page tier as 'read' with the event page."""
    corpus = [E(BOOK, "own_page", "page", OWN_TEXT), E(SUB, "strong", "subpage", SUB_TEXT)]
    v = dc.check_tiers([_tier("Member", 120, evidence_url=BOOK, evidence_identity="own_page")], ROW, ctx(14, corpus))
    assert [(k["evidence_url"], k["evidence_identity"]) for k in v.kept] == [(SUB, "strong")]


def test_the_declared_fee_page_is_searched_first():
    """guard: same amount and label on two STRONG pages: the page the extractor read the tier on is recorded."""
    other = BOOK + "/programme-a-pricing"
    corpus = [E(BOOK, "own_page", "page", OWN_TEXT), E(other, "strong", "subpage", SUB_TEXT), E(SUB, "strong", "subpage", SUB_TEXT)]
    v = dc.check_tiers([_tier("Member", 120, evidence_url=SUB)], ROW, ctx(14, corpus))
    assert v.kept[0]["evidence_url"] == SUB
    v = dc.check_tiers([_tier("Member", 120)], ROW, ctx(14, corpus))                      # guard: no hint -> first page
    assert v.kept[0]["evidence_url"] == other


def test_llm_agent_contract_stamp_names_the_page_each_tier_was_read_on():
    from llm_agent import AgentLoop
    merged = {"pricing_tiers": [_tier("Member", 120), _tier("Student", 15)]}
    own_html = f"<html><body><h1>Annual Conference 2027</h1><p>{OWN_TEXT}</p></body></html>"
    AgentLoop._stamp_tier_pages(merged, BOOK, own_html, BOOK, [evidence.CapturedPage(SUB, SUB_TEXT)])
    t_member, t_student = merged["pricing_tiers"]
    assert (t_member["evidence_url"], t_member["evidence_identity"]) == (SUB, "strong")
    # found on no page: the own page only as the provisional value the write boundary needs - check_tiers refuses it
    assert (t_student["evidence_url"], t_student["evidence_identity"]) == (BOOK, "own_page")
    v = dc.check_tiers(merged["pricing_tiers"], ROW, ctx(14, [E(BOOK, "own_page", "page", OWN_TEXT),
                                                              E(SUB, "strong", "subpage", SUB_TEXT)]))
    assert [k["evidence_url"] for k in v.kept] == [SUB] and [r[1] for r in v.rejected] == [dc.FEE_NO_EVIDENCE]


def test_guard_contract_off_stamp_is_unchanged():
    from llm_agent import AgentLoop
    merged = {"pricing_tiers": [_tier("Member", 120)]}
    AgentLoop._stamp_own_page_tiers(merged, BOOK)
    assert (merged["pricing_tiers"][0]["evidence_url"], merged["pricing_tiers"][0]["evidence_identity"]) == (BOOK, "own_page")


def test_guard_a_price_on_no_page_is_still_refused():
    v = dc.check_tiers([_tier("Member", 999, evidence_url=SUB)], ROW,
                       ctx(14, [E(BOOK, "own_page", "page", OWN_TEXT), E(SUB, "strong", "subpage", SUB_TEXT)]))
    assert not v.kept and v.rejected[0][1] == dc.FEE_NO_EVIDENCE


# ============================================================================================ 2. RCSEng courses (Playwright)
ATLS = "https://www.rcseng.ac.uk/education-and-exams/courses/search/advanced-trauma-life-support-atls-instructor-course-11e/"
INFL = "https://www.rcseng.ac.uk/education-and-exams/courses/search/influencing-how-to-make-a-positive-impact-in-leadership/"


@pytest.fixture(scope="module")
def pw_page():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as e:  # browser binary missing
        pw.stop()
        pytest.skip(f"chromium unavailable: {e}")
    page = browser.new_page()
    yield page
    browser.close()
    pw.stop()


def _rcseng(pw_page, name, title, url):
    from extractors.rcseng_courses import RCSEngCoursesExtractor as X
    html = fx8(name)
    pw_page.set_content(html)
    ext = X.__new__(X)
    ext._extract_description = lambda *a, **k: None
    out = ext.extract_detail(page=pw_page, shell={"title": title, "booking_url": url}, llm_call=lambda p: None)
    page = E(url, "own_page", "page", evidence.text_from_html(html), evidence.main_headings(html), evidence.main_text(html))
    conf = {"conference_name": title, "source_url": url, "event_type": "course", "schedule_type": "sessions"}
    tiers = [dict(t, session_id=t.get("_session_idx")) for t in out["pricing_tiers"]]
    return tiers, dc.check_tiers(tiers, conf, ctx(5, [page]))


def test_rcseng_atls_501_course_fee_760_is_kept_with_the_pages_label(pw_page):
    """Pre-flight 297df43: 'Course fee' £760 refused fee_no_evidence - the page prints "Pricing notes: Full price: £760.00"
    in the Eastbourne session's panel; "Course Fees:" is the policy note BELOW it (the £799 rows passed only because an
    unrelated sentence above the summary price says "course")."""
    tiers, v = _rcseng(pw_page, "rcseng_atls_instructor_2026-12-09.html",
                       "Advanced Trauma Life Support (ATLS) Instructor course 11E", ATLS)
    kept = {(k["tier_label"], k["price_gbp"]) for k in v.kept}
    assert ("Full price", 760.0) in kept and ("Full price", 799.0) in kept
    assert not v.rejected and len(v.kept) == len(tiers)
    k760 = next(k for k in v.kept if k["price_gbp"] == 760.0)
    assert "Full price: £760.00" in k760["evidence_text"] and k760["evidence_url"] == ATLS


def test_rcseng_summary_price_not_the_discount_note(pw_page):
    """Influencing #523: the first £ in the body is "a 40% discount worth £40" (refused as membership); the course costs
    £49.00 (summary highlights)."""
    tiers, v = _rcseng(pw_page, "rcseng_influencing_2026-12-09.html",
                       "Influencing: How to make a positive impact in leadership", INFL)
    # FW10: the page's "Course bundle options" prices are read too (test_fw10_reading.py); this test keeps its point -
    # the summary £49, never the £40 discount note
    assert [(t["tier_label"], t["price_gbp"]) for t in tiers if "·" not in t["tier_label"]] == [("Course fee", 49.0)]
    assert ("Course fee", 49.0) in [(k["tier_label"], k["price_gbp"]) for k in v.kept]
    assert 40.0 not in [t["price_gbp"] for t in tiers]


def test_rcseng_price_notes_parser():
    from extractors.rcseng_courses import RCSEngCoursesExtractor as X
    assert X._price_notes("Pricing notes:\nFull price: £1,050.00\nCourse fees:\nPlease note, we require full payment") \
        == [("Full price", 1050.0)]
    assert X._price_notes("Pricing notes:\nFull price: £999.00\nMember price: £899.10") == [("Full price", 999.0),
                                                                                         ("Member price", 899.1)]
    assert X._price_notes("Please note, members receive a 10% discount (worth £99.90).") == []


# ============================================================================================ 3. ACEP Accelerate
def _acep(monkeypatch, title, mc_url, start):
    from extractors import acep

    def page_for(url):
        p = url.split("acep.org/", 1)[1].strip("/")
        f = FW8 / f"acep_{re.sub(r'[^A-Za-z0-9]+', '_', p)}_2026-12-09.html"
        return f.read_text(encoding="utf-8") if f.exists() else ""
    monkeypatch.setattr(acep, "_CACHE", {})
    monkeypatch.setattr(acep, "_get_cached", lambda url, timeout=25.0: (url, page_for(url)))
    monkeypatch.setattr(acep, "fetch_html", lambda url, **k: page_for(url))
    ext = acep.AcepExtractor.__new__(acep.AcepExtractor)
    monkeypatch.setattr(ext, "_soft_fields", lambda *a, **k: {}, raising=False)
    shell = {"title": title, "booking_url": mc_url, "start_date": start, "event_type": "conference"}
    with evidence.capture_pages() as cap:
        res = ext.extract_detail(page=None, shell=shell, llm_call=lambda p: None)
    row = {"conference_name": title, "source_url": mc_url, "start_date": start}
    corpus = scraper._evidence_corpus(page_for(mc_url), mc_url, mc_url, [], res.get("_evidence_texts"))
    corpus += scraper._captured_corpus(list(cap), row, own_urls=[mc_url],
                                       declared_urls=[res.get("organiser_url"), res.get("booking_url")])
    tiers = res.get("pricing_tiers") or []
    return tiers, dc.check_tiers(tiers, row, ctx(59, corpus))


OBS = "https://www.acep.org/master-calendar/observation-medicine-science-and-solutions-2027"
ACC = "https://www.acep.org/master-calendar/acep-accelerate"
PRICING = "https://www.acep.org/accelerate/pricing/"


def test_acep_4429_reads_only_its_own_programme_pricing_page_and_keeps_it(monkeypatch):
    """Pre-flight: #4429 proposed all 69 Accelerate prices (6 programme pages) and every one was refused fee_no_evidence. Its
    own page is "Observation Medicine Pricing" (dated January 23-24, 2027 = the event's dates); the other 66 are other
    programmes' tickets and are no longer proposed."""
    tiers, v = _acep(monkeypatch, "Observation Medicine Science and Solutions 2027", OBS, "2027-01-23")
    assert sorted(t["price_gbp"] for t in tiers) == [355.0, 955.0, 1005.0]
    assert len(v.kept) == 3 and not v.rejected
    assert {k["evidence_url"] for k in v.kept} == {PRICING + "obsmed-pricing"}


def test_acep_programme_page_needs_the_events_own_date(monkeypatch):
    """guard (fail closed): the same programme page under another date is no evidence for this event."""
    tiers, v = _acep(monkeypatch, "Observation Medicine Science and Solutions 2027", OBS, "2027-06-01")
    assert len(tiers) == 3 and not v.kept and {r[1] for r in v.rejected} == {dc.FEE_NO_EVIDENCE}


def test_acep_accelerate_2561_tiers_carry_their_pricing_page(monkeypatch):
    """#2561 ACEP Accelerate: 69 tiers from 6 pricing pages, each proposed and kept with the page it was read on (4cc59e7: no
    evidence_url on the proposal -> llm_agent stamped the booking URL on all 69)."""
    tiers, v = _acep(monkeypatch, "ACEP Accelerate", ACC, "2027-01-21")
    assert len(tiers) == 69 and all(str(t.get("evidence_url")).startswith(PRICING) for t in tiers)
    assert len(v.kept) == 69 and not v.rejected
    assert [k["evidence_url"] for k in v.kept] == [t["evidence_url"] for t in tiers]
    assert len({k["evidence_url"] for k in v.kept}) == 6


def test_acep_pricing_link_choice():
    from extractors.acep import pricing_links_for
    links = [("/a/pricing/edda", "ED Directors Academy Pricing"), ("/a/pricing/obs", "Observation Medicine Pricing"),
             ("/a/pricing/rc", "Reimbursement &amp; Coding Pricing")]
    assert pricing_links_for("Observation Medicine Science and Solutions 2027", links) == ([links[1]], True)
    assert pricing_links_for("ACEP Accelerate Reimbursement Conference - 1/25/27", links) == ([links[2]], True)
    assert pricing_links_for("ACEP Accelerate", links) == (links, False)              # the umbrella event: every page


# ============================================================================================ 4. Resus per-row policy
RESUS_URL = "https://www.resus.org.uk/training-courses/x"
POLICY = {"pricing": "centre_set_no_candidate_fee"}


def _resus_page(name):
    html = (FIX / name).read_text(encoding="utf-8")
    return html, E(RESUS_URL, "own_page", "page", evidence.text_from_html(html), evidence.main_headings(html),
                   evidence.main_text(html))


def _resus_conf(title, schedule_type):
    return {"conference_name": title, "source_url": RESUS_URL, "event_type": "course", "schedule_type": schedule_type}


@pytest.mark.parametrize("name,title,price", [
    ("resus_none_anaphylaxis_2026-12-05.html", "Anaphylaxis essentials", 35.0),
    ("resus_none_blsi_2026-12-05.html", "BLSi (Basic Life Support Instructor Course)", 80.0),
])
def test_resus_rcuk_sold_fixed_prices_are_kept(name, title, price):
    """Pre-flight: #1545 £35 / #1546 £80 refused (and the stored ones removed) as FIELD_POLICY pricing - but these are
    RCUK's own products sold on its Learning Portal, not centre-run courses."""
    from extractors.resus import ResusExtractor as R
    html, page = _resus_page(name)
    tiers = R._direct_price(evidence.text_from_html(html))
    v = dc.check_tiers(tiers, _resus_conf(title, None), ctx(29, [page], field_policy=dict(R.FIELD_POLICY)))
    assert [(k["tier_label"], k["price_gbp"]) for k in v.kept] == [("Course fee (incl. VAT)", price)]
    assert dc.tier_static_reason(v.kept[0], _resus_conf(title, None), ctx(29, field_policy=POLICY)) is None
    # a stored copy without that evidence text is still not exempt (fail closed)
    bare = {k: val for k, val in v.kept[0].items() if k != "evidence_text"}
    assert dc.tier_static_reason(bare, _resus_conf(title, None), ctx(29, field_policy=POLICY))[0] == dc.FEE_POLICY


def test_resus_ils_centre_course_still_has_no_candidate_fee():
    """guard: a centre-run (local centres) course never carries a tier, even one shown next to RCUK's wording."""
    _html, page = _resus_page("resus_none_anaphylaxis_2026-12-05.html")
    v = dc.check_tiers([_tier("Course fee (incl. VAT)", 35.0)], _resus_conf("ILS (Immediate Life Support) Course",
                                                                              "local_centres"),
                       ctx(29, [page], field_policy=POLICY))
    assert not v.kept and v.rejected[0][1] == dc.FEE_POLICY
    from extractors.resus import ResusExtractor as R
    ils_html = (FIX / "resus_centres_ils_2026-12-05.html").read_text(encoding="utf-8")
    assert R._direct_price(evidence.text_from_html(ils_html)) == []


def test_resus_centre_charge_3157_still_refused_on_any_row():
    """guard: £31.57 per candidate is RCUK's charge to the CENTRE - refused whatever the row's schedule."""
    html, page = _resus_page("resus_dated_eals_2026-12-05.html")
    charge = _tier("Candidate registration", 31.57)
    for sched in (None, "sessions", "local_centres"):
        v = dc.check_tiers([charge], _resus_conf("e-ALS (Advanced Life Support) Course", sched),
                           ctx(29, [page], field_policy=POLICY))
        assert not v.kept, sched
    stored = dict(charge, evidence_text="Resuscitation Council UK only charges the Course Centre £31.57 per Candidate "
                                        "registration. The course costs £31.57")
    assert dc.tier_static_reason(stored, _resus_conf("x", None), ctx(29, field_policy=POLICY))[0] in (
        fee_rules.FEE_CENTRE_CHARGE, dc.FEE_POLICY)


# ============================================================================================ 5. MEDIUM-1
from test_fw7_review_fixes import _aacr_detail, _esmo_client, _esmo_detail  # noqa: E402


def test_esmo_registration_page_200_without_a_fee_table_marks_the_walk_incomplete(monkeypatch):
    out = _esmo_detail(monkeypatch, _esmo_client(status=200, text="<html><body>Registration opens soon</body></html>"),
                       capture=True)
    assert out.get("_walk_incomplete") is True


def test_guard_esmo_registration_page_with_its_table_is_a_complete_walk(monkeypatch):
    raw = (FIX / "esmo_io_2026_registration_payload_2026-12-08.html").read_text(encoding="utf-8")
    out = _esmo_detail(monkeypatch, _esmo_client(status=200, text=raw), capture=True)
    assert out.get("pricing_tiers") and "_walk_incomplete" not in out


def _esmo_split_client(reg_status, reg_text, event_text):
    """/registration answers `reg_status` / `reg_text`; the event page answers 200 with `event_text`."""
    from test_fw7_review_fixes import _Resp

    class Client:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False

        def get(self, url, *a, **k):
            if url.rstrip("/").endswith("/registration"):
                return _Resp(reg_status, reg_text, url)
            return _Resp(200, event_text, url)
    return Client


def test_esmo_event_page_payload_fallback_is_a_complete_read_of_that_page(monkeypatch):
    """FW9 (review finding): /registration answers 200 with no fee table, the event page's own payload carries the table.
    The tiers came from the event page, read in full tonight: a complete walk (was: `_walk_incomplete` every night, so the
    stored set could never be replaced), and every tier names the event page as its evidence."""
    from test_fw7_review_fixes import EV
    raw = (FIX / "esmo_io_2026_registration_payload_2026-12-08.html").read_text(encoding="utf-8")
    out = _esmo_detail(monkeypatch, _esmo_split_client(200, "<html><body>Registration opens soon</body></html>", raw),
                       capture=True)
    assert out.get("pricing_tiers") and "_walk_incomplete" not in out
    assert {t.get("evidence_url") for t in out["pricing_tiers"]} == {EV}
    assert {t.get("evidence_identity") for t in out["pricing_tiers"]} == {"own_page"}


@pytest.mark.parametrize("reg_status,reg_text", [(200, "<html><body>Registration opens soon</body></html>"),
                                                 (503, "busy")])
def test_guard_esmo_no_table_anywhere_is_still_an_incomplete_walk(monkeypatch, reg_status, reg_text):
    """MEDIUM-1 stays: a /registration page that fails or has no table AND no payload tiers on the event page."""
    out = _esmo_detail(monkeypatch, _esmo_split_client(reg_status, reg_text, "<html><body>ESMO event</body></html>"),
                       capture=True)
    assert not out.get("pricing_tiers") and out.get("_walk_incomplete") is True


def test_guard_esmo_failed_registration_page_with_payload_fallback_stays_incomplete(monkeypatch):
    """FW9 Level 2: the fallback counts as complete only when /registration was READ (200) and holds no table; a failed
    /registration (non-200 / transport error) may hold the authoritative table, so the walk stays incomplete."""
    raw = (FIX / "esmo_io_2026_registration_payload_2026-12-08.html").read_text(encoding="utf-8")
    out = _esmo_detail(monkeypatch, _esmo_split_client(503, "busy", raw), capture=True)
    assert out.get("pricing_tiers") and out.get("_walk_incomplete") is True


def test_aacr_registration_page_200_without_a_fee_table_marks_the_walk_incomplete(monkeypatch):
    out = _aacr_detail(monkeypatch, "<html><body><h1>Registration</h1><p>Just a moment...</p></body></html>", capture=True)
    assert out.get("_walk_incomplete") is True
    assert "_walk_incomplete" not in _aacr_detail(monkeypatch, "<html><body>x</body></html>", capture=False)   # OFF: inert


def test_guard_aacr_registration_page_with_its_tables_is_a_complete_walk(monkeypatch):
    reg = (FIX / "brief_f_fw3" / "aacr_am2027_registration.html").read_text(encoding="utf-8")
    out = _aacr_detail(monkeypatch, reg, capture=True)
    assert out.get("pricing_tiers") and "_walk_incomplete" not in out


def test_discovery_fee_page_answering_with_a_challenge_is_incomplete(monkeypatch):
    from extractors import discovery
    from test_fw7_review_fixes import _discover
    challenge = "<html><body><h1>Just a moment...</h1><p>Checking your browser before accessing.</p></body></html>"
    assert discovery.fees_read_incomplete(_discover(monkeypatch, challenge, contract=True)) is True
    assert discovery.fees_read_incomplete(_discover(monkeypatch, challenge, contract=False)) is False      # OFF: inert


# ============================================================================================ 6. sponsor wording
@pytest.mark.parametrize("label", [
    "Silver Package: 2 conference passes, logo on website", "Gold level – 4 complimentary registrations",
    "Breakfast meeting slot", "Platinum package with 3 delegate passes and banner", "Sponsor industry rate",  # last: guard
])
def test_sponsor_packages_bundling_passes_are_refused(label):
    ok, code, _ = fee_rules.label_verdict(label, in_fee_table=True)
    assert not ok and code == fee_rules.FEE_SPONSOR, label


@pytest.mark.parametrize("label", ["Non-sponsors industry rate", "Industry (non-sponsor)", "Not a sponsor - industry delegate"])
def test_non_sponsor_industry_rates_are_tickets(label):
    """Foreman 2026-12-09: BTOG #1628 "Non-sponsors industry rate" £360 is a genuine ticket ("Sponsor industry rate" £770
    stays refused, above)."""
    assert fee_rules.label_verdict(label, in_fee_table=True)[0] is True, fee_rules.label_verdict(label, in_fee_table=True)


@pytest.mark.parametrize("label", [
    "Delegate - Breakfast Seminar", "Breakfast meeting ticket", "Cardiology Breakfast Seminar", "Lunch symposium delegate",
    "Lunchtime symposium registration", "Silver Level · Member", "Silver Level | Member", "Gold package (full congress + workshop)",
])
def test_guard_fw7_tickets_stay_tickets(label):
    assert fee_rules.label_verdict(label, in_fee_table=True)[0] is True, label
