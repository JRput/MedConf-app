"""RD4 mass-change brake (owner decision 2026-12-11 item 8, standing rule R8). Fake Supabase client, no network.

"If a run would change the same field on more than 10 % of a source's live events (minimum 5 rows), hold those changes (not
applied, kept in the holding table as "held") and list them in the run report for the owner. They apply only after approval,
by source and field. This applies to every field, nightly and one-off runs alike."
"""
import datetime as dt
import logging
from datetime import date, timedelta

import pytest

import data_contract as dc
import database
import main as main_mod
import quarantine as Q
from test_database_contract import TIERS, URL, conf_row, ctx
from test_database_fake import FakeSB
from tools import held_changes as HC
from tools import purge_quarantine as PQ
from tools import restore_quarantine as RQ

HELD_COLS = {"held_at", "decided_at", "decision"}


def install(monkeypatch, n_live=20, held_cols=True, rows=None, **tables):
    rows = rows if rows is not None else [conf_row(id=i, booking_url=f"https://x.org/b{i}", conference_name=f"Course {i}")
                                          for i in range(1, n_live + 1)]
    sb = FakeSB({"conferences": rows, "data_quarantine": [], **tables},
                missing_columns=None if held_cols else {"data_quarantine": HELD_COLS})
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": False, "course_sessions": False})
    monkeypatch.setattr(database, "_DESC_QUALITY_COLUMN", {"conferences": False})
    monkeypatch.setattr(database, "_DETAIL_COLUMNS", {"conferences": True})
    monkeypatch.setattr(database, "_REPLACE_RPC", {})
    monkeypatch.setattr(database, "_SOURCE_FACTS", {})
    monkeypatch.setattr(database, "_FLAGS_MISSING", set(), raising=False)
    monkeypatch.setattr(database, "_OPEN_FLAGS", {}, raising=False)
    Q._AVAILABLE.clear()
    Q._HELD_AVAILABLE.clear()
    database.reset_contract_stats()
    database.reset_brake_report()
    database.set_run_id("scraper-20261212")
    return sb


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


def conf(sb, i):
    return next(r for r in sb.tables["conferences"] if r["id"] == i)


def held(sb):
    return [r for r in sb.tables.get("data_quarantine", []) if r.get("held_at")]


def change_urls(ids, ctx_=None):
    for i in ids:
        if ctx_ is None:
            database.update_conference(i, {"booking_url": f"https://x.org/new{i}"})
        else:
            database.update_conference(i, {"booking_url": f"https://x.org/new{i}"}, ctx=ctx_)


# ============================================================================================ the limit itself

def test_limit_is_more_than_ten_percent_and_at_least_five():
    assert database.brake_limit(20) == 4 and not database.brake_trips(4, 20) and database.brake_trips(5, 20)
    assert database.brake_limit(100) == 10 and not database.brake_trips(10, 100) and database.brake_trips(11, 100)
    assert database.brake_limit(55) == 5 and not database.brake_trips(5, 55) and database.brake_trips(6, 55)
    assert database.brake_limit(0) == 4 and database.brake_trips(5, 0)
    assert database.brake_limit(None) == 4


def test_report_line_format():
    assert database.brake_line(14, "city", 12, 80, 8) == "BRAKE source 14 city: 12 change(s) held (live 80, limit 8)"


# ============================================================================================ trigger

def test_four_changes_on_a_twenty_event_source_apply(monkeypatch):
    sb = install(monkeypatch)
    database.brake_begin(14)
    change_urls([1, 2, 3, 4])
    assert conf(sb, 1)["booking_url"] == "https://x.org/b1"            # staged, not yet written
    out = database.brake_end()
    assert [conf(sb, i)["booking_url"] for i in (1, 2, 3, 4)] == [f"https://x.org/new{i}" for i in (1, 2, 3, 4)]
    assert out["braked"] == [] and out["lines"] == [] and held(sb) == []


