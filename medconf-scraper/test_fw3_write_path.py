"""Brief F fix wave 3: the blocking findings of the independent write-path review (V1a C1, C2, H1, H2, H3, M1, M2, M4, LOW)
and the two tier-quarantine findings of the security review (V1b S-M4, S-M5). Each test failed on HEAD ec6cc79 and passes
after the fix (MISSION_BOARD_DATA_ACCURACY.md, fix-wave-3 log entry). The reviewer's probes (scratchpad e2e/test_probe_e2e.py)
are turned into the C1 / C2b / H3 regressions below, through the real database.py and the in-memory FakeSB.

Fixtures: test_fixtures/brief_f_fw3/ (saved 2026-12-09 with the production default fetcher, no custom User-Agent, robots.txt
respected; scripts / attributes stripped, e-mail / phone redacted) + test_fixtures/esmo_io_2026_registration_payload_2026-12-08.html.
Nothing here touches the network or a real database.
"""
from __future__ import annotations

import copy
import datetime as dt
import re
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
from test_scraper_contract import World, FakeAgent, Ext, _stored, _live, iso, stamp
from tools import purge_quarantine as PQ
from tools import restore_quarantine as RQ

FX = Path(__file__).parent / "test_fixtures" / "brief_f_fw3"
TODAY = date(2026, 12, 9)
URL = "https://x.org/aki"
ABOUT = ("About this course: a two-day programme on acute kidney injury for trainees and consultants, covering recognition, "
         "assessment and management, with case discussions and small-group workshops led by the course faculty, "
         "simulation sessions on fluid balance and renal replacement therapy, and a closing panel on service design.")
CHALLENGE = "Just a moment...\nChecking if the site connection is secure\nEnable JavaScript and cookies to continue"


def fx(name):
    return (FX / name).read_text(encoding="utf-8")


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
    database.set_run_id("fw3")
    return sb


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "14,5,29,53,74,17,18,51,59")
    monkeypatch.delenv("QUARANTINE_DAYS", raising=False)
    monkeypatch.delenv("QUARANTINE_RUN_ID", raising=False)
    monkeypatch.delenv("FRESHNESS_MAX_SECONDS", raising=False)
    monkeypatch.delenv("AI_CALLS_PER_SOURCE", raising=False)
    monkeypatch.delenv("FRESHNESS_MAX_ROWS", raising=False)
    monkeypatch.setattr(new_mod, "_mismatch_ids", lambda sid: set())
    new_mod.SHAPES.clear()
    yield monkeypatch
    database.set_run_id("")


def row(**kw):
    b = {"id": 1, "source_id": 14, "conference_name": "AKI Course 2027", "event_type": "conference", "source_url": URL,
         "start_date": "2027-03-10", "end_date": "2027-03-11", "venue_name": "Hotel Bedruthan", "city": "Leeds",
         "abstract_deadline": "2027-01-10", "abstract_open": True, "cpd_points": 12, "archived": False, "is_on_demand": False}
    b.update(kw)
    return b


def ctx(sid=14, writer="scraper", corpus=(), **kw):
    return dc.ContractContext(sid, writer, today=TODAY, corpus=list(corpus), **kw)


def tier(label, price, cur="GBP", **kw):
    t = {"tier_label": label, "price_gbp": price, "currency": cur, "is_early_bird": False, "early_bird_deadline": None,
         "evidence_url": URL, "evidence_identity": "own_page"}
    t.update(kw)
    return t


# ============================================================================================ C1 degraded own page
@pytest.mark.parametrize("page", [
    CHALLENGE,                                                                    # Cloudflare interstitial (the probe)
    "We use cookies to improve your experience. " * 20 + "Accept all cookies\nManage preferences",   # cookie wall
    "Home\nAbout\nEvents\nContact\n" * 3,                                         # partial render: chrome only
])
def test_c1_degraded_page_never_nulls_unchanged_stored_values(monkeypatch, on, page):
    """Probe 1: on HEAD a challenge page as the own_page corpus nulled venue, city, abstract deadline and CPD."""
    sb = install(monkeypatch, conferences=[row()], pricing_tiers=[], data_quarantine=[])
    c = ctx(corpus=[E(URL, "own_page", "page", page)])
    database.update_conference(1, {"last_seen_at": "2026-12-09T02:00:00"}, ctx=c, existing=row())
    stored = sb.tables["conferences"][0]
    assert (stored["venue_name"], stored["city"], stored["abstract_deadline"], stored["cpd_points"]) == \
        ("Hotel Bedruthan", "Leeds", "2027-01-10", 12)
    assert not [q for q in sb.tables["data_quarantine"] if q["reason_code"] == dc.NO_EVIDENCE]


def test_c1_a_page_that_identifies_the_event_and_lacks_the_value_still_removes_it(monkeypatch, on):
    """OR-TA (owner rule 2026-12-10) supersedes C1's "positive absence nulls": a page that is clearly this event's and lacks
    the venue no longer removes the stored venue - it stays, flagged stored_value_kept_unconfirmed."""
    sb = install(monkeypatch, conferences=[row(cpd_points=None, abstract_deadline=None)], data_quarantine=[])
    page = f"AKI Course 2027\nDate: 10 and 11 March 2027\n{ABOUT}"
    database.update_conference(1, {"last_seen_at": "x"}, ctx=ctx(corpus=[E(URL, "own_page", "page", page)]),
                               existing=row(cpd_points=None, abstract_deadline=None))
    assert sb.tables["conferences"][0]["venue_name"] == "Hotel Bedruthan"
    assert database.contract_stats()[14][dc.STORED_VALUE_KEPT_UNCONFIRMED] >= 1


def test_c1_a_changed_value_on_a_degraded_page_keeps_the_stored_one(monkeypatch, on):
    """keep-old: a new unevidenced venue is refused, and the stored one stays although our read could not evidence it."""
    sb = install(monkeypatch, conferences=[row()], data_quarantine=[])
    database.update_conference(1, {"venue_name": "Hotel Elsewhere"}, ctx=ctx(corpus=[E(URL, "own_page", "page", CHALLENGE)]),
                               existing=row())
    assert sb.tables["conferences"][0]["venue_name"] == "Hotel Bedruthan"


def _page(body):
    return f"<html><head><title>BTOG Annual Conference</title></head><body>{body}</body></html>"


