"""Tests for contradiction_scan.py (Brief F5): every reason code, the comparison with the previous run, storage, dry run."""
from datetime import date, datetime, timedelta, timezone

import pytest

import accuracy_store as acc
import contradiction_scan as cs
from test_accuracy_report import FakeClient

TODAY = date(2026, 12, 8)
NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


def row(i, source_id=1, **kw):
    r = {"id": i, "source_id": source_id, "conference_name": f"Event {i}", "event_type": "conference", "event_format": "in_person",
         "start_date": "2027-03-12", "end_date": "2027-03-14", "venue_name": "ExCeL", "city": "London", "cpd_points": None,
         "abstract_deadline": None, "description": None, "is_on_demand": False, "last_detail_at": "2026-12-07T00:00:00+00:00",
         "created_at": "2026-10-01T00:00:00+00:00"}
    r.update(kw)
    return r


def scan(live, sessions=(), tiers=(), archived=()):
    return cs.scan(list(live), list(sessions), list(tiers), list(archived), TODAY, NOW)


def ids(res, code, sid=1):
    return res.get(code, {}).get(sid, [])


# ---- one test per reason code

def test_clean_rows_report_nothing():
    assert scan([row(1), row(2)]) == {}


def test_past_live_event_uses_end_then_start():
    res = scan([row(1, start_date="2026-12-01", end_date="2026-12-02"),            # ended
                row(2, start_date="2026-12-01", end_date=None),                    # single day, past
                row(3, start_date="2026-12-07", end_date="2026-12-09"),            # still running
                row(4, start_date="2026-12-08", end_date=None)])                   # today is not past
    assert ids(res, "past_live") == [1, 2]


def test_past_live_course_uses_latest_session():
    course = row(1, event_type="course", start_date="2026-11-01", end_date="2026-11-02")
    sessions = [{"course_id": 1, "start_date": "2026-11-01", "end_date": None}, {"course_id": 1, "start_date": "2027-02-01", "end_date": "2027-02-02"}]
    assert "past_live" not in scan([course], sessions)                              # a future session keeps it live
    old = [{"course_id": 1, "start_date": "2026-11-01", "end_date": "2026-11-02"}]
    assert ids(scan([course], old), "past_live") == [1]


def test_archived_course_with_future_session():
    archived = [{"id": 9, "source_id": 2, "event_type": "course", "archived": True},
                {"id": 10, "source_id": 2, "event_type": "course", "archived": True}]
    sessions = [{"course_id": 9, "start_date": "2027-01-05", "end_date": None}, {"course_id": 10, "start_date": "2026-06-01", "end_date": None}]
    res = scan([], sessions, archived=archived)
    assert ids(res, "archived_course_future", 2) == [9]


def test_online_with_physical_venue():
    res = scan([row(1, event_format="online", venue_name="ExCeL London", city="London"),
                row(2, event_format="online", venue_name="Online (Zoom)", city="Online"),
                row(3, event_format="online", venue_name=None, city=None),
                row(4, event_format="hybrid", venue_name="ExCeL")])
    assert ids(res, "online_physical_venue") == [1]


def test_description_year_mismatch_title_year_and_wrong_edition():
    res = scan([row(1, conference_name="ESOC 2027", start_date="2026-05-01", end_date="2026-05-03"),     # title year vs dates
                row(2, conference_name="UKITE 2026", start_date="2026-09-01", end_date="2026-09-02"),    # fine
                row(3, conference_name="UKITE 2026", start_date="2026-09-01", end_date="2026-09-02",
                    description="UKITE 2025 will take place in Manchester on 3 and 4 September 2025 and brings together "
                                "trainees from every specialty for teaching, networking and prizes over two days.")])
    assert 1 in ids(res, "description_year_mismatch")
    assert 2 not in ids(res, "description_year_mismatch")
    assert 3 in ids(res, "description_year_mismatch")


