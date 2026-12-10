"""Ticket OR-TD: persistent 'kept unconfirmed' flags in the source health payload + the 7-day admin alarm (owner Q6/Q8)."""
import json
from datetime import date, datetime, timezone

import accuracy_store as acc
import source_health_report as sh
from test_accuracy_report import FakeClient
from test_source_health_report import MONDAY, NOW, TODAY, _db, conf, payloads, src


def flag(cid, first, field="tiers", source_id=1, code="stored_tiers_kept_unconfirmed", **kw):
    r = {"conference_id": cid, "field": field, "source_id": source_id, "reason_code": code, "first_flagged_on": first,
         "last_flagged_on": TODAY.isoformat(), "stored_value": "GBP 995", "detail": "page unreadable"}
    r.update(kw)
    return r


def with_flags(flags, confs=None, note=None, **kw):
    return payloads(confs or [conf(i) for i in range(1, 16)], flags=flags, flags_note=note, **kw)[1]


# ---- payload counts and the 7-day boundary

def test_no_flags_means_zeros_and_green():
    p = with_flags([])
    assert p["flags"] == {"open": 0, "over_7d": 0, "examples": [], "note": None}
    assert p["rag"] == "green"


def test_seven_day_boundary_is_inclusive_of_exactly_seven_days():
    # TODAY = 2026-12-08: first flagged 12-01 is 7 days ago (alarm), 12-02 is 6 days (not yet)
    p = with_flags([flag(1, "2026-12-01"), flag(2, "2026-12-02"), flag(3, "2026-12-08"), flag(4, "2026-11-01")])
    assert p["flags"]["open"] == 4 and p["flags"]["over_7d"] == 2


def test_only_six_day_old_flags_do_not_alarm_and_do_not_change_rag():
    p = with_flags([flag(1, "2026-12-02")])
    assert p["flags"]["over_7d"] == 0 and p["rag"] == "green" and p["rag_reasons"] == []


def test_flag_over_seven_days_makes_the_source_amber_never_red():
    p = with_flags([flag(1, "2026-11-20"), flag(2, "2026-11-21", field="city", code="stored_value_kept_unconfirmed")])
    assert p["rag"] == "amber" and any("2 stored value(s) kept unconfirmed for 7+ days" in r for r in p["rag_reasons"])


def test_flags_do_not_soften_red_and_add_their_reason():
    logs = [{"source_id": 1, "run_started_at": "2026-12-08T01:00:00", "status": "failed", "conferences_found": 0,
             "errors_encountered": 1, "error_details": "x"}]
    p = with_flags([flag(1, "2026-11-20")], logs=logs)
    assert p["rag"] == "red" and "last run failed" in p["rag_reasons"] and any("kept unconfirmed" in r for r in p["rag_reasons"])


def test_examples_are_capped_at_ten_oldest_first_and_never_carry_the_stored_value():
    fl = [flag(i, f"2026-11-{i:02d}") for i in range(1, 16)]
    ex = with_flags(fl)["flags"]["examples"]
    assert len(ex) == 10 and [e["conference_id"] for e in ex] == list(range(1, 11))
    assert set(ex[0]) == {"conference_id", "field", "reason_code", "first_flagged_on"}
    assert "GBP 995" not in json.dumps(with_flags(fl))
    assert with_flags(fl)["flags"]["open"] == 15


def test_flags_are_grouped_by_the_flags_own_source_and_ignore_events_that_are_not_live():
    confs = [conf(1, 1), conf(2, 2)]
    pay = payloads(confs, sources=[src(1), src(2, "S2")],
                   flags=[flag(1, "2026-11-01"), flag(2, "2026-11-01", source_id=2), flag(99, "2026-11-01")])
    assert pay[1]["flags"]["open"] == 1 and pay[2]["flags"]["open"] == 1       # 99 is not a live event: ignored


def test_unreadable_first_flagged_date_counts_as_open_not_over():
    p = with_flags([flag(1, "garbage"), flag(2, None)])
    assert p["flags"]["open"] == 2 and p["flags"]["over_7d"] == 0 and p["rag"] == "green"


# ---- fail soft when the table does not exist (or cannot be read)

def test_missing_table_gives_zeros_and_a_note_and_never_raises(tmp_path):
    cl = FakeClient(_db([conf(1)]), missing={"contract_flags"})
    res = sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=TODAY)
    f = res["payloads"][1]["flags"]
    assert f["open"] == 0 and f["over_7d"] == 0 and "contract_flags table missing" in f["note"]
    assert res["flag_alarm"] is None and "contract_flags table missing" in res["markdown"]


def test_other_read_error_also_fails_soft(tmp_path):
    cl = FakeClient(_db([conf(1)]))
    orig = cl.table

    def table(name):
        q = orig(name)
        if name == "contract_flags":
            def boom():
                raise RuntimeError("connection reset by peer")
            q.execute = boom
        return q
    cl.table = table
    res = sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=TODAY)
    assert res["payloads"][1]["flags"]["note"] == "contract_flags unreadable (RuntimeError)" and res["flag_alarm"] is None


# ---- the admin alarm

def _db_flags(flags, admins=("a1", "a2"), notes=(), confs=None):
    d = _db(confs or [conf(1), conf(2)], admins=admins, notes=notes)
    d["contract_flags"] = flags
    return d