@pytest.mark.parametrize("html,outcome", [
    ("<html><head><title>Just a moment...</title></head><body>Checking your browser</body></html>", "blocked"),
    (_page("<h1>BTOG</h1><p>Loading</p>"), "failed"),                                         # thin page / JS shell
    (_page("<h1>RCR Global AI Conference</h1><p>" + "Radiology and artificial intelligence. " * 20 + "</p>"), "failed"),
])
def test_c1_scraper_treats_a_degraded_read_as_failed_or_blocked(on, html, outcome):
    """On HEAD such a read was written: update_conference + the tier delete/insert ran against a page that was not the event."""
    from test_scraper_contract import _one, _detail
    det = _detail("https://btog.org/a", pricing_tiers=[tier("Delegate", 600)], _page_html=html)
    w, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9), listing_hash="old"), detail=det)
    assert w.of("mark_detail_read") == [("mark_detail_read", (1628, outcome, None), {"seen": False})]
    for name in ("update_conference", "replace_pricing_tiers", "delete_pricing_tiers", "insert_pricing_tiers"):
        assert name not in w.names()


def test_c1_a_usable_captured_own_page_clears_a_poor_snapshot(on):
    """The browser snapshot is a JS shell but the extractor read the event's own URL itself (ESMO's rendered innerText,
    ACEP's fetch): that text is a usable read of the event, so the read is judged, not dropped."""
    from test_scraper_contract import _one, _detail
    url = "https://btog.org/a"
    good = "BTOG\nVenue: Hall, Leeds\n" + "BTOG annual meeting for thoracic oncology clinicians, nurses and scientists. " * 6
    det = _detail(url, _page_html=_page("<div id='app'></div>"),
                  _captured_pages=[evidence.CapturedPage(url, good, "")])
    w, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9), listing_hash="old"), detail=det)
    assert w.of("mark_detail_read")[-1][1][1] == "ok" and w.of("update_conference")
    corpus = w.of("update_conference")[0][2]["ctx"]["corpus"]
    assert (url, "own_page", "page") in [(u, i, k) for u, i, k, _t in corpus]


def test_c1_browser_challenge_counter_rising_during_the_read_blocks_it(on):
    from test_scraper_contract import _one, _detail

    def det(shell, agent):
        agent.browser.nav_challenged_count = getattr(agent.browser, "nav_challenged_count", 0) + 1   # a sub-page challenged
        return _detail(shell["booking_url"])
    w, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9), listing_hash="old"), detail=det)
    assert w.of("mark_detail_read")[0][1][1] == "blocked"
    assert "update_conference" not in w.names()


def test_c1_detail_hash_folds_the_evidence_verdict(on):
    """Same extracted payload, page now shows what it did not before: the hash changes and the row is re-judged. On HEAD
    the hash was the payload alone, so the second read was 'unchanged' and never re-judged."""
    from test_scraper_contract import _one, _detail
    url = "https://btog.org/a"
    filler = "<p>" + "BTOG annual meeting for thoracic oncology clinicians, nurses and scientists. " * 6 + "</p>"
    without = _detail(url, venue_name="EICC", city="Edinburgh", _page_html=_page(f"<h1>BTOG</h1>{filler}"))
    w1, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9)), detail=without)
    dh = w1.of("mark_detail_read")[-1][1][2]
    with_venue = _detail(url, venue_name="EICC", city="Edinburgh",
                         _page_html=_page(f"<h1>BTOG</h1><p>Venue: EICC, Edinburgh</p>{filler}"))
    w2, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9), detail_hash=dh), detail=with_venue)
    assert w2.of("mark_detail_read")[-1][1][2] != dh
    assert w2.of("update_conference")                         # written (re-judged), not the 'unchanged' fast path
    w3, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9), detail_hash=dh), detail=without)
    assert "update_conference" not in w3.names()             # nothing changed: still the quiet path


# ============================================================================================ C2 extractor-fetched pages
def test_c2_capture_hook_records_what_the_extractors_fetch(monkeypatch):
    """The shared fetchers and the extractor helpers hand every page they parse to evidence.capture_pages (final URL)."""
    from extractors import aacr, acep, http_fetch

    class Resp:
        def __init__(self, url, text):
            self.status_code, self.url, self.text = 200, url, text

    class Client:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url):
            final = url.replace("/registration/", "/registration/") if "aacr-annual" in url else \
                "https://www.aacr.org/meeting/other-meeting/registration/"
            return Resp(final, fx("aacr_am2027_registration.html"))
    monkeypatch.setattr(aacr.httpx, "Client", Client)
    monkeypatch.setattr(http_fetch, "_fetch_httpx", lambda url, headers, timeout: (200, fx("acep_accelerate_microsite.html")))
    monkeypatch.setattr(acep, "_CACHE", {})
    monkeypatch.setattr(acep, "_get_uncached", lambda u, t=25.0: (u, fx("acep_accelerate_hotel_location.html")))
    import robots_gate
    monkeypatch.setattr(robots_gate, "allowed", lambda u: True)
    monkeypatch.setattr(robots_gate, "pace", lambda u: None)
    with evidence.capture_pages() as pages:
        aacr._fetch("https://www.aacr.org/meeting/aacr-annual-meeting-2027/registration/")
        aacr._fetch("https://www.aacr.org/meeting/early-onset-cancers/registration/")           # redirected elsewhere
        http_fetch.fetch_html("https://www.acep.org/accelerate")
        acep._get("https://www.acep.org/accelerate/hotel--location")
        acep._get("https://www.acep.org/accelerate/hotel--location")                             # cached: same page, once
    assert [p.url for p in pages] == [
        "https://www.aacr.org/meeting/aacr-annual-meeting-2027/registration/",
        "https://www.aacr.org/meeting/other-meeting/registration/",
        "https://www.acep.org/accelerate",
        "https://www.acep.org/accelerate/hotel--location"]
    assert all(p.text and p.html for p in pages)
    evidence.record_page("https://x", "<p>outside a capture</p>")                                  # a no-op


