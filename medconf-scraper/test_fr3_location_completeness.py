"""FR3 (owner review 2026-12-11): never replace a more complete stored venue / city with a less complete one.

"Never replace a more complete stored venue/city with a less complete one (ESC "European Heart House, Sophia Antipolis" ->
"Sophia Antipolis"; BSR "Newcastle upon Tyne" -> "Newcastle"; ESP HQ -> street only). Keep the fuller value unless the page
shows a different place."

Every case goes through the real write gate the scraper uses (database.update_conference, contract ON, the location
normaliser and data_contract.check_conference included) against the in-memory Supabase stand-in - never the real database.
KEEP: the stored value stays, nothing is copied to data_quarantine for that field, the proposal is counted / logged
`kept_more_complete`. REPLACE: the new value lands exactly as before this rule.
"""
import logging
from datetime import date

import pytest

import data_contract as dc
import database
from evidence import EvidenceText as E
from test_database_contract import install

TODAY = date(2026, 12, 11)
KMC = getattr(dc, "KEPT_MORE_COMPLETE", "kept_more_complete")    # the reason code (red run: before it existed)
FILLER = ("About this meeting\nThe programme brings together clinicians, trainees and allied professionals for two days of "
          "plenary lectures, case-based workshops and small-group sessions led by the faculty and invited speakers, with "
          "time for discussion, networking and poster presentations throughout both days of the meeting.\n")


def _page(title, url, venue_line, date_line="Date: 21 - 22 January 2027"):
    return E(url, "own_page", "page", f"{title}\n{date_line}\n{venue_line}\n{FILLER}")


def _ctx(source_id, page):
    return dc.ContractContext(source_id, "scraper", today=TODAY, corpus=[page])


def _row(**kw):
    base = {"id": 1, "archived": False, "is_on_demand": False, "event_format": "in_person", "event_type": "conference",
            "start_date": "2027-01-21", "end_date": "2027-01-22", "region": None}
    base.update(kw)
    return base


def _write(monkeypatch, row, change, page):
    monkeypatch.setenv(dc.ENV_SWITCH, "all")
    sb = install(monkeypatch, conferences=[dict(row)], data_quarantine=[])
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": True, "course_sessions": True})   # as in production
    database.update_conference(row["id"], dict(change), ctx=_ctx(row["source_id"], page), existing=dict(row))
    return sb, sb.tables["conferences"][0]


def _copies(sb, field):
    return [q for q in sb.tables.get("data_quarantine", []) if q.get("field") == field]


def _kept(sb, stored, field, value, source_id, caplog):
    assert stored[field] == value, f"{field}: stored {value!r} was replaced by {stored[field]!r}"
    assert _copies(sb, field) == []                                   # nothing removed -> no holding copy
    assert database.contract_stats().get(source_id, {}).get(KMC) == 1
    assert any(KMC in r.getMessage() and f".{field}" in r.getMessage() for r in caplog.records)


# ============================================================================== KEEP the more complete stored value

def test_1_esc_heart_house_is_not_replaced_by_the_bare_town(monkeypatch, caplog):
    url = "https://www.escardio.org/Congresses-Events/ACNAP-Congress"
    row = _row(id=1812, source_id=36, conference_name="ACNAP 2027", source_url=url,
               venue_name="the European Heart House in Sophia Antipolis", city="Sophia Antipolis", country="France")
    page = _page("ACNAP 2027", url, "Venue: Sophia Antipolis, France", "Date: 11 - 12 June 2027")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, row, {"venue_name": "Sophia Antipolis"}, page)
    _kept(sb, stored, "venue_name", "the European Heart House in Sophia Antipolis", 36, caplog)
    assert stored["city"] == "Sophia Antipolis"


def test_2_bsr_newcastle_upon_tyne_is_not_replaced_by_newcastle(monkeypatch, caplog):
    url = "https://www.bsr.org.uk/events/paediatric-trainees-annual-meeting"
    row = _row(id=3272, source_id=127, conference_name="Paediatric trainees annual meeting", event_type="course",
               source_url=url, venue_name="Crowne Plaza Newcastle", city="Newcastle upon Tyne", country="United Kingdom")
    page = _page("Paediatric trainees annual meeting", url, "Venue: Crowne Plaza Newcastle, Newcastle")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, row, {"city": "Newcastle"}, page)
    _kept(sb, stored, "city", "Newcastle upon Tyne", 127, caplog)
    assert stored["venue_name"] == "Crowne Plaza Newcastle" and stored.get("country") == "United Kingdom"
    assert stored.get("region") in (None, "North East")               # the region never follows the refused 'Newcastle'


