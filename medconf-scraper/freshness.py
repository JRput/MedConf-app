"""Freshness schedule (Brief F1): which stored events must be re-read from their own page tonight.

Pure: standard library only. No network, no database. scraper.py builds the rows (stored conferences of one
source, plus `next_session_date` / `next_early_bird_deadline` it reads alongside) and asks this module for the
plan; only sources with the data contract on (`data_contract.contract_on`) use it.

API
---
due_reason(row, source_type, today, near_deadline=None, mismatch_ids=()) -> str | None
    Why `row` must be re-detailed tonight, or None when it need not be:
      'new'               the row is not stored yet (no `id`): a new listing shell
      'mismatch'          the nightly accuracy sample found a mismatch on it (`mismatch_ids`)
      'daily_course_hub'  the source is a course hub (SOURCE_TYPE 'course_hub'): every course every day
      'daily_near_start'  it starts (or its next course session starts) within DAILY_START_DAYS (30) days,
                          or it is running now
      'daily_deadline'    its abstract deadline, early-bird deadline (`near_deadline`, else the row's
                          `next_early_bird_deadline`) or registration deadline is within DAILY_DEADLINE_DAYS (14)
      'weekly_overdue'    its last successful read (`last_detail_at`) is more than WEEKLY_DAYS (7) days old,
                          or it was never read
      'weekly_rolling'    a far-off row eligible for tonight's rolling share (about 1/7 of them per night)
      None                read today already (daily / weekly reasons only; 'new' and 'mismatch' always count)
    Dates are ISO strings or date objects; `last_detail_at` an ISO timestamp or datetime. `today` a date
    (a datetime is reduced to its date).

plan(rows, n_far, budget) -> FreshnessPlan
    `rows`: dicts carrying their reason under DUE_KEY ('due_reason'; rows whose reason is None are ignored).
    Order: new -> mismatch -> daily (3 reasons) -> weekly_overdue -> weekly_rolling; inside a bucket the oldest
    `last_detail_at` first, never-read (NULL) first, then listing order. The rolling share is
    ceil(n_far / 7) minus the overdue rows taken (so far-off reads stay about 1/7 per night once the backlog is
    gone); rolling candidates beyond it are `.skipped` (not due tonight). `budget` (None = unlimited) caps the
    re-reads: new rows are never deferred (a new event is always inserted), every other row beyond the budget
    is `.deferred`. A deferred row is still due and still the oldest the next night, so it comes first then:
    that is the "deferred goes first" rule, with no extra state.

default_budget(n_far, n_daily, n_mismatch=0) -> int   ceil(n_far/7) + daily-due rows + mismatch rows.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence

__all__ = [
    "DAILY_START_DAYS", "DAILY_DEADLINE_DAYS", "WEEKLY_DAYS", "ROLLING_NIGHTS", "REASONS", "DAILY_REASONS", "DUE_KEY",
    "due_reason", "plan", "default_budget", "FreshnessPlan", "is_far", "next_date",
]

DAILY_START_DAYS = 30
DAILY_DEADLINE_DAYS = 14
WEEKLY_DAYS = 7
ROLLING_NIGHTS = 7
DUE_KEY = "due_reason"
NO_DESCRIPTION = "no_description"      # a new event still without a description (scraper.build_plan, society readers only)
DAILY_REASONS = ("daily_near_start", "daily_deadline", "daily_course_hub")
REASONS = ("new", "mismatch") + DAILY_REASONS + (NO_DESCRIPTION, "weekly_overdue", "weekly_rolling")
_BUCKET = {"new": 0, "mismatch": 1, "daily_course_hub": 2, "daily_near_start": 2, "daily_deadline": 2, NO_DESCRIPTION: 2,
           "weekly_overdue": 3, "weekly_rolling": 4}


def _day(v: Any) -> Optional[date]:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _today(today: Any) -> date:
    d = _day(today)
    return d if d is not None else date.today()


def next_date(row: Dict[str, Any]) -> Optional[date]:
    """The row's next live date: its next course session when one is known, else its start date."""
    return _day(row.get("next_session_date")) or _day(row.get("start_date"))