def test_c2_llm_agent_forwards_the_captured_pages_only_for_contract_sources(monkeypatch):
    import llm_agent

    class Extr:
        DETAIL_NAVIGATION = False

        def extract_detail(self, page, shell, llm_call):
            evidence.record_page(shell["booking_url"] + "registration/", "<h1>Registration</h1><p>Delegate $500</p>")
            return {"conference_name": shell["title"]}
    agent = llm_agent.AgentLoop.__new__(llm_agent.AgentLoop)
    agent.extractor, agent.browser, agent.ai_budget = Extr(), SimpleNamespace(page=None), None
    shell = {"title": "AACR Annual Meeting 2027", "booking_url": "https://www.aacr.org/meeting/aacr-annual-meeting-2027/"}
    agent.contract = True
    got = agent.extract_detail_for_shell(dict(shell))
    assert [p.url for p in got["_captured_pages"]] == [shell["booking_url"] + "registration/"]
    agent.contract = False
    assert "_captured_pages" not in agent.extract_detail_for_shell(dict(shell))


AACR_ROW = {"conference_name": "AACR Annual Meeting 2027", "start_date": "2027-04-02", "end_date": "2027-04-07",
            "source_url": "https://www.aacr.org/meeting/aacr-annual-meeting-2027/"}


def _cap(url, name, kind="page", text=None):
    html = fx(name) if name else ""
    return evidence.CapturedPage(url, text if text is not None else evidence.text_from_html(html), html, kind)


def test_c2_aacr_registration_fees_and_key_dates_deadline_are_evidenced():
    """AACR fetches /registration/ and /key-dates/ itself: on HEAD neither entered the corpus, so all 66 fees and the
    2026-11-10 abstract deadline were refused (and the stored tiers deleted first)."""
    from extractors import aacr
    own = AACR_ROW["source_url"]
    caps = [_cap(own + "registration/", "aacr_am2027_registration.html"), _cap(own + "key-dates/", "aacr_am2027_key_dates.html"),
            evidence.CapturedPage("https://www.aacr.org/meeting/the-microbiome-viruses-and-cancer/registration/",
                                  "The Microbiome, Viruses, and Cancer\nRegistration\nMembers $950",
                                  "<h1>The Microbiome, Viruses, and Cancer</h1><h2>Registration</h2><p>Members $950</p>")]
    corpus = new_mod._evidence_corpus(fx("aacr_am2027_main.html"), own, own, [], [])
    corpus += new_mod._captured_corpus(caps, AACR_ROW, own_urls=[own], declared_urls=[])
    assert [(e.url, e.identity) for e in corpus] == [(own, "own_page"), (own + "registration/", "strong"),
                                                    (own + "key-dates/", "strong")]       # the other meeting's page is dropped
    c = ctx(18, corpus=corpus)
    tiers = [dict(t, evidence_url=own, evidence_identity="own_page")
             for t in aacr._parse_registration_tables(fx("aacr_am2027_registration.html"))]
    v = dc.check_tiers(tiers, AACR_ROW, c)
    # FW8-T2 (owner-approved update): this line used to pin a defect - the grid-label conflict of the old AACR parser (since
    # fixed: every price carries its own table's row / column / mode) - and it never looked at WHERE a kept fee was recorded.
    # The tiers above arrive pre-stamped with the event's own page (the llm_agent stamp V5 HIGH-1 named); the fees are not
    # on that page but on /registration/. Correct behaviour: all 66 fees kept, none refused, and every kept tier records
    # the page its evidence was FOUND on - the /registration/ sub-page - never the booking URL it was stamped with, so a
    # later run judges it against the page it really came from.
    assert len(tiers) == 66 and len(v.kept) == 66 and not v.rejected
    assert {(k["evidence_url"], k["evidence_identity"]) for k in v.kept} == {(own + "registration/", "strong")}
    first_table = tiers[:33]
    assert len({t["tier_label"] for t in first_table}) == 33
    assert len(dc.check_tiers(first_table, AACR_ROW, c).kept) == 33
    kd = aacr._parse_key_dates(fx("aacr_am2027_key_dates.html"))
    cv = dc.check_conference({"abstract_deadline": kd["abstract_deadline"]}, dict(AACR_ROW, id=952, source_id=18), c)
    assert cv.row.get("abstract_deadline") == "2026-11-10" and "abstract_deadline" in cv.evidence
    assert cv.evidence["abstract_deadline"]["url"] == own + "key-dates/"
    bare = dc.check_tiers(first_table, AACR_ROW, ctx(18, corpus=corpus[:1]))                # HEAD's corpus: own page only
    assert not bare.kept and {r[1] for r in bare.rejected} == {dc.FEE_NO_EVIDENCE}


def test_c2_esmo_registration_grid_is_evidenced():
    from extractors import esmo
    raw = (Path(__file__).parent / "test_fixtures" / "esmo_io_2026_registration_payload_2026-12-08.html").read_text()
    decoded = esmo._unescape_json_html(raw)
    tiers = esmo._pricing_from_registration_payload(decoded)
    own = "https://www.esmo.org/meeting-calendar/esmo-immuno-oncology-congress-2026"
    r = {"conference_name": "ESMO Immuno-Oncology Congress 2026", "start_date": "2026-12-09", "end_date": "2026-12-11",
         "source_url": own}
    caps = [evidence.CapturedPage(own + "/registration", esmo.registration_evidence_text(decoded), raw)]
    corpus = new_mod._captured_corpus(caps, r, own_urls=[own])
    assert [(e.url, e.identity) for e in corpus] == [(own + "/registration", "strong")]
    v = dc.check_tiers([dict(t, evidence_url=own, evidence_identity="own_page") for t in tiers], r, ctx(17, corpus=corpus))
    assert len(tiers) == 27 and len(v.kept) == 27, [x[1:] for x in v.rejected]


