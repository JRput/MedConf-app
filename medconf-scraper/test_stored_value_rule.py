"""Ticket OR-TA (Brief F, owner review 2026-12-10): the "NEW values vs STORED values" rule on EVERY stored conference field
(UX_ROADMAP/BRIEF_F_DATA_ACCURACY.md). A stored value changes only when a write brings a different value WITH evidence or a
specific rule (data_contract.SPECIFIC_RULE_CODES) shows it is wrong; missing evidence alone flags it
(stored_value_kept_unconfirmed, persisted in public.contract_flags) and never removes it.

Live incidents (trial-20261210): 29 RCSEng London courses lost their city (no_evidence), Resus CPD went from 11 courses to 1,
RCSEng #523 cpd 75 and Resus GIC #1547 cpd 15 were removed as cpd_out_of_range on undated rows. Tests marked "red on 9155ccd"
fail on the code before OR-TA; "guard" tests pin behaviour that must not move. No network, no real database.
"""
from __future__ import annotations

import copy
import logging
from datetime import date, timedelta

import pytest

import data_contract as dc
import database
import scraper as scraper_mod
from evidence import EvidenceText as E
from test_database_fake import FakeSB
from test_fw5_review_fixes import ABOUT, TODAY, URL, ctx, install, on, row, tier  # noqa: F401 (fixture)

KEPT = getattr(dc, "STORED_VALUE_KEPT_UNCONFIRMED", "stored_value_kept_unconfirmed")   # getattr: runs on 9155ccd too
PAGE = f"AKI Course 2027\nDate: 10 and 11 March 2027\n{ABOUT}"          # identifies the event, names no place / CPD
OWN = E(URL, "own_page", "page", PAGE)


def d(n):
    return (TODAY + timedelta(days=n)).isoformat()


def sess(n, city="London", venue="RCS - Bjorn Saven Centre", days=1):
    return {"start_date": d(n), "end_date": d(n + days - 1), "city": city, "venue_name": venue}


def course(**kw):
    return row(event_type="course", venue_name="RCS - Bjorn Saven Centre", city="London", **kw)


def codes(v):
    return {(r.field, r.reason_code) for r in v.rejections}


def flags(v):
    return {r.field for r in getattr(v, "flags", [])}


@pytest.fixture(autouse=True)
def _clean_flag_cache():
    reset = getattr(database, "reset_contract_flags_cache", lambda: None)
    reset()
    yield
    reset()


# ============================================================================================ 1. the contract (pure)
def test_red_rcseng_stored_london_kept_and_evidenced_by_its_sessions():
    """red on 9155ccd: the page does not print London, every future session is in London -> the stored city stays and is
    evidenced by the sessions (field_evidence method 'sessions'); before OR-TA it was nulled as no_evidence."""
    old = course()
    v = dc.check_conference({}, old, ctx(corpus=[OWN], sessions=[sess(10), sess(40)]))
    assert "city" not in v.row and "venue_name" not in v.row
    assert v.evidence["city"]["method"] == "sessions" and v.evidence["venue_name"]["method"] == "sessions"
    assert set(v.evidence["city"]) == {"text", "url", "identity", "method", "at"}
    assert not v.rejections and not v.flags


def test_red_stored_cpd_without_evidence_is_kept_and_flagged():
    """red on 9155ccd (Resus CPD 11 -> 1): a stored CPD value the page does not show stays; it is flagged, not removed."""
    old = row(cpd_points=10)
    v = dc.check_conference({}, old, ctx(corpus=[OWN]))
    assert "cpd_points" not in v.row and (("cpd_points", dc.NO_EVIDENCE) not in codes(v))
    (f,) = [r for r in v.flags if r.field == "cpd_points"]
    assert f.reason_code == KEPT and f.old_value == 10 and dc.NO_EVIDENCE in f.detail


def test_red_kept_venue_and_city_on_an_identified_page_are_flagged_not_removed():
    v = dc.check_conference({"last_seen_at": "x"}, row(), ctx(corpus=[OWN]))
    assert "venue_name" not in v.row and "city" not in v.row
    assert flags(v) >= {"venue_name", "city"}


