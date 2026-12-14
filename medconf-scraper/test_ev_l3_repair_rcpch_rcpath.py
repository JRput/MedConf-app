"""EV-L3 repair tool (tools/repair_online_location.py): planning from the fixed readers, reviewed ids only, and the write path
(database.patch_conference under the contract: CAS, removed values copied to data_quarantine). No network, no real database."""
from pathlib import Path

import pytest

import data_contract as dc
import database
from evidence import EvidenceText as E
from test_fw5_review_fixes import install
from tools import repair_online_location as T

FIX = Path(__file__).parent / "test_fixtures" / "ev_l3"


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


AAC = {"id": 3128, "source_id": 31, "conference_name": "Advisory Appointments Committee (AAC) Training Day (online) - March",
       "event_type": "workshop", "start_date": "2027-03-10", "end_date": None, "archived": False, "is_on_demand": False,
       "source_url": "https://www.rcpch.ac.uk/news-events/events/advisory-appointments-committee-aac-training-day-online-march",
       "event_format": "in_person", "venue_name": None, "city": "London", "region": None, "country": None}


def test_reviewed_ids_are_the_rcpch_and_rcpath_rows_only():
    assert set(T.REVIEWED.values()) == {26, 31}
    assert set(T.REVIEWED) == {2997, 3128, 3131, 3133, 5984, 5985, 5986, 5987}
    with pytest.raises(SystemExit):
        T.main(["--ids", "3128,9999"])


def test_plan_online_clears_the_place():
    target = T.plan(AAC, {"event_format": "online", "venue_name": None, "city": None, "region": None})
    assert target == {"event_format": "online", "venue_name": None, "city": None, "region": None, "country": None}
    assert T.changes(AAC, target) == {"event_format": "online", "city": None}


def test_plan_nothing_read_changes_nothing():
    assert T.plan(AAC, {}) == {} and T.changes(AAC, {}) == {}
    assert T.plan(AAC, {"event_format": None, "venue_name": None, "city": None}) == {}


def test_read_place_rcpch_and_rcpath_fixtures(pw_page):
    r = T.read_place(31, (FIX / "rcpch_aac_online_2026-12-14.html").read_text(), pw_page)
    assert r["event_format"] == "online" and r["city"] is None
    r = T.read_place(26, (FIX / "rcpath_topics_infection_2026-12-14.html").read_text(), pw_page)
    target = T.plan({"conference_name": "52nd Topics in Infection"}, r)
    assert target == {"event_format": "in_person", "venue_name": "Cavendish Venues, 44 Hallam Street", "city": "London",
                      "region": "London", "country": "United Kingdom"}
    r = T.read_place(26, (FIX / "rcpath_baup_virtual_2026-12-14.html").read_text(), pw_page)
    assert T.plan({}, r)["event_format"] == "online"


def test_patch_copies_removed_values_and_is_compare_and_swap(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "all")
    sb = install(monkeypatch, conferences=[dict(AAC)], data_quarantine=[], contract_flags=[])
    target = T.plan(AAC, {"event_format": "online"})
    ctx = database.tool_context("repair_online_location", 31, corpus=[E(AAC["source_url"], "own_page", "page",
                                                                        "AAC Training Day - March\nLocation\nOnline")])
    stale = {k: AAC[k] for k in T.PLACE} | {"city": "Leeds"}
    assert not database.patch_conference(3128, dict(target), expected=stale, ctx=ctx)       # changed since read: no write
    assert sb.tables["conferences"][0]["city"] == "London"
    assert database.patch_conference(3128, dict(target), expected={k: AAC[k] for k in T.PLACE}, ctx=ctx)
    stored = sb.tables["conferences"][0]
    assert stored["event_format"] == "online" and stored["city"] is None
    copies = {(q["field"], str(q["old_value"])) for q in sb.tables["data_quarantine"]}
    assert ("city", "London") in copies and ("event_format", "in_person") in copies