def test_c2_acep_microsite_venue_and_pricing_are_evidenced():
    """ACEP Accelerate: the event page names the microsite; the microsite (declared site), its hotel page and its pricing
    page carry the venue and the fees. On HEAD none was in the corpus."""
    from extractors import acep
    own = "https://www.acep.org/master-calendar/acep-accelerate"
    site = "https://www.acep.org/accelerate"
    r = {"conference_name": "ACEP Accelerate", "start_date": "2027-01-23", "end_date": "2027-01-25", "source_url": own}
    caps = [_cap(own, "acep_accelerate_event_page.html"), _cap(site, "acep_accelerate_microsite.html"),
            _cap(site + "/hotel--location", "acep_accelerate_hotel_location.html"),
            _cap(site + "/pricing/edda-pricing", "acep_accelerate_edda_pricing.html"),
            _cap("https://www.acep.org/lac", None, text="ACEP Leadership and Advocacy Conference " * 20)]
    corpus = new_mod._captured_corpus(caps, r, own_urls=[own], declared_urls=[site])
    assert [(e.url, e.identity) for e in corpus] == [(own, "own_page"), (site, "strong"), (site + "/hotel--location", "strong"),
                                                    (site + "/pricing/edda-pricing", "strong")]
    c = ctx(59, corpus=corpus)
    venue = acep._microsite_venue(acep._flatten(fx("acep_accelerate_hotel_location.html")))
    cv = dc.check_conference({"venue_name": venue}, dict(r, id=1, source_id=59, venue_name=None), c)
    assert cv.row["venue_name"] == "Disney's Coronado Springs Resort" and "venue_name" in cv.evidence
    tiers = [dict(t, evidence_url=site, evidence_identity="strong")
             for t in acep._parse_cr_tables(fx("acep_accelerate_edda_pricing.html"), "ED Directors Academy")]
    v = dc.check_tiers(tiers, r, c)
    assert len(tiers) == 13 and len(v.kept) == 13, [x[1:] for x in v.rejected]


def test_c2_eanm_congress_microsite_city_is_evidenced():
    own = "https://eanm.org/stec_event/eanm27-annual-congress/"
    site = "https://eanm27.eanm.org/"
    r = {"conference_name": "EANM'27 Annual Congress", "start_date": "2027-10-09", "end_date": "2027-10-13",
         "source_url": own}
    corpus = new_mod._captured_corpus([_cap(site, "eanm27_microsite.html")], r, own_urls=[own], declared_urls=[site])
    assert [(e.url, e.identity) for e in corpus] == [(site, "strong")]
    cv = dc.check_conference({"city": "Hamburg"}, dict(r, id=1, source_id=51, city=None), ctx(51, corpus=corpus))
    assert cv.row["city"] == "Hamburg" and cv.evidence["city"]["url"] == site
    # the same page is NOT evidence for another event (declared site that does not name it)
    other = dict(r, conference_name="ESMIT Onsite Course Nuclear Cardiology")
    assert new_mod._captured_corpus([_cap(site, "eanm27_microsite.html")], other, own_urls=[own], declared_urls=[site]) == []


# ============================================================================================ C2b tier write order
def test_c2b_refused_new_set_never_wipes_stored_tiers_and_restore_by_reason_is_a_noop(monkeypatch, on):
    """Probe 2: fees live on a sub-page the read did not have; on HEAD the stored tier was deleted first, then the new batch
    refused - the event went tier-less, and `restore --reason fee_no_evidence` restored nothing.
    FW5 (H-3): the stored tier (own provenance) stays while tonight's own page does NOT identify the event (here: no own page
    text at all); a page that identifies the event and lacks the price removes it (stored_tier_unevidenced), restorable."""
    t = {"id": 7, "conference_id": 1, "tier_label": "Delegate", "price_gbp": 250, "currency": "GBP", "is_early_bird": False,
         "early_bird_deadline": None, "evidence_url": URL, "evidence_identity": "own_page"}
    sb = install(monkeypatch, conferences=[row()], pricing_tiers=[dict(t)], data_quarantine=[])
    c = ctx(corpus=[E(URL + "/registration", "strong", "subpage", "AKI Course 2027 registration opens soon")])
    database.replace_pricing_tiers(1, [tier("Delegate", 250)], ctx=c, conf=row())
    assert [x["id"] for x in sb.tables["pricing_tiers"]] == [7]
    assert not [q for q in sb.tables["data_quarantine"] if q["old_value"]]                # nothing stored was removed
    rows = Q.fetch(sb, source_id=14, reason="fee_no_evidence")
    res = RQ.restore(database, sb, rows, apply=True)
    assert res["counts"] == {"noop": 1} and not any(q["restored_at"] for q in sb.tables["data_quarantine"])
    # FW8 owner rule 2026-12-09: the event's own page, identifying the event, without the price: the proposal is refused
    # for an evidence miss (the check is unsure), so the stored tier stays unchanged and is flagged (was: removed as
    # stored_tier_unevidenced and restored by that reason)
    c2 = ctx(corpus=[E(URL, "own_page", "page", f"AKI Course 2027\nAbout\nVenue: Hotel Bedruthan, Leeds\n{ABOUT}")])
    database.replace_pricing_tiers(1, [tier("Delegate", 250)], ctx=c2, conf=row())
    assert [x["id"] for x in sb.tables["pricing_tiers"]] == [7]
    assert not [q for q in sb.tables["data_quarantine"] if q["old_value"]]
    assert database.contract_stats()[14][database.STORED_TIERS_KEPT_UNCONFIRMED] == 2


