"""Wave VP: tools/clean_town_venues.py applies the contract's location_city_as_venue rule to STORED rows, inside the brake."""
import data_contract
from tools import clean_town_venues as ctv


class _V:
    def __init__(self, row, rej):
        self.row, self.rejections = row, rej


class _R:
    def __init__(self, field, code):
        self.field, self.reason_code = field, code


class _FakeDB:
    def __init__(self, fresh):
        self.fresh, self.calls, self.brakes = fresh, [], []
        self.supabase = None

    def tool_context(self, name, sid):
        return data_contract.ContractContext(source_id=sid, writer=f"tool:{name}")

    def set_run_id(self, r):
        self.run_id = r

    def brake_begin(self, sid, **k):
        self.brakes.append(("begin", sid, k.get("include_tools")))

    def brake_end(self):
        self.brakes.append(("end",))

    def update_conference(self, cid, data, ctx=None, existing=None):
        self.calls.append((cid, data, ctx.writer))


class _Client:
    def __init__(self, row):
        self.row = row

    def table(self, name):
        row = self.row

        class Q:
            def select(self, *a): return self
            def eq(self, *a): return self
            def limit(self, *a): return self
            def execute(self): return type("R", (), {"data": [row]})()
        return Q()


def test_plan_follows_the_contract_verdict(monkeypatch):
    row = {"id": 2562, "source_id": 59, "venue_name": "Irving, Texas", "city": "Irving"}
    monkeypatch.setattr(data_contract, "check_conference",
                        lambda p, r, c: _V({"venue_name": None}, [_R("venue_name", data_contract.LOCATION_CITY_AS_VENUE)]))
    assert ctv.plan_row(_FakeDB(row), row) == {"venue_name": None}
    monkeypatch.setattr(data_contract, "check_conference", lambda p, r, c: _V({}, []))
    assert ctv.plan_row(_FakeDB(row), row) is None          # the contract keeps it -> not listed


def test_apply_runs_inside_the_brake_and_skips_a_changed_row():
    plan = {"id": 2562, "source_id": 59, "title": "x", "venue_name": "Irving, Texas", "city": "Irving",
            "patch": {"venue_name": None}}
    db = _FakeDB(None)
    st = ctv.apply(db, _Client({"id": 2562, "venue_name": "Irving, Texas", "archived": False}), [dict(plan)], "t")
    assert st == {"written_or_staged": 1, "skipped_changed": 0}
    assert db.brakes == [("begin", 59, True), ("end",)] and db.calls == [(2562, {"venue_name": None}, "tool:clean_town_venues")]
    db2 = _FakeDB(None)
    st2 = ctv.apply(db2, _Client({"id": 2562, "venue_name": "Irving Convention Center", "archived": False}), [dict(plan)], "t")
    assert st2 == {"written_or_staged": 0, "skipped_changed": 1} and db2.calls == []


def test_apply_refused_without_contract_all(monkeypatch):
    monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    assert ctv.main(["--apply"]) == 2