def test_five_changes_on_a_twenty_event_source_are_all_held(monkeypatch, caplog):
    sb = install(monkeypatch)
    database.brake_begin(14)
    change_urls([1, 2, 3, 4, 5])
    with caplog.at_level(logging.WARNING, logger="database"):
        out = database.brake_end()
    assert [conf(sb, i)["booking_url"] for i in range(1, 6)] == [f"https://x.org/b{i}" for i in range(1, 6)]   # live unchanged
    h = held(sb)
    assert len(h) == 5 and {r["field"] for r in h} == {"booking_url"} and {r["source_id"] for r in h} == {14}
    one = next(r for r in h if r["conference_id"] == 3)
    assert one["old_value"] == "https://x.org/b3" and one["new_value"]["written"] == "https://x.org/new3"
    assert one["reason_code"] == "replaced" and one["run_id"] == "scraper-20261212" and one["new_value"]["held"]["limit"] == 4
    assert out["lines"] == ["BRAKE source 14 booking_url: 5 change(s) held (live 20, limit 4)"]
    assert "BRAKE source 14 booking_url: 5 change(s) held (live 20, limit 4)" in caplog.text
    assert main_mod.brake_lines() == ["BRAKE source 14 booking_url: 5 change(s) held (live 20, limit 4)"]


def test_ten_percent_boundary_on_a_hundred_event_source(monkeypatch):
    sb = install(monkeypatch, n_live=100)
    database.brake_begin(14)
    change_urls(range(1, 11))
    database.brake_end()
    assert all(conf(sb, i)["booking_url"] == f"https://x.org/new{i}" for i in range(1, 11)) and held(sb) == []
    database.brake_begin(14)
    change_urls(range(11, 22))
    out = database.brake_end()
    assert all(conf(sb, i)["booking_url"] == f"https://x.org/b{i}" for i in range(11, 22)) and len(held(sb)) == 11
    assert out["lines"] == ["BRAKE source 14 booking_url: 11 change(s) held (live 100, limit 10)"]


def test_other_fields_of_a_held_row_are_held_with_it(monkeypatch):
    """RD6 (B1) changed this RD4 assertion: a row is held ALL-OR-NOTHING - the organiser_url of a row whose booking_url is
    held no longer goes live on its own (it is held tied to booking_url); rows with no held field still apply."""
    sb = install(monkeypatch)
    database.brake_begin(14)
    for i in range(1, 6):
        database.update_conference(i, {"booking_url": f"https://x.org/new{i}", **({"organiser_url": "https://org.example"} if i == 1 else {})})
    database.update_conference(9, {"organiser_url": "https://org9.example"})
    database.brake_end()
    assert conf(sb, 1).get("organiser_url") is None and conf(sb, 1)["booking_url"] == "https://x.org/b1"
    tied = {r["field"]: r["new_value"].get("tied_to") for r in held(sb) if r["conference_id"] == 1}
    assert tied == {"booking_url": None, "organiser_url": "booking_url"}
    assert conf(sb, 9)["organiser_url"] == "https://org9.example"


def test_fills_count_and_are_held_as_filled(monkeypatch):
    rows = [conf_row(id=i, booking_url=None) for i in range(1, 21)]
    sb = install(monkeypatch, rows=rows)
    database.brake_begin(14)
    change_urls([1, 2, 3, 4, 5])
    database.brake_end()
    assert all(conf(sb, i)["booking_url"] is None for i in range(1, 6))
    assert {r["reason_code"] for r in held(sb)} == {"filled"} and {r["old_value"] for r in held(sb)} == {None}


