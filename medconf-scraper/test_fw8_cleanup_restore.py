"""FW8-T3: the one-off reported clean-up of stored junk prices (tools/cleanup_stored_junk.py) and the reminder revival after a
restore (tools/restore_quarantine.py). Fake Supabase client only (test_database_fake.py): nothing touches production."""
import json
from datetime import date

import pytest

import data_contract as dc
import database
import quarantine as Q
from test_database_fake import FakeSB
from tools import cleanup_stored_junk as C
from tools import restore_quarantine as R

CONF = {"id": 1628, "source_id": 14, "conference_name": "BTOG Annual Conference 2027", "start_date": "2027-03-10",
        "end_date": "2027-03-11", "archived": False, "event_type": "conference"}
EANM = {"id": 2000, "source_id": 51, "conference_name": "EANM 2027", "start_date": "2027-10-09", "end_date": "2027-10-13",
        "archived": False, "event_type": "conference"}


def tier(i, label, price, cid=1628, **kw):
    return {"id": i, "conference_id": cid, "tier_label": label, "price_gbp": price, "currency": "GBP",
            "evidence_url": "https://btog.example/2027", "evidence_identity": "own_page", "created_at": "2026-12-01", **kw}


GENUINE = [tier(1, "Consultant", 250), tier(2, "Trainee", 120), tier(3, "Student", 60)]
JUNK = {
    10: (tier(10, "Hotel accommodation - single room", 105), "fee_hotel"),
    11: (tier(11, "Conference dinner", 85), "fee_social"),
    12: (tier(12, "Minus a £25 administration charge on refunds", 25), "fee_refund_admin"),
    13: (tier(13, "Sponsor package - Gold", 3000), "fee_sponsor"),
    14: (tier(14, "Per candidate fee paid by the centre", 31.57), "fee_centre_charge"),
}


def seed(**kw):
    return FakeSB({"conferences": [dict(CONF), dict(EANM)],
                   "pricing_tiers": [dict(t) for t in GENUINE] + [dict(t) for t, _ in JUNK.values()], **kw})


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


def run(sb, sources=(14,), apply=False, run_id="cleanup-20261209"):
    sc = C.scan(database, sb, list(sources))
    result = C.apply_cleanup(database, sb, sc["confs"], sc["entries"], sc["tiers"], run_id) if apply else None
    return sc, result


# ------------------------------------------------------------------------------------------------ judging

def test_junk_is_judged_with_its_static_code_and_the_genuine_ticket_is_kept(db):
    sb = db(seed())
    sc, _ = run(sb)
    verdict = {e["tier_id"]: (e["verdict"], e["reason"]) for e in sc["entries"] if e["conference_id"] == 1628}
    for tid in (1, 2, 3):
        assert verdict[tid] == ("kept", None)
    for tid, (_t, code) in JUNK.items():
        assert verdict[tid] == ("removed", code)
    assert sb.writes() == []                                    # a scan only reads


def test_page_evidence_rules_are_not_used_a_tier_no_page_confirms_is_kept(db):
    odd = tier(30, "Early bird consultant", 199)                 # nothing on any page backs it; the static rules do not mind
    sb = db(FakeSB({"conferences": [dict(CONF)], "pricing_tiers": [odd]}))
    sc, _ = run(sb)
    assert [e["verdict"] for e in sc["entries"]] == ["kept"]


def test_field_policy_is_not_applied_so_resus_style_fixed_prices_stay():
    ctx = C.make_ctx(29)
    assert ctx.field_policy == {} and ctx.writer == Q.CLEANUP_WRITER
    t = tier(1, "Anaphylaxis Essentials course fee", 35, cid=5)
    assert C.judge_tier(database, t, {"id": 5, "conference_name": "Anaphylaxis Essentials", "start_date": "2027-02-01"}, ctx) is None


# ------------------------------------------------------------------------------------------------ dry run / apply

