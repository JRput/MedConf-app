"""Brief F fix wave 6: the findings of the third independent review V3 on commit 6b51b52 (HIGH-1 = the rest of H-3,
MEDIUM-1, MEDIUM-3 and LOW 1-5). Each test failed on 6b51b52 and passes after the fix, except the guards marked "both ways"
(MISSION_BOARD_DATA_ACCURACY.md, FW6 log entry; census in reports/accuracy/fw6_fee_rule_census.md).

The real rows are rebuilt in memory: ACEP #4037 (2027 Oncologic Emergency Medicine Conference: sponsor levels $2,500-$10,000
and a $15,000 lunch symposium stored as tiers) and EANM #2280 (Paper Publication $300, Certificate (Mandatory) $50, CME
credits, basket lines). Nothing here touches the network or a real database.
FW8 owner rule 2026-12-09 supersedes the empty-parse expectations here (no nightly removal of stored tiers on an empty parse,
no nightly static purge; old junk goes in the one-off clean-up): those tests now assert the new rule (comments "FW8").
"""
from __future__ import annotations

import copy
import logging
import signal
import time
from contextlib import contextmanager

import pytest

import data_contract as dc
import database
import evidence
import fee_rules
import quarantine as Q
import scraper as new_mod
from evidence import EvidenceText as E
from test_fw5_review_fixes import ABOUT, URL, _supported, ctx, install, on, own_html, row, tier  # noqa: F401 (fixture)
from test_scraper_contract import _detail, _one, _stored, stamp


def purge(conference_id, conf, c, **kw):
    return database.replace_pricing_tiers(conference_id, [], ctx=c, conf=conf,
                                          **_supported(database.replace_pricing_tiers, dict(purge_only=True, **kw)))


def labels(sb):
    return sorted(t["tier_label"] for t in sb.tables["pricing_tiers"])


def removed(sb):
    return {q["old_value"]["tier_label"]: q["reason_code"] for q in sb.tables["data_quarantine"] if q["old_value"]}


@contextmanager
def within(seconds):
    """Fail (instead of hanging for minutes on the old quadratic code) when the block runs longer than `seconds`."""
    def boom(*_a):
        raise TimeoutError(f"took longer than {seconds} s")
    old = signal.signal(signal.SIGALRM, boom)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


# ============================================================================================ HIGH-1 (a) deny additions
ACEP_4037_SPONSOR = [("Bronze Level Price", 2500), ("Silver Level Price", 5000), ("Gold Level Price", 7500),
                     ("Platinum Level Price", 10000), ("Lunch Symposium Price", 15000)]
EANM_2280_JUNK = [("Paper Publication", 300), ("Certificate (Mandatory)", 50), ("30 CME/CPD Credits", 300),
                  ("Subtotal", 30), ("Total", 32), ("Breakfast ( - Per Day)", 40)]


@pytest.mark.parametrize("label,code", [
    ("Bronze Level Price", fee_rules.FEE_SPONSOR), ("Silver Level Price", fee_rules.FEE_SPONSOR),
    ("Gold Level Price", fee_rules.FEE_SPONSOR), ("Platinum Level Price", fee_rules.FEE_SPONSOR),
    ("Diamond Package", fee_rules.FEE_SPONSOR), ("Gold Sponsor", fee_rules.FEE_SPONSOR),
    ("Lunch Symposium Price", fee_rules.FEE_SPONSOR), ("Breakfast symposium slot", fee_rules.FEE_SPONSOR),
    ("Paper Publication", fee_rules.FEE_SIDE_CHARGE), ("Paper publication", fee_rules.FEE_SIDE_CHARGE),
    ("Article processing charge", fee_rules.FEE_SIDE_CHARGE),
    ("Certificate (Mandatory)", fee_rules.FEE_SIDE_CHARGE), ("Certificate(Mandatory)", fee_rules.FEE_SIDE_CHARGE),
    ("30 CME/CPD Credits", fee_rules.FEE_SIDE_CHARGE),
    ("CME Credit Fee · Member-in-Training · Late", fee_rules.FEE_SIDE_CHARGE),        # ARVO #2053 add-on
    ("Subtotal", fee_rules.FEE_LABEL_NOT_TICKET), ("Total", fee_rules.FEE_LABEL_NOT_TICKET),
    ("Breakfast ( - Per Day)", fee_rules.FEE_SOCIAL),
])
def test_high1_non_ticket_labels_are_refused(label, code):
    ok, got, _d = fee_rules.label_verdict(label, in_fee_table=True)
    assert (ok, got) == (False, code)