def test_inserts_and_refused_proposals_do_not_count(monkeypatch, on):
    sb = install(monkeypatch)
    database.brake_begin(14, live=20)
    for n in range(6):                         # new events + their follow-up writes this run: not changes
        cid = database.insert_conference({"source_id": 14, "conference_name": f"AKI Course 2027 part {n}", "source_url": f"{URL}/{n}",
                                          "start_date": "2027-03-10", "end_date": "2027-03-11", "event_type": "course"},
                                         ctx=ctx())
        database.update_conference(cid, {"booking_url": f"https://x.org/n{n}"}, ctx=ctx())
        assert conf(sb, cid)["booking_url"] == f"https://x.org/n{n}"          # written at once
    for i in range(5, 15):                     # refused proposals (not a URL): nothing changes, nothing counts
        database.update_conference(i, {"booking_url": "javascript:void(0)"}, ctx=ctx())
    change_urls([1, 2, 3, 4], ctx())           # 4 real changes on 20 live: under the limit
    out = database.brake_end()
    assert out["braked"] == [] and held(sb) == []
    assert all(conf(sb, i)["booking_url"] == f"https://x.org/new{i}" for i in (1, 2, 3, 4))
    assert all(conf(sb, i)["booking_url"] == f"https://x.org/b{i}" for i in range(5, 15))


def test_contract_on_change_copy_becomes_the_held_entry(monkeypatch, on):
    sb = install(monkeypatch)
    database.brake_begin(14)
    change_urls([1, 2, 3, 4, 5, 6], ctx())
    database.brake_end()
    h = held(sb)
    plain = [r for r in sb.tables["data_quarantine"] if not r.get("held_at") and r["field"] == "booking_url"]
    assert len(h) == 6 and plain == []                                  # one entry per change, no stray "replaced" copy
    assert all(r["writer"] == "scraper" and r["new_value"]["proposed"] == r["new_value"]["written"] for r in h)


def test_live_count_is_measured_once_and_excludes_rows_inserted_this_run(monkeypatch):
    sb = install(monkeypatch, n_live=20)
    database.brake_begin(14)
    for n in range(30):                         # 30 inserts would lift a live count taken at the end to 50 (limit 5)
        database.insert_conference({"source_id": 14, "conference_name": f"New {n}", "source_url": f"{URL}/n{n}"})
    change_urls([1, 2, 3, 4, 5])
    out = database.brake_end()
    assert out["lines"] == ["BRAKE source 14 booking_url: 5 change(s) held (live 20, limit 4)"]


# ============================================================================================ sets: one field each

def test_tier_set_changes_count_once_per_event(monkeypatch, on):
    sb = install(monkeypatch, pricing_tiers=[])
    database.brake_begin(14)
    for i in range(1, 6):                       # five events get a price list (two tiers each): one change per event
        two = [dict(t) for t in TIERS()][:1] + [dict(TIERS()[0], tier_label="Trainee", price_gbp=150)]
        database.replace_pricing_tiers(i, two, ctx=ctx(), conf=conf_row(id=i))
    assert sb.tables["pricing_tiers"] == []
    out = database.brake_end()
    assert sb.tables["pricing_tiers"] == []
    h = held(sb)
    assert len(h) == 5 and {r["field"] for r in h} == {"pricing_tiers"} and {r["table_name"] for r in h} == {"pricing_tiers"}
    assert all(len(r["new_value"]["proposed"]) == 2 and r["old_value"] == [] for r in h)
    assert out["lines"] == ["BRAKE source 14 pricing_tiers: 5 change(s) held (live 20, limit 4)"]


def test_tier_set_under_the_limit_is_written(monkeypatch, on):
    sb = install(monkeypatch, pricing_tiers=[])
    database.brake_begin(14)
    for i in range(1, 5):
        database.replace_pricing_tiers(i, [dict(TIERS()[0])], ctx=ctx(), conf=conf_row(id=i))
    database.brake_end()
    assert sorted(t["conference_id"] for t in sb.tables["pricing_tiers"]) == [1, 2, 3, 4] and held(sb) == []


