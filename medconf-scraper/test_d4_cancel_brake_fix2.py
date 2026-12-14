"""D4-BRK fix wave 2 (blind re-verify): regression tests for NEW-1 .. NEW-5.

Each test is one of the re-verify probes (scratchpad d4rev2/test_probe2.py) or a finding turned around: it FAILS on 2868434
and passes after this wave (the guards marked 'guard' pass on both). Fake Supabase client, no network."""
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


def _day31():
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=31)


# ============================================================================ NEW-1: approvals outlive the 30-day purge
def test_fix2_new1_approval_survives_the_purge_while_the_row_shows_it(monkeypatch):
    """Probe test_approved_forgotten_after_purge: day 31, one weekly re-read of 1 of 5 approved genuine labels took all 5
    down (2868434: the purge deleted the approvals)."""
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 6)])
    _approve_all(sb)
    assert len(shown(sb)) == 5
    res = PQ.purge(sb, apply=True, now=_day31())
    assert res["deleted"] == 0 and len(label_holds(sb, open_only=False)) == 5
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(1, NOTE)])
    assert shown(sb) == {i: NOTE for i in range(1, 6)} and scraper.CANCEL_NOTICE_HOLDS == []


def test_fix2_new1_purge_deletes_an_approval_once_the_row_no_longer_shows_it(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 6)])
    _approve_all(sb)
    conf(sb, 2)["cancel_notice"] = None                 # the notice went away from #2's page
    conf(sb, 3)["cancel_notice"] = OTHER                # #3 now shows another sentence
    res = PQ.purge(sb, apply=True, now=_day31())
    assert res["deleted"] == 2
    assert sorted(x["conference_id"] for x in label_holds(sb, open_only=False)) == [1, 4, 5]


def test_fix2_new1_purge_keeps_approvals_when_the_rows_are_unreadable(monkeypatch, capsys):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 6)])
    _approve_all(sb)
    real = sb.table

    def table(name):
        if name == "conferences":
            raise RuntimeError("down")
        return real(name)
    monkeypatch.setattr(sb, "table", table)
    assert PQ.purge(sb, apply=True, now=_day31())["deleted"] == 0
    assert "approved cancellation labels kept" in capsys.readouterr().out


def test_fix2_guard_other_expired_label_entries_are_still_purged(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 6)])
    HC.reject(sb, HC.select(sb, source=14, field="cancel_notice"), apply=True, db=database)     # rejected: not kept
    assert PQ.purge(sb, apply=True, now=_day31())["deleted"] == 5


def test_fix2_new1_purge_norm_equals_the_database_norm():
    for t in ["  This   EVENT has been cancelled ", "x" * 400, "", None, "Ünïcode  ﬁ cancelled"]:
        assert PQ._label_norm(t) == database.cancel_notice_norm(t)


# ============================================================================ NEW-2: held rows re-read tonight still count
def test_fix2_new2_held_rows_reread_tonight_count(monkeypatch):
    """Probe test_drip_hole_held_rows_reread_tonight_not_counted (2868434: #5 shown although 4 rows hold the sentence)."""
    sb = world(monkeypatch, live=10)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    assert shown(sb) == {}
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(1, NOTE), (2, NOTE), (3, NOTE), (5, NOTE)])
    assert shown(sb) == {}
    h = scraper.CANCEL_NOTICE_HOLDS[-1]
    assert (h["n"], h["proposed"], h["pending"]) == (5, 1, 4)         # each live row once


def test_fix2_new2_daily_read_source_counts_its_held_sentence(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    for night in range(3):                              # every held row re-read every night + one new page
        scraper.CANCEL_NOTICE_HOLDS.clear()
        run(sb, [(i, NOTE) for i in (1, 2, 3, 4)] + [(10 + night, NOTE)])
        assert shown(sb) == {}


def test_fix2_guard_same_night_only_new_trips(monkeypatch):
    sb = world(monkeypatch, live=10)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    run(sb, [(5, NOTE)])
    assert shown(sb) == {}


# ============================================================================ NEW-3: a failed context read takes nothing down
def test_fix2_new3_transient_held_read_error_never_takes_approved_labels_down(monkeypatch, caplog):
    """Probe test_transient_held_read_error_takes_down_approved (2868434: all 5 approved labels taken down)."""
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 6)])
    _approve_all(sb)
    real = Q.fetch_held
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("timeout")
        return real(*a, **k)
    monkeypatch.setattr(Q, "fetch_held", flaky)
    scraper.CANCEL_NOTICE_HOLDS.clear()
    with caplog.at_level("ERROR"):
        run(sb, [(1, NOTE), (20, NOTE)])
    assert shown(sb) == {i: NOTE for i in range(1, 6)}                # nothing taken down
    assert 20 not in shown(sb)                                         # tonight's proposals are held
    assert "none taken down" in caplog.text
    assert scraper.CANCEL_NOTICE_HOLDS[-1]["taken_down"] == []


