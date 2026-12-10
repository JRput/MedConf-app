"""data_quarantine helpers (quarantine.py) and the quarantine -> restore round trip (tools/restore_quarantine.py).
Fake Supabase client only (test_database_fake.py); nothing touches the network or the production database."""
import datetime as dt
import decimal
from datetime import date

import pytest

import data_contract as dc
import database
import quarantine as Q
from evidence import EvidenceText as E
from test_database_fake import FakeSB
from tools import restore_quarantine as R

TODAY = date(2026, 12, 8)
PAGE = "AKI Course 2027\nDate: 10 and 11 March 2027\nVenue: Hotel Bedruthan, Leeds\n"
# fix wave 3 (C1): a page must be a real read of THIS event (>= evidence.MIN_PAGE_TEXT_CHARS, title words) before a stored
# value may be refused against it
PAGE += "About this course\nThe AKI Course is a two-day programme on acute kidney injury for trainees and consultants, covering recognition, assessment and management, with case discussions and small-group workshops led by the course faculty and visiting speakers.\n"


def ctx(source_id=14, writer="scraper", **kw):
    return dc.ContractContext(source_id, writer, today=TODAY, **kw)


def own(text=PAGE):
    return E("https://x.org/aki", "own_page", "page", text)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "14")
    database.reset_contract_stats()
    database.set_run_id("test-run")
    yield
    database.set_run_id("")


def install(monkeypatch, sb):
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": False, "course_sessions": False})
    monkeypatch.setattr(database, "_DESC_QUALITY_COLUMN", {"conferences": False})
    Q._AVAILABLE.clear()
    return sb


# ------------------------------------------------------------------------------------------------ helpers

def test_json_safe_and_make_row():
    row = Q.make_row(run_id="r", source_id=1, table_name="conferences", reason_code="no_evidence", writer="scraper",
                     row_id=3, conference_id=3, field="start_date",
                     old_value=dt.date(2026, 1, 2), new_value={"x": decimal.Decimal("2.50"), "s": {1, 2}})
    assert row["old_value"] == "2026-01-02" and row["new_value"] == {"x": 2.5, "s": [1, 2]}
    with pytest.raises(ValueError):
        Q.make_row(run_id="r", source_id=1, table_name="user_profiles", reason_code="x", writer=None)


def test_record_fails_closed_when_the_table_is_absent_or_the_insert_fails():
    row = Q.make_row(run_id="r", source_id=1, table_name="conferences", reason_code="x", writer="scraper")
    with pytest.raises(Q.QuarantineUnavailable):
        Q.record(FakeSB(absent={"data_quarantine"}), [row])
    sb = FakeSB(fail_insert={"data_quarantine"})
    with pytest.raises(Q.QuarantineUnavailable):
        Q.record(sb, [row])
    with pytest.raises(Q.QuarantineUnavailable):
        Q.require(FakeSB(absent={"data_quarantine"}))
    assert Q.record(FakeSB(), []) == []


def test_record_returns_ids_attach_discard_and_fetch_filters():
    sb = FakeSB()
    rows = [Q.make_row(run_id="a", source_id=1, table_name="conferences", reason_code="no_evidence", writer="scraper", conference_id=5),
            Q.make_row(run_id="b", source_id=2, table_name="pricing_tiers", reason_code="fee_hotel", writer="scraper", conference_id=6)]
    ids = Q.record(sb, rows)
    assert len(ids) == 2
    assert [r["id"] for r in Q.fetch(sb, source_id=1)] == [ids[0]]
    assert [r["id"] for r in Q.fetch(sb, reason="fee_hotel")] == [ids[1]]
    assert [r["id"] for r in Q.fetch(sb, run_id="a", conference_id=5)] == [ids[0]]
    Q.attach(sb, ids[:1], conference_id=99, row_id=99)
    assert sb.tables["data_quarantine"][0]["conference_id"] == 99
    Q.mark_restored(sb, ids[:1])
    assert [r["id"] for r in Q.fetch(sb)] == [ids[1]]
    assert len(Q.fetch(sb, include_restored=True)) == 2
    Q.discard(sb, ids[1:])
    assert [r["id"] for r in sb.tables["data_quarantine"]] == [ids[0]]