def test_remediator_tier_rpc_is_staged_and_held(monkeypatch):
    sb = install(monkeypatch, pricing_tiers=[])
    calls = []
    sb.rpcs[database.INSERT_TIERS_RPC] = lambda a: calls.append(a) or len(a["p_tiers"])
    rctx = dc.ContractContext(14, "remediator")
    database.brake_begin(14, writer="remediator")
    for i in range(1, 6):
        assert database.remediator_insert_tiers(i, [{"tier_label": "Delegate", "price_gbp": 100, "currency": "GBP",
                                                     "evidence_url": URL, "evidence_identity": "own_page"}], rctx) == 1
    out = database.brake_end()
    assert calls == [] and len(held(sb)) == 5 and {r["new_value"]["kind"] for r in held(sb)} == {"rpc"}
    assert out["lines"] == ["BRAKE source 14 pricing_tiers: 5 change(s) held (live 20, limit 4)"]
    res = HC.approve(database, sb, HC.select(sb, source=14, field="pricing_tiers"), apply=True)
    assert res["counts"] == {"applied": 5} and sorted(t["conference_id"] for t in sb.tables["pricing_tiers"]) == [1, 2, 3, 4, 5]


def test_session_set_changes_count_once_per_course_and_hold_their_tiers(monkeypatch, on):
    sessions = [{"id": f"s{i}", "course_id": i, "start_date": "2027-03-10", "end_date": "2027-03-11", "city": "Leeds"}
                for i in range(1, 7)]
    sb = install(monkeypatch, course_sessions=[dict(s) for s in sessions], pricing_tiers=[])
    database.brake_begin(14)
    for i in range(1, 7):
        r = conf_row(id=i)
        new = [{"start_date": "2027-03-10", "end_date": "2027-03-11", "city": "Leeds"},
               {"start_date": "2027-06-10", "end_date": "2027-06-11", "city": "York"}]
        aligned, carried = database.replace_course_sessions(i, new, ctx=ctx(corpus=[]), conf=r)
        assert all(a and a.get("id") for a in aligned) and carried == []
        database.replace_pricing_tiers(i, [dict(TIERS()[0], session_id=aligned[1]["id"])], ctx=ctx(), conf=r)
    out = database.brake_end()
    assert sorted(s["id"] for s in sb.tables["course_sessions"]) == [f"s{i}" for i in range(1, 7)]   # live sessions unchanged
    assert sb.tables["pricing_tiers"] == []
    h = held(sb)
    assert len(h) == 6 and {r["field"] for r in h} == {"course_sessions"}
    assert all(len(r["new_value"]["proposed"]) == 2 and len(r["new_value"]["tiers"]) == 1 for r in h)
    assert "BRAKE source 14 course_sessions: 6 change(s) held (live 20, limit 4)" in out["lines"]


def test_session_set_under_the_limit_is_written_with_its_tiers(monkeypatch, on):
    sessions = [{"id": f"s{i}", "course_id": i, "start_date": "2027-03-10", "end_date": "2027-03-11", "city": "Leeds"}
                for i in range(1, 3)]
    sb = install(monkeypatch, course_sessions=[dict(s) for s in sessions], pricing_tiers=[])
    database.brake_begin(14)
    for i in (1, 2):
        r = conf_row(id=i)
        aligned, _ = database.replace_course_sessions(i, [{"start_date": "2027-06-10", "end_date": "2027-06-11", "city": "York"}],
                                                      ctx=ctx(corpus=[]), conf=r)
        database.replace_pricing_tiers(i, [dict(TIERS()[0], session_id=aligned[0]["id"])], ctx=ctx(), conf=r)
    database.brake_end()
    got = {s["course_id"]: s["id"] for s in sb.tables["course_sessions"]}
    assert set(got) == {1, 2} and "s1" not in got.values()
    assert sorted((t["conference_id"], t["session_id"]) for t in sb.tables["pricing_tiers"]) == sorted(got.items())


