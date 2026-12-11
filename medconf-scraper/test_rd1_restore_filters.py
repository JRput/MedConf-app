"""RD1: restore_quarantine filters (--field, --table, repeatable values; AND across kinds, OR within one kind).
Fake Supabase client only; nothing touches the network or the production database."""
import pytest

import database
import quarantine as Q
from test_database_fake import FakeSB
from tools import restore_quarantine as R


def _row(run, source, conf, field, table="conferences", reason="no_evidence"):
    return Q.make_row(run_id=run, source_id=source, table_name=table, reason_code=reason, writer="scraper",
                      row_id=conf, conference_id=conf, field=field, old_value="x", new_value={"proposed": "y", "written": "y"})


@pytest.fixture
def sb():
    sb = FakeSB()
    rows = [
        _row("r1", 1, 10, "specialty"),                      # 0
        _row("r1", 1, 11, "specialty"),                      # 1
        _row("r1", 1, 10, "city"),                           # 2
        _row("r2", 2, 20, "specialty", reason="other"),      # 3
        _row("r1", 1, 12, None, table="pricing_tiers"),      # 4
        _row("r2", 1, 10, "specialty"),                      # 5
    ]
    ids = Q.record(sb, rows)
    sb.ids = ids
    return sb


def ids_of(rows):
    return [r["id"] for r in rows]


def test_field_selects_only_that_field(sb):
    got = Q.fetch(sb, run_id="r1", field="specialty")
    assert ids_of(got) == [sb.ids[0], sb.ids[1]]
    assert {r["field"] for r in got} == {"specialty"}


def test_filters_and_across_kinds(sb):
    assert ids_of(Q.fetch(sb, run_id="r1", field="specialty", conference_id=10)) == [sb.ids[0]]
    assert ids_of(Q.fetch(sb, run_id="r1", table_name="pricing_tiers")) == [sb.ids[4]]
    assert ids_of(Q.fetch(sb, source_id=2, run_id="r1")) == []


def test_repeatable_values_or_within_a_kind(sb):
    assert ids_of(Q.fetch(sb, run_id=["r1", "r2"], field=["city", "specialty"], source_id=[1])) == \
        [sb.ids[0], sb.ids[1], sb.ids[2], sb.ids[5]]
    assert ids_of(Q.fetch(sb, conference_id=[11, 20])) == [sb.ids[1], sb.ids[3]]
    assert ids_of(Q.fetch(sb, reason=["other", "no_evidence"], field="specialty", run_id="r2")) == [sb.ids[3], sb.ids[5]]


def test_restored_rows_are_never_selected_again(sb):
    Q.mark_restored(sb, [sb.ids[0]])
    assert ids_of(Q.fetch(sb, run_id="r1", field="specialty")) == [sb.ids[1]]
    assert sb.ids[0] in ids_of(Q.fetch(sb, run_id="r1", field="specialty", include_restored=True))


def test_existing_call_forms_unchanged(sb):
    assert ids_of(Q.fetch(sb, source_id=2)) == [sb.ids[3]]
    assert ids_of(Q.fetch(sb, reason="other")) == [sb.ids[3]]
    assert ids_of(Q.fetch(sb, run_id="r2", conference_id=10)) == [sb.ids[5]]
    assert len(Q.fetch(sb)) == 6
    assert ids_of(Q.fetch(sb, conference_id=10, table_name="conferences")) == [sb.ids[0], sb.ids[2], sb.ids[5]]


def test_cli_field_alone_or_table_alone_is_refused(capsys):
    for argv in (["--field", "specialty"], ["--table", "pricing_tiers"], ["--field", "specialty", "--reason", "no_evidence"], []):
        with pytest.raises(SystemExit) as e:
            R.parse_selection(argv)
        assert e.value.code == 2
    capsys.readouterr()


def test_cli_parse_forms():
    args, kw = R.parse_selection(["--run-id", "r1", "--field", "specialty", "--field", "city"])
    assert kw == dict(source_id=None, reason=None, run_id=["r1"], conference_id=None, field=["specialty", "city"], table_name=None)
    assert not args.apply
    # existing forms still parse
    _, kw = R.parse_selection(["--source", "14", "--reason", "no_evidence"])
    assert kw["source_id"] == [14] and kw["reason"] == ["no_evidence"] and kw["field"] is None
    _, kw = R.parse_selection(["--conference-id", "3", "--conference-id", "4", "--table", "pricing_tiers"])
    assert kw["conference_id"] == [3, 4] and kw["table_name"] == ["pricing_tiers"]
    args, _ = R.parse_selection(["--run-id", "r", "--apply"])
    assert args.apply


def test_cli_dry_run_prints_only_the_selected_rows(sb, monkeypatch, capsys):
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.setattr(Q, "_AVAILABLE", {}, raising=False)
    rc = R.main(["--run-id", "r1", "--field", "specialty"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "DRY RUN: 2 quarantined value(s) selected" in out
    assert "conferences.specialty" in out and "conferences.city" not in out