def test_kept_value_on_a_page_that_does_not_identify_the_event_is_flagged_with_that_reason():
    other = E(URL, "own_page", "page", "Some other society page\n" + "lorem ipsum " * 60)
    v = dc.check_conference({}, row(cpd_points=6), ctx(corpus=[other]))
    assert "cpd_points" not in v.row
    assert any(r.field == "cpd_points" and "does not identify" in r.detail for r in v.flags)


def test_red_new_unevidenced_value_beside_a_stored_one_keeps_the_stored_one():
    """red on 9155ccd: a NEW different city without evidence is refused (copied with the stored value as old_value) and the
    stored city stays, flagged."""
    v = dc.check_conference({"city": "York"}, row(), ctx(corpus=[OWN]))
    assert "city" not in v.row
    (r,) = [r for r in v.rejections if r.field == "city"]
    assert (r.reason_code, r.old_value, r.new_value) == (dc.NO_EVIDENCE, "Leeds", "York")
    assert "city" in flags(v)


def test_guard_new_unevidenced_value_with_nothing_stored_is_refused():
    v = dc.check_conference({"city": "York"}, row(city=None), ctx(corpus=[OWN]))
    assert v.row["city"] is None and ("city", dc.NO_EVIDENCE) in codes(v) and "city" not in flags(v)


def test_guard_new_evidenced_value_replaces_the_stored_one():
    page = E(URL, "own_page", "page", PAGE + "\nVenue: Royal Armouries, York")
    v = dc.check_conference({"city": "York"}, row(), ctx(corpus=[page]))
    assert v.row["city"] == "York" and "city" in v.evidence and "city" not in flags(v)


def test_guard_multi_city_sessions_still_null_the_stored_parent_place():
    v = dc.check_conference({}, course(), ctx(corpus=[OWN], sessions=[sess(10), sess(20, city="Leeds")]))
    assert v.row["city"] is None and v.row["venue_name"] is None
    assert {("city", dc.COURSE_MULTI_CITY_PARENT), ("venue_name", dc.COURSE_MULTI_CITY_PARENT)} <= codes(v)


def test_an_extractor_null_is_attributed_to_the_multi_city_and_carry_in_rules():
    v = dc.check_conference({"city": None, "venue_name": None}, course(),
                            ctx(corpus=[OWN], sessions=[sess(10), sess(20, city="Leeds")]))
    assert {("city", dc.COURSE_MULTI_CITY_PARENT), ("venue_name", dc.COURSE_MULTI_CITY_PARENT)} <= codes(v)
    v = dc.check_conference({"city": None}, course(schedule_type="local_centres"), ctx(corpus=[OWN]))
    assert ("city", dc.COURSE_CARRY_IN) in codes(v)


def test_guard_specific_rules_keep_their_power():
    v = dc.check_conference({"venue_name": "Location Online"}, row(), ctx(corpus=[OWN]))
    assert v.row["venue_name"] is None and ("venue_name", dc.LOCATION_MARKER_VENUE) in codes(v)
    v = dc.check_conference({"event_format": "online"}, row(), ctx(corpus=[OWN]))
    assert v.row.get("venue_name", "x") is None and ("venue_name", dc.LOCATION_ONLINE_WITH_VENUE) in codes(v)


def test_specific_rule_codes_are_one_named_set_without_missing_evidence():
    s = dc.SPECIFIC_RULE_CODES
    assert dc.NO_EVIDENCE not in s and KEPT not in s and dc.REMEDIATOR_OVERWRITE not in s
    assert {dc.LOCATION_MARKER_VENUE, dc.COURSE_CARRY_IN, dc.COURSE_MULTI_CITY_PARENT, dc.LOCATION_ONLINE_WITH_VENUE,
            dc.COURSE_ONLINE_WITH_SESSIONS, dc.ABSTRACT_SITEWIDE, dc.ABSTRACT_AFTER_START, dc.DATE_NOT_ISO,
            dc.DATE_TITLE_YEAR_MISMATCH, dc.URL_DOCUMENT, dc.URL_OTHER_EDITION, dc.CPD_OUT_OF_RANGE,
            dc.LOCATION_FOOTER_ADDRESS} <= s
    assert s <= set(dc.CONTRACT_REASON_CODES) and KEPT in dc.ALL_REASON_CODES
    assert dc.CONTRACT_VERSION == "2026-12-10.1"


