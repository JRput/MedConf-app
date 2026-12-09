"""Brief F fix wave 5: the NEW findings of the second independent write-path review (V2: H-1, H-2, H-3, M-1, M-2, M-3 and the
LOW items a-f). Each test failed on HEAD ee42671 and passes after the fix (MISSION_BOARD_DATA_ACCURACY.md, FW5 log entry).

The reviewer's probes are reproduced literally (place evidence: "12, Harley Street, Nowhere" vs "Location: Lecture theatre 12";
a London head office on a Leeds event) and the real rows' shapes are rebuilt from the saved fixtures (SAM registered office
footer: test_fixtures/brief_f_fw3/sam_4295_page.html, the same site-wide footer as SAM #2829 / #3135). Nothing here touches
the network or a real database.
FW8 owner rule 2026-12-09 supersedes the H-3 stored-tier expectations here (stored tiers are never removed because a run could
not confirm them; no nightly static purge): those tests now assert the new rule (comments "FW8").
"""
from __future__ import annotations

import ast
import copy
import inspect
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

import data_contract as dc
import database
import evidence
import fee_rules
import quarantine as Q
import scraper as new_mod
from evidence import EvidenceText as E
from test_database_fake import FakeSB
from test_scraper_contract import _detail, _one, _stored, stamp
from tools import restore_quarantine as RQ

HERE = Path(__file__).parent
FX = HERE / "test_fixtures" / "brief_f_fw3"
TODAY = date(2026, 12, 9)
URL = "https://x.org/aki"
ABOUT = ("About this course: a two-day programme on acute kidney injury for trainees and consultants, covering recognition, "
         "assessment and management, with case discussions and small-group workshops led by the course faculty, "
         "simulation sessions on fluid balance and renal replacement therapy, and a closing panel on service design.")
SAM_OFFICE = "75, Bournemouth Road, Chandlers Ford, Eastleigh, SO53 3AP, United Kingdom"


