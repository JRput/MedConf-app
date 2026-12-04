"""fire_reminders: Brief B copy, date re-sync of manual reminders, resync RPC, archived cancel, dry-run."""
from datetime import date

import fire_reminders as f

TODAY = date(2026, 12, 4)


class Resp:
    def __init__(self, data=None):
        self.data = data


class Q:
    def __init__(self, db, table):
        self.db, self.table, self.op, self.row, self.eqs = db, table, "select", None, []

    def select(self, *a, **k): self.op = "select"; return self
    def insert(self, row): self.op = "insert"; self.row = row; return self
    def update(self, row): self.op = "update"; self.row = row; return self
    def eq(self, k, v): self.eqs.append((k, v)); return self
    def lte(self, *a): return self
    def in_(self, *a): return self

    def execute(self):
        if self.op == "insert":
            self.db.inserts.append(self.row); return Resp([self.row])
        if self.op == "update":
            self.db.updates.append((self.table, self.row, self.eqs)); return Resp([])
        return Resp(self.db.data.get(self.table, []))


class RPC:
    def __init__(self, db, name): self.db, self.name = db, name

    def execute(self):
        self.db.rpcs.append(self.name)
        if self.db.rpc_fail:
            raise RuntimeError("rpc boom")
        return Resp([{"updated": 2, "cancelled": 1}])


class FakeDB:
    def __init__(self, reminders, confs, tiers=(), sessions=(), rpc_fail=False):
        self.data = {"user_reminders": list(reminders), "conferences": list(confs),
                     "pricing_tiers": list(tiers), "course_sessions": list(sessions)}
        self.inserts, self.updates, self.rpcs, self.rpc_fail = [], [], [], rpc_fail

    def table(self, name): return Q(self, name)
    def rpc(self, name, params=None): return RPC(self, name)


def rem(rtype, target, lead=7, source="auto", rid="r1"):
    return {"id": rid, "user_id": "u1", "conference_id": 1, "reminder_type": rtype,
            "lead_time_days": lead, "target_date": target, "scheduled_for": "2026-12-04", "source": source}


def conf(**kw):
    c = {"id": 1, "conference_name": "ESMO 2027", "archived": False, "abstract_deadline": None,
         "start_date": "2027-03-01", "city": "Madrid", "event_format": "in_person"}
    c.update(kw)
    return c


def run(db, **kw):
    return f.fire_due_reminders(db, today=TODAY, **kw)


def tier(price, cur="EUR", dl="2026-12-11", eb=True, i=1):
    return {"id": i, "conference_id": 1, "tier_label": "x", "price_gbp": price, "currency": cur,
            "is_early_bird": eb, "early_bird_deadline": dl}


def test_early_bird_copy_cheapest_tier():
    db = FakeDB([rem("registration_deadline", "2026-12-11")], [conf()],
                tiers=[tier(450, i=1), tier(300.5, i=2), tier(100, dl="2026-12-20", i=3), tier(50, eb=False, i=4)])
    run(db)
    n = db.inserts[0]
    assert n["title"] == "Early-bird price for ESMO 2027 ends in 7 days"
    assert n["body"] == "11 Dec 2026 — from 300.50 EUR (early-bird)"
    assert n["type"] == "reminder" and n["conference_id"] == 1 and n["reminder_id"] == "r1"


def test_early_bird_without_price_clause():
    db = FakeDB([rem("registration_deadline", "2026-12-05")], [conf()], tiers=[tier(None)])
    run(db)
    assert db.inserts[0]["title"] == "Early-bird price for ESMO 2027 ends tomorrow"
    assert db.inserts[0]["body"] == "5 Dec 2026"


def test_abstract_copy_and_today_tomorrow():
    out = []
    for tgt in ("2026-12-11", "2026-12-05", "2026-12-04"):
        db = FakeDB([rem("abstract_deadline", tgt)], [conf(abstract_deadline=tgt)])
        run(db)
        out.append((db.inserts[0]["title"], db.inserts[0]["body"]))
    assert out[0] == ("Abstract deadline for ESMO 2027 in 7 days", "11 Dec 2026")
    assert out[1][0] == "Abstract deadline for ESMO 2027 is tomorrow"
    assert out[2][0] == "Abstract deadline for ESMO 2027 is today"


def test_start_copy_city_online_unknown():
    r = rem("conference_start", "2026-12-07", lead=3)
    for c, body in ((conf(start_date="2026-12-07"), "Madrid"),
                    (conf(start_date="2026-12-07", event_format="online"), "Online"),
                    (conf(start_date="2026-12-07", city=None), "")):
        db = FakeDB([dict(r)], [c])
        run(db)
        assert db.inserts[0]["title"] == "ESMO 2027 starts in 3 days"
        assert db.inserts[0]["body"] == body


def test_manual_reminder_date_moved_updates_target_and_notes():
    db = FakeDB([rem("abstract_deadline", "2026-12-08", source="manual")], [conf(abstract_deadline="2026-12-15")])
    run(db)
    assert db.inserts[0]["title"] == "Abstract deadline for ESMO 2027 in 11 days"
    assert db.inserts[0]["body"] == "15 Dec 2026 (date changed to 15 Dec 2026)"
    assert any(t == "user_reminders" and row.get("target_date") == "2026-12-15" for t, row, _ in db.updates)


def test_manual_unchanged_has_no_suffix_and_auto_is_not_retargeted():
    db = FakeDB([rem("abstract_deadline", "2026-12-08", source="manual")], [conf(abstract_deadline="2026-12-08")])
    run(db)
    assert "changed" not in db.inserts[0]["body"]
    db = FakeDB([rem("abstract_deadline", "2026-12-08", source="auto")], [conf(abstract_deadline="2026-12-15")])
    run(db)
    assert db.inserts[0]["body"] == "8 Dec 2026" and not any("target_date" in r for _, r, _ in db.updates)


def test_resync_called_first_and_failure_tolerated():
    db = FakeDB([rem("abstract_deadline", "2026-12-11")], [conf()], rpc_fail=True)
    s = run(db)
    assert db.rpcs == ["resync_auto_reminders"]
    assert s["fired"] == 1 and s["errors"] == 0


def test_archived_cancels():
    db = FakeDB([rem("abstract_deadline", "2026-12-11")], [conf(archived=True)])
    s = run(db)
    assert s["skipped_archived"] == 1 and not db.inserts
    assert db.updates[0][1]["status"] == "cancelled"


def test_dry_run_writes_nothing():
    db = FakeDB([rem("abstract_deadline", "2026-12-11"), rem("conference_start", "2026-12-07", rid="r2"),
                 rem("abstract_deadline", "2026-12-11", rid="r3")], [conf(), ])
    db.data["conferences"][0]["archived"] = False
    s = run(db, dry_run=True)
    assert not db.inserts and not db.updates and not db.rpcs
    assert s["fired"] == 3
