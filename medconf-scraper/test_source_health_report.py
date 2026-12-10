"""Tests for source_health_report.py (Brief F9 data side): payload fields, RAG rules, upsert, weekly admin notification."""
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

import accuracy_store as acc
import source_health_report as sh
from test_accuracy_report import FakeClient

TODAY = date(2026, 12, 8)                    # a Tuesday
MONDAY = date(2026, 12, 7)
NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
ISO = lambda dt: dt.isoformat()              # noqa: E731


def conf(i, source_id=1, **kw):
    r = {"id": i, "source_id": source_id, "conference_name": f"E{i}", "event_type": "conference", "event_format": "in_person",
         "venue_name": "V", "city": "London", "country": "United Kingdom", "region": "London", "abstract_deadline": None,
         "abstract_deadline_note": None, "is_on_demand": False, "start_date": "2027-03-01", "end_date": "2027-03-02",
         "description": None, "last_detail_at": "2026-12-07T00:00:00+00:00", "created_at": "2026-10-01T00:00:00+00:00",
         "description_quality": "rewritten"}
    r.update(kw)
    return r


def src(i=1, name="S1"):
    return {"id": i, "source_name": name, "society": "S", "active": True}


def payloads(confs, **kw):
    args = dict(sources=[src()], confs=confs, sessions=[], tier_conf_ids=set(), logs=[], checks=[], contra_rows=[], shapes=[],
                previous_health={}, today=TODAY, now=NOW, enforced=lambda sid: False)
    args.update(kw)
    return sh.build_payloads(**args)


def chk(cid, field, verdict, source_id=1, run="a1"):
    return {"source_id": source_id, "conference_id": cid, "field": field, "verdict": verdict, "run_id": run, "checked_at": "2026-12-07T01:00:00"}


# ---- payload content

def test_payload_has_every_required_section():
    confs = [conf(1), conf(2, event_type="course")]
    sessions = [{"course_id": 2, "start_date": "2027-01-01"}, {"course_id": 2, "start_date": "2026-01-01"}, {"course_id": 99, "start_date": "2027-01-01"}]
    logs = [{"source_id": 1, "run_started_at": "2026-12-08T01:00:00", "status": "success", "conferences_found": 2, "errors_encountered": 0, "error_details": None},
            {"source_id": 1, "run_started_at": "2026-12-01T01:00:00", "status": "failed", "conferences_found": 0, "errors_encountered": 3, "error_details": "x"}]
    checks = [chk(i, "city", "match") for i in range(1, 7)] + [chk(7, "city", "mismatch")]
    contra = [{"reason_code": "past_live", "source_id": 1, "count": 2}, {"reason_code": "stale_detail", "source_id": 1, "count": 5},
              {"reason_code": "past_live", "source_id": None, "count": 2}]
    shapes = [{"source_id": 1, "run_at": "2026-12-08T01:00:00+00:00", "alarms": [], "stats": {"ai_due": 10, "ai_done": 8, "ai_deferred": 2}}]
    p = payloads(confs, sessions=sessions, tier_conf_ids={1}, logs=logs, checks=checks, contra_rows=contra, shapes=shapes)[1]
    assert p["last_run"]["status"] == "success" and p["last_run"]["found"] == 2          # the latest log, not the older failure
    assert p["live_events"] == 2 and p["sessions"] == 2 and p["future_sessions"] == 1
    assert p["freshness"]["max"] == pytest.approx(1.5, abs=0.01) and p["freshness"]["oldest_id"] in (1, 2)
    assert p["accuracy"]["decisive"] == 7 and p["accuracy"]["accuracy"] == pytest.approx(85.7, abs=0.1)
    assert p["contradictions"] == {"open": 2, "by_code": {"past_live": 2}, "stale_detail": 5}
    assert p["coverage"]["fees_pct"] == 50.0 and p["coverage"]["city_pct"] == 100.0
    assert p["shape"]["last_alarm"] is None and p["ai"] == {"due": 10, "done": 8, "deferred": 2}
    assert p["descriptions"]["good_pct"] == 100.0
    assert p["rag"] in acc.RAGS and isinstance(p["rag_reasons"], list)