def test_fee_label_denylist_flags_non_ticket_labels_only():
    live = [row(1), row(2), row(3), row(4)]
    tiers = [{"conference_id": 1, "tier_label": "Hotel accommodation"}, {"conference_id": 2, "tier_label": "Member · Dinner (optional)"},
             {"conference_id": 3, "tier_label": "Registration Fees · Non-Members (incl. networking dinner)"},
             {"conference_id": 4, "tier_label": "Non-sponsors industry rate"}, {"conference_id": 4, "tier_label": "Delegate"},
             {"conference_id": 99, "tier_label": "Refundable deposit"}]                   # not a live row
    assert ids(scan(live, tiers=tiers), "fee_label_denylist") == [1, 2]
    assert cs.fee_label_denied("Visa Invitation Letter") and cs.fee_label_denied("Refundable deposit")
    assert cs.fee_label_denied("Annual Associate membership fee") and not cs.fee_label_denied("Member rate")
    assert cs.fee_label_denied("Per candidate charge to centres")


def test_abstract_deadline_shared_by_five_events_of_one_source():
    live = [row(i, abstract_deadline="2026-12-07") for i in range(1, 6)] + [row(6, abstract_deadline="2026-12-07", source_id=2),
                                                                            row(7, abstract_deadline="2027-01-01")]
    res = scan(live)
    assert ids(res, "abstract_deadline_shared") == [1, 2, 3, 4, 5] and "abstract_deadline_shared" not in str(ids(res, "abstract_deadline_shared", 2))
    assert scan(live[:4]).get("abstract_deadline_shared") is None                          # 4 is not enough


def test_start_after_end():
    assert ids(scan([row(1, start_date="2027-03-14", end_date="2027-03-12"), row(2)]), "start_after_end") == [1]


def test_cpd_out_of_range():
    live = [row(1, cpd_points=0), row(2, cpd_points=-3), row(3, cpd_points=12, start_date="2027-03-12", end_date="2027-03-12"),
            row(4, cpd_points=12, start_date="2027-03-12", end_date="2027-03-13"), row(5, cpd_points=6), row(6, cpd_points=None)]
    assert ids(scan(live), "cpd_out_of_range") == [1, 2, 3]


def test_duplicates_across_sources_within_three_days():
    live = [row(1, 1, conference_name="British Society of Gastroenterology Annual Meeting 2027", start_date="2027-03-10"),
            row(2, 2, conference_name="British Society of Gastroenterology: Annual Meeting 2027", start_date="2027-03-12"),
            row(3, 3, conference_name="British Society of Gastroenterology Annual Meeting 2027", start_date="2027-06-01"),   # far apart
            row(4, 1, conference_name="British Society of Gastroenterology Annual Meeting 2027", start_date="2027-03-11"),   # same source
            row(5, 1, conference_name="Annual meeting", start_date="2027-03-10"), row(6, 2, conference_name="Annual meeting", start_date="2027-03-10")]
    res = scan(live)
    assert ids(res, "duplicate_across_sources", 1) == [1, 4] and ids(res, "duplicate_across_sources", 2) == [2]
    assert 3 not in sum(res["duplicate_across_sources"].values(), [])                      # not within 3 days
    assert 5 not in ids(res, "duplicate_across_sources", 1)                                # generic short title is ignored


def test_stale_detail_is_counted_separately():
    live = [row(1, last_detail_at="2026-11-20T00:00:00+00:00"), row(2, last_detail_at="2026-12-01T00:00:00+00:00"),
            row(3, last_detail_at=None, created_at="2026-10-01T00:00:00+00:00"), row(4, last_detail_at=None, created_at="2026-12-05T00:00:00+00:00")]
    assert ids(scan(live), "stale_detail") == [1, 3]
    assert "stale_detail" in cs.SEPARATE_CODES and "stale_detail" not in cs.GATING_CODES


# ---- comparison + storage

def test_compare_first_run_is_baseline_never_red():
    cur = scan([row(1, start_date="2026-12-01", end_date="2026-12-02")])
    assert cs.compare(cur, None) == [] and cs.compare(cur, []) == []


def _prev(run_id, current):
    return cs.storage_rows(run_id, current)