def test_finished_sessions_dropping_is_not_a_change(monkeypatch, on):
    past = (date.today() - timedelta(days=3)).isoformat()
    future = {"start_date": "2027-06-10", "end_date": "2027-06-11", "city": "York"}
    sb = install(monkeypatch, course_sessions=[], pricing_tiers=[])
    for i in range(1, 7):                      # the future session as the writer stores it (normalised columns included)
        sb.tables["course_sessions"] += [{"id": f"p{i}", "course_id": i, "start_date": past, "end_date": past, "city": "Leeds"},
                                         dict(database._session_rows(i, [dict(future)])[0], id=f"f{i}")]
    database.brake_begin(14)
    for i in range(1, 7):
        database.replace_course_sessions(i, [{"start_date": "2027-06-10", "end_date": "2027-06-11", "city": "York"}],
                                         ctx=ctx(corpus=[]), conf=conf_row(id=i))
    assert len(sb.tables["course_sessions"]) == 6                       # written at once: calendar bookkeeping
    assert database.brake_end()["braked"] == [] and held(sb) == []


# ============================================================================================ held entries in the holding table

def _hold_five(monkeypatch, **kw):
    sb = install(monkeypatch, **kw)
    database.brake_begin(14)
    change_urls([1, 2, 3, 4, 5])
    database.brake_end()
    assert len(held(sb)) == 5
    return sb


def test_held_entries_are_never_purged_before_a_decision(monkeypatch):
    sb = _hold_five(monkeypatch)
    for r in sb.tables["data_quarantine"]:
        r["expires_at"] = "2000-01-01T00:00:00+00:00"
    assert Q.expired(sb) == [] and PQ.purge(sb, apply=True)["deleted"] == 0 and len(held(sb)) == 5
    Q.mark_decided(sb, [held(sb)[0]["id"]], "rejected")
    sb.tables["data_quarantine"][0]["expires_at"] = "2000-01-01T00:00:00+00:00"
    assert PQ.purge(sb, apply=True)["deleted"] == 1                      # decided: normal retention again


def test_held_entries_are_never_restored_as_removals(monkeypatch):
    sb = _hold_five(monkeypatch)
    assert Q.fetch(sb, source_id=14) == [] and Q.fetch(sb, run_id="scraper-20261212") == []
    res = RQ.restore(database, sb, list(sb.tables["data_quarantine"]), apply=True)
    assert res["rows"] == [] and all(not r.get("restored_at") for r in sb.tables["data_quarantine"])
    assert Q.flagged_fields(sb, 1) == set()
    assert all(conf(sb, i)["booking_url"] == f"https://x.org/b{i}" for i in range(1, 6))


def test_approve_applies_with_cas_and_skips_a_row_changed_since(monkeypatch):
    sb = _hold_five(monkeypatch)
    conf(sb, 2)["booking_url"] = "https://x.org/owner-edit"            # changed since the hold
    rows = HC.select(sb, source=14, field="booking_url")
    dry = HC.approve(database, sb, rows, apply=False)
    assert dry["counts"] == {"would_apply": 5} and conf(sb, 1)["booking_url"] == "https://x.org/b1"
    res = HC.approve(database, sb, rows, apply=True)
    assert res["counts"] == {"applied": 4, "changed_since": 1}
    assert [conf(sb, i)["booking_url"] for i in (1, 3, 4, 5)] == [f"https://x.org/new{i}" for i in (1, 3, 4, 5)]
    assert conf(sb, 2)["booking_url"] == "https://x.org/owner-edit"
    decided = {r["conference_id"]: r.get("decision") for r in held(sb)}
    # RD6 (N3) changed this RD4 assertion: the entry of the row changed since is closed as 'superseded' (was: left open)
    assert decided == {1: "approved", 2: "superseded", 3: "approved", 4: "approved", 5: "approved"}
    # the replaced values were copied first (ordinary, restorable copies)
    copies = [r for r in Q.fetch(sb, source_id=14) if r["field"] == "booking_url"]
    assert sorted(r["old_value"] for r in copies) == [f"https://x.org/b{i}" for i in (1, 3, 4, 5)]


def test_approve_bypasses_an_open_brake_session(monkeypatch):
    sb = _hold_five(monkeypatch)
    database.brake_begin(14)
    res = HC.approve(database, sb, HC.select(sb, source=14, field="booking_url"), apply=True)
    assert res["counts"] == {"applied": 5} and conf(sb, 5)["booking_url"] == "https://x.org/new5"   # written at once
    assert database.brake_end()["braked"] == []