def test_a_non_specific_code_can_never_null_a_stored_value():
    w = dc._Work({}, {"city": "Leeds"}, ctx())
    w.reject("city", dc.NO_EVIDENCE, "probe")
    assert "city" not in w.row and "city" in w.flags
    w.reject("city", dc.COURSE_CARRY_IN, "probe", mode="null")
    assert w.row["city"] is None


# ---- footer / registered-office address (a specific rule)
FOOTER_TEXT = ("ATOM 2027\n" + ABOUT + "\nLocation of the event\nWe The Curious, Anchor Rd, Bristol BS1 5DB\n"
               "Log in to Register\nThe Royal College of Radiologists\n63 Lincoln's Inn Fields\nLondon WC2A 3JW\n")


def test_a_footer_address_goes_when_the_page_states_another_place():
    main = FOOTER_TEXT[:FOOTER_TEXT.index("Log in to Register")]
    old = row(conference_name="ATOM 2027", venue_name="The Royal College of Radiologists", city="London")
    v = dc.check_conference({}, old, ctx(corpus=[E(URL, "own_page", "page", FOOTER_TEXT, (), main)],
                                         identity_titles=["ATOM 2027"]))
    assert {("venue_name", dc.LOCATION_FOOTER_ADDRESS), ("city", dc.LOCATION_FOOTER_ADDRESS)} <= codes(v)
    assert v.row["venue_name"] is None and v.row["city"] is None


def test_red_a_footer_city_on_a_page_that_states_no_other_place_stays_flagged():
    """a London society's footer may print the event's own city: without another labelled place it is not proof"""
    text = f"AKI Course 2027\n{ABOUT}\nRegistered office: 1 Main Street, Leeds LS1 1AA\n"
    v = dc.check_conference({}, row(), ctx(corpus=[E(URL, "own_page", "page", text)]))
    assert "city" not in v.row and "city" in flags(v)


def test_registered_office_line_is_footer_even_without_main_content():
    text = (f"AKI Course 2027\n{ABOUT}\nVenue: Royal Armouries, York\nRegistered office: Hotel Bedruthan, 1 Main Street, "
            f"Leeds LS1 1AA\n")
    v = dc.check_conference({}, row(), ctx(corpus=[E(URL, "own_page", "page", text)]))
    assert ("venue_name", dc.LOCATION_FOOTER_ADDRESS) in codes(v) and ("city", dc.LOCATION_FOOTER_ADDRESS) in codes(v)


# ---- abstracts
def test_a_new_sitewide_deadline_never_takes_a_good_stored_one_with_it():
    facts = {"abstract_deadline_counts": {"2027-01-15": 9, "2027-01-20": 1}}
    old = row(abstract_deadline="2027-01-20", abstract_open=True)
    v = dc.check_conference({"abstract_deadline": "2027-01-15"}, old, ctx(corpus=[OWN], source_facts=facts))
    assert ("abstract_deadline", dc.ABSTRACT_SITEWIDE) in codes(v) and "abstract_deadline" not in v.row


# ---- CPD range (course length)
def test_red_course_cpd_uses_the_longest_session_not_the_schedule_span():
    """red on 9155ccd: a 2-day session course with 15 points over a 1-day row window passes; one-day sessions spanning
    months do not make 30 points plausible (start..end of a course is its schedule, not a length)."""
    two_day = course(start_date=d(10), end_date=d(10), cpd_points=15)
    v = dc.check_conference({}, two_day, ctx(sessions=[sess(10, days=2), sess(60, days=2)]))
    assert ("cpd_points", dc.CPD_OUT_OF_RANGE) not in codes(v)
    span = course(start_date=d(10), end_date=d(200), cpd_points=30)
    v = dc.check_conference({}, span, ctx(sessions=[sess(10), sess(200)]))
    assert ("cpd_points", dc.CPD_OUT_OF_RANGE) in codes(v) and v.row["cpd_points"] is None