@pytest.mark.parametrize("label", [
    "Gold member", "Silver early-bird", "Gold Member · Early bird", "Silver Member Package", "Gold tier member",
    "Evening symposium ticket", "Workshop slot 1 (morning)", "Package A ( 30 CME Credits )",
    "CPD points Delegate fees", "CPD Points-TBC Course Cost", "Certificate course fee",
    "Postgraduate Certificate in Medical Education · Home", "Delegate (breakfast included)", "Symposium registration fee",
    "Speaker/Poster Package", "Delegate/Listener 1 Day Entry", "Total immersion course fee",
])
def test_high1_real_tickets_stay_tickets_both_ways(label):
    """Guard (both ways): the census of every live label (reports/accuracy/fw6_fee_rule_census.md) found no real ticket the
    new rules refuse; these are the near misses the rules were shaped around."""
    assert fee_rules.label_verdict(label, in_fee_table=True)[0] is True


def test_high1_sweep_refuses_sponsor_levels_on_a_page():
    page = ("Registration fees\nACEP Member Physician $595\nNon-Member Physician $795\n"
            "Exhibitor and sponsor opportunities\nBronze Level Price $2,500\nGold Level Price $7,500\n"
            "Lunch Symposium Price $15,000")
    kept = fee_rules.ticket_tiers_from_text(page)
    assert sorted(t["tier_label"] for t in kept) == ["ACEP Member Physician", "Non-Member Physician"]


# ============================================================================================ HIGH-1 (b) empty-parse path
ACEP_URL = "https://www.acep.org/oem"
ACEP_ROW = dict(id=4037, source_id=59, conference_name="2027 Oncologic Emergency Medicine Conference",
                source_url=ACEP_URL, start_date="2027-02-05", end_date="2027-02-06")
ACEP_PAGE = ("2027 Oncologic Emergency Medicine Conference\n" + ABOUT + "\nRegistration fees\n"
             "ACEP Member Physician: $595\nNon-Member Physician: $795\nResident / Student: $295")
ACEP_TICKETS = [("ACEP Member Physician", 595), ("Non-Member Physician", 795), ("Resident / Student", 295)]


def _acep_stored():
    rows = ACEP_TICKETS + ACEP_4037_SPONSOR
    return [dict(tier(lab, p, "USD", evidence_url=ACEP_URL), id=10 + n, conference_id=4037) for n, (lab, p) in enumerate(rows)]


def test_high1_acep_4037_empty_parse_keeps_only_the_real_tickets(monkeypatch, on):
    """V3 HIGH-1: no tiers parsed tonight -> purge_only; on 6b51b52 the sponsor levels and the $15,000 lunch symposium passed
    every static rule and stayed. FW8 owner rule 2026-12-09: an empty parse never removes stored tiers (no nightly static
    purge either) - all eight stay, flagged; the sponsor rows are found by the same static rules in the separate one-off
    clean-up (was: the five sponsor rows removed with fee_sponsor)."""
    r = row(**ACEP_ROW)
    sb = install(monkeypatch, conferences=[r], pricing_tiers=_acep_stored(), data_quarantine=[])
    purge(4037, r, ctx(59, corpus=[E(ACEP_URL, "own_page", "page", ACEP_PAGE)]))
    assert labels(sb) == sorted(lab for lab, _p in ACEP_TICKETS + ACEP_4037_SPONSOR) and removed(sb) == {}
    assert database.contract_stats()[59][database.STORED_TIERS_KEPT_UNCONFIRMED] == 1
    assert {dc.tier_static_reason(t, r, ctx(59))[0] for t in _acep_stored()[3:]} == {fee_rules.FEE_SPONSOR}


EANM_URL = "https://www.eanm.org/events/pathology-2027"
EANM_ROW = dict(id=2280, source_id=51, conference_name="18th International Conference on Pathology & Laboratory Medicine",
                source_url=EANM_URL, start_date="2027-04-12", end_date="2027-04-13")
EANM_TICKETS = [("Speaker/Poster Package", 399), ("Delegate/Listener Package", 349), ("Student Fee (ID card required)", 199)]


