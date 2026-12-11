"""Wave RD2 rule D (owner decision 2026-12-11, recheck report items W4 / W5): notice words and fragments are never venues or
cities. A value that is ONLY a notice ("RECORDING ONLY", "Recording", "On demand", "TBC", "TBA", "To be confirmed", "To be
announced", "Cancelled", "Postponed", "Sold out", "Fully booked"; case / punctuation tolerant) or a single lower-case word
("royal") is refused as a NEW value. Real failures: BCS #3767 venue "Royal College of Physicians" replaced by "royal"; APM #2774
venue filled with "RECORDING ONLY".

Level 2 boundary: a value that still names something once the notice phrases, place labels ("Venue:", "Location -") and
fillers are taken out is NOT notice-only - "Central London - to be confirmed" and "London (TBC)" are judged like any other
place (evidence rules), not by rule D.

A STORED notice value is removed only by the owner's clean-up step (tools/cleanup_stored_junk.py --apply): the contract
records that removal under `location_notice_value`. Fake database only.
"""
from __future__ import annotations

import copy
from datetime import date

import pytest

import data_contract as dc
import database
import location
import quarantine as Q
from evidence import EvidenceText as E
from test_database_fake import FakeSB
from tools import cleanup_stored_junk as C

TODAY = date(2026, 12, 11)
URL = "https://www.britishcardiovascularsociety.org/events/cvd-prevention-course"
PAGE = ("CVD Prevention Course\nDate: 4 March 2027\nVenue: Royal College of Physicians, 11 St Andrews Place, London\n"
        "A one-day course on cardiovascular disease prevention for cardiologists and GPs.")
NOTICES = ["RECORDING ONLY", "Recording", "On demand", "TBC", "TBA", "To be confirmed", "To be announced", "Cancelled",
           "Postponed", "Sold out", "Fully booked", "tbc.", "Venue: TBC", "Location to be confirmed", "(Sold-out)"]


def ctx(sid=155, corpus=(), writer="scraper"):
    return dc.ContractContext(sid, writer, today=TODAY, corpus=list(corpus))


def bcs(**kw):
    b = {"id": 3767, "source_id": 155, "conference_name": "CVD Prevention Course", "source_url": URL, "event_type": "course",
         "start_date": "2027-03-04", "end_date": "2027-03-04", "venue_name": "Royal College of Physicians", "city": "London",
         "event_format": "in_person", "archived": False}
    b.update(kw)
    return b


def codes(v):
    return {(r.field, r.reason_code) for r in v.rejections}


def test_notice_values_and_the_boundary():
    for v in NOTICES:
        assert location.is_notice_value(v), v
    assert location.is_notice_value("royal")
    for v in ("Central London - to be confirmed", "London (TBC)", "Venue TBC, Manchester", "Royal College of Physicians",
              "Recording Studio 3, BBC Broadcasting House", "ExCeL", "Leeds", "Wellcome Collection"):
        assert not location.is_notice_value(v), v


def test_red_bcs_3767_royal_never_replaces_the_stored_venue():
    """red on e778b6b: the recheck wrote venue 'royal' over 'Royal College of Physicians' (the word is on the page)."""
    v = dc.check_conference({"venue_name": "royal"}, bcs(), ctx(corpus=[E(URL, "own_page", "page", PAGE)]))
    assert "venue_name" not in v.row and ("venue_name", dc.LOCATION_NOTICE_VALUE) in codes(v)


def test_red_apm_2774_recording_only_never_fills_a_venue():
    """red on e778b6b: APM #2774's empty venue was filled with 'RECORDING ONLY'."""
    page = E("https://apmonline.org/x", "own_page", "page", "Stuck for ideas?\nVenue: RECORDING ONLY\nDate: 14 January 2027")
    old = bcs(id=2774, source_id=68, venue_name=None, city=None, event_format=None, conference_name="Stuck for ideas?",
              source_url="https://apmonline.org/x", start_date="2027-01-14", end_date="2027-01-14")
    for val in NOTICES:
        v = dc.check_conference({"venue_name": val}, dict(old), ctx(68, [page]))
        assert v.row.get("venue_name") in (None,) and ("venue_name", dc.LOCATION_NOTICE_VALUE) in codes(v), val
        v = dc.check_conference({"city": val}, dict(old), ctx(68, [page]))
        assert not v.row.get("city"), val


def test_guard_a_place_with_a_caveat_is_not_rule_d():
    page = E(URL, "own_page", "page", PAGE.replace("Royal College of Physicians, 11 St Andrews Place, London",
                                                   "Central London - to be confirmed"))
    v = dc.check_conference({"venue_name": "Central London - to be confirmed"}, bcs(venue_name=None), ctx(corpus=[page]))
    assert ("venue_name", dc.LOCATION_NOTICE_VALUE) not in codes(v)
    assert v.row.get("venue_name") == "Central London - to be confirmed"       # evidenced on its labelled line