def test_dry_run_writes_nothing_and_the_report_lists_every_removed_price(db, tmp_path):
    sb = db(seed())
    sc, result = run(sb)
    assert result is None and sb.writes() == [] and "data_quarantine" not in sb.tables
    per = C.summarise(sc["confs"], sc["entries"])
    assert per[14]["removed"] == 5 and per[14]["kept"] == 3
    assert per[14]["by_reason"] == {"fee_hotel": 1, "fee_social": 1, "fee_refund_admin": 1, "fee_sponsor": 1, "fee_centre_charge": 1}
    rep = C.report_json({"apply": False, "run_id": "cleanup-20261209", "sources": [14]}, per, sc["entries"], [], result)
    md, js = C.write_reports(str(tmp_path / "out" / "r"), rep)
    data = json.loads(js.read_text())
    assert sorted(e["tier_id"] for e in data["removed"]) == sorted(JUNK)
    text = md.read_text()
    assert "DRY RUN" in text
    for tid, (t, code) in JUNK.items():
        assert t["tier_label"].replace("|", "/") in text and code in text and str(t["price_gbp"]) in text
    assert "1628" in text and "BTOG Annual Conference 2027" in text
    assert {e["detail"] for e in data["removed"]} and all(e["reason"] and e["detail"] for e in data["removed"])


def test_apply_quarantines_first_then_deletes_only_the_junk_with_its_codes(db):
    sb = db(seed())
    sc, result = run(sb, apply=True)
    assert result == {"deleted": 5, "skipped": 0, "aborted": None}
    assert sorted(t["id"] for t in sb.tables["pricing_tiers"]) == [1, 2, 3]
    cps = sb.tables["data_quarantine"]
    assert len(cps) == 5 and {c["row_id"]: c["reason_code"] for c in cps} == {str(k): v[1] for k, v in JUNK.items()}
    assert all(c["run_id"] == "cleanup-20261209" and c["writer"] == Q.CLEANUP_WRITER and c["source_id"] == 14
               and c["conference_id"] == 1628 and c["old_value"]["tier_label"] for c in cps)
    # copy BEFORE delete
    ops = [(op, name) for op, name, *_ in sb.log if op in ("insert", "delete") and name in ("data_quarantine", "pricing_tiers")]
    assert ops.index(("insert", "data_quarantine")) < ops.index(("delete", "pricing_tiers"))
    assert all(e.get("status") == "removed" for e in sc["entries"] if e["verdict"] == "removed")


def test_apply_with_the_contract_on_copies_once_through_the_database_helper(db, monkeypatch):
    sb = db(seed())
    monkeypatch.setenv(dc.ENV_SWITCH, "14")
    run(sb, apply=True)
    assert len(sb.tables["data_quarantine"]) == 5                # the helper copied; the tool did not copy a second time
    assert sorted(t["id"] for t in sb.tables["pricing_tiers"]) == [1, 2, 3]


def test_quarantine_unavailable_deletes_nothing(db):
    sb = db(FakeSB({"conferences": [dict(CONF)], "pricing_tiers": [dict(t) for t in GENUINE] + [dict(t) for t, _ in JUNK.values()]},
                   absent={"data_quarantine"}))
    with pytest.raises(Q.QuarantineUnavailable):
        run(sb, apply=True)
    assert len(sb.tables["pricing_tiers"]) == 8 and sb.writes("pricing_tiers") == []
    sb2 = db(FakeSB({"conferences": [dict(CONF)], "pricing_tiers": [dict(t) for t, _ in JUNK.values()]}, fail_insert={"data_quarantine"}))
    sc = C.scan(database, sb2, [14])
    res = C.apply_cleanup.__wrapped__ if hasattr(C.apply_cleanup, "__wrapped__") else C.apply_cleanup
    out = res(database, sb2, sc["confs"], sc["entries"], sc["tiers"], "cleanup-x")
    assert out["aborted"] and out["deleted"] == 0 and len(sb2.tables["pricing_tiers"]) == 5     # insert failed: no delete
    assert all(e["status"] == "not_applied" for e in sc["entries"] if e["verdict"] == "removed")


