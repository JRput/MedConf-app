"""Wave RD rule R5: a future-dated event is never archived only because it left the listing. Fake Supabase client."""
import datetime as dt
from datetime import date, timedelta

import pytest

import database
from test_database_contract import conf_row, install
from tools import unarchive_listing_drops as tool

FUT = (date.today() + timedelta(days=120)).isoformat()
FUT2 = (date.today() + timedelta(days=122)).isoformat()
PAST = (date.today() - timedelta(days=20)).isoformat()


def ago(days):
    return (dt.datetime.utcnow() - timedelta(days=days)).isoformat()


def world(monkeypatch, rows):
    sb = install(monkeypatch, conferences=rows, course_sessions=[], contract_flags=[],
                 scraper_logs=[{"id": 1, "source_id": 14, "status": "success", "run_started_at": dt.datetime.utcnow().isoformat()}],
                 scraper_sources=[{"id": 14}])
    monkeypatch.setattr(database, "_FLAGS_MISSING", set())
    monkeypatch.setattr(database, "_OPEN_FLAGS", {})
    return sb


def row(i, **kw):
    base = dict(id=i, event_type="conference", start_date=FUT, end_date=FUT2, last_seen_at=ago(30), last_detail_at=ago(30),
                last_detail_attempt_at=ago(1), last_detail_outcome="ok")
    base.update(kw)
    return conf_row(**base)


def state(sb):
    return {r["id"]: r["archived"] for r in sb.tables["conferences"]}


def flags(sb):
    return {(f["conference_id"], f["reason_code"]) for f in sb.tables["contract_flags"]}


def test_future_unlisted_unreadable_is_kept_and_flagged(monkeypatch):
    sb = world(monkeypatch, [row(1, last_detail_outcome="failed"), row(2, last_detail_outcome="blocked")])
    assert database.archive_stale_conferences(14) == 0
    assert state(sb) == {1: False, 2: False}
    assert flags(sb) == {(1, "archive_kept_unlisted_unreadable"), (2, "archive_kept_unlisted_unreadable")}


def test_future_unlisted_page_ok_is_kept_and_flagged(monkeypatch):
    sb = world(monkeypatch, [row(1), row(2, last_detail_outcome=None)])
    assert database.archive_stale_conferences(14) == 0
    assert state(sb) == {1: False, 2: False}
    assert flags(sb) == {(1, "archive_kept_unlisted"), (2, "archive_kept_unlisted")}


def test_future_page_gone_or_cancelled_is_archived(monkeypatch):
    # 'error_page' is the one recorded "own page gone / cancelled" outcome
    sb = world(monkeypatch, [row(1, last_detail_outcome="error_page")])
    assert database.archive_stale_conferences(14) == 1
    assert state(sb) == {1: True} and flags(sb) == set()


def test_past_and_undated_rows_archive_as_before(monkeypatch):
    sb = world(monkeypatch, [row(1, start_date=PAST, end_date=PAST), row(2, start_date=PAST, end_date=None),
                             row(3, start_date=None, end_date=None, last_detail_outcome="failed")])
    assert database.archive_stale_conferences(14) == 3
    assert all(state(sb).values()) and flags(sb) == set()


def test_course_with_a_future_session_is_kept(monkeypatch):
    sb = world(monkeypatch, [row(1, event_type="course", start_date=PAST, end_date=PAST)])
    sb.tables["course_sessions"].append({"id": "s", "course_id": 1, "start_date": FUT})
    assert database.archive_stale_conferences(14) == 0 and state(sb) == {1: False}


def test_seen_rows_and_unhealthy_sources_untouched(monkeypatch):
    sb = world(monkeypatch, [row(1, last_seen_at=ago(1)), row(2, source_id=99, start_date=PAST, end_date=PAST)])
    assert database.archive_stale_conferences(14) == 0 and state(sb) == {1: False, 2: False}


# ---- the restore tool ----
def tool_world(monkeypatch):
    return world(monkeypatch, [
        row(3889, archived=True, updated_at=ago(0), source_id=50),                                    # the EAU / LPCCC case
        row(2, archived=True, updated_at=ago(0), start_date=PAST, end_date=PAST),                      # date reason: not listed
        row(3, archived=True, updated_at=ago(90)),                                                     # too old
        row(4, archived=False),
    ])


def test_tool_dry_run_lists_only_future_recent_archived_rows(monkeypatch):
    sb = tool_world(monkeypatch)
    lines = []
    assert tool.run(sb, 30, [], False, out=lines.append) == 0
    text = "\n".join(lines)
    assert "id=3889" in text and "id=2 " not in text and "id=3 " not in text and "id=4 " not in text
    assert state(sb)[3889] is True                                                                     # nothing changed


def _page_ok_fetch(url):
    """FX2 N2: --conference-id --apply reads the own page too (classify); a page that supports the stored date."""
    d = date.fromisoformat(FUT).strftime("%d %B %Y")
    return 200, url, f"<html><head><title>AKI Course</title></head><body><h1>AKI Course</h1><p>Date: {d}</p>" + "<p>x</p>" * 60 + "</body></html>", False


def test_tool_apply_unarchives_only_the_given_id(monkeypatch):
    sb = world(monkeypatch, [row(3889, archived=True, updated_at=ago(0), source_id=14, conference_name="AKI Course"),
                             row(3890, archived=True, updated_at=ago(0), source_id=14, conference_name="AKI Course")])
    lines = []
    assert tool.run(sb, 30, [3889], True, out=lines.append, fetch=_page_ok_fetch, plain_fetch=lambda u: 200) == 0
    assert state(sb) == {3889: False, 3890: True}
    assert tool.run(sb, 30, [], True, out=lines.append) == 2                                           # no ids: refuses


def test_tool_apply_skips_an_id_outside_the_selection(monkeypatch):
    sb = tool_world(monkeypatch)
    assert tool.run(sb, 30, [2], True, out=lambda s: None) == 1 and state(sb)[2] is True
