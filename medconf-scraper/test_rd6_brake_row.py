"""RD6 fix wave on the RD4 mass-change brake (focused review of e778b6b..245f1a8). Fake Supabase client, no network.

B1  a row is held ALL-OR-NOTHING (no half-changed live row: new start + old end, new city + old region / country).
N3  an open held entry stands in for tonight's proposal only while it was held over the value stored now; approve / reject
    of a row that changed since closes the entry as 'superseded'.
N4  approving a held archive re-checks the archive rule (the row may have come back to the listing / got a future date).
N5  identical held entries are not recorded twice (parallel workers); a duplicate that slipped through is closed.
N6  one event's tier set staged twice in a session: only the last staged set is written.
"""
import datetime as dt
from datetime import timedelta

import pytest

import data_contract as dc
import database
import quarantine as Q
from test_database_contract import TIERS, conf_row, ctx
from test_rd4_brake import conf, held, install
from tools import held_changes as HC


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv(dc.ENV_SWITCH, raising=False)
    yield
    if database.brake_active():
        database.brake_end()
    database.set_run_id("")
    database.reset_brake_report()


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "14")


def _rows(n=20, **kw):
    return [conf_row(id=i, event_type="conference", conference_name=f"Meeting {i}", **kw) for i in range(1, n + 1)]


def _dates_case(monkeypatch):
    """20 live rows stored 10-11 Mar 2027; rows 1-5 re-read move start_date to 9 Mar; row 6 moves to 4-5 Jan 2027."""
    sb = install(monkeypatch, rows=_rows())
    database.brake_begin(14)
    for i in range(1, 6):
        database.update_conference(i, {"start_date": "2027-03-09"})
    database.update_conference(6, {"start_date": "2027-01-04", "end_date": "2027-01-05"})
    out = database.brake_end()
    return sb, out


# ============================================================================================ B1: all-or-nothing per row

def test_rd6_b1_dates_never_go_live_half_changed(monkeypatch):
    sb, out = _dates_case(monkeypatch)
    # before RD6: start 2027-03-10 (held) + end 2027-01-05 (applied) on the live row
    assert (conf(sb, 6)["start_date"], conf(sb, 6)["end_date"]) == ("2027-03-10", "2027-03-11")
    tied = {r["field"]: r["new_value"].get("tied_to") for r in held(sb) if r["conference_id"] == 6}
    assert tied == {"start_date": None, "end_date": "start_date"}
    # counting: the tied end_date did not count against its own limit and is not reported as braked
    assert out["lines"] == ["BRAKE source 14 start_date: 6 change(s) held (live 20, limit 4)"]
    assert [b["field"] for b in out["braked"]] == ["start_date"]
    assert len({r["new_value"]["group"] for r in held(sb) if r["conference_id"] == 6}) == 1


def test_rd6_b1_city_never_goes_live_beside_a_held_region(monkeypatch):
    sb = install(monkeypatch, rows=_rows(region="Yorkshire and the Humber"))
    s = database.brake_begin(14)
    for i in range(1, 7):
        ex = dict(conf(sb, i))
        payload = {"region": "Yorkshire"}
        if i == 6:
            payload = {"city": "Manchester", "region": "North West"}
        database._brake_stage_conference(s, i, 14, dict(payload, updated_at="x"), ex, [])
    database.brake_end()
    assert (conf(sb, 6)["city"], conf(sb, 6)["region"]) == ("Leeds", "Yorkshire and the Humber")
    tied = {r["field"]: r["new_value"].get("tied_to") for r in held(sb) if r["conference_id"] == 6}
    assert tied == {"city": "region", "region": None}


def test_rd6_b1_city_never_goes_live_beside_a_held_country(monkeypatch):
    """the ISUOG "London + Belgium" class: country held on 6 rows, the city of one of them moving."""
    sb = install(monkeypatch, rows=_rows(city="Brussels", venue_name=None, country="Belgium"))
    s = database.brake_begin(14)
    for i in range(1, 7):
        payload = {"country": "Kingdom of Belgium"} if i < 6 else {"city": "London", "country": "United Kingdom"}
        database._brake_stage_conference(s, i, 14, dict(payload, updated_at="x"), dict(conf(sb, i)), [])
    database.brake_end()
    assert (conf(sb, 6)["city"], conf(sb, 6)["country"]) == ("Brussels", "Belgium")
    tied = {r["field"]: r["new_value"].get("tied_to") for r in held(sb) if r["conference_id"] == 6}
    assert tied == {"city": "country", "country": None}


def test_rd6_b1_rows_without_a_held_field_still_apply(monkeypatch):
    sb = install(monkeypatch, rows=_rows())
    database.brake_begin(14)
    for i in range(1, 6):
        database.update_conference(i, {"start_date": "2027-03-09"})
    database.update_conference(7, {"end_date": "2027-03-12"})          # its own row holds nothing
    database.brake_end()
    assert conf(sb, 7)["end_date"] == "2027-03-12"