GIC_PAGE = ("GIC (Generic Instructor Course)\n" + ABOUT + "\nIs this course eligible for CPD points? Yes. Candidates attending "
            "the GIC can claim 15 CPD points and Instructors can claim up to 10 points a year.")


def test_red_resus_gic_1547_genuine_15_points_on_an_undated_course_are_kept():
    """red on 9155ccd: undated local-centres course, no sessions -> length unknown; the page says 15 CPD points."""
    old = row(conference_name="GIC (Generic Instructor Course)", event_type="course", start_date=None, end_date=None,
              venue_name=None, city=None, cpd_points=15)
    v = dc.check_conference({}, old, ctx(29, corpus=[E(URL, "own_page", "page", GIC_PAGE)]))
    assert ("cpd_points", dc.CPD_OUT_OF_RANGE) not in codes(v) and "cpd_points" not in v.row
    assert v.evidence.get("cpd_points") is not None


def test_guard_rcseng_523_misread_75_points_still_out_of_range():
    """the page prints '8.75 CPD Points'; 75 is a misread (reader fix), never evidenced -> removed by the specific rule"""
    page = E(URL, "own_page", "page", "Influencing: How to make a positive impact in leadership\n" + ABOUT +
             "\n£49.00 4 days 8.75 CPD Points")
    old = row(conference_name="Influencing: How to make a positive impact in leadership", event_type="course",
              start_date=None, end_date=None, cpd_points=75)
    v = dc.check_conference({}, old, ctx(5, corpus=[page]))
    assert ("cpd_points", dc.CPD_OUT_OF_RANGE) in codes(v) and v.row["cpd_points"] is None


@pytest.mark.parametrize("pts", [0, -2])
def test_guard_zero_or_negative_cpd_is_always_out_of_range(pts):
    v = dc.check_conference({}, row(cpd_points=pts), ctx(corpus=[OWN]))
    assert ("cpd_points", dc.CPD_OUT_OF_RANGE) in codes(v)


def test_session_evidence_needs_every_naming_session_to_agree_and_no_online_session():
    assert dc.session_evidence("city", "london", [sess(5), sess(9, city=None)], TODAY) is not None
    assert dc.session_evidence("city", "London", [sess(5), sess(9, city="Leeds")], TODAY) is None
    assert dc.session_evidence("city", "London", [sess(-5, city="London")], TODAY) is None          # past sessions only
    assert dc.session_evidence("city", "London", [sess(5, venue="Virtual - online meeting London")], TODAY) is None
    assert dc.session_evidence("cpd_points", 10, [sess(5)], TODAY) is None                          # sessions carry no CPD


# ============================================================================================ 2. database.update_conference
def _upd(monkeypatch, existing, data, c, **tables):
    sb = install(monkeypatch, conferences=[existing], data_quarantine=[], **tables)
    database.update_conference(existing["id"], dict(data), ctx=c, existing=copy.deepcopy(existing))
    return sb


def test_red_an_extractor_none_over_a_stored_value_is_kept_and_flagged(monkeypatch, on):
    """red on 9155ccd: {"city": None} from an extractor (authoritative / evidence key) nulled the stored city."""
    sb = _upd(monkeypatch, row(), {"city": None, "last_seen_at": "x"}, ctx(corpus=[OWN]))
    assert sb.tables["conferences"][0]["city"] == "Leeds"
    assert not [q for q in sb.tables["data_quarantine"] if q["field"] == "city"]
    (f,) = [f for f in sb.tables["contract_flags"] if f["field"] == "city"]
    assert (f["conference_id"], f["source_id"], f["reason_code"], f["stored_value"]) == (1, 14, KEPT, "Leeds")
    assert f["first_flagged_on"] == f["last_flagged_on"] == TODAY.isoformat() and "extractor returned no value" in f["detail"]
    assert database.contract_stats()[14][KEPT] >= 1