def test_description_share_counts_ok_and_rewritten():
    rows = [{"description_quality": "ok"}, {"description_quality": "rewritten"}, {"description_quality": "blanked"}, {"description_quality": None}]
    assert sh.description_share(rows)["good_pct"] == 50.0
    assert sh.description_share([{"id": 1}])["good_pct"] is None               # column not read


def test_oldest_unchecked_event_is_named():
    confs = [conf(1, last_detail_at="2026-12-07T00:00:00+00:00"), conf(2, last_detail_at="2026-10-01T00:00:00+00:00"), conf(3, last_detail_at=None, created_at="2026-11-01T00:00:00+00:00")]
    assert payloads(confs)[1]["freshness"]["oldest_id"] == 2


# ---- RAG

def base(**kw):
    p = {"live_events": 10, "last_run": {"status": "success"}, "shape": {"alarm_recent": False}, "accuracy": {"decisive": 0},
         "contradictions": {"open": 0}, "freshness": {"stale_n": 0, "max": 1.0}, "descriptions": {"good_pct": 90.0}}
    p.update(kw)
    return p


def test_rag_green_and_grey():
    assert sh.rag_for(base(), enforced=False)[0] == "green"
    assert sh.rag_for(base(live_events=0), enforced=False)[0] == "grey"


def test_rag_run_status():
    assert sh.rag_for(base(last_run={"status": "failed"}), enforced=False)[0] == "red"
    assert sh.rag_for(base(last_run={"status": "blocked"}), enforced=False)[0] == "amber"
    assert sh.rag_for(base(last_run={"status": "unreachable"}), enforced=False)[0] == "amber"


def test_rag_structural_alarm_is_red():
    p = base(shape={"alarm_recent": True, "last_alarm": {"alarms": ["sessions_zero:120"]}})
    st, why = sh.rag_for(p, enforced=False)
    assert st == "red" and "sessions_zero" in why[0]


def test_rag_accuracy_thresholds():
    assert sh.rag_for(base(accuracy={"decisive": 20, "accuracy": 88.0, "fields": {}}), enforced=False)[0] == "red"
    assert sh.rag_for(base(accuracy={"decisive": 20, "accuracy": 93.0, "fields": {}}), enforced=False)[0] == "amber"
    assert sh.rag_for(base(accuracy={"decisive": 20, "accuracy": 97.0, "fields": {}}), enforced=False)[0] == "green"
    assert sh.rag_for(base(accuracy={"decisive": 3, "accuracy": 10.0, "fields": {}}), enforced=False)[0] == "green"   # too few verdicts
    f = {"city": {"accuracy": 70.0, "decisive": 6}}
    assert sh.rag_for(base(accuracy={"decisive": 50, "accuracy": 96.0, "fields": f}), enforced=False)[0] == "red"


def test_rag_contradictions_amber():
    assert sh.rag_for(base(contradictions={"open": 2}), enforced=False)[0] == "amber"


def test_rag_freshness_red_only_when_enforced():
    p = base(freshness={"stale_n": 3, "max": 14.0})
    assert sh.rag_for(p, enforced=True)[0] == "red"
    assert sh.rag_for(p, enforced=False)[0] == "amber"
    p = base(freshness={"stale_n": 3, "max": 14.0}, last_run={"status": "blocked"})
    assert sh.rag_for(p, enforced=True)[0] == "amber"                       # blocked sources are excluded from the red rule


def test_rag_description_share_drop_is_red():
    assert sh.rag_for(base(descriptions={"good_pct": 70.0, "previous_good_pct": 90.0}), enforced=False)[0] == "red"
    assert sh.rag_for(base(descriptions={"good_pct": 85.0, "previous_good_pct": 90.0}), enforced=False)[0] == "green"
    assert sh.rag_for(base(descriptions={"good_pct": 40.0, "previous_good_pct": None}), enforced=False)[0] == "amber"


def test_payload_previous_description_share_comes_from_the_last_health_row():
    confs = [conf(i, description_quality="blanked") for i in range(1, 11)]
    p = payloads(confs, previous_health={1: {"descriptions": {"good_pct": 95.0}}})[1]
    assert p["descriptions"]["previous_good_pct"] == 95.0 and p["rag"] == "red"


