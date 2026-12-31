"""EV-D7: tools/merge_duplicate_events.py + the database.py reference-move helpers.

Fakes only (an in-memory PostgREST-style client and a fake database module); nothing reaches the network or the production
database. Covers: the collision rules of plan_reference_moves (a user who saved both keeps one save with the earliest saved_at,
reminders / CPD entries that collide stay on the archived row, duplicate prompt dismissals go), compare-and-swap moves,
the reviewed-pair checks, the survivor rule, the write order of --apply (holding copy first, stop at the first write that does
not land), the dry run writing nothing, and the read-only scan grouping.
"""
import copy

import pytest

import database
from tools import merge_duplicate_events as tool

OLD = tool.REVIEWED[0]["old_url"]
NEW = tool.REVIEWED[0]["new_url"]


# ---------------------------------------------------------------- an in-memory client
class _Res:
    def __init__(self, data, count=None):
        self.data, self.count = data, count


class _Q:
    def __init__(self, client, table):
        self.c, self.t, self.filters, self.action, self.payload = client, table, [], "select", None

    # builders
    def select(self, *a, **k):
        self.action = "select"
        return self

    def update(self, payload):
        self.action, self.payload = "update", payload
        return self

    def delete(self):
        self.action = "delete"
        return self

    def eq(self, col, v):
        self.filters.append(("eq", col, v))
        return self

    def gt(self, col, v):
        self.filters.append(("gt", col, v))
        return self

    def contains(self, col, v):
        self.filters.append(("cs", col, [int(x) for x in v]))
        return self

    def limit(self, n):
        return self

    def _match(self, r):
        for op, col, v in self.filters:
            x = r.get(col)
            if op == "eq" and str(x) != str(v):
                return False
            if op == "gt" and not (x is not None and str(x) > str(v)):
                return False
            if op == "cs" and not all(i in (x or []) for i in v):
                return False
        return True

    def execute(self):
        rows = self.c.tables.setdefault(self.t, [])
        hit = [r for r in rows if self._match(r)]
        self.c.log.append((self.t, self.action, tuple(self.filters), copy.deepcopy(self.payload)))
        if self.action == "select":
            return _Res(copy.deepcopy(hit), len(hit))
        if self.action == "update":
            for r in hit:
                r.update(copy.deepcopy(self.payload))
            return _Res(copy.deepcopy(hit))
        for r in hit:
            rows.remove(r)
        return _Res(copy.deepcopy(hit))


class FakeClient:
    def __init__(self, tables):
        self.tables = copy.deepcopy(tables)
        self.log = []

    def table(self, name):
        return _Q(self, name)

    def writes(self):
        return [e for e in self.log if e[1] != "select"]


U1, U2, U3 = "11111111-aaaa", "22222222-bbbb", "33333333-cccc"


def _world():
    return {
        "saved_conferences": [
            {"id": 1, "user_id": U1, "conference_id": 3622, "saved_at": "2026-11-05T10:00:00"},   # only the dropped row
            {"id": 2, "user_id": U2, "conference_id": 3622, "saved_at": "2026-11-04T10:00:00"},   # saved both, drop earlier
            {"id": 3, "user_id": U2, "conference_id": 1884, "saved_at": "2026-12-01T10:00:00"},
            {"id": 4, "user_id": U3, "conference_id": 3622, "saved_at": "2026-12-09T10:00:00"},   # saved both, keep earlier
            {"id": 5, "user_id": U3, "conference_id": 1884, "saved_at": "2026-10-01T10:00:00"}],
        "user_reminders": [
            {"id": "r1", "user_id": U1, "conference_id": 3622, "reminder_type": "conference_start", "lead_time_days": 3,
             "source": "auto", "status": "scheduled"},
            {"id": "r2", "user_id": U2, "conference_id": 3622, "reminder_type": "conference_start", "lead_time_days": 3,
             "source": "auto", "status": "scheduled"},
            {"id": "r3", "user_id": U2, "conference_id": 1884, "reminder_type": "conference_start", "lead_time_days": 3,
             "source": "auto", "status": "scheduled"}],
        "notifications": [
            {"id": "n1", "user_id": U1, "conference_id": 3622, "conference_ids": None},
            {"id": "n2", "user_id": U2, "conference_id": None, "conference_ids": [3622, 1884, 77]},
            {"id": "n3", "user_id": U3, "conference_id": None, "conference_ids": [3622, 9]}],
        "cpd_entries": [
            {"id": "c1", "user_id": U1, "conference_id": 3622},
            {"id": "c2", "user_id": U2, "conference_id": 3622},
            {"id": "c3", "user_id": U2, "conference_id": 1884}],
        "cpd_prompt_dismissals": [
            {"user_id": U1, "conference_id": 3622}, {"user_id": U2, "conference_id": 3622},
            {"user_id": U2, "conference_id": 1884}],
        "community_contributions": [{"id": "cc1", "conference_id": 3622}],
        "community_facts": [{"id": "cf1", "conference_id": 3622}],
        "community_tiers": [{"id": "ct1", "conference_id": 3622}],
    }