def test_main_aborts_with_exit_2_when_the_holding_table_is_missing(db, tmp_path, capsys):
    sb = db(FakeSB({"conferences": [dict(CONF)], "pricing_tiers": [dict(t) for t, _ in JUNK.values()]}, absent={"data_quarantine"}))
    assert C.main(["--sources", "14", "--apply", "--out", str(tmp_path / "r")]) == 2
    assert len(sb.tables["pricing_tiers"]) == 5 and not list(tmp_path.iterdir())
    assert "nothing was written" in capsys.readouterr().out


def test_a_tier_edited_since_the_read_is_skipped_not_deleted(db):
    sb = db(seed())
    sc = C.scan(database, sb, [14])
    next(t for t in sb.tables["pricing_tiers"] if t["id"] == 10)["tier_label"] = "Edited by the owner meanwhile"
    out = C.apply_cleanup(database, sb, sc["confs"], sc["entries"], sc["tiers"], "cleanup-x")
    assert out["deleted"] == 4 and out["skipped"] == 1
    assert 10 in [t["id"] for t in sb.tables["pricing_tiers"]]
    assert next(e for e in sc["entries"] if e["tier_id"] == 10)["status"] == "skipped_changed"


def test_archived_conferences_and_other_sources_are_left_alone(db):
    arch = dict(CONF, id=1700, archived=True)
    sb = db(FakeSB({"conferences": [dict(CONF), arch, dict(EANM)],
                    "pricing_tiers": [tier(10, "Conference dinner", 85), tier(50, "Conference dinner", 85, cid=1700),
                                      tier(60, "Conference dinner", 85, cid=2000)]}))
    run(sb, apply=True)
    assert sorted(t["id"] for t in sb.tables["pricing_tiers"]) == [50, 60]


# ------------------------------------------------------------------------------------------------ EANM listing

def test_eanm_section_lists_every_stored_tier_removed_or_kept(db, tmp_path):
    sb = db(FakeSB({"conferences": [dict(EANM)],
                    "pricing_tiers": [tier(1, "Full member", 600, cid=2000), tier(2, "Gala dinner", 90, cid=2000)]}))
    sc, _ = run(sb, sources=(51,))
    per = C.summarise(sc["confs"], sc["entries"])
    rep = C.report_json({"apply": False, "run_id": "cleanup-x", "sources": [51]}, per, sc["entries"], C.DEFAULT_LIST_ALL, None)
    assert [e["verdict"] for e in rep["listed_in_full"]["51"]] == ["kept", "removed"]
    text = C.write_reports(str(tmp_path / "e"), rep)[0].read_text()
    assert "Source 51: every stored tier" in text and "Full member" in text and "Gala dinner" in text and "fee_social" in text


# ------------------------------------------------------------------------------------------------ restore + reminders

U1, U2, U3 = "11111111-aaaa-bbbb-cccc-000000000001", "22222222-aaaa-bbbb-cccc-000000000002", "33333333-aaaa-bbbb-cccc-000000000003"


def removed_early_bird_sb():
    """Conference 7 lost its only tier (an early-bird price) to a removal; U1 and U2 save it, U3 unsaved it."""
    eb = {"id": 70, "conference_id": 7, "tier_label": "Early bird delegate", "price_gbp": 200, "currency": "GBP",
          "is_early_bird": True, "early_bird_deadline": "2027-01-15", "created_at": "x"}
    sb = FakeSB({"conferences": [{"id": 7, "source_id": 14, "conference_name": "AKI Course 2027"}],
                 "saved_conferences": [{"user_id": U1, "conference_id": 7}, {"user_id": U2, "conference_id": 7},
                                       {"user_id": U3, "conference_id": 8}],
                 "user_reminders": [{"id": 1, "user_id": U1, "conference_id": 7, "source": "auto", "status": "cancelled",
                                     "reminder_type": "registration_deadline"},
                                    {"id": 2, "user_id": U2, "conference_id": 7, "source": "manual", "status": "cancelled",
                                     "reminder_type": "registration_deadline"}],
                 "data_quarantine": [dict(Q.make_row(run_id="cleanup-1", source_id=14, table_name="pricing_tiers",
                                                     reason_code="fee_social", writer="scraper", row_id=70, conference_id=7,
                                                     old_value=eb), id=1, restored_at=None)]})
    sb.rpcs["auto_reminders_for_save"] = lambda a: 1
    return sb