def test_high1_eanm_2280_loses_paper_publication_and_certificate(monkeypatch, on):
    r = row(**EANM_ROW)
    stored = [dict(tier(lab, p, "USD", evidence_url=EANM_URL), id=30 + n, conference_id=2280)
              for n, (lab, p) in enumerate(EANM_TICKETS + EANM_2280_JUNK)]
    sb = install(monkeypatch, conferences=[r], pricing_tiers=stored, data_quarantine=[])
    page = (EANM_ROW["conference_name"] + "\n" + ABOUT + "\nRegistration\n" +
            "\n".join(f"{lab} ${p}" for lab, p in EANM_TICKETS + EANM_2280_JUNK))
    purge(2280, r, ctx(51, corpus=[E(EANM_URL, "own_page", "page", page)]))
    # FW8 owner rule 2026-12-09: the empty parse keeps every stored row (was: the six junk rows removed); the static rules
    # still name them for the one-off clean-up
    assert labels(sb) == sorted(lab for lab, _p in EANM_TICKETS + EANM_2280_JUNK) and removed(sb) == {}
    junk = {t["tier_label"]: dc.tier_static_reason(t, r, ctx(51)) for t in stored if t["tier_label"] in dict(EANM_2280_JUNK)}
    assert junk["Paper Publication"][0] == fee_rules.FEE_SIDE_CHARGE and junk["Certificate (Mandatory)"][0] == fee_rules.FEE_SIDE_CHARGE
    assert all(junk.values())


def test_high1_empty_parse_on_an_identifying_page_removes_an_unevidenced_stored_tier(monkeypatch, on):
    """FW8 owner rule 2026-12-09: the page names the event and shows no such price, but tonight's parse proposed nothing:
    the stored tier stays, flagged (was: removed as stored_tier_unevidenced)."""
    r = row(**ACEP_ROW)
    sb = install(monkeypatch, conferences=[r], data_quarantine=[],
                 pricing_tiers=[dict(tier("Coding Course ONLY · Member", 900, "USD", evidence_url=ACEP_URL), id=5,
                                     conference_id=4037)] + [dict(t, id=6 + n) for n, t in enumerate(_acep_stored()[:3])])
    purge(4037, r, ctx(59, corpus=[E(ACEP_URL, "own_page", "page", ACEP_PAGE)]))
    assert labels(sb) == sorted(["Coding Course ONLY · Member"] + [lab for lab, _p in ACEP_TICKETS]) and removed(sb) == {}


def test_high1_empty_parse_without_identification_or_on_a_partial_walk_runs_only_the_static_purge(monkeypatch, on):
    """When tonight's page does not identify the event (no own page), or the extractor said its walk was incomplete, a stored
    tier tonight's pages do not show is kept. FW8 owner rule 2026-12-09: the sponsor level is kept too (no nightly static
    purge; was: removed with fee_sponsor)."""
    r = row(**ACEP_ROW)
    stored = [dict(tier("Delegate", 600, "USD", evidence_url=ACEP_URL), id=1, conference_id=4037),
              dict(tier("Gold Level Price", 7500, "USD", evidence_url=ACEP_URL), id=2, conference_id=4037)]
    for corpus, kw in (([], {}), ([E(ACEP_URL, "own_page", "page", ACEP_PAGE)], {"partial_read": True})):
        if kw and "partial_read" not in _supported(database.replace_pricing_tiers, kw):
            pytest.fail("replace_pricing_tiers has no partial_read: an incomplete walk cannot keep the stored tiers")
        sb = install(monkeypatch, conferences=[r], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
        purge(4037, r, ctx(59, corpus=corpus), **kw)
        assert labels(sb) == ["Delegate", "Gold Level Price"] and removed(sb) == {}


def test_high1_scraper_tells_the_tier_write_whether_the_walk_was_complete(on):
    url = "https://btog.org/a"
    for walk_incomplete in (False, True):
        det = _detail(url, conference_name="BTOG", pricing_tiers=[], _walk_incomplete=walk_incomplete)
        w, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9), listing_hash="old"), detail=det)
        calls = w.of("replace_pricing_tiers")
        assert calls and calls[-1][2].get("purge_only") is True
        assert calls[-1][2].get("partial_read") is walk_incomplete


# ============================================================================================ MEDIUM-1 main content
VENUE = "Venue: Leeds Royal Infirmary, Leeds"
SITE_NAV = "<header class='site'><nav><a href='/'>Home</a><a href='/events'>Events</a></nav></header>"
SITE_FOOT = ("<footer>Society for Acute Medicine<br>Registered Office Address :<br>75, Bournemouth Road, Eastleigh, "
             "SO53 3AP</footer>")