def test_approve_tier_and_session_sets(monkeypatch, on):
    sessions = [{"id": f"s{i}", "course_id": i, "start_date": "2027-03-10", "end_date": "2027-03-11", "city": "Leeds"}
                for i in range(1, 6)]
    sb = install(monkeypatch, course_sessions=[dict(s) for s in sessions], pricing_tiers=[])
    database.brake_begin(14)
    for i in range(1, 6):
        r = conf_row(id=i)
        aligned, _ = database.replace_course_sessions(i, [{"start_date": "2027-06-10", "end_date": "2027-06-11", "city": "York"}],
                                                      ctx=ctx(corpus=[]), conf=r)
        database.replace_pricing_tiers(i, [dict(TIERS()[0], session_id=aligned[0]["id"])], ctx=ctx(), conf=r)
    database.brake_end()
    res = HC.approve(database, sb, HC.select(sb, source=14, field="course_sessions"), apply=True)
    assert res["counts"] == {"applied": 5}
    assert sorted(s["start_date"] for s in sb.tables["course_sessions"]) == ["2027-06-10"] * 5
    sess_of = {s["course_id"]: s["id"] for s in sb.tables["course_sessions"]}
    assert sorted((t["conference_id"], t["session_id"]) for t in sb.tables["pricing_tiers"]) == sorted(sess_of.items())


def test_reject_leaves_values_and_the_same_change_is_not_proposed_again(monkeypatch):
    sb = _hold_five(monkeypatch)
    rows = HC.select(sb, source=14, field="booking_url")
    assert HC.reject(sb, rows, apply=False)["counts"] == {"would_reject": 5} and all(not r.get("decided_at") for r in held(sb))
    HC.reject(sb, rows, apply=True)
    assert {r["decision"] for r in held(sb)} == {"rejected"}
    assert all(conf(sb, i)["booking_url"] == f"https://x.org/b{i}" for i in range(1, 6))
    database.set_run_id("scraper-20261213")
    database.brake_begin(14)
    change_urls([1, 2, 3, 4, 5])                                       # the same proposals the owner rejected
    out = database.brake_end()
    assert out["skipped_held"] == 5 and out["braked"] == [] and len(held(sb)) == 5
    assert all(conf(sb, i)["booking_url"] == f"https://x.org/b{i}" for i in range(1, 6))


def test_open_held_change_is_not_applied_later_under_the_limit(monkeypatch):
    sb = _hold_five(monkeypatch)
    database.brake_begin(14)
    change_urls([1, 2])                                                  # 2 of the 5 held proposals again: still waiting
    out = database.brake_end()
    assert out["skipped_held"] == 2 and conf(sb, 1)["booking_url"] == "https://x.org/b1" and len(held(sb)) == 5


# ============================================================================================ owner tools bypass

def test_tool_writers_and_owner_restores_are_not_braked(monkeypatch, on):
    sb = install(monkeypatch)
    database.brake_begin(14)
    for i in range(1, 7):
        database.update_conference(i, {"booking_url": f"https://x.org/tool{i}"}, ctx=database.tool_context("cleanup_stored_junk", 14))
    assert conf(sb, 6)["booking_url"] == "https://x.org/tool6"          # written at once
    for i in range(1, 7):
        assert database.restore_conference_values(i, {"booking_url": f"https://x.org/b{i}"},
                                                  {"booking_url": f"https://x.org/tool{i}"})
    assert database.brake_end()["braked"] == [] and held(sb) == []
    assert conf(sb, 6)["booking_url"] == "https://x.org/b6"


def test_no_session_no_brake(monkeypatch):
    sb = install(monkeypatch)
    change_urls(range(1, 11))
    assert conf(sb, 10)["booking_url"] == "https://x.org/new10" and held(sb) == []


# ============================================================================================ fail safe