def test_c2b_stored_tiers_failing_a_static_rule_are_removed_with_that_reason(monkeypatch, on):
    # FW5 (H-3): stored tiers carry their own provenance (the protected case: no own page tonight)
    prov = {"evidence_url": URL, "evidence_identity": "own_page"}
    stored = [{"id": 7, "conference_id": 1, "tier_label": "Delegate", "price_gbp": 250, "currency": "GBP", **prov},
              {"id": 8, "conference_id": 1, "tier_label": "Hotel room per night", "price_gbp": 120, "currency": "GBP", **prov}]
    sb = install(monkeypatch, conferences=[row()], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
    database.replace_pricing_tiers(1, [], ctx=ctx(corpus=[]), conf=row())
    # FW8 owner rule 2026-12-09: no nightly static purge on an empty read - the hotel row stays for the one-off clean-up
    # (was: removed with fee_hotel); the static rule still names it
    assert [x["id"] for x in sb.tables["pricing_tiers"]] == [7, 8]
    assert not [q for q in sb.tables["data_quarantine"] if q["old_value"]]
    assert dc.tier_static_reason(stored[1], row(), ctx())[0] == fee_rules.FEE_HOTEL


def test_c2b_identical_re_read_writes_and_copies_nothing(monkeypatch, on):
    page = f"AKI Course 2027\nRegistration fees\nDelegate: £250\n{ABOUT}"
    sb = install(monkeypatch, conferences=[row()], data_quarantine=[], pricing_tiers=[])
    c = ctx(corpus=[E(URL, "own_page", "page", page)])
    database.replace_pricing_tiers(1, [tier("Delegate", 250)], ctx=c, conf=row())
    first = copy.deepcopy(sb.tables["pricing_tiers"])
    n_log = len(sb.writes("pricing_tiers"))
    database.replace_pricing_tiers(1, [tier("Delegate", 250)], ctx=c, conf=row())
    assert sb.tables["pricing_tiers"] == first and len(sb.writes("pricing_tiers")) == n_log
    assert sb.tables["data_quarantine"] == []


def test_c2b_a_kept_set_replaces_stored_but_keeps_what_the_read_only_failed_to_evidence(monkeypatch, on):
    stored = [{"id": 7, "conference_id": 1, "tier_label": "Delegate", "price_gbp": 250, "currency": "GBP"},
              {"id": 8, "conference_id": 1, "tier_label": "Trainee", "price_gbp": 150, "currency": "GBP"},
              {"id": 9, "conference_id": 1, "tier_label": "Old rate", "price_gbp": 99, "currency": "GBP"}]
    sb = install(monkeypatch, conferences=[row()], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
    page = f"AKI Course 2027\nRegistration fees\nDelegate: £275\n{ABOUT}"             # trainee price not on tonight's read
    database.replace_pricing_tiers(1, [tier("Delegate", 275), tier("Trainee", 150)], ctx=ctx(corpus=[E(URL, "own_page", "page", page)]),
                                   conf=row())
    got = sorted((x["tier_label"], x["price_gbp"]) for x in sb.tables["pricing_tiers"])
    # FW8 owner rule 2026-12-09: the trainee proposal is refused for an evidence miss (the check is unsure), so the stored
    # set stays UNCHANGED and the new Delegate rate waits for a complete read (was: [("Delegate", 275)], 7 / 9
    # replaced_by_contract, 8 stored_tier_unevidenced)
    assert got == [("Delegate", 250), ("Old rate", 99), ("Trainee", 150)]
    assert not [q for q in sb.tables["data_quarantine"] if q["old_value"]]
    # the same stored trainee tier with its own provenance, on a read whose own page does not identify the event, stays
    stored[1].update(evidence_url=URL, evidence_identity="own_page")
    sb = install(monkeypatch, conferences=[row()], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
    sub = E(URL + "/fees", "strong", "subpage", "Registration fees\nDelegate: £275")
    database.replace_pricing_tiers(1, [tier("Delegate", 275), tier("Trainee", 150)], ctx=ctx(corpus=[sub]), conf=row())
    # FW8: own page not read tonight -> not a complete read: the stored set stays unchanged (was: Delegate 275 + Trainee 150)
    assert sorted((x["tier_label"], x["price_gbp"]) for x in sb.tables["pricing_tiers"]) == \
        [("Delegate", 250), ("Old rate", 99), ("Trainee", 150)]


def test_c2b_m1_field_policy_wipe_round_trips_by_reason(monkeypatch, on):
    """Resus FIELD_POLICY: stored tiers go with the reason that removed them (fee_policy), so `restore --reason fee_policy`
    finds and restores exactly them; a second restore is a no-op and nothing is stamped for it."""
    stored = [{"id": 7, "conference_id": 1, "tier_label": "Candidate fee", "price_gbp": 31.57, "currency": "GBP"},
              {"id": 8, "conference_id": 1, "tier_label": "Course fee", "price_gbp": 600, "currency": "GBP"}]
    r = row(source_id=29)
    sb = install(monkeypatch, conferences=[r], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
    c = ctx(29, corpus=[], field_policy={"pricing": "centre_set_no_candidate_fee"})
    database.replace_pricing_tiers(1, [tier("Course fee", 600)], ctx=c, conf=r)
    # FW8 owner rule 2026-12-09: the new proposal is refused by the policy (copied fee_policy, not saved), but the nightly
    # path never removes stored tiers on a read with nothing kept - they stay for the one-off clean-up, which removes
    # them by the policy's reason (was: both removed fee_policy and restored by that reason)
    assert sorted(x["tier_label"] for x in sb.tables["pricing_tiers"]) == ["Candidate fee", "Course fee"]
    assert not [q for q in sb.tables["data_quarantine"] if q["old_value"]]
    assert {q["reason_code"] for q in sb.tables["data_quarantine"]} == {dc.FEE_POLICY}
    res = RQ.restore(database, sb, Q.fetch(sb, source_id=29, reason=dc.FEE_POLICY), apply=True)
    assert res["counts"] == {"noop": 1}                                 # the refused proposal itself has nothing to restore


def test_c2b_tiers_of_replaced_sessions_are_carried_not_lost(monkeypatch, on):
    """pricing_tiers.session_id cascades on delete: a changed schedule used to take the session fees with it, uncopied."""
    r = row(source_id=5, event_type="course", schedule_type="sessions")
    sessions = [{"id": "s1", "course_id": 1, "start_date": "2027-02-09", "end_date": "2027-02-10", "city": "Harrogate"},
                {"id": "s2", "course_id": 1, "start_date": "2027-06-07", "end_date": "2027-06-08", "city": "Eastbourne"}]
    prov = {"evidence_url": URL, "evidence_identity": "own_page"}      # FW5 (H-3): protected stored tiers carry provenance
    stored_tiers = [{"id": 7, "conference_id": 1, "session_id": "s1", "tier_label": "Course fee", "price_gbp": 799, "currency": "GBP",
                     **prov},
                    {"id": 8, "conference_id": 1, "session_id": "s2", "tier_label": "Course fee", "price_gbp": 760, "currency": "GBP",
                     **prov}]
    sb = install(monkeypatch, conferences=[r], course_sessions=copy.deepcopy(sessions), pricing_tiers=copy.deepcopy(stored_tiers),
                 data_quarantine=[])
    c = ctx(5, corpus=[])
    new = [{"start_date": "2027-02-09", "end_date": "2027-02-10", "city": "Harrogate"},
           {"start_date": "2027-06-07", "end_date": "2027-06-08", "city": "Eastbourne"},
           {"start_date": "2027-09-01", "end_date": "2027-09-02", "city": "Leeds"}]
    real_delete = database.supabase.table

    def cascade(name):                                      # the FK: deleting a session deletes its tiers
        q = real_delete(name)
        if name == "course_sessions":
            orig = q.execute

            def ex():
                res = orig()
                if q.op == "delete":
                    gone = {s["id"] for s in res.data}
                    sb.tables["pricing_tiers"] = [t for t in sb.tables["pricing_tiers"] if t.get("session_id") not in gone]
                return res
            q.execute = ex
        return q
    monkeypatch.setattr(database.supabase, "table", cascade)
    aligned, carried = database.replace_course_sessions(1, new, ctx=c, conf=r)
    assert [a["start_date"] for a in aligned] == ["2027-02-09", "2027-06-07", "2027-09-01"]
    assert sorted(t["price_gbp"] for t in carried) == [760, 799]
    database.replace_pricing_tiers(1, [tier("Course fee", 799, session_id=aligned[0]["id"])], ctx=c, conf=r, carried=carried)
    got = sorted((t["price_gbp"], t["session_id"]) for t in sb.tables["pricing_tiers"])
    assert got == [(760, aligned[1]["id"]), (799, aligned[0]["id"])]
    assert {q["reason_code"] for q in sb.tables["data_quarantine"] if q["table_name"] == "pricing_tiers" and q["old_value"]} \
        == {"session_replaced"}


def test_c2b_identical_schedule_writes_nothing(monkeypatch, on):
    r = row(source_id=5, event_type="course", schedule_type="sessions")
    s = [{"start_date": "2027-02-09", "end_date": "2027-02-10", "city": "Harrogate"}]
    sb = install(monkeypatch, conferences=[r], course_sessions=[], data_quarantine=[])
    c = ctx(5, corpus=[])
    first, _ = database.replace_course_sessions(1, s, ctx=c, conf=r)
    n = len(sb.writes("course_sessions"))
    again, carried = database.replace_course_sessions(1, s, ctx=c, conf=r)
    assert again[0]["id"] == first[0]["id"] and carried == [] and len(sb.writes("course_sessions")) == n
    assert sb.tables["data_quarantine"] == []


# ============================================================================================ H1 fee sections
def test_h1_sam_4295_cost_line_is_a_fee():
    page = evidence.text_from_html(fx("sam_4295_page.html"))
    html = fx("sam_4295_page.html")
    r = {"conference_name": "FAMUS & FUSIC Heart Courses, 10 & 11 March 2027, Middlesbrough", "start_date": "2027-03-10",
         "end_date": "2027-03-11"}
    for heads in (evidence.main_headings(html), ()):
        v = dc.check_tiers([tier("Cost · per course", 200)], r, ctx(74, corpus=[E(URL, "own_page", "page", page, heads)]))
        assert [k["price_gbp"] for k in v.kept] == [200.0], v.rejected            # HEAD: fee_not_ticket_section 'Membership'


def test_h1_rcseng_528_free_course_fee_is_kept():
    html = fx("rcseng_528_page.html")
    r = {"conference_name": "Professional Passport: Mentoring Skills Fundamentals Part 1", "start_date": "2027-01-01",
         "end_date": "2027-06-30", "event_type": "course"}
    v = dc.check_tiers([tier("Course fee", 0.0)], r,
                       ctx(5, corpus=[E(URL, "own_page", "page", evidence.text_from_html(html), evidence.main_headings(html))]))
    assert [k["price_gbp"] for k in v.kept] == [0.0], v.rejected                   # HEAD: under heading 'Media Centre'


NAV_PAGE = ("Home\nMembership\nAwards\nPress\nTravel grants\nContact\n"
            "Annual Scientific Meeting 2027\n" + ABOUT + "\nRegistration fees\nMember: £300\nNon-member: £400\n")


def test_h1_a_menu_run_is_not_a_section_heading():
    r = {"conference_name": "Annual Scientific Meeting 2027", "start_date": "2027-05-01", "end_date": "2027-05-02"}
    v = dc.check_tiers([tier("Member", 300), tier("Non-member", 400)], r, ctx(corpus=[E(URL, "own_page", "page", NAV_PAGE)]))
    assert len(v.kept) == 2
    no_heading = NAV_PAGE.replace("Registration fees\n", "")
    v = dc.check_tiers([tier("Member", 300)], r, ctx(corpus=[E(URL, "own_page", "page", no_heading)]))
    assert len(v.kept) == 1, v.rejected                                            # HEAD: under heading 'Travel grants'
    assert fee_rules.section_of(no_heading, no_heading.index("£300")) == (None, None)
    assert fee_rules.section_of("Hotels\nRooms from\nDouble: £150", 25)[0] == "other"      # a real non-fee heading still counts
    # with the page's real headings known, only those lines are sections
    assert fee_rules.section_of(NAV_PAGE, NAV_PAGE.index("£300"), headings=("annual scientific meeting 2027",))[0] is None
    assert fee_rules.section_of(NAV_PAGE, NAV_PAGE.index("£300"), headings=("registration fees",))[0] == "fee"


def test_h1_the_sweep_takes_a_cost_line_under_a_nav_heading():
    text = "Membership\nPress\nAbout this event\nVenue: Leeds\nCost: £200 per course\n"
    kept, rejected = fee_rules.scan_ticket_amounts(text, conf={"conference_name": "X", "start_date": "2027-01-01"})
    assert [t["price_gbp"] for t in kept] == [200.0], rejected


# ============================================================================================ H2 sessions
def test_h2_session_tiers_sharing_a_label_never_conflict():
    """RCSEng 501 / 502: 'Course fee' £799 (Harrogate) and £760 (Eastbourne). On HEAD the pair was a GRID_LABEL_CONFLICT and
    every fee of the course was refused (27 trial rows)."""
    a = tier("Course fee", 799, session_id="21c6efbe")
    b = tier("Course fee", 760, session_id="68c1e645")
    assert fee_rules.check_grid([a, b]) == []
    assert fee_rules.check_grid([dict(a, _session_idx=1, session_id=None), dict(b, _session_idx=2, session_id=None)]) == []
    clash = fee_rules.check_grid([a, dict(b, session_id="21c6efbe")])
    assert {x[1] for x in clash} == {fee_rules.GRID_LABEL_CONFLICT}                # same session, two prices: still refused
    page = ("Advanced Trauma Life Support (ATLS) Instructor course 11E\n" + ABOUT +
            "\nHarrogate 9-10 Feb 2027\nCourse fee £799.00\nEastbourne 7-8 Jun 2027\nCourse fee £760.00\n")
    r = {"conference_name": "Advanced Trauma Life Support (ATLS) Instructor course 11E", "event_type": "course",
         "start_date": "2026-12-17", "end_date": "2027-06-29"}
    v = dc.check_tiers([a, b], r, ctx(5, corpus=[E(URL, "own_page", "page", page)]))
    assert sorted(k["price_gbp"] for k in v.kept) == [760, 799], v.rejected


# ============================================================================================ H3 flagged fields
def test_h3_an_ordinary_replacement_is_not_a_flag_so_the_remediator_cannot_revert_it(monkeypatch, on):
    """A specialty v2 relabel writes a 'replaced' copy. On HEAD that copy made specialty 'flagged' and the remediator could
    write it back."""
    r = row(specialty="General Practice")
    sb = install(monkeypatch, conferences=[r], data_quarantine=[])
    database.update_conference(1, {"specialty": "Oncology"}, ctx=ctx(corpus=[]), existing=r)
    # RD2 rule A (owner 2026-12-11): specialty is fill-only - the relabel is a refused proposal (the stored value stays); its
    # copy is still no flag, so the remediator cannot write the field either
    assert {(q["field"], q["reason_code"]) for q in sb.tables["data_quarantine"]} == {("specialty", "specialty_fill_only")}
    assert database.flagged_fields(1) == set()
    now = dict(sb.tables["conferences"][0])
    assert not database.remediator_patch(1, "specialty", "Oncology", "General Practice", ctx(writer="remediator"), existing=now)
    assert sb.tables["conferences"][0]["specialty"] == "General Practice"


def test_h3_remediator_patch_records_only_its_own_field(monkeypatch, on):
    """Probe 3: the remediator filled cpd_points; on HEAD the verdict's unrelated NO_EVIDENCE on venue_name was quarantined and
    then counted as 'flagged', licensing the remediator to overwrite a venue it never judged."""
    r = row(cpd_points=None)
    sb = install(monkeypatch, conferences=[r], pricing_tiers=[], data_quarantine=[])
    page = "AKI Course 2027\nThis meeting is approved for 12 CPD credits.\n" + ABOUT
    c = dc.ContractContext(14, "remediator", today=TODAY, corpus=[E(URL, "own_page", "page", page)])
    assert database.remediator_patch(1, "cpd_points", 12, None, c, existing=r)
    assert {q["field"] for q in sb.tables["data_quarantine"]} <= {"cpd_points"}
    assert sb.tables["conferences"][0]["venue_name"] == "Hotel Bedruthan"
    assert database.flagged_fields(1) == set()


def test_h3_a_contract_removal_by_the_scraper_is_flagged(monkeypatch, on):
    page = f"AKI Course 2027\n{ABOUT}"
    sb = install(monkeypatch, conferences=[row()], data_quarantine=[])
    database.update_conference(1, {"last_seen_at": "x"}, ctx=ctx(corpus=[E(URL, "own_page", "page", page)]), existing=row())
    # OR-TA: the stored venue the page lacks is no longer removed; it is kept and its flag persisted (contract_flags)
    assert sb.tables["conferences"][0]["venue_name"] == "Hotel Bedruthan"
    assert {(f["conference_id"], f["field"]) for f in sb.tables["contract_flags"]} >= {(1, "venue_name")}


# ============================================================================================ M1 restore
def test_m1_restore_never_mixes_two_generations_of_tiers(monkeypatch, on):
    sb = install(monkeypatch, conferences=[row()], pricing_tiers=[], data_quarantine=[])
    mk = lambda run, tid, label: Q.make_row(run_id=run, source_id=14, table_name="pricing_tiers",   # noqa: E731
                                            reason_code="replaced_by_contract", writer="scraper", row_id=tid,
                                            conference_id=1, old_value={"id": tid, "tier_label": label, "price_gbp": 1,
                                                                        "currency": "GBP"})
    Q.record(sb, [mk("night-1", 1, "Old A"), mk("night-1", 2, "Old B"), mk("night-2", 3, "New A")])
    res = RQ.restore(database, sb, Q.fetch(sb, source_id=14), apply=True)
    assert res["counts"] == {"skipped_older_generation": 2, "restored": 1}
    assert [t["tier_label"] for t in sb.tables["pricing_tiers"]] == ["New A"]
    assert [q["restored_at"] is not None for q in sb.tables["data_quarantine"]] == [False, False, True]


# ============================================================================================ M4 deny-list
@pytest.mark.parametrize("label,ok", [
    ("Early booking fee", True), ("Late booking fee", True), ("Standard booking fee", True), ("Super early-bird booking fee", True),
    ("Delegate (meals included)", True), ("Full delegate rate with dinner", True), ("Full delegate rate with lunch", True),
    ("Delegate with lunch and dinner", True),
    ("Booking fee", False), ("Non-sponsors industry rate", True), ("Industry (non-sponsor)", True), ("Gala dinner", False),
    ("Conference dinner ticket", False), ("Accompanying person with dinner", False),
])
def test_m4_ticket_labels(label, ok):
    assert fee_rules.label_verdict(label)[0] is ok, fee_rules.label_verdict(label)


# ============================================================================================ S-M4 / S-M5
def _tiers_conf(monkeypatch):
    stored = [{"id": 7, "conference_id": 1, "tier_label": "Registration", "price_gbp": 0, "currency": "GBP"}]
    return install(monkeypatch, conferences=[row()], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])


def test_s_m4_rpc_error_after_a_committed_replace_keeps_the_copies(monkeypatch, on):
    sb = _tiers_conf(monkeypatch)

    def committed_then_lost(args):
        sb.tables["pricing_tiers"] = [dict(t, id=100 + i, conference_id=1) for i, t in enumerate(args["p_tiers"])]
        raise TimeoutError("read timed out")
    sb.rpcs[database.REPLACE_TIERS_RPC] = committed_then_lost
    page = f"AKI Course 2027\nRegistration fees\nDelegate: £250\n{ABOUT}"
    c = dc.ContractContext(14, "remediator", today=TODAY, corpus=[E(URL, "own_page", "page", page)])
    assert database.remediator_replace_tiers(1, [tier("Delegate", 250)], c, row()) == 0
    (cp,) = [q for q in sb.tables["data_quarantine"] if q["old_value"]]
    assert cp["row_id"] == "7"                       # HEAD discarded it: the replaced tier was gone with no copy left


def test_s_m4_rpc_error_with_nothing_changed_and_a_clean_zero_drop_the_copies(monkeypatch, on):
    sb = _tiers_conf(monkeypatch)
    page = f"AKI Course 2027\nRegistration fees\nDelegate: £250\n{ABOUT}"
    c = dc.ContractContext(14, "remediator", today=TODAY, corpus=[E(URL, "own_page", "page", page)])

    def boom(args):
        raise TimeoutError("refused before commit")
    sb.rpcs[database.REPLACE_TIERS_RPC] = boom
    assert database.remediator_replace_tiers(1, [tier("Delegate", 250)], c, row()) == 0
    assert not [q for q in sb.tables["data_quarantine"] if q["old_value"]]
    sb.rpcs[database.REPLACE_TIERS_RPC] = lambda args: 0
    assert database.remediator_replace_tiers(1, [tier("Delegate", 250)], c, row()) == 0
    assert not [q for q in sb.tables["data_quarantine"] if q["old_value"]]


def test_s_m5_copy_then_delete_removes_only_the_copied_tiers(monkeypatch, on):
    sb = install(monkeypatch, conferences=[row()], data_quarantine=[],
                 pricing_tiers=[{"id": 7, "conference_id": 1, "tier_label": "Delegate", "price_gbp": 250, "currency": "GBP"}])
    real = Q.record

    def record_then_race(client, rows):
        ids = real(client, rows)
        sb.tables["pricing_tiers"].append({"id": 50, "conference_id": 1, "tier_label": "Late", "price_gbp": 300,
                                           "currency": "GBP"})                      # another writer, between copy and delete
        return ids
    monkeypatch.setattr(Q, "record", record_then_race)
    database.delete_pricing_tiers(1, ctx=ctx(), reason="replaced")
    assert [t["id"] for t in sb.tables["pricing_tiers"]] == [50]                    # HEAD deleted it, uncopied


# ============================================================================================ LOW
def test_low_b_title_year_never_nulls_a_stored_date_and_skips_webinars(monkeypatch, on):
    r = row(id=2364, source_id=53, conference_name="Advance HE surveys 2027 – December webinar", event_type="workshop",
            start_date="2026-12-15", end_date="2026-12-15", venue_name=None, city=None, abstract_deadline=None, cpd_points=None)
    v = dc.check_conference({"start_date": "2026-12-15", "end_date": "2026-12-15"}, r, ctx(53))
    assert dc.DATE_TITLE_YEAR_MISMATCH not in v.codes() and v.row.get("start_date", "2026-12-15") == "2026-12-15"
    conf = row(conference_name="ESOC 2027", start_date="2026-05-01", end_date="2026-05-02")
    v = dc.check_conference({}, conf, ctx())                                         # stored mismatch: kept as it is
    assert "start_date" not in v.row and dc.DATE_TITLE_YEAR_MISMATCH not in v.codes()
    v = dc.check_conference({"start_date": "2026-06-01", "end_date": "2026-06-02"}, conf, ctx())
    assert "start_date" not in v.row and "end_date" not in v.row                      # a new mismatching date: refused
    assert ("start_date", dc.DATE_TITLE_YEAR_MISMATCH) in {(x.field, x.reason_code) for x in v.rejections}


def test_low_c_tool_context_carries_the_sources_field_policy():
    from extractors.resus import ResusExtractor
    assert database.tool_context("x", 29).field_policy == dict(ResusExtractor.FIELD_POLICY)
    assert database.tool_context("x", 14).field_policy == {}
    assert database.tool_context("x", 29, field_policy={}).field_policy == {}


def test_low_e_a_deferred_read_keeps_its_age(monkeypatch, on):
    sb = install(monkeypatch, conferences=[row(last_detail_at="2026-11-01T00:00:00", detail_hash="h0")])
    monkeypatch.setattr(database, "_DETAIL_COLUMNS", {"conferences": True})
    database.mark_detail_read(1, "ok", "h1", seen=True, fresh=False)
    stored = sb.tables["conferences"][0]
    assert stored["last_detail_at"] == "2026-11-01T00:00:00" and stored["detail_hash"] == "h0"
    assert stored["last_detail_outcome"] == "ok" and stored["last_seen_at"]
    database.mark_detail_read(1, "ok", "h1", seen=True)
    assert sb.tables["conferences"][0]["detail_hash"] == "h1"


def test_low_f_quarantine_retention(monkeypatch):
    monkeypatch.delenv("QUARANTINE_DAYS", raising=False)
    now = dt.datetime.now(dt.timezone.utc)

    def days(run):
        r = Q.make_row(run_id=run, source_id=1, table_name="conferences", reason_code="x", writer="scraper")
        return (dt.datetime.fromisoformat(r["expires_at"]) - now).days
    assert days("scraper-20261209") in (29, 30) and days("trial-20261210") in (89, 90)
    monkeypatch.setenv("QUARANTINE_DAYS", "45")
    assert days("trial-20261210") in (44, 45)
    sb = FakeSB({"data_quarantine": [
        {"id": 1, "expires_at": (now + dt.timedelta(days=50)).isoformat(), "restored_at": (now - dt.timedelta(days=40)).isoformat()},
        {"id": 2, "expires_at": (now - dt.timedelta(days=1)).isoformat(), "restored_at": None}]})
    res = PQ.purge(sb, apply=True, now=now)
    assert res["selected"] == 1 and [r["id"] for r in sb.tables["data_quarantine"]] == [1]   # a restored copy waits for expiry


def test_low_f_trial_run_id_from_the_environment(monkeypatch):
    database.set_run_id("")
    monkeypatch.setenv("QUARANTINE_RUN_ID", "trial-20261210")
    assert database.current_run_id() == "trial-20261210"
    monkeypatch.delenv("QUARANTINE_RUN_ID")
    assert re.fullmatch(r"\w+-\d{8}", database.current_run_id())