def test_rd6_b1_approve_the_parent_applies_the_tied_group_together(monkeypatch):
    sb, _ = _dates_case(monkeypatch)
    rows = HC.select(sb, source=14, field="start_date")
    assert {(r["conference_id"], r["field"]) for r in rows} >= {(6, "start_date"), (6, "end_date")}
    res = HC.approve(database, sb, rows, apply=True)
    assert res["counts"] == {"applied": 7}
    assert (conf(sb, 6)["start_date"], conf(sb, 6)["end_date"]) == ("2027-01-04", "2027-01-05")
    assert {r["decision"] for r in held(sb)} == {"approved"}


def test_rd6_b1_approve_the_tied_field_takes_its_whole_row(monkeypatch):
    sb, _ = _dates_case(monkeypatch)
    rows = HC.select(sb, source=14, field="end_date")
    assert sorted((r["conference_id"], r["field"]) for r in rows) == [(6, "end_date"), (6, "start_date")]
    HC.approve(database, sb, rows, apply=True)
    assert (conf(sb, 6)["start_date"], conf(sb, 6)["end_date"]) == ("2027-01-04", "2027-01-05")
    assert conf(sb, 1)["start_date"] == "2027-03-10"                    # other rows' groups untouched


def test_rd6_b1_approve_is_cas_per_row_nothing_of_a_changed_row_is_written(monkeypatch):
    sb, _ = _dates_case(monkeypatch)
    conf(sb, 6)["end_date"] = "2027-03-12"                              # the row changed since the hold
    res = HC.approve(database, sb, HC.select(sb, source=14, field="start_date"), apply=True)
    assert res["counts"] == {"applied": 5, "changed_since": 2}
    assert (conf(sb, 6)["start_date"], conf(sb, 6)["end_date"]) == ("2027-03-10", "2027-03-12")   # start NOT applied alone
    assert {r["decision"] for r in held(sb) if r["conference_id"] == 6} == {"superseded"}


def test_rd6_b1_reject_decides_the_tied_group_together(monkeypatch):
    sb, _ = _dates_case(monkeypatch)
    res = HC.reject(sb, HC.select(sb, source=14, field="start_date"), apply=True, db=database)
    assert res["counts"] == {"rejected": 7}
    assert {r["decision"] for r in held(sb)} == {"rejected"}
    assert (conf(sb, 6)["start_date"], conf(sb, 6)["end_date"]) == ("2027-03-10", "2027-03-11")


def test_rd6_b1_a_change_already_held_holds_the_rest_of_its_row(monkeypatch):
    sb, _ = _dates_case(monkeypatch)
    database.set_run_id("scraper-20261213")
    database.brake_begin(14)
    database.update_conference(1, {"start_date": "2027-03-09", "booking_url": "https://x.org/new1"})   # start still held
    out = database.brake_end()
    assert out["skipped_held"] == 1 and conf(sb, 1).get("booking_url") is None
    b = [r for r in held(sb) if r["conference_id"] == 1 and r["field"] == "booking_url"]
    assert len(b) == 1 and b[0]["new_value"]["tied_to"] == "start_date"


def test_rd6_b1_course_session_set_holds_its_parent_dates_and_summaries(monkeypatch, on):
    sessions = [{"id": f"s{i}", "course_id": i, "start_date": "2027-03-10", "end_date": "2027-03-11", "city": "Leeds"}
                for i in range(1, 7)]
    sb = install(monkeypatch, course_sessions=[dict(x) for x in sessions], pricing_tiers=[])
    s = database.brake_begin(14)
    for i in range(1, 7):
        r = conf_row(id=i)
        database.replace_course_sessions(i, [{"start_date": "2027-06-10", "end_date": "2027-06-11", "city": "York"}],
                                         ctx=ctx(corpus=[]), conf=r)
    conf(sb, 1)["location_count"] = 1
    ex = dict(conf(sb, 1))
    database._brake_stage_conference(s, 1, 14, {"start_date": "2027-06-10", "end_date": "2027-06-11", "city": "York",
                                                "location_count": 2, "updated_at": "x"}, ex, [])
    database.brake_end()
    assert (conf(sb, 1)["start_date"], conf(sb, 1)["city"]) == ("2027-03-10", "Leeds")
    tied = {r["field"]: r["new_value"].get("tied_to") for r in held(sb) if r["conference_id"] == 1}
    assert tied == {"course_sessions": None, "start_date": "course_sessions", "end_date": "course_sessions",
                    "city": "course_sessions", "location_count": "course_sessions"}
    res = HC.approve(database, sb, HC.select(sb, source=14, field="course_sessions"), apply=True)
    assert set(res["counts"]) == {"applied"}
    assert (conf(sb, 1)["start_date"], conf(sb, 1)["city"], conf(sb, 1)["location_count"]) == ("2027-06-10", "York", 2)
    assert {x["start_date"] for x in sb.tables["course_sessions"] if x["course_id"] == 1} == {"2027-06-10"}


