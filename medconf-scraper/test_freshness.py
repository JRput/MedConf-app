"""freshness.py (Brief F1): due reasons and the nightly plan. Pure, no database."""
from datetime import date, timedelta

import freshness as F

TODAY = date(2026, 12, 9)


def d(n):
    return (TODAY + timedelta(days=n)).isoformat()


def ts(n):
    return f"{d(n)}T03:00:00+00:00"


def row(i, **kw):
    r = {"id": i, "start_date": d(120), "end_date": d(121), "last_detail_at": ts(-3)}
    r.update(kw)
    return r


# ---------------------------------------------------------------- due_reason
def test_new_row_has_no_id():
    assert F.due_reason({"id": None, "start_date": d(200)}, "listing", TODAY) == "new"


def test_mismatch_beats_everything_even_when_read_today():
    assert F.due_reason(row(1, last_detail_at=ts(0)), "listing", TODAY, mismatch_ids=[1]) == "mismatch"


def test_course_hub_is_daily():
    assert F.due_reason(row(1), "course_hub", TODAY) == "daily_course_hub"


def test_near_start_within_30_days_and_running_now():
    assert F.due_reason(row(1, start_date=d(30), end_date=d(31)), "listing", TODAY) == "daily_near_start"
    assert F.due_reason(row(1, start_date=d(31), end_date=d(32)), "listing", TODAY) == "weekly_rolling"
    assert F.due_reason(row(1, start_date=d(-2), end_date=d(1)), "listing", TODAY) == "daily_near_start"


def test_next_course_session_counts_as_the_start():
    r = row(1, start_date=d(200), next_session_date=d(10))
    assert F.due_reason(r, "listing", TODAY) == "daily_near_start"


def test_deadlines_within_14_days():
    assert F.due_reason(row(1, abstract_deadline=d(14)), "listing", TODAY) == "daily_deadline"
    assert F.due_reason(row(1, abstract_deadline=d(15)), "listing", TODAY) == "weekly_rolling"
    assert F.due_reason(row(1), "listing", TODAY, near_deadline=d(5)) == "daily_deadline"
    assert F.due_reason(row(1, next_early_bird_deadline=d(5)), "listing", TODAY) == "daily_deadline"
    # a deadline already passed is not "near"
    assert F.due_reason(row(1, abstract_deadline=d(-1)), "listing", TODAY) == "weekly_rolling"


def test_weekly_overdue_and_never_read():
    assert F.due_reason(row(1, last_detail_at=ts(-8)), "listing", TODAY) == "weekly_overdue"
    assert F.due_reason(row(1, last_detail_at=None), "listing", TODAY) == "weekly_overdue"
    assert F.due_reason(row(1, last_detail_at=ts(-7)), "listing", TODAY) == "weekly_rolling"


def test_read_today_is_not_due_again():
    assert F.due_reason(row(1, last_detail_at=ts(0), start_date=d(2)), "listing", TODAY) is None
    assert F.due_reason(row(1, last_detail_at=ts(0)), "course_hub", TODAY) is None


def test_is_far():
    assert F.is_far(row(1), "listing", TODAY)
    assert not F.is_far(row(1, start_date=d(3)), "listing", TODAY)
    assert not F.is_far(row(1), "course_hub", TODAY)


# ---------------------------------------------------------------- plan
def _with_reasons(rows, mismatch=()):
    for r in rows:
        r[F.DUE_KEY] = F.due_reason(r, "listing", TODAY, mismatch_ids=mismatch)
    return rows


def test_plan_order_new_mismatch_daily_overdue_rolling():
    rows = _with_reasons([
        row(1),                                         # rolling
        row(2, last_detail_at=ts(-9)),                  # overdue
        row(3, start_date=d(4)),                        # daily
        row(4),                                         # mismatch
        {"id": None, "start_date": d(50)},              # new
    ], mismatch=[4])
    p = F.plan(rows, n_far=14, budget=None)
    # rolling share ceil(14/7) = 2 minus the 1 overdue row -> 1 rolling slot
    assert [r[F.DUE_KEY] for r in p.do] == ["new", "mismatch", "daily_near_start", "weekly_overdue",
                                            "weekly_rolling"]
    p = F.plan(rows, n_far=7, budget=None)               # share 1, taken by the overdue row
    assert [r[F.DUE_KEY] for r in p.do][-1] == "weekly_overdue" and len(p.skipped) == 1


def test_rolling_share_is_one_seventh_oldest_first_null_first():
    rows = _with_reasons([row(i, last_detail_at=ts(-1 - (i % 6))) for i in range(1, 15)]
                         + [row(99, last_detail_at=ts(-6))])
    rows[0][F.DUE_KEY] = "weekly_rolling"
    rows[0]["last_detail_at"] = None                    # never read but not overdue-tagged: goes first
    p = F.plan(rows, n_far=len(rows), budget=None)
    assert len(p.do) == 3                               # ceil(15 / 7)
    assert p.do[0]["id"] == 1                           # NULL first
    ages = [r["last_detail_at"] for r in p.do[1:]]
    assert ages == sorted(ages)                         # then oldest first
    assert len(p.skipped) == 12 and p.deferred == []


def test_overdue_rows_use_the_rolling_share():
    rows = _with_reasons([row(i, last_detail_at=ts(-10)) for i in range(1, 4)] + [row(i) for i in range(4, 15)])
    p = F.plan(rows, n_far=14, budget=None)
    assert {r[F.DUE_KEY] for r in p.do} == {"weekly_overdue"}   # 3 overdue >= share 2: no rolling slot left
    assert len(p.do) == 3


def test_budget_defers_and_never_defers_new_rows():
    rows = _with_reasons([{"id": None}, {"id": None}] + [row(i, start_date=d(i)) for i in range(1, 6)])
    p = F.plan(rows, n_far=0, budget=3)
    assert [r.get("id") for r in p.do] == [None, None, 1]       # new rows count against the budget, never deferred
    assert [r["id"] for r in p.deferred] == [2, 3, 4, 5]
    assert p.due == 7


def test_deferred_rows_go_first_the_next_night():
    """Night 1 reads 2 of 5 overdue rows; the 3 deferred ones are still the oldest on night 2 and are read before
    the rows read on night 1 (oldest-first does it, no extra state)."""
    rows = [row(i, last_detail_at=ts(-20 + i)) for i in range(1, 6)]
    night1 = F.plan(_with_reasons(rows), n_far=5, budget=2)
    read1 = [r["id"] for r in night1.do]
    deferred1 = [r["id"] for r in night1.deferred]
    assert read1 == [1, 2] and deferred1 == [3, 4, 5]
    for r in rows:                                     # the night-1 reads are stamped
        if r["id"] in read1:
            r["last_detail_at"] = f"{TODAY.isoformat()}T03:00:00+00:00"
    tomorrow = TODAY + timedelta(days=1)
    for r in rows:
        r[F.DUE_KEY] = F.due_reason(r, "listing", tomorrow)
    night2 = F.plan(rows, n_far=5, budget=2)
    assert [r["id"] for r in night2.do] == [3, 4]
    assert [r["id"] for r in night2.deferred] == [5]


def test_daily_rows_beat_far_rows_for_the_budget():
    rows = _with_reasons([row(1, last_detail_at=ts(-30)), row(2, start_date=d(2), last_detail_at=ts(-1))])
    p = F.plan(rows, n_far=1, budget=1)
    assert [r["id"] for r in p.do] == [2] and [r["id"] for r in p.deferred] == [1]


def test_default_budget():
    assert F.default_budget(0, 0) == 0
    assert F.default_budget(15, 4, 1) == 3 + 4 + 1
