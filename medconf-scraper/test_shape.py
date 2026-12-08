"""Tests for shape.py (Brief F6): recorder counters, the pure alarm function (incl. a simulated layout change), storage."""
import pytest

import shape
from shape import LayoutUnknown, ShapeRecorder, alarms, normalise_header
from test_accuracy_report import FakeClient


def night(shells=40, sessions=120, headers=("date | course | venue",), **kw):
    n = {"shells": shells, "details_parsed": shells, "details_failed": 0, "sessions_parsed": sessions,
         "header_signatures": list(headers), "fields_filled": {"city": shells}, "stats": {}, "alarms": []}
    n.update(kw)
    return n


HISTORY = [night() for _ in range(7)]


# ---- recorder

def test_recorder_counts_everything():
    r = ShapeRecorder(5)
    r.add_shells(30)
    r.detail_parsed({"city": "Leeds", "venue_name": "", "cpd_points": None, "description": "x"})
    r.detail_parsed({"city": "York"})
    r.detail_failed("unknown layout on /course/ils")
    r.add_sessions(12)
    r.note_header(["Date", "Course", "Venue"])
    r.note_header("date | course | venue")           # same signature, different spelling
    r.set_stat("freshness_due", 40)
    r.add_stat("ai_done", 2)
    r.add_stat("ai_done", 3)
    snap = r.snapshot()
    assert snap["shells"] == 30 and snap["details_parsed"] == 2 and snap["details_failed"] == 1 and snap["sessions_parsed"] == 12
    assert snap["fields_filled"] == {"city": 2, "description": 1}
    assert snap["header_signatures"] == ["date | course | venue"]
    assert snap["stats"] == {"freshness_due": 40, "ai_done": 5}


def test_header_normalisation():
    assert normalise_header(["Date", " Course ", "Venue / City"]) == "date | course | venue city"
    assert normalise_header("Date|Course") == "date | course"
    assert normalise_header("") == ""


def test_pager_flag_lands_in_stats():
    r = ShapeRecorder(1)
    r.pager_seen_but_zero_rows("https://x.org/events?page=2")
    assert r.snapshot()["stats"]["pager_seen_but_zero_rows"] == ["https://x.org/events?page=2"]


def test_layout_unknown_is_an_exception_parsers_raise():
    def parse(html):
        if "<table" not in html:
            raise LayoutUnknown("no session table on /course/ils")
        return [1, 2]
    rec = ShapeRecorder(5)
    for page in ("<table></table>", "<div>new layout</div>"):
        try:
            rec.add_sessions(len(parse(page)))
        except LayoutUnknown as e:
            rec.detail_failed(str(e))
    assert rec.sessions_parsed == 2 and rec.details_failed == 1 and issubclass(LayoutUnknown, Exception)


# ---- alarms (pure)

def test_no_alarm_when_the_run_looks_like_the_history():
    assert alarms(night(), HISTORY) == []
    assert alarms(night(shells=33), HISTORY) == []                 # -17 %: within tolerance


def test_shells_drop_over_30_percent():
    a = alarms(night(shells=27), HISTORY)                          # -32.5 %
    assert any(x.startswith("shells_drop:27/40") for x in a)
    assert not any(x.startswith("shells_drop") for x in alarms(night(shells=28), HISTORY))   # exactly -30 %: no alarm


def test_sessions_drop_and_zero():
    assert any(x.startswith("sessions_drop:70/120") for x in alarms(night(sessions=70), HISTORY))
    z = alarms(night(sessions=0), HISTORY)
    assert any(x.startswith("sessions_zero:120") for x in z) and not any(x.startswith("sessions_drop") for x in z)
    assert alarms(night(sessions=0), [night(sessions=0) for _ in range(7)]) == []   # never had sessions: no alarm


def test_new_header_signature():
    a = alarms(night(headers=("date | course | venue", "session date | centre")), HISTORY)
    assert a == ["new_header_signature:session date | centre"]
    assert alarms(night(headers=("Date | Course | Venue",)), HISTORY) == []          # spelling differences are not a layout change


def test_pager_seen_but_zero_rows_alarm():
    cur = night(stats={"pager_seen_but_zero_rows": ["https://x.org/events?page=3"]})
    assert alarms(cur, HISTORY) == ["pager_seen_but_zero_rows:https://x.org/events?page=3"]
    assert alarms(cur, []) == ["pager_seen_but_zero_rows:https://x.org/events?page=3"]   # needs no baseline


def test_too_little_history_suppresses_drop_alarms_but_not_headers():
    two = [night(), night()]
    assert alarms(night(shells=0, sessions=0), two) == []
    assert alarms(night(headers=("brand new",)), two) == ["new_header_signature:brand new"]
    assert alarms(night(headers=("brand new",)), []) == []                     # first ever night: nothing is "new"


def test_median_is_robust_to_one_blocked_night():
    hist = [night(shells=0, sessions=0, headers=())] + [night() for _ in range(6)]
    assert alarms(night(), hist) == []                             # the blocked night does not drag the median to 0


def test_simulated_layout_change_turns_the_run_red():
    """ILS-style silent failure: the site redesigns its session table. Parser finds the shells, no sessions, a new
    header layout and a pager with 0 rows; every rule fires."""
    rec = ShapeRecorder(29)
    rec.add_shells(38)
    for _ in range(38):
        rec.detail_parsed({"conference_name": "ILS course"})
    rec.note_header("centre | town | course dates")
    rec.pager_seen_but_zero_rows("https://resus.org.uk/courses?page=2")
    found = alarms(rec.snapshot(), HISTORY)
    assert any(x.startswith("sessions_zero") for x in found)
    assert any(x.startswith("new_header_signature") for x in found)
    assert any(x.startswith("pager_seen_but_zero_rows") for x in found)
    assert not any(x.startswith("shells_drop") for x in found)       # shells alone looked fine: the silent part


def test_history_uses_only_the_last_seven_nights():
    old_bad = [night(shells=1, sessions=0) for _ in range(20)]
    assert alarms(night(shells=1, sessions=0), HISTORY + old_bad) != []        # newest 7 (HISTORY first) are the baseline


# ---- storage

def test_store_writes_one_row_and_returns_alarms():
    cl = FakeClient()
    rec = ShapeRecorder(29)
    rec.add_shells(10)
    out = rec.store("r1", cl, history=HISTORY)
    assert any(a.startswith("shells_drop") for a in out)
    row = cl.tables["source_shape_runs"][0]
    assert row["run_id"] == "r1" and row["source_id"] == 29 and row["shells"] == 10 and row["alarms"] == out
    assert cl.written_tables() == {"source_shape_runs"}


def test_store_reads_history_from_the_table():
    cl = FakeClient({"source_shape_runs": [dict(night(), run_id=f"h{i}", run_at=f"2026-12-0{i}T01:00:00+00:00", source_id=29) for i in range(1, 8)]})
    rec = ShapeRecorder(29)
    rec.add_shells(10)
    rec.add_sessions(120)
    out = rec.store("r8", cl)
    assert any(a.startswith("shells_drop:10/40") for a in out)


def test_store_dry_run_and_missing_table_are_quiet():
    cl = FakeClient()
    ShapeRecorder(1).store("r", cl, dry_run=True)
    assert cl.writes == []
    cl = FakeClient(missing={"source_shape_runs"})
    assert ShapeRecorder(1).store("r", cl) == []
    assert cl.writes == []