def install(monkeypatch, **tables):
    sb = FakeSB({k: v for k, v in tables.items()})
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": False, "course_sessions": False})
    monkeypatch.setattr(database, "_DESC_QUALITY_COLUMN", {"conferences": False})
    monkeypatch.setattr(database, "_DETAIL_COLUMNS", {})
    monkeypatch.setattr(database, "_SOURCE_FACTS", {})
    monkeypatch.setattr(database, "_REPLACE_RPC", {})
    Q._AVAILABLE.clear()
    database.reset_contract_stats()
    database.set_run_id("fw5")
    return sb


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "14,5,29,53,74,17,18,51,59")
    for k in ("QUARANTINE_DAYS", "QUARANTINE_RUN_ID", "FRESHNESS_MAX_SECONDS", "AI_CALLS_PER_SOURCE", "FRESHNESS_MAX_ROWS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(new_mod, "_mismatch_ids", lambda sid: set())
    new_mod.SHAPES.clear()
    yield monkeypatch
    database.set_run_id("")


def row(**kw):
    b = {"id": 1, "source_id": 14, "conference_name": "AKI Course 2027", "event_type": "conference", "source_url": URL,
         "start_date": "2027-03-10", "end_date": "2027-03-11", "venue_name": "Hotel Bedruthan", "city": "Leeds",
         "abstract_deadline": None, "abstract_open": False, "cpd_points": None, "archived": False, "is_on_demand": False}
    b.update(kw)
    return b


def _supported(fn, kw):
    """Only the keyword arguments `fn` accepts: the same test runs against HEAD (to show it failing there on behaviour, not
    on a new keyword) and after the fix."""
    names = set(getattr(fn, "__dataclass_fields__", {})) or set(inspect.signature(fn).parameters)
    return {k: v for k, v in kw.items() if k in names}


def ctx(sid=14, writer="scraper", corpus=(), **kw):
    return dc.ContractContext(sid, writer, today=TODAY, corpus=list(corpus), **_supported(dc.ContractContext, kw))


def own_html(url, html):
    """The own_page EvidenceText exactly as scraper._evidence_corpus builds it."""
    extra = (evidence.main_text(html),) if hasattr(evidence, "main_text") else ()
    return E(url, "own_page", "page", evidence.text_from_html(html), evidence.main_headings(html), *extra)


def corpus_of(caps, row_, **kw):
    return new_mod._captured_corpus(caps, row_, **_supported(new_mod._captured_corpus, kw))


def purge(conference_id, conf, c):
    return database.replace_pricing_tiers(conference_id, [], ctx=c, conf=conf,
                                          **_supported(database.replace_pricing_tiers, {"purge_only": True}))


def tier(label, price, cur="GBP", **kw):
    t = {"tier_label": label, "price_gbp": price, "currency": cur, "is_early_bird": False, "early_bird_deadline": None,
         "evidence_url": URL, "evidence_identity": "own_page"}
    t.update(kw)
    return t


# ============================================================================================ H-1 place evidence
def test_h1_sam_registered_office_footer_never_evidences_a_venue():
    """SAM #2829 / #3135 stored venue = SAM's registered office (footer: 'Registered Office Address :' + the address). On
    HEAD the footer line evidenced it ('address' within 200 characters)."""
    page = own_html("https://www.acutemedicine.org.uk/events/famus/", (FX / "sam_4295_page.html").read_text("utf-8"))
    assert evidence.find("venue_name", SAM_OFFICE, [page], event_dates=["2027-03-10"]) is None
    assert evidence.find("city", "Eastleigh", [page], event_dates=["2027-03-10"]) is None
    # the event's own venue / city on the same page are still evidenced
    assert evidence.find("venue_name", "The James Cook University Hospital", [page]) is not None
    assert evidence.find("city", "Middlesbrough", [page], event_dates=["2027-03-10"]) is not None


def test_h1_sam_registered_office_is_neither_kept_nor_evidenced_by_the_contract():
    page = own_html("https://www.acutemedicine.org.uk/events/famus/", (FX / "sam_4295_page.html").read_text("utf-8"))
    old = row(source_id=74, conference_name="FAMUS & FUSIC Heart Courses, 10 & 11 March 2027, Middlesbrough",
              venue_name=SAM_OFFICE, city="Middlesbrough")
    v = dc.check_conference({"venue_name": SAM_OFFICE}, old, ctx(74, corpus=[page]))
    assert v.row.get("venue_name") is None and "venue_name" not in v.evidence


@pytest.mark.parametrize("field,value,text", [
    ("venue_name", "12, Harley Street, Nowhere", "Location: Lecture theatre 12\n" + ABOUT),          # numeric first segment
    ("city", "London", "Leeds Teaching Hospitals\nHead office address: 1 Main Street, London EC1\n" + ABOUT),
    ("city", "London", "The venue has changed this year. Delegates travel from London and Manchester.\n" + ABOUT),
    ("city", "Eastleigh", "Company number 07551254. Registered office: 75, Bournemouth Road, Eastleigh\n" + ABOUT),
])
def test_h1_reviewer_probes_are_not_place_evidence(field, value, text):
    assert evidence.find(field, value, [E(URL, "own_page", "page", text)], event_dates=["2027-03-10"]) is None


def test_h1_a_label_only_line_above_the_place_still_labels_it():
    for lab in ("Primary venue", "Venue", "Location of the event"):
        assert evidence.find("venue_name", "Hillscourt Hotel", [E(URL, "own_page", "page", f"{lab}\nHillscourt Hotel\nRose Hill")])


# ============================================================================================ H-2 declared event sites
HPC = "https://www.hospitalprocedures.org/"
HPC_HTML = ("<html><head><title>Emergency Procedures One-Day Course 2027 | Hospital Procedures Consultants</title></head><body>"
            "<header><nav><a href='/'>Home</a><a href='/courses'>Courses</a></nav></header>"
            "<h1>Hospital Procedures Consultants</h1><h2>Emergency Procedures One-Day Course 2027</h2>"
            "<p>Emergency Procedures One-Day Course 2027 - Las Vegas. Emergency Procedures Two-Day Course 2027 - Las Vegas.</p>"
            "<p>Venue: Bellagio Conference Center, Las Vegas</p><p>Registration fees</p><p>Physician: $1,495</p>"
            "</body></html>")
HPC_ROW = {"conference_name": "Emergency Procedures One-Day Course 2027", "start_date": "2027-02-10", "end_date": "2027-02-10",
           "source_url": "https://www.acep.org/master-calendar/emergency-procedures-one-day-course-2027"}


def _hpc_cap(url=HPC, html=HPC_HTML):
    return evidence.CapturedPage(url, evidence.text_from_html(html), html, "page")


def test_h2_a_society_homepage_is_not_the_events_declared_site():
    """hospitalprocedures.org was STRONG for 16/16 ACEP Emergency Procedures courses on HEAD (its <title> / h2 named the
    course). It lists the source's other course too: with the source's titles passed, it is never this course's site."""
    got = corpus_of([_hpc_cap()], HPC_ROW, own_urls=[HPC_ROW["source_url"]], declared_urls=[HPC],
                                   shell_titles=["Emergency Procedures Two-Day Course 2027"])
    assert got == []


def test_h2_a_declared_page_naming_another_event_of_the_source_is_never_strong():
    html = HPC_HTML.replace("<h1>Hospital Procedures Consultants</h1>", "<h1>Emergency Procedures One-Day Course 2027</h1>")
    got = corpus_of([_hpc_cap(html=html)], HPC_ROW, own_urls=[HPC_ROW["source_url"]], declared_urls=[HPC],
                                   shell_titles=["Emergency Procedures Two-Day Course 2027"])
    assert got == []


def test_h2_a_declared_url_shared_by_two_rows_is_never_strong_and_roots_nothing():
    html = HPC_HTML.replace("<h1>Hospital Procedures Consultants</h1>", "<h1>Emergency Procedures One-Day Course 2027</h1>")
    reg = html.replace("<h1>Emergency Procedures One-Day Course 2027</h1>", "<h1>Registration</h1>")
    caps = [_hpc_cap(html=html), _hpc_cap(url=HPC + "registration", html=reg)]
    got = corpus_of(caps, HPC_ROW, own_urls=[HPC_ROW["source_url"]], declared_urls=[HPC],
                                   shared_urls={new_mod._url_key(HPC)})
    assert got == []
    # unshared and naming the event in its main h1, the page itself counts - but a bare host never roots its whole site
    got = corpus_of(caps + [_hpc_cap(url=HPC + "about-us", html="<html><body><h1>About us</h1><p>x</p></body></html>")],
                                   HPC_ROW, own_urls=[HPC_ROW["source_url"]], declared_urls=[HPC])
    assert [(e.url, e.identity) for e in got] == [(HPC, "strong")]


def test_h2_esmit_school_site_is_not_strong_for_an_esmit_course_unless_its_h1_names_it():
    site = "https://esmit.eanm.org/"
    r = {"conference_name": "ESMIT Onsite Course Nuclear Cardiology", "start_date": "2027-03-04", "end_date": "2027-03-06",
         "source_url": "https://eanm.org/stec_event/esmit-onsite-course-nuclear-cardiology/"}
    html = ("<html><head><title>ESMIT Onsite Course Nuclear Cardiology | ESMIT</title></head><body>"
            "<h1>ESMIT - European School of Multimodality Imaging &amp; Therapy</h1><h2>ESMIT Onsite Course Nuclear Cardiology</h2>"
            "<p>Venue: EANM Executive Office, Vienna</p>" + "<p>" + ABOUT + "</p></body></html>")
    cap = evidence.CapturedPage(site, evidence.text_from_html(html), html, "page")
    assert corpus_of([cap], r, own_urls=[r["source_url"]], declared_urls=[site], ignore={"eanm", "esmit"}) == []
    named = html.replace("<h1>ESMIT - European School of Multimodality Imaging &amp; Therapy</h1>",
                         "<h1>ESMIT Onsite Course Nuclear Cardiology</h1>")
    cap2 = evidence.CapturedPage(site, evidence.text_from_html(named), named, "page")
    got = corpus_of([cap2], r, own_urls=[r["source_url"]], declared_urls=[site], ignore={"eanm", "esmit"})
    assert [(e.url, e.identity) for e in got] == [(site, "strong")]


class _Page:
    def __init__(self, landed, html):
        self.url, self._html = "about:blank", html
        self._landed = landed

    def set_default_timeout(self, *_):
        pass

    def goto(self, url, **_):
        self.url = self._landed                     # the site redirects the requested course page to its homepage

    def wait_for_load_state(self, *_a, **_k):
        pass

    def content(self):
        return self._html

    def wait_for_timeout(self, *_):
        pass

    def query_selector(self, *_):
        return object()

    def close(self):
        pass


def test_h2_browser_fallback_records_the_url_it_landed_on(monkeypatch):
    from extractors import http_fetch
    landed = "https://www.hospitalprocedures.org/"
    html = "<html><body>" + "".join(f"<a href='/p{i}'>p{i}</a>" for i in range(5)) + "<p>" + ABOUT + "</p></body></html>"
    page = _Page(landed, html)
    ctxobj = SimpleNamespace(new_page=lambda: page, close=lambda: None)
    caller = SimpleNamespace(context=SimpleNamespace(browser=SimpleNamespace(new_context=lambda **_: ctxobj)))
    monkeypatch.setattr(http_fetch, "_fetch_httpx", lambda *a, **k: (403, "Forbidden"))
    with evidence.capture_pages() as pages:
        got = http_fetch.fetch_html("https://www.hospitalprocedures.org/courses/one-day-2027", browser=caller)
    assert got == html and [p.url for p in pages] == [landed]
    # the caller's own page navigated (listing / reuse_page path) too
    own = _Page(landed, html)
    with evidence.capture_pages() as pages:
        http_fetch.fetch_html("https://www.hospitalprocedures.org/courses/one-day-2027", browser=own, reuse_page=True)
    assert [p.url for p in pages] == [landed]


def test_h2_esmo_browser_pages_are_recorded_under_the_landed_url():
    from extractors import esmo
    br = SimpleNamespace(page=SimpleNamespace(url="https://www.esmo.org/meeting-calendar/"))
    assert esmo._landed_url(br, "https://www.esmo.org/meeting-calendar/esmo-gynaecological-cancers-congress-2027/venue") == \
        "https://www.esmo.org/meeting-calendar/"
    # every browser-text _record_page call in the extractor goes through _landed_url
    tree = ast.parse((HERE / "extractors" / "esmo.py").read_text("utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "_record_page" and \
                any(k.arg == "text" for k in node.keywords) and len(node.args) == 1:
            arg = node.args[0]
            assert isinstance(arg, ast.Call) and getattr(arg.func, "id", None) == "_landed_url", ast.dump(arg)[:120]


# ============================================================================================ H-3 stored tiers
def test_h3_acep_4199_stored_tiers_of_another_course_go_when_the_page_identifies_the_event(monkeypatch, on):
    """ACEP #4199 'The Nuts and Bolts of Physician Reimbursement': 30 stored 'Coding Course ONLY · ...' tiers; tonight's
    proposals are refused (not on the page). FW8 owner rule 2026-12-09: a proposal refused for an evidence miss means the
    check was unsure - the 30 stored tiers stay unchanged and are flagged (was: removed as stored_tier_unevidenced). Wrong
    stored tiers are a reader fix or the one-off clean-up."""
    r = row(id=4199, source_id=59, conference_name="The Nuts and Bolts of Physician Reimbursement",
            source_url="https://www.acep.org/master-calendar/nuts-and-bolts")
    stored = [dict(tier(f"Coding Course ONLY · Category {n}", 900 + n, "USD", evidence_url=r["source_url"]),
                   id=100 + n, conference_id=4199) for n in range(30)]
    sb = install(monkeypatch, conferences=[r], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
    page = E(r["source_url"], "own_page", "page",
             "The Nuts and Bolts of Physician Reimbursement\nA one-day reimbursement course for emergency physicians. " + ABOUT)
    proposals = [tier("Reimbursement & Coding · ACEP Member", 1670, "USD")]
    database.replace_pricing_tiers(4199, proposals, ctx=ctx(59, corpus=[page]), conf=r)
    assert sorted(t["id"] for t in sb.tables["pricing_tiers"]) == [100 + n for n in range(30)]
    assert not [q for q in sb.tables["data_quarantine"] if q["old_value"]]
    assert database.contract_stats()[59][database.STORED_TIERS_KEPT_UNCONFIRMED] == 1


def test_h3_stored_tier_without_provenance_is_not_protected(monkeypatch, on):
    r = row()
    sb = install(monkeypatch, conferences=[r], data_quarantine=[],
                 pricing_tiers=[{"id": 7, "conference_id": 1, "tier_label": "Delegate", "price_gbp": 250, "currency": "GBP"}])
    # FW7 (NEW-H1): a stored tier is judged only when its page was read tonight - here the own page was read (a legacy tier
    # with no evidence_url needs that) but does not name the event, so a tier without provenance is not protected
    other = evidence.EvidenceText(URL, "own_page", "page", "Members' area\nPlease log in to see this content.\n" + ABOUT)
    database.replace_pricing_tiers(1, [tier("Delegate", 260)], ctx=ctx(corpus=[other]), conf=r)
    # FW8 owner rule 2026-12-09: a page that does not identify the event is not a complete read - the legacy tier stays and
    # the new proposal is not written beside it (was: removed)
    assert [(t["id"], t["price_gbp"]) for t in sb.tables["pricing_tiers"]] == [(7, 250)]


def test_h3_btog_2606_static_purge_runs_on_an_empty_parse(monkeypatch, on):
    """BTOG #2606 kept 'Industry (non-sponsor) £750' because an empty parse on a non-destructive source never called the tier
    write (HEAD). Now the scraper always calls the tier write (purge_only). FW8 owner rule 2026-12-09: that empty parse no
    longer purges - both stored rows stay, flagged (was: 'Industry (non-sponsor)' removed with fee_sponsor; whether that
    label is a ticket is fee_rules' call, FW8-T2)."""
    url = "https://btog.org/a"
    det = _detail(url, conference_name="BTOG", pricing_tiers=[])
    w, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9), listing_hash="old"), detail=det)
    calls = w.of("replace_pricing_tiers")
    assert calls and calls[-1][1][1] == [] and calls[-1][2].get("purge_only") is True
    # the database side of that call
    r = row(id=2606, conference_name="BTOG Annual Conference 2027")
    stored = [dict(tier("Industry (non-sponsor)", 750), id=1, conference_id=2606),
              dict(tier("Delegate", 600), id=2, conference_id=2606)]
    sb = install(monkeypatch, conferences=[r], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
    # identifies the event and shows the delegate rate (FW6: on an identifying page an empty parse no longer keeps a stored
    # tier the page does not show - test_fw6_review_fixes.py; the static purge is what this test pins)
    page = E(URL, "own_page", "page", "BTOG Annual Conference 2027\n" + ABOUT + "\nRegistration fees\nDelegate: £600")
    purge(2606, r, ctx(corpus=[page]))
    assert sorted(t["tier_label"] for t in sb.tables["pricing_tiers"]) == ["Delegate", "Industry (non-sponsor)"]
    assert not [q for q in sb.tables["data_quarantine"] if q["old_value"]]


@pytest.mark.parametrize("label,code", [
    ("101 > 399 km", fee_rules.FEE_LABEL_NOT_TICKET),           # ESMO #2082 travel-grant distance bands
    ("Up to 100 km", fee_rules.FEE_TRAVEL_GRANT),               # ... and the other band of the same table (#882, #888 ...)
    ("Visa Invitation Letter", fee_rules.FEE_SIDE_CHARGE),      # EANM UCG
    ("Hilton Columbus Room Rate", fee_rules.FEE_HOTEL),         # ACEP
])
def test_h3_trial_static_failures_go_on_every_write_path(monkeypatch, on, label, code):
    """FW8 owner rule 2026-12-09: the nightly empty parse (nothing read) keeps the stored row (was: removed with `code`); the
    static rule that the one-off clean-up uses still names it."""
    r = row()
    stored = [dict(tier(label, 150, "EUR"), id=9, conference_id=1)]
    sb = install(monkeypatch, conferences=[r], data_quarantine=[], pricing_tiers=copy.deepcopy(stored))
    purge(1, r, ctx(corpus=[]))
    assert [t["id"] for t in sb.tables["pricing_tiers"]] == [9]
    assert not [q for q in sb.tables["data_quarantine"] if q["old_value"]]
    assert dc.tier_static_reason(stored[0], r, ctx())[0] == code


# ============================================================================================ M-1 partial render
NAV = "".join(f"<a href='/{w.lower()}'>{w}</a>" for w in (
    "Home", "About BTOG", "Membership", "Annual Conference", "Programme", "Registration", "Abstracts", "Sponsors",
    "Exhibitors", "Travel", "Accommodation", "Contact us", "News", "Education", "Webinars", "Committees", "Resources",
    "Join BTOG", "Login", "Privacy policy", "Cookie policy", "Accessibility", "Terms", "Site map", "Careers", "Press",
    "Lung cancer resources", "Thoracic oncology network", "Patient information", "Members area", "Annual reports"))


@pytest.mark.parametrize("html", [
    f"<html><head><title>BTOG Annual Conference 2027</title></head><body><nav>{NAV}</nav>"
    f"<h1>BTOG Annual Conference 2027</h1><p>Loading…</p></body></html>",
    f"<html><head><title>BTOG Annual Conference 2027</title></head><body><div class='menu'>"
    + NAV.replace("<a", "<div><a").replace("</a>", "</a></div>")
    + "</div><h1>BTOG Annual Conference 2027</h1><p>Loading…</p></body></html>",
])
def test_m1_title_plus_menu_render_is_degraded(on, html):
    assert len(evidence.body_text(html)) > evidence.MIN_PAGE_TEXT_CHARS          # passed HEAD's size check
    assert new_mod._degraded_read(html, ["BTOG Annual Conference 2027"]) == "thin_page"
    det = _detail("https://btog.org/a", conference_name="BTOG Annual Conference 2027", _page_html=html)
    w, _, _ = _one(on, row=_stored(conference_name="BTOG Annual Conference 2027", last_detail_at=stamp(-9),
                                   listing_hash="old"), detail=det,
                   shells=[{"title": "BTOG Annual Conference 2027", "booking_url": "https://btog.org/a"}])
    assert w.of("mark_detail_read") == [("mark_detail_read", (1628, "failed", None), {"seen": False})]
    assert "update_conference" not in w.names()


SAM_2829_SPARSE = ("<html><body><header><nav>" + NAV + "</nav></header><a>Skip to content</a>"
                   "<header><h1>Acute Medicine &amp; Critical Care Conference, 18-20 December 2026, Bangladesh</h1></header>"
                   "<header><p>Back to Events</p><p>SAM Event</p>"
                   "<h2>Acute Medicine &amp; Critical Care Conference, 18-20 December 2026, Bangladesh</h2>"
                   "<p>18 December 2026 – 20 December 2026</p><p>Event information</p><p>View all events</p></header>"
                   "<main><h3>About this event</h3><p>Acute Medicine &amp; Critical Care Conference</p><p>18-20 December 2026</p>"
                   "<p>Bangladesh</p><p>View the event flyer for more information</p>"
                   "<p>Conference website and registration details</p></main>"
                   "<footer>Company Name : Society for Acute Medicine<br>Registered Office Address :<br>" + SAM_OFFICE + "</footer>"
                   "</body></html>")


def test_m1_a_sparse_but_real_event_page_is_not_degraded():
    """Guard (Level 2 threshold): SAM #2829's real page publishes only its title / dates / place strip (main content ~443
    characters, 113 beyond the title and menus). It is a read of the event, not a partial render."""
    t = "Acute Medicine & Critical Care Conference, 18-20 December 2026, Bangladesh"
    assert new_mod._degraded_read(SAM_2829_SPARSE, [t]) is None


@pytest.mark.parametrize("title,body", [
    ("FAMUS/FUSIC Course, 12 December 2026, Ireland",
     "<p>The 6th FAMUS(+)/FUSIC Course</p><p>12 December 2026</p><p>Venue: Naas Hospital, Ireland</p><p>Book online here</p>"
     "<p>View the event flyer</p>"),
    ("FAMUS Course, 7 November 2026, Birmingham",
     "<p>FAMUS Course</p><p>7th Nov 2026</p><p>Venue: University hospitals Birmingham</p><p>Cost £250</p>"
     "<p>Book online here</p><p>Screenshot</p>"),
])
def test_m1_sam_sparse_pages_with_short_data_lines_are_not_degraded(title, body):
    """Guard: the two real SAM pages the first FW5 pre-flight wrongly counted thin (short data lines were read as a menu)."""
    html = ("<html><body><header><nav>" + NAV + "</nav></header><p>Skip to content</p><header><h1>" + title + "</h1>"
            "<p>Back to Events</p><p>SAM Event</p><h2>" + title + "</h2><p>Event information</p><p>View all events</p></header>"
            "<main><h3>About this event</h3>" + body + "</main></body></html>")
    assert new_mod._degraded_read(html, [title]) is None


def test_m1_cookie_banner_and_loading_text_are_not_content():
    html = (f"<html><body><nav>{NAV}</nav><h1>BTOG Annual Conference 2027</h1>"
            "<div>We use cookies to improve your experience on our website and to analyse traffic. Accept all cookies or "
            "manage your cookie settings.</div><div>Please enable JavaScript in your browser to view this page.</div>"
            "<p>Loading…</p></body></html>")
    assert new_mod._degraded_read(html, ["BTOG Annual Conference 2027"]) == "thin_page"


# ============================================================================================ M-2 ACEP listing API
def test_m2_acep_api_values_enter_the_corpus():
    from extractors import acep
    shell = {"title": "ACEP/CORD Teaching Fellowship Phase 2 2027", "start_date": "2027-01-24", "end_date": "2027-01-28",
             "cpd_points": 23.0, "city": "Lake Buena Vista", "region": "FL", "event_format": "in_person",
             "venue_name": None, "booking_url": "https://www.acep.org/master-calendar/teaching-fellowship-phase-2"}
    text = acep.api_evidence_text(shell)
    assert "CME hours: 23" in text and "City: Lake Buena Vista" in text
    page_html = ("<html><body><h1>ACEP/CORD Teaching Fellowship Phase 2 2027</h1><p>" + ABOUT + "</p>"
                 "<p>Teaching fellowship for emergency medicine educators.</p></body></html>")
    corpus = [own_html(shell["booking_url"], page_html),
              E(shell["booking_url"], "own_page", "structured", text)]
    old = row(id=4396, source_id=59, conference_name=shell["title"], source_url=shell["booking_url"],
              start_date="2027-01-24", end_date="2027-01-28", venue_name=None, city="Lake Buena Vista", cpd_points=23)
    v = dc.check_conference({"cpd_points": 23, "city": "Lake Buena Vista"}, old, ctx(59, corpus=corpus))
    assert not v.rejections and v.evidence["cpd_points"]["identity"] == "own_page" and "city" in v.evidence


def test_m2_api_decimal_cme_hours_evidence_the_stored_integer():
    """ACEP #4396 / #4117: the API says CMEHours 23.25 / 27.25; cpd_points is an INTEGER column (the validator stores 23 /
    27). On HEAD 23 was never found next to its unit, so the stored value was removed."""
    api = E(URL, "own_page", "structured", "ACEP calendar listing\nCME hours: 23.25")
    assert evidence.find("cpd_points", 23, [api]) is not None
    assert evidence.find("cpd_points", 27, [E(URL, "own_page", "structured", "CME hours: 27.25")]) is not None
    assert evidence.find("cpd_points", 24, [api]) is None


def test_m2_structured_cpd_needs_its_key_on_the_line():
    """An ISO date's day ("2027-01-23") is no CPD evidence in a structured text (HEAD: any number matched)."""
    s = E(URL, "own_page", "structured", "Start date: 2027-01-23\nEnd date: 2027-01-27")
    assert evidence.find("cpd_points", 23, [s]) is None
    assert evidence.find("cpd_points", 23, [E(URL, "own_page", "structured", "CME hours: 23")]) is not None


# ============================================================================================ M-3 not-this-event identity
GYN = ("ESMO Gynaecological Cancers Congress 2027\nThe ESMO Gynaecological Cancers Congress brings together experts in "
       "ovarian, endometrial and cervical cancer. Cancer care, research and education across Europe. " * 3)


def test_m3_society_and_generic_words_do_not_identify_a_sibling_event():
    assert evidence.identifies_event(GYN, "ESMO Breast Cancer Annual Congress 2027", ignore={"esmo"}) is False
    assert evidence.identifies_event(GYN, "ESMO Gynaecological Cancers Congress 2027", ignore={"esmo"}) is True


def test_m3_identity_is_judged_on_the_stored_title_not_the_page_derived_name():
    """The extractor read 'ESMO Gynaecological Cancers Congress 2027' off a sibling page; the stored row is the breast
    congress. HEAD judged identity on the merged (page) name and nulled the stored venue."""
    old = row(source_id=17, conference_name="ESMO Breast Cancer Annual Congress 2027", venue_name="Messe Berlin", city="Berlin")
    c = ctx(17, corpus=[E(URL, "own_page", "page", GYN)], society_tokens={"esmo"},
            identity_titles=["ESMO Breast Cancer Annual Congress 2027"])
    v = dc.check_conference({"conference_name": "ESMO Gynaecological Cancers Congress 2027"}, old, c)
    assert v.row.get("venue_name", "Messe Berlin") == "Messe Berlin" and v.row.get("city", "Berlin") == "Berlin"


def test_m3_scraper_never_lets_the_page_derived_name_vouch_for_the_page(on):
    """(The harness source is BTOG, so its society token is 'btog'.)"""
    url = "https://btog.org/a"
    gyn = GYN.replace("ESMO", "BTOG")
    html = "<html><body><h1>BTOG Gynaecological Cancers Congress 2027</h1><p>" + gyn + "</p></body></html>"
    det = _detail(url, conference_name="BTOG Gynaecological Cancers Congress 2027", _page_html=html)
    w, _, _ = _one(on, row=_stored(conference_name="BTOG Breast Cancer Annual Congress 2027", last_detail_at=stamp(-9),
                                   listing_hash="old"), detail=det,
                   shells=[{"title": "BTOG Breast Cancer Annual Congress 2027", "booking_url": url}])
    assert w.of("mark_detail_read")[0][1][1] == "failed" and "update_conference" not in w.names()


# ============================================================================================ LOW
def test_low_a_start_time_seconds_are_not_a_change(monkeypatch, on):
    sb = install(monkeypatch, conferences=[row(start_time="09:00:00")], data_quarantine=[])
    database.update_conference(1, {"start_time": "09:00"}, ctx=ctx(corpus=[]), existing=row(start_time="09:00:00"))
    assert sb.tables["conferences"][0]["start_time"] == "09:00:00" and sb.tables["data_quarantine"] == []


def test_low_b_a_note_alone_does_not_keep_the_call_open():
    page = E(URL, "own_page", "page", "AKI Course 2027\n" + ABOUT)
    old = row(abstract_open=False, abstract_deadline_note=None)
    patch = {"abstract_deadline": "2027-01-10", "abstract_open": True,
             "abstract_deadline_note": "Deadline from call for papers (x.org)"}
    v = dc.check_conference(patch, old, ctx(corpus=[page]))
    assert v.row["abstract_open"] is False and "abstract_deadline_note" not in v.row
    open_page = E(URL, "own_page", "page", "AKI Course 2027\nThe call for abstracts is now open\n" + ABOUT)
    v2 = dc.check_conference(patch, old, ctx(corpus=[open_page]))
    assert v2.row["abstract_open"] is True
    # a menu item / button is no statement that the call is open (EANM UCG #2250 / #2258 / #2261 microsite menus)
    menu = E(URL, "own_page", "page", "AKI Course 2027\nHome\nCall for Papers\nSubmit Abstract\nRegister\n"
             "How can I submit an abstract?\n" + ABOUT)
    assert dc.check_conference(patch, old, ctx(corpus=[menu])).row["abstract_open"] is False
    # a deadline refused because it falls after the event start never leaves the call open
    late = dict(patch, abstract_deadline="2027-03-12")
    assert dc.check_conference(late, old, ctx(corpus=[open_page])).row["abstract_open"] is False


def test_low_c_accommodation_included_is_a_ticket():
    assert fee_rules.label_verdict("Trainee - accommodation included")[0] is True
    assert fee_rules.label_verdict("Accommodation")[1] == fee_rules.FEE_HOTEL


def test_low_d_session_tier_restore_reattaches_or_reports_no_session(monkeypatch, on):
    sb = install(monkeypatch, conferences=[row(id=1, event_type="course")],
                 course_sessions=[{"id": "new1", "course_id": 1, "start_date": "2027-02-09", "end_date": "2027-02-10",
                                   "city": "Harrogate"}],
                 pricing_tiers=[], data_quarantine=[])
    old_s1 = {"id": "s1", "course_id": 1, "start_date": "2027-02-09", "end_date": "2027-02-10", "city": "Harrogate"}
    old_s2 = {"id": "s2", "course_id": 1, "start_date": "2027-06-07", "end_date": "2027-06-08", "city": "Eastbourne"}
    rows = [
        {"id": 1, "table_name": "course_sessions", "conference_id": 1, "row_id": "s1", "reason_code": "replaced",
         "run_id": "r", "old_value": old_s1},
        {"id": 2, "table_name": "course_sessions", "conference_id": 1, "row_id": "s2", "reason_code": "replaced",
         "run_id": "r", "old_value": old_s2},
        {"id": 3, "table_name": "pricing_tiers", "conference_id": 1, "row_id": "7", "reason_code": "session_replaced",
         "run_id": "r", "old_value": {"id": 7, "session_id": "s1", "tier_label": "Course fee", "price_gbp": 799, "currency": "GBP"}},
        {"id": 4, "table_name": "pricing_tiers", "conference_id": 1, "row_id": "8", "reason_code": "session_replaced",
         "run_id": "r", "old_value": {"id": 8, "session_id": "s2", "tier_label": "Course fee", "price_gbp": 760, "currency": "GBP"}},
    ]
    res = RQ.restore(database, sb, [r for r in rows if r["table_name"] == "pricing_tiers"] + rows[:1], apply=True)
    st = {r["id"]: r["status"] for r in res["rows"]}
    assert st[3] == "restored" and st[4] == "skipped_no_session"
    assert [(t["session_id"], t["price_gbp"]) for t in sb.tables["pricing_tiers"]] == [("new1", 799)]


def test_low_e_a_listing_page_never_replaces_the_events_own_booking_site():
    old = row(source_id=51, conference_name="16th World Gastroenterology, IBD, Hepatology Conference",
              source_url="https://eanm.org/stec_event/16th-world-gastroenterology/",
              booking_url="https://gastroenterology.ucgconferences.com/")
    c = ctx(51, corpus=[], listing_hosts={"eanm.org"})
    v = dc.check_conference({"booking_url": "https://eanm.org/stec_event/16th-world-gastroenterology/"}, old, c)
    assert "booking_url" not in v.row and dc.URL_LISTING_PAGE in v.codes()
    # a move inside one site is not "the event's own site" vs "the listing" (ACEP #2562 webapps.acep.org -> www.acep.org)
    acep = row(source_id=59, source_url="https://www.acep.org/master-calendar/independent-em-group-master-class",
               booking_url="https://webapps.acep.org/meetingsv1/Registration")
    v3 = dc.check_conference({"booking_url": "https://www.acep.org/indyclass"}, acep, ctx(59, corpus=[], listing_hosts={"acep.org"}))
    assert v3.row["booking_url"] == "https://www.acep.org/indyclass"
    # a move between two external sites still lands
    v2 = dc.check_conference({"booking_url": "https://register.ucgconferences.com/gastro"}, old, c)
    assert v2.row["booking_url"] == "https://register.ucgconferences.com/gastro"


def test_low_f_twin_sessions_carry_their_own_fees(monkeypatch, on):
    r = row(source_id=5, event_type="course", schedule_type="sessions")
    twin = {"course_id": 1, "start_date": "2027-02-09", "end_date": "2027-02-10", "city": "Harrogate", "venue_name": "Old Swan"}
    sessions = [dict(twin, id="a1", start_time="09:00"), dict(twin, id="a2", start_time="13:00")]
    prov = {"evidence_url": URL, "evidence_identity": "own_page"}
    tiers = [{"id": 7, "conference_id": 1, "session_id": "a1", "tier_label": "Course fee", "price_gbp": 799, "currency": "GBP", **prov},
             {"id": 8, "conference_id": 1, "session_id": "a2", "tier_label": "Course fee", "price_gbp": 650, "currency": "GBP", **prov}]
    sb = install(monkeypatch, conferences=[r], course_sessions=copy.deepcopy(sessions), pricing_tiers=copy.deepcopy(tiers),
                 data_quarantine=[])
    new = [{k: v for k, v in twin.items() if k != "course_id"}, {k: v for k, v in twin.items() if k != "course_id"},
           {"start_date": "2027-09-01", "end_date": "2027-09-02", "city": "Leeds"}]
    aligned, carried = database.replace_course_sessions(1, new, ctx=ctx(5, corpus=[]), conf=r)
    assert len({t["session_id"] for t in carried}) == 2


# ============================================================================================ contract version
def test_contract_version_bumped_for_fw5():
    assert dc.CONTRACT_VERSION != "2026-12-09.1"