def test_flagged_fields_ignores_writer_discipline_restored_and_other_tables():
    sb = FakeSB()
    mk = lambda reason, field, table="conferences", cid=7: Q.make_row(  # noqa: E731
        run_id="r", source_id=1, table_name=table, reason_code=reason, writer="scraper", conference_id=cid, field=field)
    def mk(reason, field, table="conferences", cid=7, old="Old", written=None, writer="scraper"):
        return Q.make_row(run_id="r", source_id=1, table_name=table, reason_code=reason, writer=writer, conference_id=cid,
                          field=field, old_value=old, new_value={"proposed": "x", "written": written})
    ids = Q.record(sb, [mk("no_evidence", "venue_name"), mk("remediator_overwrite", "city"), mk("cpd_out_of_range", "cpd_points"),
                        mk("no_evidence", "city", cid=8), mk("fee_hotel", None, table="pricing_tiers")])
    Q.mark_restored(sb, [ids[2]])
    assert Q.flagged_fields(sb, 7) == {"venue_name"}
    assert database_flagged(sb) == {"venue_name"}
    assert Q.flagged_fields(FakeSB(absent={"data_quarantine"}), 7) == set()      # unreadable table: nothing is flagged


def database_flagged(sb):
    old, database.supabase = database.supabase, sb
    try:
        return database.flagged_fields(7)
    finally:
        database.supabase = old


# ------------------------------------------------------------------------------------------------ contract-on writes need the table

def test_a_contract_on_write_without_the_holding_table_raises_and_writes_nothing(monkeypatch, on):
    sb = install(monkeypatch, FakeSB({"conferences": [{"id": 1, "source_id": 14, "conference_name": "AKI Course 2027"}]},
                                     absent={"data_quarantine"}))
    with pytest.raises(Q.QuarantineUnavailable):
        database.update_conference(1, {"venue_name": "Hotel X"}, ctx=ctx(corpus=[own()]))
    with pytest.raises(Q.QuarantineUnavailable):
        database.insert_conference({"conference_name": "AKI Course 2027", "source_id": 14}, ctx=ctx())
    with pytest.raises(Q.QuarantineUnavailable):
        database.delete_pricing_tiers(1, ctx=ctx())
    assert sb.writes("conferences") == [] and sb.writes("pricing_tiers") == []


def test_a_failing_copy_stops_the_write(monkeypatch, on):
    sb = install(monkeypatch, FakeSB({"conferences": [{"id": 1, "source_id": 14, "conference_name": "AKI Course 2027",
                                                       "venue_name": "Old Hotel"}]}, fail_insert={"data_quarantine"}))
    with pytest.raises(Q.QuarantineUnavailable):
        database.update_conference(1, {"venue_name": "Hotel Nowhere"}, ctx=ctx(corpus=[own()]))
    assert sb.tables["conferences"][0]["venue_name"] == "Old Hotel"


# ------------------------------------------------------------------------------------------------ round trip

def _seed():
    return FakeSB({"conferences": [{"id": 1, "source_id": 14, "conference_name": "AKI Course 2027", "event_type": "course",
                                    "source_url": "https://x.org/aki", "start_date": "2027-03-10", "end_date": "2027-03-11",
                                    "venue_name": "Old Hotel", "city": "Leeds"}]})