def test_red_multi_city_null_passes_and_is_attributed_to_its_rule(monkeypatch, on):
    """the multi-city course rule (scraper._place_summary venue/city/region None) still clears the parent - and the copy
    names COURSE_MULTI_CITY_PARENT, never the generic 'nulled'; region follows the place actually stored."""
    existing = course(region="London")
    data = {"venue_name": None, "city": None, "region": None, "location_count": 2}
    sb = _upd(monkeypatch, existing, data, ctx(corpus=[OWN], sessions=[sess(10), sess(20, city="Leeds")]))
    stored = sb.tables["conferences"][0]
    assert stored["city"] is None and stored["venue_name"] is None and stored["region"] is None
    reasons = {(q["field"], q["reason_code"]) for q in sb.tables["data_quarantine"]}
    assert ("city", dc.COURSE_MULTI_CITY_PARENT) in reasons and ("venue_name", dc.COURSE_MULTI_CITY_PARENT) in reasons
    assert not {r for r in reasons if r[1] == "nulled" and r[0] in ("city", "venue_name")}


def test_local_centres_carry_in_null_passes(monkeypatch, on):
    existing = course(schedule_type="local_centres")
    sb = _upd(monkeypatch, existing, {"venue_name": None, "city": None}, ctx(corpus=[OWN]))
    assert sb.tables["conferences"][0]["city"] is None
    assert ("city", dc.COURSE_CARRY_IN) in {(q["field"], q["reason_code"]) for q in sb.tables["data_quarantine"]}


def test_red_rcseng_course_city_kept_by_session_evidence_through_the_write(monkeypatch, on):
    existing = course(cpd_points=None, field_evidence={})
    sb = _upd(monkeypatch, existing, {"last_seen_at": "x"}, ctx(corpus=[OWN], sessions=[sess(10), sess(30)]))
    stored = sb.tables["conferences"][0]
    assert stored["city"] == "London" and stored["field_evidence"]["city"]["method"] == "sessions"


def test_a_flag_moves_last_flagged_on_and_is_cleared_by_evidence(monkeypatch, on):
    first = {"conference_id": 1, "field": "venue_name", "source_id": 14, "reason_code": KEPT, "detail": "x",
             "stored_value": "Hotel Bedruthan", "first_flagged_on": "2026-12-01", "last_flagged_on": "2026-12-01"}
    sb = _upd(monkeypatch, row(), {"last_seen_at": "x"}, ctx(corpus=[OWN]), contract_flags=[first])
    (f,) = [f for f in sb.tables["contract_flags"] if f["field"] == "venue_name"]
    assert f["first_flagged_on"] == "2026-12-01" and f["last_flagged_on"] == TODAY.isoformat()
    database.reset_contract_flags_cache()
    page = E(URL, "own_page", "page", PAGE + "\nVenue: Hotel Bedruthan, Leeds")
    database.update_conference(1, {"last_seen_at": "y"}, ctx=ctx(corpus=[page]), existing=row())
    assert not [f for f in sb.tables["contract_flags"] if f["field"] == "venue_name"]


def test_a_missing_flags_table_is_one_warning_and_never_fails_a_write(monkeypatch, on, caplog):
    sb = FakeSB({"conferences": [row()], "data_quarantine": []}, absent={"contract_flags"})
    install(monkeypatch)
    monkeypatch.setattr(database, "supabase", sb)
    with caplog.at_level(logging.WARNING):
        for _ in range(2):
            database.update_conference(1, {"city": None, "last_seen_at": "x"}, ctx=ctx(corpus=[OWN]), existing=row())
    assert sb.tables["conferences"][0]["city"] == "Leeds" and sb.tables["conferences"][0]["last_seen_at"] == "x"
    assert sum("contract_flags table not found" in r.getMessage() for r in caplog.records) == 1


def test_guard_contract_off_is_byte_identical(monkeypatch):
    monkeypatch.delenv(dc.ENV_SWITCH, raising=False)
    sb = install(monkeypatch, conferences=[row()])
    database.update_conference(1, {"city": None})
    assert sb.tables["conferences"][0]["city"] is None
    assert not [w for w in sb.log if w[1] == "contract_flags"]


