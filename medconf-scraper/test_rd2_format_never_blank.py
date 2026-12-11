"""Wave RD2 rule F (owner decision 2026-12-11, recheck report item 4): the FORMAT IS NEVER BLANKED. The 11 Dec recheck set
event_format to NULL on 14 rows (rule `location_online_with_venue`: a physical venue beside 'online'). Now:
  * a venue / city that is an online marker ("Location Online", "Online", "Virtual event", "Zoom", "Webinar") -> format
    'online' and that venue / city cleared (the existing marker rule);
  * a REAL physical venue beside online evidence FROM THIS READ (RD6, owner reading: the title / page states online,
    virtual, hybrid or a livestream; a stored 'online' alone is not evidence) -> format 'hybrid', the venue kept;
  * otherwise the stored format stays, flagged (contract_flags);
  * event_format is only 'in_person' | 'online' | 'hybrid' | NULL, and no path moves a non-null format to NULL.
No network, no real database.
"""
from __future__ import annotations

import copy
from datetime import date

import data_contract as dc
import database
from evidence import EvidenceText as E
from test_fw5_review_fixes import ABOUT, URL, ctx, install, on, row  # noqa: F401 (fixture)

PAGE = "AKI Course 2027\nDate: 10 and 11 March 2027\n" + ABOUT


def codes(v):
    return {(r.field, r.reason_code) for r in v.rejections}


def flagged(v):
    return {r.field for r in v.flags}


def test_red_online_plus_evidenced_real_venue_keeps_online_flagged_not_blank():
    """RD6 changed this RD2 assertion (was: 'hybrid'): the page shows the venue but says nothing about online / hybrid - the
    stored 'online' alone is no evidence, so the stored format stays, flagged; never NULL, the venue kept."""
    page = E(URL, "own_page", "page", PAGE + "\nVenue: Hotel Bedruthan, Leeds")
    v = dc.check_conference({}, row(event_format="online"), ctx(corpus=[page]))
    assert "event_format" not in v.row and "event_format" in flagged(v)
    assert "venue_name" not in v.row and "city" not in v.row


def test_red_a_stored_venue_beside_a_stored_online_keeps_online_flagged():
    """RD6 changed this RD2 assertion (was: 'hybrid'): no statement on tonight's page -> kept + flagged."""
    v = dc.check_conference({}, row(event_format="online"), ctx(corpus=[E(URL, "own_page", "page", PAGE)]))
    assert "event_format" not in v.row and "event_format" in flagged(v) and "venue_name" not in v.row


def test_rd6_a_hybrid_or_livestream_statement_tonight_makes_a_stored_online_hybrid():
    for say in ("AKI Course 2027 is a hybrid event: join us in Leeds or online.",
                "All sessions will be livestreamed for remote delegates.",
                "Delegates can attend in person or online."):
        page = E(URL, "own_page", "page", PAGE + "\nVenue: Hotel Bedruthan, Leeds\n" + say)
        v = dc.check_conference({}, row(event_format="online"), ctx(corpus=[page]))
        assert v.row["event_format"] == "hybrid" and "venue_name" not in v.row, say
    v = dc.check_conference({}, row(event_format="online", conference_name="AKI Course 2027 (Hybrid)"),
                            ctx(corpus=[E(URL, "own_page", "page", PAGE)]))
    assert v.row["event_format"] == "hybrid"


def test_rd6_registering_online_is_no_hybrid_statement():
    page = E(URL, "own_page", "page", PAGE + "\nVenue: Hotel Bedruthan, Leeds\nRegister online or in person at the desk.")
    v = dc.check_conference({}, row(event_format="online"), ctx(corpus=[page]))
    assert "event_format" not in v.row and "event_format" in flagged(v)


def test_rd6_a_stored_marker_beside_a_real_venue_keeps_the_stored_format_flagged():
    """the (b) marker path: a marker city read TONIGHT beside a real venue -> hybrid (unchanged, last test of this file); a
    STORED marker city with no statement tonight -> cleared, the stored format kept + flagged (never hybrid by itself)."""
    v = dc.check_conference({}, row(venue_name="Hotel Bedruthan", city="Online", event_format="in_person"),
                            ctx(corpus=[E(URL, "own_page", "page", PAGE)]))
    assert not v.row.get("city") and "event_format" not in v.row and "event_format" in flagged(v)


def test_red_an_online_statement_beside_a_real_venue_is_hybrid_and_keeps_the_venue():
    page = E(URL, "own_page", "page", PAGE + "\nThis is a fully online course: every session is a live webinar.")
    v = dc.check_conference({"event_format": "online"}, row(), ctx(corpus=[page]))
    assert v.row["event_format"] == "hybrid" and "venue_name" not in v.row


def test_guard_marker_venue_is_online_and_cleared():
    for marker in ("Location Online", "Online", "Virtual event", "Zoom", "Webinar"):
        v = dc.check_conference({"venue_name": marker}, row(venue_name=None, city=None, event_format="in_person"),
                                ctx(corpus=[E(URL, "own_page", "page", PAGE)]))
        assert v.row["venue_name"] is None and v.row["event_format"] == "online", marker
        assert ("venue_name", dc.LOCATION_MARKER_VENUE) in codes(v), marker


def test_guard_a_booking_online_never_turns_an_in_person_event_online_or_hybrid():
    page = E(URL, "own_page", "page", PAGE + "\nBook online now - places are limited.")
    v = dc.check_conference({"event_format": "online"}, row(event_format="in_person"), ctx(corpus=[page]))
    assert "event_format" not in v.row                                     # the stored in_person stays