def test_red_a_cleanup_write_that_empties_a_stored_notice_is_recorded_under_the_rule():
    old = bcs(id=2774, venue_name="RECORDING ONLY", city=None)
    v = dc.check_conference({"venue_name": None}, old, ctx(68, writer=Q.CLEANUP_WRITER))
    assert v.row["venue_name"] is None and ("venue_name", dc.LOCATION_NOTICE_VALUE) in codes(v)
    assert dc.LOCATION_NOTICE_VALUE in dc.SPECIFIC_RULE_CODES


def test_guard_a_stored_notice_is_not_removed_by_a_read_that_does_not_empty_it():
    """only the owner's clean-up step removes stored values (no silent nightly removal)."""
    v = dc.check_conference({}, bcs(id=2774, venue_name="RECORDING ONLY", city=None), ctx(68))
    assert "venue_name" not in v.row


# ------------------------------------------------------------------------------------- the stored-junk clean-up tool
@pytest.fixture
def db(monkeypatch):
    def install(sb):
        monkeypatch.setattr(database, "supabase", sb)
        monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": False, "course_sessions": False})
        monkeypatch.setattr(database, "_DESC_QUALITY_COLUMN", {"conferences": False})
        Q._AVAILABLE.clear()
        return sb
    monkeypatch.delenv(dc.ENV_SWITCH, raising=False)
    monkeypatch.delenv("QUARANTINE_RUN_ID", raising=False)
    database.reset_contract_stats()
    yield install
    database.set_run_id("")


def _seed():
    apm = bcs(id=2774, source_id=68, venue_name="RECORDING ONLY", city=None, conference_name="Stuck for ideas?")
    good = bcs(id=3767)
    w = [{"id": 1, "conference_id": 3767, "tier_label": "Consultant", "price_gbp": 150, "currency": "GBP"},
         {"id": 2, "conference_id": 3767, "tier_label": (
             "This study day has been designed specifically for Clinical Nurse Specialists working with patients living "
             "with myeloproliferative neoplasms and will explore some of the key challenges faced in contemp"),
          "price_gbp": 25, "currency": "GBP"},
         {"id": 3, "conference_id": 3767, "tier_label": "member", "price_gbp": 14.7, "currency": "GBP",
          "evidence_text": "Local authorities in England spent a record £14.7bn on children's services in 2024/25"}]
    return FakeSB({"conferences": [apm, good], "pricing_tiers": w, "data_quarantine": []})


def test_red_cleanup_dry_run_lists_rules_b_c_d_and_writes_nothing(db, tmp_path):
    sb = db(_seed())
    before = copy.deepcopy(sb.tables)
    sc = C.scan(database, sb, [68, 155])
    removed = {e["tier_id"]: e["reason"] for e in sc["entries"] if e["verdict"] == "removed"}
    assert removed == {2: "fee_label_sentence", 3: "fee_narrative_amount"}
    assert [(e["conference_id"], e["field"], e["value"]) for e in sc["locations"]] == [(2774, "venue_name", "RECORDING ONLY")]
    rep = C.report_json({"apply": False, "run_id": "r", "sources": [68, 155]}, C.summarise(sc["confs"], sc["entries"]),
                        sc["entries"], [], None, sc["locations"])
    assert "RECORDING ONLY" in C.report_md(rep)
    assert sb.tables == before


def test_red_cleanup_apply_empties_the_stored_notice_with_a_copy_first(db):
    sb = db(_seed())
    sc = C.scan(database, sb, [68])
    res = C.apply_locations(database, sb, sc["locations"], "cleanup-rd2")
    assert res == {"loc_emptied": 1, "loc_skipped": 0}
    row = next(r for r in sb.tables["conferences"] if r["id"] == 2774)
    assert row["venue_name"] is None
    q = sb.tables["data_quarantine"]
    assert [(x["field"], x["old_value"], x["reason_code"]) for x in q] == [("venue_name", "RECORDING ONLY",
                                                                            dc.LOCATION_NOTICE_VALUE)]


def test_red_cleanup_apply_with_the_contract_on_records_the_rule_code(db, monkeypatch):
    sb = db(_seed())
    monkeypatch.setenv(dc.ENV_SWITCH, "68,155")
    sc = C.scan(database, sb, [68])
    assert C.apply_locations(database, sb, sc["locations"], "cleanup-rd2") == {"loc_emptied": 1, "loc_skipped": 0}
    assert next(r for r in sb.tables["conferences"] if r["id"] == 2774)["venue_name"] is None
    q = [x for x in sb.tables["data_quarantine"] if x.get("field") == "venue_name"]
    assert [(x["old_value"], x["reason_code"]) for x in q] == [("RECORDING ONLY", dc.LOCATION_NOTICE_VALUE)]


def test_guard_a_lower_case_town_name_is_a_place_not_a_fragment():
    """full-dataset dry run 2026-12-11: RCGP #1673 venue 'warrington' is a town (gazetteer), not a fragment like 'royal'."""
    assert not location.is_notice_value("warrington")
    assert location.is_notice_value("royal") and location.is_notice_value("thestudio")