def test_the_preflight_recording_client_records_a_flag_write(monkeypatch, on):
    from tools import contract_preflight as cp
    sb = install(monkeypatch, conferences=[row()], data_quarantine=[])
    patches = cp.Patches()
    try:
        rec_client = cp.install_recording(database, patches)
        database.update_conference(1, {"city": None, "last_seen_at": "x"}, ctx=ctx(corpus=[OWN]), existing=row())
        ops = [(o["table"], o["op"]) for o in rec_client.recorder.ops]
        assert ("contract_flags", "update") in ops and sb.writes() == []
    finally:
        patches.undo()


# ============================================================================================ 3. tiers: flags + remediator RPC
def _st(label, price, i, **kw):
    return dict(tier(label, price, **kw), id=i, conference_id=1)


def test_scraper_tiers_kept_unconfirmed_is_persisted_and_a_complete_read_clears_it(monkeypatch, on):
    stored = [_st("Delegate", 250, 7, evidence_url=URL + "/fees", evidence_identity="strong")]
    sb = install(monkeypatch, conferences=[row()], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
    page = E(URL, "own_page", "page", PAGE + "\nRegistration fees\nDelegate: £275")
    database.replace_pricing_tiers(1, [tier("Delegate", 275)], ctx=ctx(corpus=[page]), conf=row())
    (f,) = sb.tables["contract_flags"]
    assert f["field"] == "pricing_tiers" and f["reason_code"] == database.STORED_TIERS_KEPT_UNCONFIRMED
    assert "evidence_page_not_read" in f["detail"] and "Delegate 250" in f["stored_value"]
    database.reset_contract_flags_cache()
    fees = E(URL + "/fees", "strong", "subpage", "AKI Course 2027 registration\nRegistration fees\nDelegate: £275")
    database.replace_pricing_tiers(1, [tier("Delegate", 275, evidence_url=URL + "/fees", evidence_identity="strong")],
                                   ctx=ctx(corpus=[page, fees]), conf=row())
    assert sb.tables["contract_flags"] == [] and [t["price_gbp"] for t in sb.tables["pricing_tiers"]] == [275]


def _rpc_world(monkeypatch, stored):
    sb = install(monkeypatch, conferences=[row()], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])

    def replace(args):
        sb.tables["pricing_tiers"] = [dict(t, conference_id=1, id=100 + n) for n, t in enumerate(args["p_tiers"])]
        return len(args["p_tiers"])
    sb.rpcs[database.REPLACE_TIERS_RPC] = replace
    return sb


def test_red_remediator_rpc_does_not_replace_a_free_tier_after_an_incomplete_read(monkeypatch, on):
    """red on 9155ccd: a lone GBP 0 'Free' tier read from a fee page the remediator did not read tonight IS a stored value -
    the replace RPC is not called, the row is flagged."""
    free = [_st("Free", 0, 7, evidence_url=URL + "/registration", evidence_identity="strong")]
    sb = _rpc_world(monkeypatch, free)
    page = E(URL, "own_page", "page", PAGE + "\nRegistration fees\nDelegate: £275")
    n = database.remediator_replace_tiers(1, [tier("Delegate", 275)], ctx(writer="remediator", corpus=[page]), row())
    assert n == 0 and sb.rpc_log == [] and [t["tier_label"] for t in sb.tables["pricing_tiers"]] == ["Free"]
    assert [f["field"] for f in sb.tables["contract_flags"]] == ["pricing_tiers"]
    assert database.contract_stats()[14][database.STORED_TIERS_KEPT_UNCONFIRMED] == 1