def test_alarm_goes_to_every_admin_once_per_calendar_date(tmp_path):
    cl = FakeClient(_db_flags([flag(1, "2026-11-20"), flag(2, "2026-11-25", field="city")]))
    r = sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=TODAY)
    notes = cl.tables["notifications"]
    assert r["flag_alarm"]["notified"] == 2 and {n["user_id"] for n in notes} == {"a1", "a2"}
    n = notes[0]
    assert n["type"] == "source_health" and n["conference_id"] is None
    assert n["title"] == "2 stored values flagged for 7+ days on 1 source"
    assert n["body"].startswith("[2026-12-08 flags]") and n["body"].endswith("/admin/sources")
    r2 = sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=TODAY)            # same night again
    assert len(cl.tables["notifications"]) == 2 and r2["flag_alarm"]["skipped"] == 2 and r2["flag_alarm"]["notified"] == 0


def test_alarm_also_fires_after_a_missed_night_and_replaces_the_older_unread_alarm_only(tmp_path):
    old_flag = {"id": "n1", "user_id": "a1", "type": "source_health", "title": "x", "body": "[2026-12-07 flags] old", "read_at": None}
    weekly = {"id": "n2", "user_id": "a1", "type": "source_health", "title": "w", "body": "[2026-W49] weekly", "read_at": None}
    cl = FakeClient(_db_flags([flag(1, "2026-11-20")], admins=("a1",), notes=[old_flag, weekly]))
    sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=TODAY)
    bodies = sorted(n["body"] for n in cl.tables["notifications"])
    assert len(bodies) == 2 and bodies[0].startswith("[2026-12-08 flags]") and bodies[1].startswith("[2026-W49]")


def test_weekly_notice_does_not_remove_the_flag_alarm_and_both_arrive_on_a_monday(tmp_path):
    cl = FakeClient(_db_flags([flag(1, "2026-11-20")], admins=("a1",)))
    r = sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=MONDAY)
    bodies = sorted(n["body"] for n in cl.tables["notifications"])
    assert r["weekly"]["notified"] == 1 and r["flag_alarm"]["notified"] == 1
    assert bodies[0].startswith("[2026-12-07 flags]") and bodies[1].startswith("[2026-W50]")
    r2 = sh.run(cl, dry_run=False, weekly=True, out_dir=tmp_path, run_date=date(2026, 12, 9))   # next night, --weekly
    assert r2["weekly"]["skipped"] == 1 and r2["flag_alarm"]["notified"] == 1
    # the weekly notice survived; yesterday's unread flag alarm was replaced by today's (never two flag alarms per admin)
    assert sorted(n["body"][:11] for n in cl.tables["notifications"]) == ["[2026-12-09", "[2026-W50] "]


def test_no_alarm_when_nothing_is_over_seven_days(tmp_path):
    cl = FakeClient(_db_flags([flag(1, "2026-12-05"), flag(2, "2026-12-08", field="city")]))
    r = sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=TODAY)
    assert r["flag_alarm"] is None and cl.tables["notifications"] == []


def test_alarm_dry_run_prints_8_char_ids_and_writes_nothing(tmp_path, capsys):
    uid = "3f2a9c1e-77aa-4b1c-9d3e-0123456789ab"
    cl = FakeClient(_db_flags([flag(1, "2026-11-20")], admins=(uid,)))
    r = sh.run(cl, dry_run=True, weekly=False, out_dir=tmp_path, run_date=TODAY)
    out = capsys.readouterr().out
    assert "DRY RUN: would notify admin 3f2a9c1e: 1 stored value flagged for 7+ days on 1 source" in out
    assert uid not in out and cl.writes == [] and r["flag_alarm"]["notified"] == 1


def test_alarm_failure_is_soft_and_logs_no_admin_id(tmp_path, caplog):
    uid = "3f2a9c1e-77aa-4b1c-9d3e-0123456789ab"
    cl = FakeClient(_db_flags([flag(1, "2026-11-20")], admins=(uid,)))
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
        sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, run_date=TODAY)
    text = " ".join(r.getMessage() for r in caplog.records)
    assert cl.tables["notifications"] == [] and uid not in text and uid[:8] not in text


def test_partial_sources_run_never_sends_the_alarm(tmp_path):
    cl = FakeClient(_db_flags([flag(1, "2026-11-20")]))
    r = sh.run(cl, dry_run=False, weekly=False, out_dir=tmp_path, source_ids=[1], run_date=TODAY)
    assert r["flag_alarm"] is None and cl.tables["notifications"] == []


def test_alarm_text_singular_plural_and_marker():
    one = {1: {"flags": {"over_7d": 1}}}
    many = {1: {"flags": {"over_7d": 3}}, 2: {"flags": {"over_7d": 2}}, 3: {"flags": {"over_7d": 0}}, 4: {}}
    assert sh.flag_notification_text(one, TODAY)[0] == "1 stored value flagged for 7+ days on 1 source"
    assert sh.flag_notification_text(many, TODAY)[0] == "5 stored values flagged for 7+ days on 2 sources"
    assert sh.flag_notification_text({1: {"flags": {"over_7d": 0}}}, TODAY) is None
    assert sh.flags_marker(TODAY) == "[2026-12-08 flags]"


def test_run_only_writes_health_and_notifications(tmp_path):
    cl = FakeClient(_db_flags([flag(1, "2026-11-20")]))
    sh.run(cl, dry_run=False, weekly=True, out_dir=tmp_path, run_date=TODAY)
    assert cl.written_tables() <= {"source_health", "notifications"}
    assert cl.tables["contract_flags"][0]["stored_value"] == "GBP 995"                   # read-only: the flag row is untouched


def test_payload_flags_block_conforms_to_the_schema():
    p = with_flags([flag(1, "2026-11-20")])
    assert sh.payload_schema_violations(p) == []
    assert acc.is_missing_schema(Exception("PGRST205 Could not find the table"))