def test_compare_increase_is_red_with_new_row_ids():
    prev = _prev("p", scan([row(1, start_date="2026-12-01", end_date="2026-12-02")]))
    cur = scan([row(1, start_date="2026-12-01", end_date="2026-12-02"), row(2, start_date="2026-11-01", end_date="2026-11-02")])
    inc = cs.compare(cur, prev)
    assert inc == [{"code": "past_live", "source_id": 1, "prev": 1, "now": 2, "new_ids": [2]}]


def test_compare_equal_or_fewer_is_not_red_and_stale_never_gates():
    prev = _prev("p", scan([row(1, start_date="2026-12-01", end_date="2026-12-02"), row(2, start_date="2026-11-01", end_date="2026-11-02")]))
    assert cs.compare(scan([row(1, start_date="2026-12-01", end_date="2026-12-02")]), prev) == []
    stale = scan([row(i, last_detail_at="2026-01-01T00:00:00+00:00") for i in range(1, 30)])
    assert cs.compare(stale, _prev("p", {})) == []                       # more stale rows than before: separate, no gate


def test_compare_new_code_for_a_source_counts_from_zero():
    prev = _prev("p", {})
    inc = cs.compare(scan([row(1, start_date="2027-03-14", end_date="2027-03-12")]), prev)
    assert [(i["code"], i["prev"], i["now"]) for i in inc] == [("start_after_end", 0, 1)]


def test_storage_rows_totals_and_per_source():
    cur = scan([row(1, start_date="2027-03-14", end_date="2027-03-12"), row(2, 5, start_date="2027-03-14", end_date="2027-03-12")])
    rows = cs.storage_rows("r1", cur)
    codes = {r["reason_code"] for r in rows}
    assert codes == set(cs.ALL_CODES)                                   # a totals row even for clean codes
    tot = [r for r in rows if r["reason_code"] == "start_after_end" and r["source_id"] is None][0]
    assert tot["count"] == 2
    per = {r["source_id"]: r for r in rows if r["reason_code"] == "start_after_end" and r["source_id"] is not None}
    assert per[1]["row_ids"] == [1] and per[5]["row_ids"] == [2]
    clean = [r for r in rows if r["reason_code"] == "past_live"][0]
    assert clean["count"] == 0 and clean["source_id"] is None


# ---- run() end to end

def _db(live, sessions=(), tiers=(), archived=(), contra=()):
    return {"conferences": [dict(r, archived=False) for r in live] + [dict(r) for r in archived],
            "course_sessions": [dict(s, id=i) for i, s in enumerate(sessions)], "pricing_tiers": [dict(t, id=i) for i, t in enumerate(tiers)],
            "scraper_sources": [{"id": 1, "source_name": "S1", "active": True}], "contradiction_runs": list(contra)}


def test_run_dry_run_writes_nothing_but_reports(tmp_path):
    cl = FakeClient(_db([row(1, start_date="2026-12-01", end_date="2026-12-02")]))
    res = cs.run(cl, run_id="c1", dry_run=True, out_dir=tmp_path, today=TODAY)
    assert cl.writes == [] and "dry run" in res["stored"]
    assert (tmp_path / "contradictions-2026-12-08-dryrun.md").exists() and (tmp_path / "contradictions-2026-12-08-dryrun.json").exists()
    assert "baseline" in res["markdown"] and res["red"] is False


def test_run_two_nights_second_night_increase_is_red(tmp_path):
    live = [row(1, start_date="2026-12-01", end_date="2026-12-02")]
    cl = FakeClient(_db(live))
    r1 = cs.run(cl, run_id="c1", dry_run=False, out_dir=tmp_path, today=TODAY)
    assert r1["red"] is False and cl.written_tables() == {"contradiction_runs"}
    stored = cl.tables["contradiction_runs"]
    assert any(r["reason_code"] == "past_live" and r["source_id"] == 1 and r["row_ids"] == [1] for r in stored)
    for r in stored:
        r["run_at"] = "2026-12-07T01:00:00+00:00"                          # make the first run "yesterday"
    cl.tables["conferences"].append(dict(row(2, start_date="2026-11-30", end_date="2026-12-01"), archived=False))
    r2 = cs.run(cl, run_id="c2", dry_run=False, out_dir=tmp_path, today=TODAY)
    assert r2["red"] is True and r2["increases"][0]["new_ids"] == [2]
    assert "RED" in r2["markdown"] or "new ids" in r2["markdown"]