LINKS6 = "".join(f"<a href='#{w}'>{w}</a> " for w in ("Register", "Programme", "Abstracts", "Venue", "Sponsors", "Contact"))


@pytest.mark.parametrize("body", [
    # WordPress "Event details" sidebar inside the article / main content
    f"<main><article><h1>AKI Course 2027</h1><p>{ABOUT}</p><aside><h3>Event details</h3><p>{VENUE}</p></aside></article></main>",
    f"<main><h1>AKI Course 2027</h1><p>{ABOUT}</p><aside class='event-meta'><p>{VENUE}</p></aside></main>",
    # an article footer
    f"<article><h1>AKI Course 2027</h1><p>{ABOUT}</p><footer class='entry-meta'><p>{VENUE}</p></footer></article>",
    # a link-rich event header inside the content
    f"<main><header class='event-header'><h1>AKI Course 2027</h1><p>{VENUE}</p><p>{LINKS6}</p></header><p>{ABOUT}</p></main>",
    # a link-rich event header carrying the event title, on a page without <main> / <article>
    f"<header class='event-header'><h1>AKI Course 2027</h1><p>{VENUE}</p><ul><li>{LINKS6}</li></ul></header><p>{ABOUT}</p>",
])
def test_medium1_event_venue_in_sidebar_footer_or_event_header_is_main_content(body):
    html = f"<html><body>{SITE_NAV}{body}{SITE_FOOT}</body></html>"
    main = evidence.main_text(html)
    assert "Leeds Royal Infirmary" in main and "Bournemouth Road" not in main and "Events" not in main.split("\n")
    page = own_html(URL, html)
    assert evidence.find("venue_name", "Leeds Royal Infirmary", [page]) is not None
    assert evidence.find("city", "Leeds", [page]) is not None
    assert evidence.find("city", "Eastleigh", [page], event_dates=["2027-03-10"]) is None


@pytest.mark.parametrize("chrome", [
    SITE_FOOT,                                                                                   # site footer
    "<aside class='widget'><p>Venue: Harrogate Convention Centre</p><p>Registered office: 1 Main Street</p></aside>",
    "<header><div class='menu'><ul>" + "".join(f"<li><a href='/{w}'>{w}</a></li>" for w in ("Home", "Venue Hire", "Contact"))
    + "</ul></div><p>Venue: Harrogate Convention Centre</p></header>",                          # site header: menu, no h1
    "<header><nav><a href='/'>Home</a></nav><p>Venue: Harrogate Convention Centre</p></header>",  # holds a <nav>
])
def test_medium1_site_chrome_outside_the_content_is_still_removed_both_ways(chrome):
    """Guard: H-1 - site footers, site sidebars and site headers never evidence a venue (both ways, except the menu-list site
    header without a <nav>: FW5 kept a header with fewer than 6 links, FW6 removes a site header holding a link list)."""
    html = f"<html><body>{chrome}<main><h1>AKI Course 2027</h1><p>{ABOUT}</p></main></body></html>"
    main = evidence.main_text(html)
    assert "Harrogate" not in main and "Bournemouth" not in main
    assert evidence.find("venue_name", "Harrogate Convention Centre", [own_html(URL, html)]) is None


def test_medium1_a_nav_inside_the_content_is_still_chrome_both_ways():
    html = (f"<html><body><main><header><nav><a href='/'>Home</a><a href='/x'>Venue: Harrogate</a></nav>"
            f"<h1>AKI Course 2027</h1></header><p>{ABOUT}</p></main></body></html>")
    assert "Harrogate" not in evidence.main_text(html)


# ============================================================================================ MEDIUM-3 copy dedupe
def _refused(conference_id=1, price=750):
    return database._qrow(ctx(14), 14, "pricing_tiers", fee_rules.FEE_SPONSOR, conference_id=conference_id,
                          new=tier("Industry (non-sponsor)", price))


def test_medium3_an_identical_refused_proposal_is_copied_once(monkeypatch, on):
    sb = install(monkeypatch, data_quarantine=[])
    Q.record(sb, [_refused()])
    Q.record(sb, [_refused()])                       # the next night: the extractor proposes the same refused tier
    Q.record(sb, [_refused(), _refused()])           # twice in one batch
    assert len(sb.tables["data_quarantine"]) == 1
    Q.record(sb, [_refused(price=760)])              # a different value is a new copy
    Q.record(sb, [_refused(conference_id=2)])        # another row too
    assert len(sb.tables["data_quarantine"]) == 3


