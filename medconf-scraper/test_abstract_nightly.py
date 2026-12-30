"""The nightly abstract step: which events are read, when a date is saved, and that nobody else writes the columns."""
import json
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

import abstract_nightly as N
import database

TODAY = date(2026, 12, 23)
OLD = {"abstract_open": True, "abstract_deadline": "2027-01-10", "abstract_deadline_note": None}


def rec(what, new_day, old_day="2027-01-10", rid=1, sid=9, live=20):
    return {"id": rid, "source_id": sid, "live": live, "what": what, "conference_name": "X", "society": "S", "start_date": "2027-05-01",
            "stored": {**OLD, "abstract_deadline": old_day}, "new": {**OLD, "abstract_deadline": new_day}, "excerpt": "text",
            "line": "Deadline", "url": "https://x.org"}


def test_every_event_is_due_once_a_week_and_urgent_ones_nightly():
    week = [TODAY + timedelta(d) for d in range(7)]
    ev = {"id": 700, "created_at": "2026-01-01T00:00:00+00:00", "abstract_deadline": None}
    assert sum(N.due(ev, d) for d in week) == 1
    assert all(N.due({**ev, "abstract_deadline": "2026-12-31"}, d) for d in week)
    assert sum(N.due({**ev, "abstract_deadline": "2027-06-01"}, d) for d in week) == 1
    assert all(N.due({**ev, "abstract_opens": "2027-03-01"}, d) for d in week)
    assert all(N.due({**ev, "created_at": "2026-12-22T09:00:00+00:00"}, d) for d in week[:3])


@pytest.mark.parametrize("what,new,haiku,saved", [
    ("changed", "2027-02-01", {"status": "open", "deadline": "2027-02-01"}, True),
    ("changed", "2027-02-01", {"status": "open", "deadline": "2027-01-10"}, False),
    ("changed", "2027-02-01", {"status": "none", "deadline": None}, False),
    ("changed", "2026-12-01", {"status": "closed", "deadline": None}, False),
    ("added", "2027-02-01", {"status": "none", "deadline": None, "refused": "x", "said": "2027-02-01"}, True),
    ("added", "2026-12-01", {"status": "closed", "deadline": None}, True),
    ("added", "2027-02-01", {"status": "closed", "deadline": None}, False),
    ("removed", None, {"status": "none", "deadline": None}, True),
    ("removed", None, {"status": "open", "deadline": "2027-01-10"}, False),
    ("removed", None, {"status": "error"}, False),
])
def test_a_date_is_saved_only_when_haiku_agrees(what, new, haiku, saved):
    assert (N.haiku_agrees(rec(what, new), haiku, TODAY) == "") is saved


def test_brake_counts_replaced_and_removed_dates_per_source():
    many = [rec("changed", "2027-02-01", rid=i) for i in range(5)]
    assert N.braked(many) == {9} and N.braked(many[:4]) == set()
    assert N.braked([{**r, "live": 60} for r in many]) == set()
    assert N.braked([{**r, "what": "added"} for r in many]) == set()