def _refs(cl, cid):
    out = {}
    for t in database.MERGE_MOVED_TABLES:
        out[t] = [r for r in cl.tables.get(t, []) if r.get("conference_id") == cid]
    out[database.NOTIFICATIONS_ARRAY] = [r for r in cl.tables["notifications"] if cid in (r.get("conference_ids") or [])]
    return out


def _ops(cl):
    return database.plan_reference_moves(3622, 1884, _refs(cl, 3622), _refs(cl, 1884))


# ---------------------------------------------------------------- plan_reference_moves
def test_collision_rules():
    cl = FakeClient(_world())
    ops = _ops(cl)
    got = {(o["table"], o["op"], o.get("id") or o.get("user")) for o in ops}
    assert ("saved_conferences", "move", 1) in got
    assert ("saved_conferences", "set_saved_at", 3) in got           # U2: the survivor's save takes the earlier date
    assert ("saved_conferences", "delete", 2) in got
    assert ("saved_conferences", "delete", 4) in got                 # U3: survivor's save already earlier, no date change
    assert ("saved_conferences", "set_saved_at", 5) not in got
    assert ("user_reminders", "move", "r1") in got and ("user_reminders", "leave", "r2") in got
    assert ("cpd_entries", "move", "c1") in got and ("cpd_entries", "leave", "c2") in got
    assert ("cpd_prompt_dismissals", "move", U1[:8]) in got and ("cpd_prompt_dismissals", "delete", U2[:8]) in got
    assert {("community_contributions", "move", "cc1"), ("community_facts", "move", "cf1"),
            ("community_tiers", "move", "ct1"), ("notifications", "move", "n1")} <= got
    arr = {o["id"]: o["new"] for o in ops if o["op"] == "array_replace"}
    assert arr == {"n2": [1884, 77], "n3": [1884, 9]}               # replaced, never a duplicate id
    # reminders are planned before any save delete (the AFTER DELETE trigger cancels the user's auto reminders on drop_id)
    tables = [o["table"] for o in ops]
    assert tables.index("user_reminders") < tables.index("saved_conferences")


def test_apply_moves_land_with_compare_and_swap():
    cl = FakeClient(_world())
    out = database.apply_reference_moves(_ops(cl), 3622, 1884, client=cl)
    saves = {(r["user_id"], r["conference_id"]): r for r in cl.tables["saved_conferences"]}
    assert set(saves) == {(U1, 1884), (U2, 1884), (U3, 1884)}         # one save per user, all on the survivor
    assert saves[(U2, 1884)]["saved_at"] == "2026-11-04T10:00:00"     # earliest kept
    assert saves[(U3, 1884)]["saved_at"] == "2026-10-01T10:00:00"
    rem = {r["id"]: r["conference_id"] for r in cl.tables["user_reminders"]}
    assert rem == {"r1": 1884, "r2": 3622, "r3": 1884}                # the colliding reminder stays on the archived row
    cpd = {r["id"]: r["conference_id"] for r in cl.tables["cpd_entries"]}
    assert cpd == {"c1": 1884, "c2": 3622, "c3": 1884}
    assert sorted((r["user_id"], r["conference_id"]) for r in cl.tables["cpd_prompt_dismissals"]) == [(U1, 1884), (U2, 1884)]
    assert {r["id"]: r["conference_ids"] for r in cl.tables["notifications"]}["n2"] == [1884, 77]
    assert all(r["conference_id"] == 1884 for t in ("community_contributions", "community_facts", "community_tiers")
               for r in cl.tables[t])
    assert not any(k.endswith("skipped") for k in out)
    # every update / delete is conditioned on the row still naming the dropped id (or the survivor for set_saved_at)
    for t, action, filters, _ in cl.writes():
        cols = {(op, col) for op, col, _v in filters}
        assert ("eq", "conference_id") in cols or ("cs", "conference_ids") in cols