# ============================================================================================ N3: stale open entries

def _hold_urls(monkeypatch):
    sb = install(monkeypatch)
    database.brake_begin(14)
    for i in range(1, 6):
        database.update_conference(i, {"booking_url": f"https://x.org/B{i}"})
    database.brake_end()
    assert len(held(sb)) == 5
    return sb


def test_rd6_n3_a_stale_open_entry_no_longer_blocks_the_correct_value(monkeypatch):
    sb = _hold_urls(monkeypatch)                                         # A -> B held
    conf(sb, 1)["booking_url"] = "https://x.org/C1"                       # later: A -> C applied
    database.set_run_id("scraper-20261214")
    database.brake_begin(14)
    database.update_conference(1, {"booking_url": "https://x.org/B1"})    # the page is back on B
    out = database.brake_end()
    assert out["skipped_held"] == 0 and conf(sb, 1)["booking_url"] == "https://x.org/B1"


def test_rd6_n3_an_open_entry_over_the_stored_value_still_stands(monkeypatch):
    sb = _hold_urls(monkeypatch)
    database.brake_begin(14)
    database.update_conference(1, {"booking_url": "https://x.org/B1"})
    assert database.brake_end()["skipped_held"] == 1 and conf(sb, 1)["booking_url"] == "https://x.org/b1"


def test_rd6_n3_approve_and_reject_close_a_changed_row_as_superseded(monkeypatch):
    sb = _hold_urls(monkeypatch)
    conf(sb, 1)["booking_url"] = "https://x.org/C1"
    conf(sb, 2)["booking_url"] = "https://x.org/C2"
    res = HC.approve(database, sb, [r for r in HC.select(sb, source=14, field="booking_url") if r["conference_id"] == 1],
                     apply=True)
    assert res["counts"] == {"changed_since": 1} and conf(sb, 1)["booking_url"] == "https://x.org/C1"
    res = HC.reject(sb, [r for r in HC.select(sb, source=14, field="booking_url") if r["conference_id"] in (2, 3)],
                    apply=True, db=database)
    assert res["counts"] == {"superseded": 1, "rejected": 1}
    dec = {r["conference_id"]: r.get("decision") for r in held(sb)}
    assert dec == {1: "superseded", 2: "superseded", 3: "rejected", 4: None, 5: None}
    assert HC.select(sb, source=14, field="booking_url") and all(r["conference_id"] in (4, 5)
                                                                for r in HC.select(sb, source=14, field="booking_url"))


def test_rd6_n3_superseded_is_a_valid_decision():
    assert "superseded" in Q.HELD_DECISIONS


def test_rd6_n3_migration_check_allows_superseded():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    mig = (root / "supabase/migrations/20261211000001_quarantine_held.sql").read_text()
    assert "'superseded'" in mig and "IF NOT EXISTS" in mig
    schema = (root / "supabase_schema.sql").read_text()
    assert "'approved','rejected','superseded'" in schema.replace(" ", "")


# ============================================================================================ N4: held archive re-check

def _archive_case(monkeypatch):
    old = (dt.datetime.utcnow() - timedelta(days=30)).isoformat()
    rows = [conf_row(id=i, start_date=None, end_date=None, last_seen_at=old, last_detail_at=old) for i in range(1, 7)]
    rows += [conf_row(id=i) for i in range(7, 21)]
    sb = install(monkeypatch, rows=rows, course_sessions=[], contract_flags=[], scraper_sources=[{"id": 14}],
                 scraper_logs=[{"id": 1, "source_id": 14, "status": "success", "run_started_at": dt.datetime.utcnow().isoformat()}])
    assert database.archive_stale_conferences(14) == 0 and len(held(sb)) == 6
    return sb


def test_rd6_n4_approving_a_held_archive_rechecks_the_archive_rule(monkeypatch):
    sb = _archive_case(monkeypatch)
    conf(sb, 1)["last_seen_at"] = dt.datetime.utcnow().isoformat()        # back in the listing
    conf(sb, 2).update(start_date="2027-09-01", end_date="2027-09-02", last_detail_outcome="ok")   # future, page fine
    conf(sb, 3).update(start_date="2027-09-01", end_date="2027-09-02", last_detail_outcome="error_page")  # future, gone
    res = HC.approve(database, sb, HC.select(sb, source=14, field="archived"), apply=True)
    assert res["counts"] == {"applied": 4, "changed_since": 2}
    assert [conf(sb, i)["archived"] for i in range(1, 7)] == [False, False, True, True, True, True]
    dec = {r["conference_id"]: r["decision"] for r in held(sb)}
    assert dec[1] == dec[2] == "superseded" and dec[3] == "approved"