def test_guard_remediator_rpc_replaces_after_a_complete_read(monkeypatch, on):
    free = [_st("Free", 0, 7, evidence_url=URL, evidence_identity="own_page")]
    sb = _rpc_world(monkeypatch, free)
    page = E(URL, "own_page", "page", PAGE + "\nRegistration fees\nDelegate: £275")
    n = database.remediator_replace_tiers(1, [tier("Delegate", 275)], ctx(writer="remediator", corpus=[page]), row())
    assert n == 1 and [r[0] for r in sb.rpc_log] == [database.REPLACE_TIERS_RPC]
    assert [t["tier_label"] for t in sb.tables["pricing_tiers"]] == ["Delegate"]
    assert {q["reason_code"] for q in sb.tables["data_quarantine"]} == {database.REPLACED_BY_CONTRACT}


def test_guard_remediator_insert_rpc_with_nothing_stored_is_unchanged(monkeypatch, on):
    sb = install(monkeypatch, conferences=[row()], pricing_tiers=[], data_quarantine=[])
    sb.rpcs[database.INSERT_TIERS_RPC] = lambda args: len(args["p_tiers"])
    page = E(URL, "own_page", "page", PAGE + "\nRegistration fees\nDelegate: £275")
    assert database.remediator_insert_tiers(1, [tier("Delegate", 275)], ctx(writer="remediator", corpus=[page]), row()) == 1


# ============================================================================================ 4. scraper: parent place from sessions
def test_one_session_city_becomes_the_parent_city_with_its_one_venue_and_region():
    places = [{"city": "London", "region": "London"}, {"city": "London", "region": "London"}]
    assert scraper_mod._session_parent_place(places, ["RCS", "RCS"]) == {"city": "London", "region": "London",
                                                                         "venue_name": "RCS"}
    assert scraper_mod._session_parent_place(places, ["RCS", "Other hall"]) == {"city": "London", "region": "London"}
    assert scraper_mod._session_parent_place(places, [None, None]) == {"city": "London", "region": "London"}


def test_no_parent_place_from_several_cities_or_an_online_session():
    two = [{"city": "London", "region": "London"}, {"city": "Leeds", "region": "Yorkshire and the Humber"}]
    assert scraper_mod._session_parent_place(two, []) == {}
    one = [{"city": "London", "region": "London"}]
    assert scraper_mod._session_parent_place(one, ["Virtual - online meeting London"]) == {}
    # the junk filter: 'Venue TBC' on one session is no second location
    junk = one * 2 + [{"city": "Venue TBC", "region": None}]
    assert scraper_mod._session_parent_place(junk, [])["city"] == "London"


@pytest.mark.parametrize("over", [{"event_type": "conference"}, {"event_format": "online"},
                                  {"schedule_type": "local_centres"}, {"schedule_type": "none_published"}])
def test_never_over_a_specific_rule_null_or_for_a_non_course(over):
    cleaned = dict({"event_type": "course", "event_format": "in_person"}, **over)
    assert scraper_mod._derive_session_place(cleaned, None, [{"city": "London", "region": "London"}], []) == {}


def test_red_scraper_course_write_carries_the_session_city(monkeypatch):
    """red on 9155ccd: a contract-on course whose extractor gives no city and whose future sessions are all in London
    writes city London (the multi-city rule is unchanged)."""
    from test_scraper_contract import _detail, _one, _stored, iso
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "14")
    for k in ("FRESHNESS_MAX_SECONDS", "AI_CALLS_PER_SOURCE", "FRESHNESS_MAX_ROWS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(scraper_mod, "_mismatch_ids", lambda sid: set())
    scraper_mod.SHAPES.clear()
    url = "https://btog.org/a"
    sessions = [{"start_date": iso(20), "end_date": iso(20), "city": "London", "venue_name": "RCS"},
                {"start_date": iso(50), "end_date": iso(50), "city": "London", "venue_name": "RCS"}]
    det = _detail(url, event_type="course", city=None, venue_name=None, sessions=sessions)
    w, _, _ = _one(monkeypatch, row=_stored(listing_hash="old", event_type="course", city=None, venue_name=None),
                   detail=det)
    (_, (cid, changes), kw), = w.of("update_conference")
    assert changes["city"] == "London" and changes["venue_name"] == "RCS"
    assert [s["city"] for s in kw["ctx"]["sessions"]] == ["London", "London"]