def _save(monkeypatch, tmp_path, recs, answer):
    from extractors import abstract_haiku
    (tmp_path / "0.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    wrote = []
    monkeypatch.setattr(database, "write_abstract_fields", lambda cid, new, old, **k: wrote.append((cid, new["abstract_deadline"])) or True)
    monkeypatch.setattr(database, "clear_contract_flag", lambda *a: False)
    monkeypatch.setattr(abstract_haiku, "ask", lambda c, b, R, r, t, today: answer)
    monkeypatch.setitem(__import__("sys").modules, "anthropic", SimpleNamespace(Anthropic=lambda **k: None))
    code = None
    try:
        N.save(SimpleNamespace(parts=str(tmp_path), dry_run=False))
    except SystemExit as e:
        code = str(e)
    return wrote, code


def test_save_writes_agreed_dates_and_quiet_changes_only(monkeypatch, tmp_path):
    recs = [rec("changed", "2027-02-01", rid=1), rec("changed", "2027-03-01", rid=2), rec("note", "2027-01-10", rid=3),
            rec("same", "2027-01-10", rid=4), rec("kept_unproven", "2027-01-10", rid=5), rec("kept_unread", "2027-01-10", rid=6)]
    wrote, code = _save(monkeypatch, tmp_path, recs, {"status": "open", "deadline": "2027-02-01"})
    assert wrote == [(1, "2027-02-01"), (3, "2027-01-10")] and code is None


def test_braked_source_saves_no_date_and_turns_the_job_red(monkeypatch, tmp_path):
    recs = [rec("changed", "2027-02-01", rid=i) for i in range(5)] + [rec("changed", "2027-02-01", rid=9, sid=10)]
    wrote, code = _save(monkeypatch, tmp_path, recs, {"status": "open", "deadline": "2027-02-01"})
    assert wrote == [(9, "2027-02-01")] and "BRAKE" in code


def test_silent_haiku_saves_no_date_and_turns_the_job_red(monkeypatch, tmp_path):
    wrote, code = _save(monkeypatch, tmp_path, [rec("changed", "2027-02-01")], {"status": "error"})
    assert wrote == [] and "did not answer" in code


@pytest.mark.parametrize("haiku,kept", [({"answer": "none", "opens": None}, True), ({"answer": "date", "opens": "2027-01-12"}, False)])
def test_the_opening_note_goes_only_when_the_opening_day_is_saved(monkeypatch, tmp_path, haiku, kept):
    from extractors import abstract_haiku
    monkeypatch.setattr(abstract_haiku, "ask_opens", lambda c, b, R, r, t, today: haiku)
    r = rec("note_removed", None)
    r["stored"] = {**r["stored"], "abstract_deadline": None, "abstract_deadline_note": "Abstract submission opens 12 January 2027",
                   "abstract_opens": None, "abstract_opens_text": None}
    r.update(opens="added", new_opens={"abstract_opens": "2027-01-12", "abstract_opens_text": None})
    wrote, code = _save(monkeypatch, tmp_path, [r], {"status": "none"})
    assert (wrote == []) is kept and code is None


# ------------------------------------------------------------------ the one writer
class _Table:
    def __init__(self, log): self.log, self.eqs = log, []
    def update(self, row): self.row = row; return self
    def eq(self, c, v): self.eqs.append((c, v)); return self
    def is_(self, c, v): self.eqs.append((c, None)); return self
    def execute(self): self.log.append((self.row, self.eqs)); return SimpleNamespace(data=[{"id": 1}])


@pytest.fixture
def db(monkeypatch):
    s = SimpleNamespace(row={"id": 1, "source_id": 9, **OLD, "field_evidence": {"city": {"text": "c"}, "abstract_deadline": {"text": "old"}}},
                        wrote=[], copies=[])
    monkeypatch.setattr(database, "supabase", SimpleNamespace(table=lambda n: _Table(s.wrote)))
    monkeypatch.setattr(database, "_read_conference", lambda cid, *a: dict(s.row))
    monkeypatch.setattr(database.quarantine, "require", lambda sb: None)
    monkeypatch.setattr(database.quarantine, "record", lambda sb, rows: s.copies.extend(rows))
    return s


def test_writer_copies_the_old_value_and_writes_against_what_was_read(db):
    new = {"abstract_open": True, "abstract_deadline": "2027-02-01", "abstract_deadline_note": None}
    assert database.write_abstract_fields(1, new, OLD, line="Deadline: 1 February 2027", url="https://x.org/a")
    row, eqs = db.wrote[0]
    assert row["abstract_deadline"] == "2027-02-01" and row["abstract_evidence_url"] == "https://x.org/a"
    assert row["field_evidence"]["abstract_deadline"]["text"] == "Deadline: 1 February 2027" and row["field_evidence"]["city"]
    assert ("abstract_deadline", "2027-01-10") in eqs
    assert [c["field"] for c in db.copies] == ["abstract_deadline"]


def test_writer_refuses_when_the_row_moved_on_or_nothing_changes(db):
    assert not database.write_abstract_fields(1, {**OLD, "abstract_deadline": None}, {**OLD, "abstract_deadline": "2027-01-09"})
    assert not database.write_abstract_fields(1, OLD, OLD)
    assert db.wrote == [] and db.copies == []


def test_no_other_writer_may_touch_the_columns_except_community_entries_and_owner_tools():
    def kept(ctx_writer, sid):
        data = {"city": "Leeds", "abstract_open": True, "abstract_deadline": "2027-02-01", "abstract_evidence_url": "u"}
        database._drop_abstracts(data, SimpleNamespace(writer=ctx_writer, source_id=sid))
        return set(data) != {"city"}
    assert not kept("scraper", 60) and not kept("remediator", 60)
    assert kept("scraper", 1000) and kept("tool:restore", 60)


def test_approved_list_is_well_formed():
    rows = json.load(open("abstract_approved.json"))
    assert len({r["id"] for r in rows}) == len(rows)
    for r in rows:
        assert set(r["new"]) <= set(database.ABSTRACT_FIELDS) and set(r["stored"]) <= set(database.ABSTRACT_FIELDS)


def test_own_page_that_covers_several_years_is_cut_to_this_meeting():
    """abstract_page also gets the event's own page (SCTS 2028 stands on the page about 2027's call for abstracts)."""
    import inspect
    src = inspect.getsource(N.run_source)
    assert "own_part(ev, own[0], own[1])" in src and "words(own[1]) >= 30" in src


def _opens(rec=None, h=None):
    return N.haiku_agrees_opens({"new_opens": rec}, h)


def test_opening_is_saved_only_when_haiku_says_the_same():
    day, words = {"abstract_opens": "2027-03-01", "abstract_opens_text": None}, {"abstract_opens": None, "abstract_opens_text": "soon"}
    assert _opens(day, {"answer": "date", "opens": "2027-03-01"}) == ""
    assert _opens(words, {"answer": "later", "opens": None}) == ""
    assert _opens(day, {"answer": "date", "opens": "2027-03-02"}) and _opens(words, {"answer": "none", "opens": None})
    assert _opens(day, {"answer": "later", "opens": None}) and _opens(day, {"answer": "not_asked", "opens": None})


def test_writer_saves_the_opening_alone_and_leaves_the_deadline_as_it_is(db):
    assert database.write_abstract_fields(1, {"abstract_opens": "2027-01-05", "abstract_opens_text": None}, OLD, opens_line="Opens 5 January", opens_url="https://x.org/o")
    row, _ = db.wrote[0]
    assert row["abstract_opens"] == "2027-01-05" and not {"abstract_deadline", "abstract_open", "abstract_evidence_url"} & set(row)
    assert row["field_evidence"]["abstract_opens"]["text"] == "Opens 5 January" and row["field_evidence"]["abstract_deadline"]