def test_red_a_city_only_online_event_with_an_evidenced_city_keeps_its_format_flagged():
    page = E(URL, "own_page", "page", PAGE + "\nVenue: Leeds")
    v = dc.check_conference({}, row(event_format="online", venue_name=None), ctx(corpus=[page]))
    assert "event_format" not in v.row and "event_format" in flagged(v)


def test_red_course_carry_in_and_sessions_never_blank_the_format():
    course = row(event_type="course", schedule_type="local_centres", event_format="online", venue_name=None, city=None,
                 start_date=None, end_date=None)
    v = dc.check_conference({}, course, ctx(corpus=[E(URL, "own_page", "page", PAGE)]))
    assert "event_format" not in v.row and "event_format" in flagged(v)
    v = dc.check_conference({"event_format": "online"}, dict(course, event_format="in_person"),
                            ctx(corpus=[E(URL, "own_page", "page", PAGE)]))
    assert "event_format" not in v.row and ("event_format", dc.COURSE_CARRY_IN) in codes(v)
    sessions = [{"start_date": "2027-03-10", "end_date": "2027-03-10", "venue_name": "Romford Hospital", "city": "Romford"}]
    hub = row(event_type="course", schedule_type="sessions", event_format="online", venue_name=None, city=None)
    v = dc.check_conference({}, hub, ctx(corpus=[E(URL, "own_page", "page", PAGE)], sessions=sessions))
    assert "event_format" not in v.row and "event_format" in flagged(v)


def test_red_no_path_moves_a_non_null_format_to_null():
    for patch in ({"event_format": None}, {"event_format": ""}):
        v = dc.check_conference(patch, row(event_format="in_person"), ctx(writer="tool:x"))
        assert "event_format" not in v.row and "event_format" in flagged(v)
    for fmt in ("online", "in_person", "hybrid"):
        for base in ({}, {"venue_name": None, "city": None}, {"venue_name": "Location Online"}):
            v = dc.check_conference({}, row(event_format=fmt, **base), ctx(corpus=[E(URL, "own_page", "page", PAGE)]))
            assert v.row.get("event_format", fmt) is not None, (fmt, base)


def test_red_only_the_three_formats_are_stored():
    v = dc.check_conference({"event_format": "in-person"}, row(event_format="online", venue_name=None, city=None), ctx())
    assert "event_format" not in v.row and ("event_format", dc.FORMAT_INVALID) in codes(v)
    v = dc.check_conference({"event_format": "hybrid"}, row(event_format="online"), ctx())
    assert v.row["event_format"] == "hybrid"


def test_red_update_conference_never_writes_a_blank_format(monkeypatch, on):
    """the database path: neither the extractor's None (null guard) nor a rule blanks the stored format. RD6 changed this
    RD2 assertion (was: the 14-row recheck case writes 'hybrid'): with no online / hybrid statement on tonight's page the
    stored 'online' stays (flagged); with one, 'hybrid' is written."""
    r = row(event_format="online")
    sb = install(monkeypatch, conferences=[copy.deepcopy(r)], data_quarantine=[], contract_flags=[])
    page = E(URL, "own_page", "page", PAGE + "\nVenue: Hotel Bedruthan, Leeds")
    database.update_conference(1, {"event_format": None, "venue_name": "Hotel Bedruthan"}, ctx=ctx(corpus=[page]),
                               existing=copy.deepcopy(r))
    assert sb.tables["conferences"][0]["event_format"] == "online"
    assert not [x for x in sb.tables["data_quarantine"]
                if x.get("field") == "event_format" and (x.get("new_value") or {}).get("written") == "hybrid"]
    page = E(URL, "own_page", "page", PAGE + "\nVenue: Hotel Bedruthan, Leeds\nThis is a hybrid meeting.")
    database.update_conference(1, {"event_format": None, "venue_name": "Hotel Bedruthan"}, ctx=ctx(corpus=[page]),
                               existing=copy.deepcopy(sb.tables["conferences"][0]))
    assert sb.tables["conferences"][0]["event_format"] == "hybrid"
    q = [x for x in sb.tables["data_quarantine"] if x.get("field") == "event_format"]
    assert q and all(x["new_value"]["written"] == "hybrid" for x in q)


def test_red_a_venue_that_opens_with_a_marker_is_virtual_online_and_cleared():
    """RCPath #4608 (blanked by the recheck): 'Virtual event, United Kingdom Also of Interest ...' is no physical venue -
    rule F bullet 1, not 'hybrid'. A marker AFTER a real place ("Washington, D.C. & Online", DDW #3031) stays hybrid."""
    junk = "Virtual event, United Kingdom Also of Interest International Congress of"
    for fmt in (None, "online", "in_person"):
        v = dc.check_conference({}, row(venue_name=junk, city=None, event_format=fmt), ctx())
        assert v.row["venue_name"] is None and v.row.get("event_format", fmt) == "online", fmt
    v = dc.check_conference({}, row(venue_name="Virtual - online meeting London", city=None, event_format=None), ctx())
    assert v.row["venue_name"] is None and v.row["event_format"] == "online"
    # Level 2: beside a stored real city the venue is cleared but the stored format stays (never blanked, never guessed)
    v = dc.check_conference({}, row(venue_name="Virtual - online meeting London", city="London", event_format="in_person"),
                            ctx())
    assert v.row["venue_name"] is None and "event_format" not in v.row
    v = dc.check_conference({}, row(venue_name="Washington, D.C. & Online", city="Washington", event_format="hybrid"), ctx())
    assert "venue_name" not in v.row and "event_format" not in v.row
    v = dc.check_conference({"city": "Online"}, row(venue_name="Hotel Bedruthan", city=None, event_format="in_person"), ctx())
    assert v.row["event_format"] == "hybrid" and "venue_name" not in v.row and not v.row.get("city")