def test_3_esp_headquarters_is_not_replaced_by_a_street_fragment(monkeypatch, caplog):
    url = "https://www.esp-pathology.org/education/escop-perinatal"
    row = _row(id=2172, source_id=49, conference_name="EScoP Course on Perinatal Pathology", event_type="course",
               source_url=url, venue_name="European Society of Pathology Headquarters, Brussels", city="Brussels",
               country="Belgium")
    page = _page("EScoP Course on Perinatal Pathology", url, "Venue and Hotel Accommodation\nAddress: Sq. de Meeûs 18, 1000 Brussels",
                 "Date: 9 - 11 December 2026")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, row, {"venue_name": "Sq. de Meeûs 18"}, page)
    _kept(sb, stored, "venue_name", "European Society of Pathology Headquarters, Brussels", 49, caplog)
    assert stored["city"] == "Brussels"


def test_kept_value_without_evidence_goes_through_the_keep_and_flag_path(monkeypatch, caplog):
    # the stored, fuller venue is not printed on tonight's page: it stays, flagged stored_value_kept_unconfirmed
    url = "https://www.escardio.org/Congresses-Events/ACNAP-Congress"
    row = _row(id=1812, source_id=36, conference_name="ACNAP 2027", source_url=url,
               venue_name="the European Heart House in Sophia Antipolis", city="Sophia Antipolis", country="France")
    page = _page("ACNAP 2027", url, "Venue: Sophia Antipolis, France", "Date: 11 - 12 June 2027")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, row, {"venue_name": "Sophia Antipolis"}, page)
    flags = [f for f in sb.tables.get(database.CONTRACT_FLAGS_TABLE, []) if f.get("field") == "venue_name"]
    assert len(flags) == 1 and flags[0]["reason_code"] == dc.STORED_VALUE_KEPT_UNCONFIRMED
    assert stored["venue_name"] == "the European Heart House in Sophia Antipolis"


# ============================================================================== REPLACE: a different place / a fuller value

def test_4_sabcs_kettering_to_san_antonio_is_replaced(monkeypatch):
    url = "https://www.sabcs.org/"
    row = _row(id=40, source_id=20, conference_name="San Antonio Breast Cancer Symposium 2027", source_url=url,
               venue_name=None, city="Kettering", country="United Kingdom")
    page = _page("San Antonio Breast Cancer Symposium 2027", url, "Location: San Antonio, Texas", "Date: 7 - 10 December 2027")
    sb, stored = _write(monkeypatch, row, {"city": "San Antonio"}, page)
    assert stored["city"] == "San Antonio" and stored.get("country") == "United States"
    assert [q["reason_code"] for q in _copies(sb, "city")] == ["replaced"]


def test_5_rcpath_glasgow_to_manchester_is_replaced(monkeypatch):
    url = "https://www.rcpath.org/event/autumn-meeting.html"
    row = _row(id=41, source_id=26, conference_name="RCPath Autumn Meeting", source_url=url, venue_name=None,
               city="Glasgow", country="United Kingdom")
    page = _page("RCPath Autumn Meeting", url, "Location: Manchester")
    sb, stored = _write(monkeypatch, row, {"city": "Manchester"}, page)
    assert stored["city"] == "Manchester"
    assert [q["reason_code"] for q in _copies(sb, "city")] == ["replaced"]


def test_6_a_different_named_venue_in_the_same_city_is_replaced(monkeypatch):
    url = "https://x.org/expo-2027"
    row = _row(id=42, source_id=3, conference_name="Clinical Expo 2027", source_url=url, venue_name="ExCeL London",
               city="London", country="United Kingdom")
    page = _page("Clinical Expo 2027", url, "Venue: Olympia London, London")
    sb, stored = _write(monkeypatch, row, {"venue_name": "Olympia London"}, page)
    assert stored["venue_name"] == "Olympia London"
    assert [q["reason_code"] for q in _copies(sb, "venue_name")] == ["replaced"]