def test_missing_held_columns_apply_nothing_over_the_limit_and_log_an_error(monkeypatch, caplog):
    sb = install(monkeypatch, held_cols=False)
    database.brake_begin(14)
    change_urls([1, 2, 3, 4, 5])
    database.mark_detail_read(1, "ok", "hash-new")
    with caplog.at_level(logging.ERROR, logger="database"):
        out = database.brake_end()
    assert all(conf(sb, i)["booking_url"] == f"https://x.org/b{i}" for i in range(1, 6))
    assert sb.tables["data_quarantine"] == [] and out["errors"] == 5
    assert "NOT applied and NOT recorded" in caplog.text
    assert conf(sb, 1).get("detail_hash") is None                        # re-read and re-proposed next run
    assert main_mod.brake_lines()[0].startswith("BRAKE source 14 booking_url: 5 change(s) NOT applied")


def test_missing_held_columns_still_apply_changes_under_the_limit(monkeypatch):
    sb = install(monkeypatch, held_cols=False)
    database.brake_begin(14)
    change_urls([1, 2, 3, 4])
    database.brake_end()
    assert all(conf(sb, i)["booking_url"] == f"https://x.org/new{i}" for i in (1, 2, 3, 4))


def test_detail_hash_of_a_staged_row_is_stamped_after_its_write(monkeypatch):
    sb = install(monkeypatch)
    database.brake_begin(14)
    change_urls([1])
    database.mark_detail_read(1, "ok", "hash-1")
    database.mark_detail_read(9, "ok", "hash-9")                         # nothing staged: written at once
    assert conf(sb, 1).get("detail_hash") is None and conf(sb, 9)["detail_hash"] == "hash-9"
    database.brake_end()
    assert conf(sb, 1)["detail_hash"] == "hash-1" and conf(sb, 1)["booking_url"] == "https://x.org/new1"


# ============================================================================================ companions, calendar, remediator, archive

def test_region_is_held_with_its_city(monkeypatch):
    sb = install(monkeypatch)
    s = database.brake_begin(14)
    for i in range(1, 6):
        ex = dict(conf(sb, i), region="Yorkshire and the Humber")
        database._brake_stage_conference(s, i, 14, {"city": "Bristol", "region": "South West", "updated_at": "x"}, ex, [])
    database.brake_end()
    tied = {r["field"]: r["new_value"].get("tied_to") for r in held(sb) if r["conference_id"] == 1}
    assert tied == {"city": None, "region": "city"} and conf(sb, 1)["city"] == "Leeds"
    assert HC.select(sb, source=14, field="city")[1]["field"] == "region"   # approved / rejected with its city


def test_a_course_start_moving_off_a_passed_date_is_not_counted(monkeypatch):
    past = (date.today() - timedelta(days=2)).isoformat()
    rows = [conf_row(id=i, start_date=past) for i in range(1, 21)]
    sb = install(monkeypatch, rows=rows)
    database.brake_begin(14)
    for i in range(1, 8):
        database.update_conference(i, {"start_date": "2027-06-10"})
    assert database.brake_end()["braked"] == [] and conf(sb, 7)["start_date"] == "2027-06-10"


def test_remediator_patch_is_staged_with_its_compare_and_swap(monkeypatch):
    sb = install(monkeypatch)
    rctx = dc.ContractContext(14, "remediator")
    database.brake_begin(14, writer="remediator")
    assert database.remediator_patch(1, "organiser_url", "https://org.example/1", None, rctx) is True
    conf(sb, 1)["organiser_url"] = "https://owner.example"                # changed between read and flush
    for i in range(2, 4):
        assert database.remediator_patch(i, "organiser_url", f"https://org.example/{i}", None, rctx) is True
    database.brake_end()
    assert conf(sb, 1)["organiser_url"] == "https://owner.example"        # the CAS kept the edit
    assert conf(sb, 2)["organiser_url"] == "https://org.example/2"