def test_medium3_a_restored_copy_does_not_suppress_a_new_one(monkeypatch, on):
    """Guard (both ways): only un-restored copies count as already held."""
    sb = install(monkeypatch, data_quarantine=[])
    Q.record(sb, [_refused()])
    Q.mark_restored(sb, [sb.tables["data_quarantine"][0]["id"]])
    Q.record(sb, [_refused()])
    assert len(sb.tables["data_quarantine"]) == 2


def test_medium3_a_removed_stored_value_is_always_copied_both_ways(monkeypatch, on):
    """Guard (both ways): no copy -> no write. Copies of a STORED value (a tier row as stored, a conference value that
    changes) are inserted every time, identical or not."""
    sb = install(monkeypatch, data_quarantine=[])
    stored_tier = dict(tier("Delegate", 600), id=7, conference_id=1)
    for _ in range(2):
        Q.record(sb, [database._qrow(ctx(14), 14, "pricing_tiers", database.STORED_TIER_UNEVIDENCED, row_id=7,
                                     conference_id=1, old=stored_tier)])
        Q.record(sb, [database._qrow(ctx(14), 14, "conferences", "no_evidence", row_id=1, conference_id=1,
                                     field="city", old="Southampton", new={"proposed": "Southampton", "written": None})])
    assert len(sb.tables["data_quarantine"]) == 4


def test_medium3_nightly_rerun_of_the_same_refused_tiers_does_not_grow_the_copies(monkeypatch, on):
    r = row(**ACEP_ROW)
    sb = install(monkeypatch, conferences=[r], pricing_tiers=[], data_quarantine=[])
    page = E(ACEP_URL, "own_page", "page", ACEP_PAGE)
    proposals = [tier(lab, p, "USD", evidence_url=ACEP_URL) for lab, p in ACEP_4037_SPONSOR]
    database.replace_pricing_tiers(4037, copy.deepcopy(proposals), ctx=ctx(59, corpus=[page]), conf=r)
    first = len(sb.tables["data_quarantine"])
    assert first == len(ACEP_4037_SPONSOR)
    database.replace_pricing_tiers(4037, copy.deepcopy(proposals), ctx=ctx(59, corpus=[page]), conf=r)
    assert len(sb.tables["data_quarantine"]) == first


# ============================================================================================ LOW 1 logo-only h1
def test_low1_a_logo_only_h1_gives_its_alt_text():
    html = ("<html><body><main><h1><img src='/logo.svg' alt='EANM&#39;27 Congress Hamburg'></h1>"
            f"<p>{ABOUT}</p></main></body></html>")
    assert new_mod._main_h1(html) == "EANM'27 Congress Hamburg"
    html2 = f"<html><body><main><h1 title='ESMO Breast Cancer Annual Congress 2027'><svg></svg></h1></main></body></html>"
    assert new_mod._main_h1(html2) == "ESMO Breast Cancer Annual Congress 2027"


# ============================================================================================ LOW 2 linear time
def test_low2_place_evidence_on_a_megabyte_single_line_is_linear():
    line = "Delegates travel from Leeds and other cities. " * 24000                  # 1.1 MB, 24,000 matches, no label
    page = E(URL, "own_page", "page", line)
    t = time.monotonic()
    with within(8):
        assert evidence.find("city", "Leeds", [page], event_dates=["2027-03-10"], near=["Leeds General Infirmary"]) is None
        assert evidence.find("city", "Leeds", [E(URL, "own_page", "page", line.replace(". ", " and "))],
                             event_dates=["2027-03-10"]) is None
    assert time.monotonic() - t < 8


def test_low2_main_text_and_main_h1_on_a_megabyte_of_unclosed_headers_are_linear():
    html = "<html><body>" + "<header><a href='/x'>x</a> " * 40000 + "<main><h1>AKI Course 2027</h1></main></body></html>"
    with within(8):
        evidence.main_text(html)
        evidence.main_headings(html)
        assert new_mod._main_h1(html) == "AKI Course 2027"


def test_low2_sentence_bounds_are_unchanged_both_ways():
    text = "Dr. Smith will talk. The venue is the Old Swan, Harrogate. Rd. works ahead! Then lunch."
    ls, le = 0, len(text)
    s = text.index("Old Swan")
    assert text[slice(*evidence._sentence_bounds(text, ls, le, s, s + 8))].strip() == "The venue is the Old Swan, Harrogate"
    s = text.index("Smith")
    assert text[slice(*evidence._sentence_bounds(text, ls, le, s, s + 5))].strip() == "Dr. Smith will talk"