def test_run_never_writes_conferences_tiers_or_sessions(tmp_path):
    cl = FakeClient(_db([row(1, event_format="online", venue_name="ExCeL")]))
    cs.run(cl, run_id="c1", dry_run=False, out_dir=tmp_path, today=TODAY)
    assert cl.written_tables() <= {"contradiction_runs"}


def test_run_without_the_table_degrades(tmp_path):
    cl = FakeClient(_db([row(1, start_date="2026-12-01", end_date="2026-12-02")]), missing={"contradiction_runs"})
    res = cs.run(cl, run_id="c1", dry_run=False, out_dir=tmp_path, today=TODAY)
    assert "missing" in res["stored"] and res["red"] is False and cl.writes == []


def test_main_exit_codes(tmp_path, monkeypatch):
    real = date.today()
    d = lambda n: (real - timedelta(days=n)).isoformat()                           # noqa: E731
    cl = FakeClient(_db([row(1, start_date=d(5), end_date=d(4))]))
    monkeypatch.setattr(acc, "get_client", lambda: cl)
    assert cs.main(["--out-dir", str(tmp_path), "--run-id", "c1"]) == 0            # baseline
    for r in cl.tables["contradiction_runs"]:
        r["run_at"] = "2020-01-01T00:00:00+00:00"
    cl.tables["conferences"].append(dict(row(2, start_date=d(9), end_date=d(8)), archived=False))
    assert cs.main(["--out-dir", str(tmp_path), "--run-id", "c2", "--dry-run"]) == 1   # red
    assert cs.main(["--out-dir", str(tmp_path), "--run-id", "c3", "--dry-run", "--no-fail"]) == 0


# ---- security review V1b M1: the scan fails closed

def _stored_runs(cl):
    return cl.tables.get("contradiction_runs", [])


def test_main_gate_on_a_failed_read_exits_nonzero_and_stores_nothing(tmp_path, monkeypatch, caplog):
    """A missing/renamed table or column used to read as [] (missing_ok) and the scan stored a clean baseline, or an exception
    was swallowed with exit 0. With the gate on (no --no-fail) the job must go red; nothing is stored."""
    cl = FakeClient(_db([row(1)]), missing={"course_sessions"})
    monkeypatch.setattr(acc, "get_client", lambda: cl)
    with caplog.at_level("ERROR"):
        assert cs.main(["--out-dir", str(tmp_path), "--run-id", "c1"]) == 1
    assert _stored_runs(cl) == [] and cl.writes == []
    assert any(r.levelname == "ERROR" for r in caplog.records)


def test_main_advisory_a_failed_read_exits_zero_but_logs_error(tmp_path, monkeypatch, caplog):
    cl = FakeClient(_db([row(1)]), missing={"pricing_tiers"})
    monkeypatch.setattr(acc, "get_client", lambda: cl)
    with caplog.at_level("ERROR"):
        assert cs.main(["--out-dir", str(tmp_path), "--run-id", "c1", "--no-fail"]) == 0
    assert cl.writes == [] and any(r.levelname == "ERROR" and "FAILED" in r.getMessage() for r in caplog.records)


def test_zero_live_rows_is_a_failed_read_not_a_clean_baseline(tmp_path, monkeypatch):
    cl = FakeClient(_db([]))
    with pytest.raises(Exception):
        cs.run(cl, run_id="c1", dry_run=False, out_dir=tmp_path, today=TODAY)
    assert cl.writes == []
    monkeypatch.setattr(acc, "get_client", lambda: cl)
    assert cs.main(["--out-dir", str(tmp_path), "--run-id", "c1"]) == 1
    assert cs.main(["--out-dir", str(tmp_path), "--run-id", "c2", "--no-fail"]) == 0
    assert cl.writes == []


def test_load_data_reads_are_strict():
    with pytest.raises(Exception):
        cs.load_data(FakeClient(_db([row(1)]), missing={"scraper_sources"}))