def test_round_trip_update_quarantines_then_restore_puts_the_old_value_back(monkeypatch, on):
    sb = install(monkeypatch, _seed())
    # OR-TA (owner rule 2026-12-10): missing evidence no longer removes a stored value - an unevidenced proposal leaves
    # 'Old Hotel' in place. The removal this round trip restores comes from a specific rule (an online marker is no place).
    database.update_conference(1, {"venue_name": "Hotel Nowhere"}, ctx=ctx(corpus=[own()]))
    assert sb.tables["conferences"][0]["venue_name"] == "Old Hotel"
    database.reset_contract_stats()
    sb = install(monkeypatch, _seed())
    database.update_conference(1, {"venue_name": "Location Online"}, ctx=ctx(corpus=[own()]))
    # the contract refused the venue (an online marker, not a place): NULL, the old value copied first
    assert sb.tables["conferences"][0]["venue_name"] is None
    cp = [r for r in sb.tables["data_quarantine"] if r["field"] == "venue_name"]
    assert len(cp) == 1 and cp[0]["old_value"] == "Old Hotel" and cp[0]["reason_code"] == dc.LOCATION_MARKER_VENUE
    assert cp[0]["new_value"] == {"proposed": "Location Online", "written": None}
    assert cp[0]["run_id"] == "test-run" and cp[0]["source_id"] == 14 and cp[0]["writer"] == "scraper"
    assert cp[0]["conference_id"] == 1 and cp[0]["table_name"] == "conferences"
    order = [(w[0], w[1]) for w in sb.log if w[0] in ("insert", "update")]
    assert order.index(("insert", "data_quarantine")) < order.index(("update", "conferences"))   # copy BEFORE the write
    assert database.contract_stats() == {14: {dc.LOCATION_MARKER_VENUE: 1}}

    # dry run changes nothing
    rows = Q.fetch(sb, source_id=14)
    dry = R.restore(database, sb, rows, apply=False)
    assert dry["counts"] == {"would_restore": 1} and sb.tables["conferences"][0]["venue_name"] is None
    assert sb.tables["data_quarantine"][0]["restored_at"] is None

    res = R.restore(database, sb, rows, apply=True)
    assert res["counts"] == {"restored": 1}
    assert sb.tables["conferences"][0]["venue_name"] == "Old Hotel"
    assert sb.tables["data_quarantine"][0]["restored_at"] is not None
    assert R.restore(database, sb, Q.fetch(sb, source_id=14), apply=True)["counts"] == {}       # nothing left to restore


def test_restore_leaves_a_row_that_changed_since(monkeypatch, on):
    sb = install(monkeypatch, _seed())
    database.update_conference(1, {"venue_name": "Location Online"}, ctx=ctx(corpus=[own()]))     # OR-TA: a specific-rule removal
    sb.tables["conferences"][0]["venue_name"] = "Hotel Bedruthan"            # someone fixed it by hand afterwards
    res = R.restore(database, sb, Q.fetch(sb, conference_id=1), apply=True)
    assert res["counts"] == {"skipped_changed": 1}
    assert sb.tables["conferences"][0]["venue_name"] == "Hotel Bedruthan"
    assert sb.tables["data_quarantine"][0]["restored_at"] is None            # still open for a later decision


def test_restore_cas_loses_a_race(monkeypatch, on):
    sb = install(monkeypatch, _seed())
    database.update_conference(1, {"venue_name": "Location Online"}, ctx=ctx(corpus=[own()]))     # OR-TA: a specific-rule removal
    rows = Q.fetch(sb, conference_id=1)
    real = database.restore_conference_values
    monkeypatch.setattr(database, "restore_conference_values",
                        lambda cid, values, expected: sb.tables["conferences"][0].update(venue_name="Raced") or real(cid, values, expected))
    assert R.restore(database, sb, rows, apply=True)["counts"] == {"skipped_changed": 1}
    assert sb.tables["conferences"][0]["venue_name"] == "Raced"