def test_payload_enforcement_uses_contract_setting():
    confs = [conf(1, last_detail_at="2026-10-01T00:00:00+00:00")]
    assert payloads(confs, enforced=lambda sid: True)[1]["rag"] == "red"
    assert payloads(confs, enforced=lambda sid: False)[1]["rag"] == "amber"


# ---- run(): upsert + notification

def _db(confs, admins=("a1", "a2"), notes=()):
    return {"scraper_sources": [src()], "conferences": [dict(c, archived=False) for c in confs], "course_sessions": [],
            "pricing_tiers": [], "scraper_logs": [], "field_checks": [], "contradiction_runs": [], "source_shape_runs": [],
            "source_health": [], "user_profiles": [{"id": a, "is_admin": True} for a in admins] + [{"id": "u9", "is_admin": False}],
            "notifications": list(notes)}


def test_run_dry_run_writes_nothing(tmp_path):
    cl = FakeClient(_db([conf(1)]))
    res = sh.run(cl, dry_run=True, weekly=True, out_dir=tmp_path, run_date=TODAY)
    assert cl.writes == [] and "dry run" in res["stored"]
    assert (tmp_path / "source_health-2026-12-08-dryrun.md").exists()


def test_run_upserts_one_row_per_source_and_is_idempotent_per_day(tmp_path):
    cl = FakeClient(_db([conf(1)]))
    sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=TODAY)
    sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=TODAY)
    rows = cl.tables["source_health"]
    assert len(rows) == 1 and rows[0]["source_id"] == 1 and rows[0]["run_date"] == "2026-12-08" and rows[0]["rag"] in acc.RAGS
    assert rows[0]["payload"]["live_events"] == 1
    assert cl.written_tables() == {"source_health"}                      # Tuesday: no weekly notification


def test_weekly_notification_on_monday_to_every_admin_once_per_iso_week(tmp_path):
    bad = [conf(i, last_detail_at="2026-10-01T00:00:00+00:00") for i in range(1, 4)]
    cl = FakeClient(_db(bad))
    cl.tables["scraper_logs"] = [{"source_id": 1, "run_started_at": "2026-12-07T01:00:00", "status": "failed", "conferences_found": 0,
                                  "errors_encountered": 1, "error_details": "boom"}]
    r = sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=MONDAY)
    notes = cl.tables["notifications"]
    assert {n["user_id"] for n in notes} == {"a1", "a2"} and r["weekly"]["notified"] == 2
    n = notes[0]
    assert n["type"] == "source_health" and n["title"] == "1 source red, 0 amber" and n["conference_id"] is None
    assert n["body"].startswith("[2026-W50]") and "/admin/sources" in n["body"]
    r2 = sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=MONDAY)           # same ISO week again
    assert len(cl.tables["notifications"]) == 2 and r2["weekly"]["skipped"] == 2 and r2["weekly"]["notified"] == 0
    r3 = sh.run(cl, dry_run=False, weekly=True, out_dir=tmp_path, run_date=date(2026, 12, 9))  # --weekly, same ISO week
    assert len(cl.tables["notifications"]) == 2
    r4 = sh.run(cl, dry_run=False, weekly=True, out_dir=tmp_path, run_date=date(2026, 12, 14))  # next week
    assert len(cl.tables["notifications"]) == 4 or r4["weekly"]["notified"] == 2


def test_weekly_flag_forces_a_non_monday_send_and_replaces_older_unread_notice(tmp_path):
    old = {"id": "n1", "user_id": "a1", "type": "source_health", "title": "old", "body": "[2026-W49] x", "read_at": None}
    cl = FakeClient(_db([conf(1)], admins=("a1",), notes=[old]))
    sh.run(cl, dry_run=False, weekly=True, out_dir=tmp_path, run_date=TODAY)
    notes = cl.tables["notifications"]
    assert len(notes) == 1 and notes[0]["body"].startswith("[2026-W50]")


def test_non_admins_are_never_notified(tmp_path):
    cl = FakeClient(_db([conf(1)], admins=()))
    r = sh.run(cl, dry_run=False, weekly=True, out_dir=tmp_path, run_date=TODAY)
    assert cl.tables["notifications"] == [] and r["weekly"]["notified"] == 0


