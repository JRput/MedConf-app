"""D3-FX (foreman 2026-12-13): conferences.gone_on - the Europe/London date of the FIRST error_page read.

Owner (2026-12-13): "An event whose page went away (or was marked gone) after it ended still counts as attended and stays in
the calendar feed for its 12 months. Only an event cancelled before its date drops out." Migration 20261213000007 decides
"gone before its date" from gone_on (last_detail_attempt_at moves when an archived row is re-read). database.mark_detail_read
sets gone_on ONCE on an error_page read, clears it on an ok read, leaves it alone otherwise, and fails soft without the
column. No network, no database (FakeSB only)."""
import pytest

import database
from test_database_fake import FakeSB


def _row(**kw):
    base = {"id": 7, "source_id": 3, "conference_name": "Gone Meeting", "start_date": "2026-11-01", "end_date": "2026-11-02",
            "archived": True, "gone_on": None}
    base.update(kw)
    return base


@pytest.fixture
def sb(monkeypatch):
    fake = FakeSB({"conferences": [_row()]})
    monkeypatch.setattr(database, "supabase", fake)
    monkeypatch.setattr(database, "_DETAIL_COLUMNS", {"conferences": True})
    monkeypatch.setattr(database, "_GONE_ON_COLUMN", {})
    monkeypatch.setattr(database, "_BRAKE_SESSION", None, raising=False)
    return fake


def _gone(fake):
    return fake.tables["conferences"][0].get("gone_on")


def test_error_page_read_sets_gone_on_to_the_london_date(sb, monkeypatch):
    monkeypatch.setattr(database, "london_today", lambda: "2026-10-30")
    database.mark_detail_read(7, "error_page", None, seen=False)
    r = sb.tables["conferences"][0]
    assert r["gone_on"] == "2026-10-30" and r["last_detail_outcome"] == "error_page"


def test_a_second_error_page_read_does_not_move_it(sb, monkeypatch):
    """The cancelled-before-its-date case: a 404 re-read after the end date (e.g. --recheck-all of an archived row) keeps
    the FIRST gone date, so the CPD functions still drop the row."""
    monkeypatch.setattr(database, "london_today", lambda: "2026-10-30")
    database.mark_detail_read(7, "error_page", None, seen=False)
    monkeypatch.setattr(database, "london_today", lambda: "2026-12-14")
    database.mark_detail_read(7, "error_page", None, seen=False)
    assert _gone(sb) == "2026-10-30"
    assert sb.tables["conferences"][0]["last_detail_attempt_at"]          # the attempt stamp itself still moves


@pytest.mark.parametrize("fresh", [True, False])
def test_an_ok_read_clears_it(sb, monkeypatch, fresh):
    sb.tables["conferences"][0]["gone_on"] = "2026-10-30"
    database.mark_detail_read(7, "ok", "h1", seen=True, fresh=fresh)
    assert _gone(sb) is None
    monkeypatch.setattr(database, "london_today", lambda: "2026-12-20")
    database.mark_detail_read(7, "error_page", None, seen=False)          # gone again later: a NEW first-gone date
    assert _gone(sb) == "2026-12-20"


def test_an_ok_read_without_a_stored_date_sends_no_gone_on_write(sb):
    database.mark_detail_read(7, "ok", "h1", seen=True)
    ups = sb.writes("conferences", "update")
    assert len(ups) == 1 and "gone_on" not in ups[0][2]                    # only the bookkeeping patch


@pytest.mark.parametrize("outcome", ["failed", "blocked"])
def test_failed_and_blocked_reads_leave_it_untouched(sb, outcome):
    sb.tables["conferences"][0]["gone_on"] = "2026-10-30"
    database.mark_detail_read(7, outcome, None, seen=False)
    assert _gone(sb) == "2026-10-30"
    assert not [w for w in sb.writes("conferences", "update") if "gone_on" in (w[2] or {})]


def test_missing_column_fails_soft_and_is_probed_once(monkeypatch, caplog):
    fake = FakeSB({"conferences": [_row()]}, missing_columns={"conferences": {"gone_on"}})
    monkeypatch.setattr(database, "supabase", fake)
    monkeypatch.setattr(database, "_DETAIL_COLUMNS", {"conferences": True})
    monkeypatch.setattr(database, "_GONE_ON_COLUMN", {})
    monkeypatch.setattr(database, "_BRAKE_SESSION", None, raising=False)
    database.mark_detail_read(7, "error_page", None, seen=False)
    database.mark_detail_read(7, "ok", "h", seen=True)
    r = fake.tables["conferences"][0]
    assert r["last_detail_outcome"] == "ok"                                # the bookkeeping itself still lands
    assert database._GONE_ON_COLUMN == {id(fake): False}
    assert sum(1 for w in fake.log if w[0] == "select") == 0               # the failed probe raised before logging
    assert "gone_on column not found" in caplog.text


def test_a_failing_write_is_logged_never_raised(sb, monkeypatch, caplog):
    database._GONE_ON_COLUMN[id(sb)] = True

    class Boom:
        def __getattr__(self, name):
            raise RuntimeError("network down")
    real = sb.table

    def table(name):
        if name == "conferences" and getattr(table, "armed", False):
            return Boom()
        return real(name)
    monkeypatch.setattr(sb, "table", table)
    database.mark_detail_read(7, "failed", None, seen=False)              # bookkeeping first (unarmed)
    table.armed = True
    database._mark_gone_on(7, "error_page")                                # must not raise
    assert "gone_on write failed" in caplog.text


def test_london_today_is_an_iso_date():
    d = database.london_today()
    assert len(d) == 10 and d[4] == "-" and d[7] == "-"