# ============================================================================================ LOW 3 twin sessions
def test_low3_am_and_pm_twins_keep_their_own_fees_whatever_the_uuid_order(monkeypatch, on):
    """On 6b51b52 the stored twins were paired in str(UUID) order: here the PM session's id sorts first, so its £650 moved
    onto the new AM session."""
    r = row(source_id=5, event_type="course", schedule_type="sessions")
    twin = {"course_id": 1, "start_date": "2027-02-09", "end_date": "2027-02-09", "city": "Harrogate", "venue_name": "Old Swan"}
    sessions = [dict(twin, id="f0000000-am", start_time="09:00:00", spots_left=4),
                dict(twin, id="00000000-pm", start_time="13:00:00", spots_left=4)]
    prov = {"evidence_url": URL, "evidence_identity": "own_page"}
    tiers = [{"id": 7, "conference_id": 1, "session_id": "f0000000-am", "tier_label": "Course fee", "price_gbp": 799,
              "currency": "GBP", **prov},
             {"id": 8, "conference_id": 1, "session_id": "00000000-pm", "tier_label": "Course fee", "price_gbp": 650,
              "currency": "GBP", **prov}]
    install(monkeypatch, conferences=[r], course_sessions=copy.deepcopy(sessions), pricing_tiers=copy.deepcopy(tiers),
            data_quarantine=[])
    base = {k: v for k, v in twin.items() if k != "course_id"}
    new = [dict(base, start_time="09:00", spots_left=2), dict(base, start_time="13:00", spots_left=1)]
    aligned, carried = database.replace_course_sessions(1, new, ctx=ctx(5, corpus=[]), conf=r)
    by_session = {t["session_id"]: t["price_gbp"] for t in carried}
    assert by_session == {aligned[0]["id"]: 799, aligned[1]["id"]: 650}


# ============================================================================================ LOW 4 EANM landed URL
def test_low4_eanm_cached_page_is_recorded_under_the_landed_url(monkeypatch):
    from extractors import eanm, http_fetch
    html = f"<html><body><h1>EANM</h1><p>{ABOUT}</p></body></html>"

    def fake_fetch(url, browser=None, **_k):
        http_fetch._attempt.update(final_url="https://www.eanm.org/", landed_url=None)
        return html
    monkeypatch.setattr(eanm, "fetch_html", fake_fetch)
    ex = eanm.EanmExtractor.__new__(eanm.EanmExtractor)
    ex._page("https://eanm27.eanm.org/registration")                 # first fetch: outside any capture
    with evidence.capture_pages() as pages:
        ex._page("https://eanm27.eanm.org/registration")             # cached: recorded again as evidence
    assert [p.url for p in pages] == ["https://www.eanm.org/"]


# ============================================================================================ LOW 5 truthful detail
def test_low5_unevidenced_tier_detail_says_why_when_the_page_does_not_identify_the_event(monkeypatch, on, caplog):
    """FW8 owner rule 2026-12-09: the stored tier is no longer removed on a page that does not identify the event; the
    truthful detail is now the flag's condition list (was: a 'no provenance' removal line for the stored tier)."""
    r = row()
    install(monkeypatch, conferences=[r], data_quarantine=[],
            pricing_tiers=[{"id": 7, "conference_id": 1, "tier_label": "Delegate", "price_gbp": 250, "currency": "GBP"}])
    with caplog.at_level(logging.INFO, logger="database"):
        # FW7 (NEW-H1): the own page WAS read tonight (a legacy tier is judged only then) but does not name the event
        other = E(URL, "own_page", "page", "Members' area\nPlease log in to see this content.\n" + ABOUT)
        database.replace_pricing_tiers(1, [tier("Delegate", 260)], ctx=ctx(corpus=[other]), conf=r)
    assert not [m for m in caplog.messages if "stored tier='Delegate'" in m]                 # nothing stored was removed
    (line,) = [m for m in caplog.messages if database.STORED_TIERS_KEPT_UNCONFIRMED in m]
    assert "event_not_identified" in line and "page_not_read" not in line


# ============================================================================================ contract version
def test_contract_version_bumped_for_fw6():
    assert dc.CONTRACT_VERSION != "2026-12-09.2"      # FW7 bumped it again (test_fw7_review_fixes.py pins the value)