def test_a_move_whose_row_changed_since_read_is_skipped():
    cl = FakeClient(_world())
    ops = _ops(cl)
    cl.tables["community_facts"][0]["conference_id"] = 555                # moved by someone else meanwhile
    out = database.apply_reference_moves(ops, 3622, 1884, client=cl)
    assert out.get("community_facts move skipped") == 1
    assert cl.tables["community_facts"][0]["conference_id"] == 555


def test_conference_references_reads_every_table():
    cl = FakeClient(_world())
    refs = database.conference_references(3622, client=cl)
    assert {t for t, v in refs["moved"].items() if v} == set(database.MERGE_MOVED_TABLES) | {database.NOTIFICATIONS_ARRAY}
    assert set(refs["kept"]) == {t for t, _c, _a in database.MERGE_KEPT_TABLES}
    assert cl.writes() == []


def test_hold_copy_records_row_tiers_and_sessions(monkeypatch):
    got = {}
    monkeypatch.setattr(database.quarantine, "record", lambda client, rows, dedupe=True: got.setdefault("rows", rows) and [1, 2, 3])
    database.hold_merged_event_copy(1884, {"id": 3622, "source_id": 31, "conference_name": "X", "search_vector": "v"},
                                    [{"id": 10, "price_gbp": 145}], [{"id": "s-1"}], run_id="merge-x", writer="tool:t",
                                    client=object())
    rows = got["rows"]
    assert [r["table_name"] for r in rows] == ["conferences", "pricing_tiers", "course_sessions"]
    assert all(r["reason_code"] == database.MERGE_HOLD_REASON and r["new_value"] == {"merged_into": 1884} for r in rows)
    assert rows[0]["field"] is None and "search_vector" not in rows[0]["old_value"]
    assert rows[1]["row_id"] == "10" and rows[2]["row_id"] == "s-1"


# ---------------------------------------------------------------- the tool
def _row(cid, url, **kw):
    r = {"id": cid, "source_id": 31, "source_url": url, "conference_name": tool.REVIEWED[0]["title"],
         "start_date": tool.REVIEWED[0]["start_date"], "archived": False, "city": None, "venue_name": None,
         "created_at": "2026-09-21", "last_seen_at": "2026-12-14"}
    r.update(kw)
    return r


def test_check_pair_accepts_the_reviewed_state_and_refuses_drift():
    p = tool.REVIEWED[0]
    assert tool.check_pair(database, p, _row(1884, OLD), _row(3622, NEW)) == []
    assert tool.check_pair(database, p, _row(1884, NEW), _row(3622, NEW))                 # survivor address changed
    assert tool.check_pair(database, p, _row(1884, OLD), _row(3622, NEW, archived=True))  # already merged
    assert tool.check_pair(database, p, _row(1884, OLD), _row(3622, NEW, source_id=60))   # OR-FW10: never across sources
    assert tool.check_pair(database, p, _row(1884, OLD, city="Leeds"), _row(3622, NEW, city="York"))
    assert tool.check_pair(database, p, _row(1884, OLD), _row(3622, NEW, start_date="2027-01-01"))
    assert tool.check_pair(database, p, None, _row(3622, NEW))


def test_survivor_rule():
    empty = {"moved": {"saved_conferences": []}, "kept": {}}
    saved = {"moved": {"saved_conferences": [{"id": 1}]}, "kept": {}}
    p = tool.REVIEWED[0]
    assert tool.survivor_note(p, {"id": 1884}, {"id": 3622}, empty, empty) is None       # older id, no user data
    assert tool.survivor_note(p, {"id": 1884}, {"id": 3622}, saved, empty) is None
    assert "re-review" in tool.survivor_note(p, {"id": 1884}, {"id": 3622}, empty, saved)
    assert "re-review" in tool.survivor_note(p, {"id": 3622}, {"id": 1884}, empty, empty)