def _within(d: Optional[date], today: date, days: int) -> bool:
    return d is not None and today <= d <= today + timedelta(days=days)


def _near_start(row: Dict[str, Any], today: date) -> bool:
    nd = next_date(row)
    if nd is None:
        return False
    if _within(nd, today, DAILY_START_DAYS):
        return True
    # running now: started, not finished
    end = _day(row.get("end_date"))
    return nd < today and end is not None and end >= today


def _near_deadline(row: Dict[str, Any], today: date, near_deadline: Any) -> bool:
    eb = _day(near_deadline) if near_deadline is not None else _day(row.get("next_early_bird_deadline"))
    for d in (_day(row.get("abstract_deadline")), eb, _day(row.get("registration_deadline"))):
        if _within(d, today, DAILY_DEADLINE_DAYS):
            return True
    return False


def is_far(row: Dict[str, Any], source_type: Optional[str], today: Any, near_deadline: Any = None) -> bool:
    """True when the row is not daily-due by its dates or its source type (the rolling-weekly population)."""
    t = _today(today)
    return not (source_type == "course_hub" or _near_start(row, t) or _near_deadline(row, t, near_deadline))


def due_reason(row: Dict[str, Any], source_type: Optional[str], today: Any, near_deadline: Any = None,
               mismatch_ids: Iterable[int] = ()) -> Optional[str]:
    t = _today(today)
    rid = row.get("id")
    if rid is None:
        return "new"
    if rid in set(mismatch_ids or ()):
        return "mismatch"
    last = _day(row.get("last_detail_at"))
    if last is not None and last >= t:
        return None                                   # read today already
    if source_type == "course_hub":
        return "daily_course_hub"
    if _near_start(row, t):
        return "daily_near_start"
    if _near_deadline(row, t, near_deadline):
        return "daily_deadline"
    if last is None or last < t - timedelta(days=WEEKLY_DAYS):
        return "weekly_overdue"
    return "weekly_rolling"


def default_budget(n_far: int, n_daily: int, n_mismatch: int = 0) -> int:
    return int(math.ceil(max(0, n_far) / ROLLING_NIGHTS)) + max(0, n_daily) + max(0, n_mismatch)


@dataclass
class FreshnessPlan:
    do: List[Dict[str, Any]] = field(default_factory=list)          # read tonight, in this order
    deferred: List[Dict[str, Any]] = field(default_factory=list)    # due but beyond the budget
    skipped: List[Dict[str, Any]] = field(default_factory=list)     # rolling candidates not due tonight

    @property
    def due(self) -> int:
        return len(self.do) + len(self.deferred)

    def counts(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for r in self.do:
            out[r.get(DUE_KEY)] = out.get(r.get(DUE_KEY), 0) + 1
        return out


def _age_key(item):
    idx, row = item
    last = row.get("last_detail_at")
    return (last is not None and last != "", str(last or ""), idx)


def plan(rows: Sequence[Dict[str, Any]], n_far: int, budget: Optional[int]) -> FreshnessPlan:
    buckets: Dict[int, list] = {0: [], 1: [], 2: [], 3: [], 4: []}
    for idx, r in enumerate(rows):
        reason = r.get(DUE_KEY)
        if reason in _BUCKET:
            buckets[_BUCKET[reason]].append((idx, r))
    out = FreshnessPlan()
    for b in (1, 2, 3, 4):
        buckets[b].sort(key=_age_key)
    share = int(math.ceil(max(0, n_far) / ROLLING_NIGHTS))
    rolling_slots = max(0, share - len(buckets[3]))
    rolling = buckets[4][:rolling_slots]
    out.skipped = [r for _, r in buckets[4][rolling_slots:]]
    ordered = [r for _, r in buckets[0]] + [r for b in (1, 2, 3) for _, r in buckets[b]] + [r for _, r in rolling]
    taken = 0
    for r in ordered:
        if r.get(DUE_KEY) == "new":
            out.do.append(r)                          # never deferred; still counts against the budget
            taken += 1
        elif budget is None or taken < budget:
            out.do.append(r)
            taken += 1
        else:
            out.deferred.append(r)
    return out
