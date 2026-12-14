import copy
import datetime as dt

import database
import quarantine as Q
import scraper
from test_d4_cancel_brake import NOTE, OTHER, _clean, label_flags, label_holds, run, shown, world  # noqa: F401
from test_rd4_brake import _env, conf, held  # noqa: F401
from tools import held_changes as HC
from tools import purge_quarantine as PQ


def _approve_all(sb):
    return HC.approve(database, sb, HC.select(sb, source=14, field="cancel_notice"), apply=True)


def _day(n):
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=n)


# P1 NEW-3 variant: the held-columns probe answers False transiently (cache cold) at context time
def test_p1_held_available_transient_false_takes_down_approved(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 6)])
    _approve_all(sb)
    assert len(shown(sb)) == 5
    real = Q.held_available
    calls = {"n": 0}

    def flaky(client, refresh=False):
        calls["n"] += 1
        if calls["n"] == 1:
            return False
        return real(client, refresh=True)
    monkeypatch.setattr(Q, "held_available", flaky)
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(1, NOTE), (20, NOTE)])
    print("shown", shown(sb), scraper.CANCEL_NOTICE_HOLDS[-1:] and scraper.CANCEL_NOTICE_HOLDS[-1]["taken_down"])
    assert shown(sb) == {i: NOTE for i in range(1, 6)}


# P2 NEW-1 over two purge cycles (day 31, day 62) + re-reads
def test_p2_approval_survives_two_purges_and_reads(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 6)])
    _approve_all(sb)
    for d in (31, 62, 400):
        PQ.purge(sb, apply=True, now=_day(d))
        scraper.CANCEL_NOTICE_HOLDS.clear()
        run(sb, [(1, NOTE), (2, NOTE), (30, NOTE)])
        assert {k: v for k, v in shown(sb).items() if k <= 5} == {i: NOTE for i in range(1, 6)}
    # still no take-down, new strip label 30 shown below limit? count = 1 (30) -> shown
    print(shown(sb))


# P3 NEW-1: purge dry run selects nothing approved-and-shown; purge still deletes a non-label expired copy
def test_p3_purge_still_purges_non_label_copies(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 6)])
    _approve_all(sb)
    past = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat()
    sb.tables[Q.TABLE].append({"id": 99999, "table_name": "conferences", "field": "venue_name", "reason_code": "x",
                               "conference_id": 3, "source_id": 14, "expires_at": past, "new_value": {"written": None}})
    res = PQ.purge(sb, apply=True, now=_day(31))
    assert res["deleted"] == 1
    assert not any(r["id"] == 99999 for r in sb.tables[Q.TABLE])


# P4 NEW-2: weekly-rotation drip where only held rows + one new row read
def test_p4_drip_rotation_with_held_reread(monkeypatch):
    sb = world(monkeypatch, live=20)                     # limit = 3 (flat, R-T3)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])            # trip
    for night, new in enumerate((5, 6, 7)):
        scraper.CANCEL_NOTICE_HOLDS.clear()
        run(sb, [(1 + night, NOTE), (new, NOTE)])
        assert shown(sb) == {}, (night, shown(sb))


# P5 NEW-4: a hold closed by a no-notice read cannot let the strip back in a burst
def test_p5_close_then_strip_back(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    run(sb, [(1, ""), (2, "")])
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(1, NOTE), (2, NOTE)])                      # 2 proposals + 2 still-open holds (3,4) = 4 -> trip
    assert shown(sb) == {}


# P6 NEW-3 error path: approved rows re-read under error, then normal night: approved keep showing, no loop
def test_p6_error_then_normal_night_no_takedown(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 6)])
    _approve_all(sb)
    real = database._cancel_notice_rows
    calls = {"n": 0}

    def flaky(sid):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("timeout")
        return real(sid)
    monkeypatch.setattr(database, "_cancel_notice_rows", flaky)
    run(sb, [(1, NOTE), (2, NOTE)])
    monkeypatch.setattr(database, "_cancel_notice_rows", real)
    for night in range(3):
        scraper.CANCEL_NOTICE_HOLDS.clear()
        run(sb, [(1, NOTE), (2, NOTE), (40 + night, NOTE), (50 + night, NOTE), (60 + night, NOTE), (70 + night, NOTE)])
        assert {k: v for k, v in shown(sb).items() if k <= 5} == {i: NOTE for i in range(1, 6)}
    print("open holds", sorted(x["conference_id"] for x in label_holds(sb)))


# P7 rows never archived across all paths
def test_p7_never_archived(monkeypatch):
    sb = world(monkeypatch, live=10)
    run(sb, [(i, NOTE) for i in range(1, 8)])
    run(sb, [(i, "") for i in range(1, 8)])
    assert all(r["archived"] is False for r in sb.tables["conferences"])


# P8 NEW-1: approve -> label cleared by a no-notice read -> purge (day 31) -> notice back -> counted again (no stale approval)
def test_p8_cleared_then_purged_then_back(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 6)])
    _approve_all(sb)
    run(sb, [(1, "")])
    assert 1 not in shown(sb)
    res = PQ.purge(sb, apply=True, now=_day(31))
    assert res["deleted"] == 1
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(1, NOTE)])
    print(shown(sb), scraper.CANCEL_NOTICE_HOLDS)