def test_7_a_bare_city_venue_is_replaced_by_the_full_venue(monkeypatch):
    url = "https://x.org/rsm-day"
    full = "Royal Society of Medicine, 1 Wimpole Street, London"
    row = _row(id=43, source_id=3, conference_name="RSM Study Day", source_url=url, venue_name="London", city="London",
               country="United Kingdom")
    page = _page("RSM Study Day", url, f"Venue: {full}")
    sb, stored = _write(monkeypatch, row, {"venue_name": full}, page)
    assert stored["venue_name"] == full


@pytest.mark.parametrize("marker", ["Location Online", "online"])
def test_8_a_stored_online_marker_is_still_removed_as_today(monkeypatch, marker):
    url = "https://www.rcpch.ac.uk/events/safeguarding-update"
    row = _row(id=44, source_id=31, conference_name="Safeguarding update", source_url=url, venue_name=marker, city=None)
    page = _page("Safeguarding update", url, "Location: Online")
    sb, stored = _write(monkeypatch, row, {"venue_name": "Online"}, page)
    assert stored["venue_name"] is None                                     # marker rule, unchanged
    assert [q["reason_code"] for q in _copies(sb, "venue_name")] == [dc.LOCATION_MARKER_VENUE]
    assert KMC not in database.contract_stats().get(31, {})


def test_8b_a_stored_online_marker_is_replaced_by_a_real_venue(monkeypatch):
    url = "https://www.rcpch.ac.uk/events/safeguarding-update"
    row = _row(id=45, source_id=31, conference_name="Safeguarding update", source_url=url, venue_name="Location Online",
               city="London", country="United Kingdom")
    page = _page("Safeguarding update", url, "Venue: RCPCH, 5-11 Theobalds Road, London")
    sb, stored = _write(monkeypatch, row, {"venue_name": "RCPCH, 5-11 Theobalds Road, London"}, page)
    assert stored["venue_name"] == "RCPCH, 5-11 Theobalds Road, London"


def test_9_newcastle_with_australian_evidence_is_a_different_place(monkeypatch):
    url = "https://x.org/anzics-asm"
    row = _row(id=46, source_id=3, conference_name="Critical Care ASM 2027", source_url=url, venue_name=None,
               city="Newcastle upon Tyne", region="North East", country="United Kingdom")
    page = _page("Critical Care ASM 2027", url, "Location: Newcastle, New South Wales, Australia")
    sb, stored = _write(monkeypatch, row, {"city": "Newcastle", "region": "New South Wales"}, page)
    assert stored["city"] == "Newcastle" and stored.get("country") == "Australia"
    assert KMC not in database.contract_stats().get(3, {})


@pytest.mark.parametrize("field,value,line", [("city", "Leeds", "Location: Leeds"),
                                              ("venue_name", "Hotel Bedruthan", "Venue: Hotel Bedruthan, Leeds")])
def test_10_an_empty_stored_value_is_filled_as_today(monkeypatch, field, value, line):
    url = "https://x.org/aki"
    row = _row(id=47, source_id=14, conference_name="AKI Course 2027", source_url=url, venue_name=None, city=None)
    page = _page("AKI Course 2027", url, line)
    sb, stored = _write(monkeypatch, row, {field: value}, page)
    assert stored[field] == value
    assert _copies(sb, field) == []


# ============================================================================== unit level (the rule, without the gate)

def test_session_derived_parent_place_keeps_todays_behaviour():
    # a course's parent city derived from its sessions (scraper._derive_session_place) is not judged by this rule
    page = _page("Ultrasound course", "https://x.org/us", "Venue: Freeman Hospital, Newcastle")
    sessions = [{"start_date": "2027-02-01", "end_date": "2027-02-01", "city": "Newcastle", "venue_name": None}]
    ctx = dc.ContractContext(5, "scraper", today=TODAY, corpus=[page], sessions=sessions)
    old = _row(id=48, source_id=5, conference_name="Ultrasound course", event_type="course", source_url="https://x.org/us",
               venue_name=None, city="Newcastle upon Tyne", country="United Kingdom")
    v = dc.check_conference({"city": "Newcastle"}, old, ctx)
    assert v.row.get("city") == "Newcastle"
    assert KMC not in v.codes()


def test_kept_more_complete_is_a_known_code_and_not_a_specific_rule():
    assert dc.KEPT_MORE_COMPLETE == "kept_more_complete"
    assert dc.KEPT_MORE_COMPLETE in dc.ALL_REASON_CODES
    assert dc.KEPT_MORE_COMPLETE not in dc.SPECIFIC_RULE_CODES