def test_rd6_n4_a_course_with_a_future_session_is_not_archived_by_an_old_approval(monkeypatch):
    sb = _archive_case(monkeypatch)
    sb.tables["course_sessions"].append({"id": "f1", "course_id": 4, "start_date": "2027-10-01", "end_date": "2027-10-01"})
    HC.approve(database, sb, HC.select(sb, source=14, field="archived"), apply=True)
    assert conf(sb, 4)["archived"] is False and conf(sb, 5)["archived"] is True


def test_rd6_n4_list_shows_the_age_of_the_hold():
    now = dt.datetime(2026, 12, 20, tzinfo=dt.timezone.utc)
    assert HC._age({"held_at": "2026-12-11T05:00:00+00:00"}, now) == "8d"
    assert HC._age({"held_at": "2026-12-19T01:00:00+00:00"}, now) == "23h"
    assert HC._age({"held_at": None}, now) == "?"
    line = HC.describe({"id": 1, "run_id": "r", "conference_id": 2, "field": "archived", "old_value": False,
                        "new_value": {"written": True}, "reason_code": "archive_stale", "held_at": "2000-01-01T00:00:00"})
    assert "held " in line and "d ago" in line


# ============================================================================================ N5: duplicates

def test_rd6_n5_identical_open_entries_are_not_recorded_twice(monkeypatch):
    sb = _archive_case(monkeypatch)
    monkeypatch.setattr(Q, "held_index", lambda *a, **k: {})            # a parallel worker that read before the first wrote
    assert database.archive_stale_conferences(14) == 0
    assert len(held(sb)) == 6


def test_rd6_n5_a_duplicate_that_slipped_through_is_closed_at_decision_time(monkeypatch):
    sb = _archive_case(monkeypatch)
    monkeypatch.setattr(Q, "held_index", lambda *a, **k: {})
    monkeypatch.setattr(Q, "_open_held_identities", lambda client, ids: set())   # the true race: both inserted
    database.archive_stale_conferences(14)
    assert len(held(sb)) == 12
    rows = HC.select(sb, source=14, field="archived")
    keep, dups = HC.split_duplicates(rows)
    assert len(keep) == 6 and len(dups) == 6
    res = HC.approve(database, sb, rows, apply=True)
    assert res["counts"] == {"applied": 6, "duplicate": 6}
    assert {r["decision"] for r in held(sb)} == {"approved", "superseded"} and not [r for r in held(sb) if not r.get("decided_at")]
    assert all(conf(sb, i)["archived"] is True for i in range(1, 7))


def test_rd6_n5_reject_closes_duplicates_too(monkeypatch):
    sb = _archive_case(monkeypatch)
    monkeypatch.setattr(Q, "held_index", lambda *a, **k: {})
    monkeypatch.setattr(Q, "_open_held_identities", lambda client, ids: set())
    database.archive_stale_conferences(14)
    res = HC.reject(sb, HC.select(sb, source=14, field="archived"), apply=True, db=database)
    assert res["counts"] == {"rejected": 6, "duplicate": 6}


# ============================================================================================ N6: a tier set staged twice

def test_rd6_n6_only_the_last_staged_tier_set_of_an_event_is_written(monkeypatch):
    stored = [dict(TIERS()[0], id=1, conference_id=1)]
    sb = install(monkeypatch, pricing_tiers=[dict(t) for t in stored])
    s = database.brake_begin(14)
    b = [dict(TIERS()[0], tier_label="Trainee", price_gbp=150, conference_id=1)]
    c = [dict(TIERS()[0], tier_label="Consultant", price_gbp=300, conference_id=1)]
    for rows in (b, c):
        database._brake_stage_tiers(s, 1, 14, None, counted=True, old=stored, rows=rows, delete_ids=[1], reason="replaced")
    database.brake_end()
    assert [t["tier_label"] for t in sb.tables["pricing_tiers"]] == ["Consultant"]


def test_rd6_n6_rows_added_beside_after_the_last_set_still_run(monkeypatch):
    sb = install(monkeypatch, pricing_tiers=[])
    s = database.brake_begin(14)
    a = [dict(TIERS()[0], tier_label="Trainee", price_gbp=150, conference_id=2)]
    d = [dict(TIERS()[0], tier_label="Student", price_gbp=50, conference_id=2)]
    database._brake_stage_tiers(s, 2, 14, None, counted=True, old=[], rows=a, reason="filled")
    database._brake_stage_tiers(s, 2, 14, None, counted=True, old=[], rows=d, reason="filled", keep_old=True)
    database.brake_end()
    assert sorted(t["tier_label"] for t in sb.tables["pricing_tiers"]) == ["Student", "Trainee"]