def test_fix2_new3_stored_label_read_error_takes_nothing_down(monkeypatch):
    sb = world(monkeypatch, live=100, stored={7: NOTE, 8: NOTE})
    calls = {"n": 0}
    real = database._cancel_notice_rows

    def flaky(sid):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("timeout")
        return real(sid)
    monkeypatch.setattr(database, "_cancel_notice_rows", flaky)
    run(sb, [(1, NOTE)])
    assert shown(sb) == {7: NOTE, 8: NOTE} and 1 in {x["conference_id"] for x in label_holds(sb)}


# ============================================================================ NEW-4: an open hold closes when the notice goes
def test_fix2_new4_open_hold_closes_when_a_complete_read_finds_no_notice(monkeypatch):
    """Probe test_open_hold_forever_blocks_genuine_same_sentence (2868434: the genuine label on #50 stayed held)."""
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    run(sb, [(i, "") for i in (1, 2, 3, 4)])           # the strip is gone: complete reads find no notice
    assert label_holds(sb) == []
    assert {x["decision"] for x in label_holds(sb, open_only=False)} == {"superseded"}
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(50, NOTE)])
    assert shown(sb) == {50: NOTE}


def test_fix2_new4_only_the_rows_read_without_a_notice_are_closed(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    run(sb, [(1, ""), (2, "")])
    assert sorted(x["conference_id"] for x in label_holds(sb)) == [3, 4]


def test_fix2_new4_rejected_and_approved_entries_are_not_closed(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    rows = HC.select(sb, source=14, field="cancel_notice")
    HC.approve(database, sb, [r for r in rows if r["conference_id"] == 1], apply=True)
    HC.reject(sb, [r for r in rows if r["conference_id"] == 2], apply=True, db=database)
    run(sb, [(1, ""), (2, ""), (3, "")])
    by = {x["conference_id"]: x.get("decision") for x in label_holds(sb, open_only=False)}
    assert by == {1: "approved", 2: "rejected", 3: "superseded", 4: None}


def test_fix2_new4_outside_a_run_a_clear_closes_the_hold(monkeypatch):
    import copy
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    scraper._apply_cancel_notice({"id": 14}, 1, copy.deepcopy(conf(sb, 1)), "", "https://x.org/e1", "Event 1", None)
    assert sorted(x["conference_id"] for x in label_holds(sb)) == [2, 3, 4]


# ============================================================================ NEW-5: a held un-archive's label is reported
from test_d3_fx3 import _held_world  # noqa: E402


def test_fix2_new5_held_unarchive_label_held_by_the_brake_is_reported(monkeypatch, capsys):
    sb, ids = _held_world(monkeypatch)
    database.LABEL_NOTES.clear()
    res = HC.approve(database, sb, HC.select(sb, source=14, field="archived"), apply=True)
    assert res["counts"] == {"applied": 7}
    notes = res["label_notes"]
    assert [n["conference_id"] for n in notes if n["held"]] == [4, 5, 6, 7]
    out = capsys.readouterr().out
    assert "  label of #4 (source 14) HELD by the cancellation-label brake (possible site-wide notice: 4 events of" in out
    assert "label of #7 (source 14) HELD" in out
    assert database.LABEL_NOTES == []
    listed = HC.select(sb, source=14, field="cancel_notice")              # listed like the others
    assert sorted(r["conference_id"] for r in listed) == ids


def test_fix2_guard_below_limit_no_holds_equals_d3(monkeypatch):
    sb = world(monkeypatch, live=100, stored={9: OTHER})
    calls = []
    real = database.set_cancel_notice
    monkeypatch.setattr(database, "set_cancel_notice",
                        lambda ctx, cid, t, **k: calls.append((cid, t, k)) or real(ctx, cid, t, **k))
    run(sb, [(1, NOTE), (2, OTHER), (9, OTHER)])
    assert shown(sb) == {1: NOTE, 2: OTHER, 9: OTHER}
    assert calls == [(1, NOTE, {"source_id": 14, "booking_url": "https://x.org/e1", "stored": None}),
                     (2, OTHER, {"source_id": 14, "booking_url": "https://x.org/e2", "stored": None}),
                     (9, OTHER, {"source_id": 14, "booking_url": "https://x.org/e9", "stored": OTHER})]