def test_archive_stale_brakes_per_source_and_does_not_hold_twice(monkeypatch):
    old = (dt.datetime.utcnow() - timedelta(days=30)).isoformat()
    rows = [conf_row(id=i, start_date=None, end_date=None, last_seen_at=old, last_detail_at=old) for i in range(1, 7)]
    rows += [conf_row(id=i) for i in range(7, 21)]
    sb = install(monkeypatch, rows=rows, course_sessions=[], contract_flags=[], scraper_sources=[{"id": 14}],
                 scraper_logs=[{"id": 1, "source_id": 14, "status": "success", "run_started_at": dt.datetime.utcnow().isoformat()}])
    assert database.archive_stale_conferences(14) == 0
    assert all(conf(sb, i)["archived"] is False for i in range(1, 7)) and len(held(sb)) == 6
    assert {r["reason_code"] for r in held(sb)} == {"archive_stale"} and {r["field"] for r in held(sb)} == {"archived"}
    assert "BRAKE source 14 archived: 6 change(s) held (live 20, limit 4)" in main_mod.brake_lines()
    assert database.archive_stale_conferences(14) == 0 and len(held(sb)) == 6          # the next sweep: not held again
    HC.approve(database, sb, HC.select(sb, source=14, field="archived"), apply=True)
    assert all(conf(sb, i)["archived"] is True for i in range(1, 7))


def test_archive_stale_under_the_limit_archives(monkeypatch):
    old = (dt.datetime.utcnow() - timedelta(days=30)).isoformat()
    rows = [conf_row(id=i, start_date=None, end_date=None, last_seen_at=old, last_detail_at=old) for i in range(1, 5)]
    rows += [conf_row(id=i) for i in range(5, 21)]
    sb = install(monkeypatch, rows=rows, course_sessions=[], contract_flags=[], scraper_sources=[{"id": 14}],
                 scraper_logs=[{"id": 1, "source_id": 14, "status": "success", "run_started_at": dt.datetime.utcnow().isoformat()}])
    assert database.archive_stale_conferences(14) == 4 and held(sb) == []


def test_unarchive_is_a_change_of_archived(monkeypatch, on):
    rows = [conf_row(id=i, archived=(i <= 6)) for i in range(1, 27)]
    sb = install(monkeypatch, rows=rows)
    database.brake_begin(14)                                             # live = 20 (rows 7..26)
    for i in range(1, 7):
        assert database.unarchive_conference(i, "re-read", ctx()) is True
    out = database.brake_end()
    assert all(conf(sb, i)["archived"] is True for i in range(1, 7))
    assert out["lines"] == ["BRAKE source 14 archived: 6 change(s) held (live 20, limit 4)"]
    assert {r["reason_code"] for r in held(sb)} == {"re-read"}


# ============================================================================================ health page

def test_source_health_amber_reason_counts_held_changes():
    import source_health_report as sh
    assert sh.held_reason(None) is None
    msg = sh.held_reason({"city": 12, "pricing_tiers": 5})
    assert msg.startswith("17 change(s) held by the mass-change brake (city 12, pricing_tiers 5)")
    p = {"live_events": 3, "last_run": {"status": "success"}}
    assert sh.rag_for(p, enforced=False, held={"city": 12}) == ("amber", [sh.held_reason({"city": 12})])
    assert sh.rag_for(p, enforced=False) == ("green", [])


# ============================================================================================ run hooks

def test_scraper_hook_puts_the_held_counts_in_front_of_the_run_log(monkeypatch):
    import scraper
    install(monkeypatch)
    scraper._brake_open({"id": 14})
    change_urls([1, 2, 3, 4, 5])
    summary = {"error_details": "listing verified empty: none"}
    scraper._brake_close({"id": 14}, summary)
    assert summary["error_details"] == "BRAKE booking_url 5 held (live 20, limit 4) | listing verified empty: none"
    assert not database.brake_active()


def test_scraper_hook_leaves_a_quiet_run_alone(monkeypatch):
    import scraper
    install(monkeypatch)
    scraper._brake_open({"id": 14})
    change_urls([1])
    summary = {"error_details": None}
    scraper._brake_close({"id": 14}, summary)
    assert summary["error_details"] is None