def test_notification_failure_is_soft(tmp_path, monkeypatch):
    cl = FakeClient(_db([conf(1)], admins=("a1",)))
    orig = cl.table

    def table(name):
        q = orig(name)
        if name == "notifications":
            real = q.execute

            def boom():
                if q.op == "insert":
                    raise RuntimeError('new row violates check constraint "notifications_type_check"')
                return real()
            q.execute = boom
        return q
    cl.table = table
    sh.run(cl, dry_run=False, weekly=True, out_dir=tmp_path, run_date=TODAY)       # must not raise
    assert cl.tables["notifications"] == []


def test_run_without_new_tables_degrades(tmp_path):
    cl = FakeClient(_db([conf(1)]), missing={"field_checks", "contradiction_runs", "source_shape_runs", "source_health"})
    res = sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=TODAY)
    assert "missing" in res["stored"] and cl.writes == []
    assert res["payloads"][1]["live_events"] == 1


def test_never_writes_event_tables(tmp_path):
    cl = FakeClient(_db([conf(1)]))
    sh.run(cl, dry_run=False, weekly=True, out_dir=tmp_path, run_date=TODAY)
    assert cl.written_tables() <= {"source_health", "notifications"}


def test_week_marker_and_text():
    assert sh.week_marker(date(2026, 12, 7)) == "[2026-W50]" and sh.week_marker(date(2027, 1, 1)) == "[2026-W53]"
    ps = {1: {"rag": "red", "source_name": "A"}, 2: {"rag": "amber"}, 3: {"rag": "amber"}, 4: {"rag": "green"}}
    title, body = sh.notification_text(ps, TODAY)
    assert title == "1 source red, 2 amber" and "A (1)" in body and body.endswith("/admin/sources")


# ---- security review V1b L1: no admin id in a log line

def test_notification_failure_logs_class_and_code_never_the_message(tmp_path, caplog):
    uid = "3f2a9c1e-77aa-4b1c-9d3e-0123456789ab"
    cl = FakeClient(_db([conf(1)], admins=(uid,)))
    orig = cl.table

    def table(name):
        q = orig(name)
        if name == "notifications":
            real = q.execute

            def boom():
                if q.op == "insert":
                    raise RuntimeError(f'Key (user_id)=({uid}) violates check constraint "notifications_type_check"')
                return real()
            q.execute = boom
        return q
    cl.table = table
    with caplog.at_level("WARNING"):
        sh.run(cl, dry_run=False, weekly=True, out_dir=tmp_path, run_date=TODAY)
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "RuntimeError" in text and uid not in text and uid[:8] not in text and "violates" not in text


# ---- security review V1b M2: ONE payload shape, shared with the website reader through a generated fixture

FIXTURE = Path(__file__).resolve().parent.parent / "medconf-website" / "src" / "lib" / "__tests__" / "fixtures" / "source_health_payload.json"