def test_restore_revives_auto_reminders_once_per_current_saver_only(db):
    sb = db(removed_early_bird_sb())
    res = R.restore(database, sb, Q.fetch(sb, conference_id=7), apply=True)
    assert res["counts"] == {"restored": 1} and len(sb.tables["pricing_tiers"]) == 1
    calls = [a for n, a in sb.rpc_log if n == "auto_reminders_for_save"]
    assert sorted((c["p_user"], c["p_conference"]) for c in calls) == [(U1, 7), (U2, 7)]       # once each; never U3 (unsaved)
    assert res["reminders"]["savers"] == 2 and res["reminders"]["revived"] == 2 and res["reminders"]["errors"] == 0
    # a second run restores nothing and revives nothing more (idempotent)
    before = len(sb.rpc_log)
    res2 = R.restore(database, sb, Q.fetch(sb, conference_id=7), apply=True)
    assert res2["reminders"] is None and len(sb.rpc_log) == before


def test_restore_dry_run_prints_counts_and_prefixes_only_and_calls_nothing(db, capsys):
    sb = db(removed_early_bird_sb())
    res = R.restore(database, sb, Q.fetch(sb, conference_id=7), apply=False)
    assert res["counts"] == {"would_restore": 1} and sb.rpc_log == [] and not sb.tables.get("pricing_tiers")
    rem = res["reminders"]
    assert rem["savers"] == 2 and rem["revived"] == 0 and sb.writes("user_reminders") == []
    assert rem["per_conference"][7]["savers"] == [U1[:8], U2[:8]]
    assert rem["per_conference"][7]["cancelled_auto"] == 1                 # U1's auto row; U2's manual row is not counted
    assert U1 not in json.dumps(res)                                         # full ids never leave the function


def test_restore_without_tier_restores_makes_no_reminder_call(db):
    sb = db(removed_early_bird_sb())
    sb.tables["pricing_tiers"] = [{"id": 99, "conference_id": 7, "tier_label": "Newer", "price_gbp": 300, "currency": "GBP"}]
    res = R.restore(database, sb, Q.fetch(sb, conference_id=7), apply=True)
    assert res["counts"] == {"skipped_changed": 1} and sb.rpc_log == [] and res["reminders"] is None


def test_a_failing_reminder_call_never_undoes_the_restore(db):
    sb = db(removed_early_bird_sb())
    del sb.rpcs["auto_reminders_for_save"]                                   # PGRST202: function missing
    res = R.restore(database, sb, Q.fetch(sb, conference_id=7, include_restored=True), apply=True)
    assert res["counts"] == {"restored": 1} and len(sb.tables["pricing_tiers"]) == 1 and res["reminders"]["errors"] == 2
    assert sb.tables["data_quarantine"][0]["restored_at"] is not None


def test_the_sql_function_only_touches_auto_rows():
    sql = open("../supabase/migrations/20261205000000_auto_reminders.sql", encoding="utf-8").read()
    body = sql[sql.index("FUNCTION public.auto_reminders_for_save"):sql.index("FUNCTION public.resync_auto_reminders")]
    assert "WHERE ur.source = 'auto' AND ur.status IN ('scheduled','cancelled')" in body and "'auto')" in body


def test_cleanup_copies_come_back_next_to_the_surviving_tiers(db):
    sb = db(seed())
    run(sb, apply=True)
    assert sorted(t["id"] for t in sb.tables["pricing_tiers"]) == [1, 2, 3]
    res = R.restore(database, sb, Q.fetch(sb, run_id="cleanup-20261209"), apply=True)
    assert res["counts"] == {"restored": 5} and len(sb.tables["pricing_tiers"]) == 8
    again = R.restore(database, sb, Q.fetch(sb, run_id="cleanup-20261209", include_restored=True), apply=True)
    assert "restored" not in again["counts"] and len(sb.tables["pricing_tiers"]) == 8      # idempotent: same label+price present