def test_round_trip_tiers_deleted_then_reinserted(monkeypatch, on):
    sb = install(monkeypatch, FakeSB({
        "conferences": [{"id": 1, "source_id": 14, "conference_name": "AKI Course 2027"}],
        "pricing_tiers": [{"id": 10, "conference_id": 1, "tier_label": "Delegate", "price_gbp": 250, "currency": "GBP",
                           "evidence_url": "https://x.org/aki", "evidence_identity": "own_page", "created_at": "2026-12-01"},
                          {"id": 11, "conference_id": 1, "tier_label": "Trainee", "price_gbp": 150, "currency": "GBP",
                           "evidence_url": "https://x.org/aki", "evidence_identity": "own_page", "created_at": "2026-12-01"}]}))
    database.delete_pricing_tiers(1, ctx=ctx(), reason="replaced")
    assert sb.tables["pricing_tiers"] == []
    cps = sb.tables["data_quarantine"]
    assert len(cps) == 2 and {c["old_value"]["tier_label"] for c in cps} == {"Delegate", "Trainee"}
    assert all(c["table_name"] == "pricing_tiers" and c["reason_code"] == "replaced" and c["row_id"] in ("10", "11") for c in cps)
    res = R.restore(database, sb, Q.fetch(sb, source_id=14), apply=True)
    assert res["counts"] == {"restored": 2}
    back = sorted((t["tier_label"], t["price_gbp"]) for t in sb.tables["pricing_tiers"])
    assert back == [("Delegate", 250), ("Trainee", 150)] and all(t["id"] not in (10, 11) for t in sb.tables["pricing_tiers"])
    assert all(c["restored_at"] for c in cps)


def test_tiers_are_not_restored_next_to_a_newer_set(monkeypatch, on):
    sb = install(monkeypatch, FakeSB({"conferences": [{"id": 1, "source_id": 14, "conference_name": "AKI Course 2027"}],
                                      "pricing_tiers": [{"id": 10, "conference_id": 1, "tier_label": "Delegate", "price_gbp": 250,
                                                         "currency": "GBP"}]}))
    database.delete_pricing_tiers(1, ctx=ctx())
    sb.tables["pricing_tiers"].append({"id": 50, "conference_id": 1, "tier_label": "Standard", "price_gbp": 300, "currency": "GBP"})
    assert R.restore(database, sb, Q.fetch(sb, conference_id=1), apply=True)["counts"] == {"skipped_changed": 1}
    assert [t["id"] for t in sb.tables["pricing_tiers"]] == [50]


def test_round_trip_sessions(monkeypatch, on):
    sb = install(monkeypatch, FakeSB({
        "conferences": [{"id": 1, "source_id": 14, "conference_name": "AKI Course 2027", "event_type": "course"}],
        "course_sessions": [{"id": "s1", "course_id": 1, "start_date": "2027-03-10", "city": "Leeds", "created_at": "x"}]}))
    database.delete_course_sessions(1, ctx=ctx())
    assert sb.tables["course_sessions"] == []
    assert R.restore(database, sb, Q.fetch(sb, conference_id=1), apply=True)["counts"] == {"restored": 1}
    assert [(s["course_id"], s["start_date"], s["city"]) for s in sb.tables["course_sessions"]] == [(1, "2027-03-10", "Leeds")]


def test_noop_rows_are_neither_stamped_nor_restored(monkeypatch, on):
    sb = install(monkeypatch, _seed())
    sb.tables["conferences"][0]["venue_name"] = "Hotel Bedruthan"            # on the page: kept
    # a refused proposal for an empty field: nothing was stored before, nothing to give back
    sb.tables["conferences"][0]["cpd_points"] = None
    database.update_conference(1, {"cpd_points": 999}, ctx=ctx(corpus=[own()]))
    rows = Q.fetch(sb, conference_id=1)
    assert rows and all(r["old_value"] is None for r in rows if r["field"] == "cpd_points")
    res = R.restore(database, sb, rows, apply=True)
    assert set(res["counts"]) == {"noop"} and sb.tables["conferences"][0]["cpd_points"] is None
    # fix wave 3 (M1): a no-op is never stamped restored (it stays visible for the owner's review)
    assert not any(r["restored_at"] for r in sb.tables["data_quarantine"])


def test_restore_cli_requires_a_selector(capsys):
    with pytest.raises(SystemExit):
        R.main([])
    assert "at least one of" in capsys.readouterr().err