def fixture_rows() -> list[dict]:
    """The RPC rows admin_source_health() returns, with payloads built by the REAL builder from a synthetic scenario:
    source 1 red and fully populated (every column of /admin/sources has a value), 2 green, 3 grey (no live events), 4 has no
    health row yet (LEFT JOIN nulls)."""
    confs = ([conf(1, 1, last_detail_at="2026-11-20T00:00:00+00:00", description_quality="ok", abstract_deadline="2027-01-15"),
              conf(2, 1, event_type="course", description_quality="rewritten"), conf(3, 1, description_quality="blanked", city=None)]
             + [conf(10, 2), conf(11, 2)])
    sessions = [{"course_id": 2, "start_date": "2027-02-01"}, {"course_id": 2, "start_date": "2026-01-01"}]
    logs = [{"source_id": 1, "run_started_at": "2026-12-08T01:00:00+00:00", "status": "partial", "conferences_found": 3,
             "errors_encountered": 1, "error_details": "one detail page timed out"},
            {"source_id": 2, "run_started_at": "2026-12-08T01:05:00+00:00", "status": "success", "conferences_found": 2,
             "errors_encountered": 0, "error_details": None}]
    checks = ([chk(i, "city", "match", 1) for i in range(1, 6)] + [chk(6, "city", "mismatch", 1)]
              + [chk(i, "fees", "match", 1) for i in range(1, 5)] + [chk(9, "fees", "mismatch", 1), chk(8, "fees", "mismatch", 1)]
              + [chk(i, "venue", "match", 2) for i in range(10, 18)])
    contra = [{"reason_code": "past_live", "source_id": 1, "count": 2}, {"reason_code": "start_after_end", "source_id": 1, "count": 1},
              {"reason_code": "stale_detail", "source_id": 1, "count": 4}]
    shapes = [{"source_id": 1, "run_at": "2026-12-08T01:00:00+00:00", "alarms": ["sessions_zero:120"],
               "stats": {"ai_due": 12, "ai_done": 30, "ai_deferred": 3}},
              {"source_id": 2, "run_at": "2026-12-08T01:05:00+00:00", "alarms": [], "stats": {}}]
    previous = {1: {"descriptions": {"good_pct": 90.0}}}
    sources = [src(1, "Alpha Society Congress"), src(2, "Beta College Events"), src(3, "Gamma Quiet Source")]
    flags = [{"conference_id": 1, "field": "tiers", "source_id": 1, "reason_code": "stored_tiers_kept_unconfirmed",
              "first_flagged_on": "2026-11-25", "last_flagged_on": "2026-12-08"},
             {"conference_id": 3, "field": "city", "source_id": 1, "reason_code": "stored_value_kept_unconfirmed",
              "first_flagged_on": "2026-12-06", "last_flagged_on": "2026-12-08"}]
    pay = sh.build_payloads(sources, confs, sessions, {1, 10}, logs, checks, contra, shapes, previous, TODAY, NOW,
                            enforced=lambda sid: sid == 1, flags=flags)
    rows = [{"source_id": sid, "source_name": p["source_name"], "society": p["society"], "is_active": True,
             "run_date": TODAY.isoformat(), "rag": p["rag"], "payload": p} for sid, p in sorted(pay.items())]
    rows.append({"source_id": 4, "source_name": "Delta No Health Row", "society": None, "is_active": False,
                 "run_date": None, "rag": None, "payload": None})
    return json.loads(json.dumps(rows, default=str, sort_keys=True))


def test_payload_schema_is_what_the_builder_produces():
    rows = fixture_rows()
    for r in rows[:3]:
        assert sh.payload_schema_violations(r["payload"]) == [], r["source_id"]
    assert sh.payload_schema_violations({"live_events": 1}) != []                       # the check itself bites


def test_the_shared_fixture_is_what_the_builder_produces():
    """Fails when the builder's keys or values drift from the committed fixture the website test parses. After an intended
    change run: REGEN_SOURCE_HEALTH_FIXTURE=1 pytest test_source_health_report.py -k shared_fixture  (then update the reader)."""
    want = fixture_rows()
    if os.environ.get("REGEN_SOURCE_HEALTH_FIXTURE") == "1":
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE.write_text(json.dumps(want, indent=2, sort_keys=True) + "\n")
    have = json.loads(FIXTURE.read_text())
    assert have == want, "source_health payload drifted from medconf-website/src/lib/__tests__/fixtures/source_health_payload.json"
    rich = want[0]["payload"]                                                            # the fixture really exercises every column
    assert rich["rag"] == "red" and rich["last_run"]["status"] == "partial" and rich["freshness"]["stale_n"] >= 1
    assert rich["accuracy"]["accuracy"] is not None and set(rich["accuracy"]["fields"]) == {"city", "fees"}
    assert rich["contradictions"]["open"] == 3 and rich["shape"]["last_alarm"]["alarms"] == ["sessions_zero:120"]
    assert rich["ai"] == {"due": 12, "done": 30, "deferred": 3} and rich["descriptions"]["good_pct"] is not None
    assert all(rich["coverage"][k] is not None for k in ("fees_pct", "venue_pct", "city_pct"))
    assert rich["flags"]["open"] == 2 and rich["flags"]["over_7d"] == 1 and rich["flags"]["examples"][0]["field"] == "tiers"
    assert want[1]["payload"]["flags"] == {"open": 0, "over_7d": 0, "examples": [], "note": None}