class FakeDB:
    """database stand-in for the tool: real pure helpers, recorded writes."""
    dedupe_title_key = staticmethod(database.dedupe_title_key)
    plan_reference_moves = staticmethod(database.plan_reference_moves)

    def __init__(self, keep, drop, patch_results=(True, True)):
        self.rows = {keep["id"]: keep, drop["id"]: drop}
        self.calls = []
        self.patch_results = list(patch_results)

    def conference_references(self, cid, client=None):
        return {"moved": {t: [] for t in database.MERGE_MOVED_TABLES}, "kept": {}}

    def tool_context(self, name, source_id=None, **kw):
        return database.tool_context(name, source_id, field_policy={})

    def hold_merged_event_copy(self, keep_id, drop, tiers, sessions, **kw):
        self.calls.append(("hold", keep_id, drop["id"], len(tiers)))
        return [1]

    def patch_conference(self, cid, patch, expected=None, ctx=None, existing=None):
        self.calls.append(("patch", cid, dict(patch), dict(expected or {})))
        return self.patch_results.pop(0)

    def apply_reference_moves(self, ops, drop_id, keep_id, client=None):
        self.calls.append(("moves", drop_id, keep_id))
        return {}


class FakeSB:
    def __init__(self, db):
        self.db = db

    def table(self, name):
        db = self.db

        class Q:
            def __init__(self):
                self.f = {}

            def select(self, *a, **k):
                return self

            def eq(self, c, v):
                self.f[c] = v
                return self

            def limit(self, n):
                return self

            def execute(self):
                if name == "conferences":
                    r = db.rows.get(int(self.f["id"]))
                    return _Res([copy.deepcopy(r)] if r else [])
                if name == "pricing_tiers":
                    return _Res([{"id": 10, "conference_id": self.f.get("conference_id"), "price_gbp": 145}])
                return _Res([])

            def __getattr__(self, attr):           # any write method on the reader is a test failure
                raise AssertionError(f"write {attr} on {name} through the reader")
        return Q()


def test_apply_order_hold_copy_then_archive_then_moves_then_survivor():
    db = FakeDB(_row(1884, OLD), _row(3622, NEW))
    sb = FakeSB(db)
    plan = tool.plan_pair(db, sb, tool.REVIEWED[0])
    assert plan["problems"] == []
    assert tool.apply_pair(db, sb, plan) == "ok"
    assert [c[0] for c in db.calls] == ["hold", "patch", "moves", "patch"]
    _, did, dpatch, dexp = db.calls[1]
    assert did == 3622 and dpatch == {"archived": True, "source_url": NEW + "#merged-into-1884"}
    assert dexp == {"source_url": NEW, "archived": False}
    _, kid, kpatch, kexp = db.calls[3]
    assert kid == 1884 and kpatch == {"source_url": NEW} and kexp == {"source_url": OLD, "archived": False}


def test_a_retired_double_is_archived_and_the_survivor_is_not_touched():
    pair = dict(tool._retire(3622, 1884, 31, "2026-12-15"))
    db = FakeDB(_row(1884, OLD, city="Leeds"), _row(3622, NEW, city="York"))                        # the place was compared by hand
    sb = FakeSB(db)
    plan = tool.plan_pair(db, sb, pair)
    assert plan["problems"] == [] and tool.apply_pair(db, sb, plan) == "ok"
    assert [c[0] for c in db.calls] == ["hold", "patch", "moves"]
    _, did, dpatch, dexp = db.calls[1]
    assert did == 1884 and dpatch == {"archived": True, "source_url": OLD + "#merged-into-3622"} and dexp == {"source_url": OLD, "archived": False}
    assert tool.check_pair(db, pair, _row(3622, NEW), _row(1884, OLD, start_date="2026-12-16"))     # another day: refused
    assert tool.check_pair(db, pair, _row(3622, NEW), _row(1884, OLD, archived=True))


def test_apply_stops_when_the_archive_step_does_not_land():
    db = FakeDB(_row(1884, OLD), _row(3622, NEW), patch_results=(False,))
    sb = FakeSB(db)
    note = tool.apply_pair(db, sb, tool.plan_pair(db, sb, tool.REVIEWED[0]))
    assert note.startswith("drop row changed")
    assert [c[0] for c in db.calls] == ["hold", "patch"]                  # no reference move, survivor untouched


def test_apply_refuses_drift_before_any_write():
    db = FakeDB(_row(1884, OLD), _row(3622, NEW, archived=True))
    sb = FakeSB(db)
    note = tool.apply_pair(db, sb, {"pair": tool.REVIEWED[0]})
    assert note.startswith("refused") and db.calls == []


def test_merged_address_keeps_the_page_key():
    import scraper
    a = tool.merged_address(NEW, 1884)
    assert a != NEW and scraper._url_key(a) == scraper._url_key(NEW)    # unique column freed; same page for duplicate_of
    assert scraper._readable_url({"source_url": a}) is None              # never re-read


def test_only_reviewed_pairs_are_accepted(capsys):
    assert tool.main(["--pair", "1900:3645"]) == 1
    assert "not reviewed" in capsys.readouterr().err


def test_scan_groups_and_marks():
    rows = [
        {"id": 1, "source_id": 9, "conference_name": "ROBuST", "start_date": "2027-01-23", "city": "Pune"},
        {"id": 2, "source_id": 9, "conference_name": "robust", "start_date": "2027-01-23", "city": "Abu Dhabi"},
        {"id": 3, "source_id": 31, "conference_name": "A: B", "start_date": "2027-01-12", "last_seen_at": "2026-11-02"},
        {"id": 4, "source_id": 31, "conference_name": "a b", "start_date": "2027-01-12", "last_seen_at": "2026-12-14"},
        {"id": 5, "source_id": 31, "conference_name": "a b", "start_date": "2027-01-13"},
        {"id": 6, "source_id": 32, "conference_name": "a b", "start_date": "2027-01-12"},     # another source: own group
    ]
    groups = tool.duplicate_groups(database, rows)
    assert [[r["id"] for r in g] for g in groups] == [[1, 2], [3, 4]]
    assert tool.classify(database, groups[0], set()).startswith("place differs")
    assert "possible address move" in tool.classify(database, groups[1], set())
    assert tool.classify(database, groups[1], {31}).startswith("course hub")


# ---------------------------------------------------------------- group 'rcpch-redirects' (foreman request, EV-L3 evidence)
def test_redirect_pairs_match_on_dates_not_titles():
    p = next(x for x in tool.REDIRECT_PAIRS if x["keep"] == 3128)
    keep = _row(3128, p["old_url"], conference_name="Advisory Appointments Committee (AAC) Training Day (online) - March",
                start_date="2027-03-10", end_date="2027-03-10", city="London")
    drop = _row(3643, p["new_url"], conference_name="Advisory Appointments Committee (AAC) Training Day - March",
                start_date="2027-03-10", end_date="2027-03-10", city=None)
    assert tool.check_pair(database, p, keep, drop) == []
    # the multi-date series row (2997: 2027-03-10..2027-10-13, also 301 -> the March page) is never folded
    series = dict(keep, id=2997, end_date="2027-10-13")
    assert any("end_date differs" in x for x in tool.check_pair(database, p, series, drop))


def test_redirect_group_survivors_are_the_older_rows_and_disjoint_from_the_owner_pairs():
    assert all(p["keep"] < p["drop"] for p in tool.GROUPS["all"])
    owner = {(p["keep"], p["drop"]) for p in tool.REVIEWED}
    red = {(p["keep"], p["drop"]) for p in tool.REDIRECT_PAIRS}
    assert owner == {(1884, 3622), (1887, 3625)} and not owner & red and len(red) == 9
    ids = [i for p in tool.GROUPS["all"] for i in (p["keep"], p["drop"])]
    assert len(ids) == len(set(ids))                                  # no row in two pairs
    assert 2997 not in ids


def test_group_switch_limits_pairs(capsys):
    assert tool.main(["--group", "rcpch-redirects", "--pair", "1884:3622"]) == 1
    assert "not reviewed in group rcpch-redirects" in capsys.readouterr().err
