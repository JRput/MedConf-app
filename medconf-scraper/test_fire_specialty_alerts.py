"""fire_specialty_alerts: conference_ids on the insert, paging past 1000 rows, non-clinical filter by specialty."""
import fire_specialty_alerts as f


class Resp:
    def __init__(self, data=None):
        self.data = data


class Q:
    def __init__(self, db, table):
        self.db, self.table, self.op, self.calls, self.row, self.rng = db, table, "select", [], None, None

    def select(self, *a, **k): self.op = "select"; return self
    def insert(self, row): self.op = "insert"; self.row = row; return self
    def update(self, row): self.op = "update"; self.row = row; return self
    def eq(self, k, v): self.calls.append(("eq", k, v)); return self
    def in_(self, k, v): self.calls.append(("in", k, v)); return self
    def ilike(self, k, v): self.calls.append(("ilike", k, v)); return self
    def gt(self, k, v): self.calls.append(("gt", k, v)); return self
    def order(self, *a, **k): return self
    def range(self, a, b): self.rng = (a, b); return self

    def execute(self):
        if self.op == "insert":
            self.db.inserts.append(self.row); return Resp([self.row])
        if self.op == "update":
            self.db.updates.append(self.row); return Resp([])
        if self.table == "notification_preferences":
            return Resp([{"id": u["id"], "email_new_conferences": True} for u in self.db.users])
        if self.table == "user_profiles":
            return Resp(self.db.users)
        if self.table in ("user_follows", "saved_searches", "notifications"):  # UX brief E section 3 (covered by test_e3_alerts.py)
            return Resp([])
        self.db.conf_queries.append(self.calls)
        a, b = self.rng
        return Resp(self.db.conferences[a:b + 1])


class FakeDB:
    def __init__(self, specialty, conferences):
        self.users = [{"id": "u1", "specialty": specialty, "last_specialty_alert_at": None}]
        self.conferences = conferences
        self.inserts, self.updates, self.conf_queries = [], [], []

    def table(self, name): return Q(self, name)


def _confs(n):
    return [{"id": i, "conference_name": f"Event {i}", "event_type": "conference", "created_at": "2026-12-01"} for i in range(n, 0, -1)]


def test_insert_carries_every_counted_id():
    db = FakeDB("oncology", _confs(7))
    f.fire_alerts(db)
    assert len(db.inserts) == 1
    row = db.inserts[0]
    assert row["conference_ids"] == [7, 6, 5, 4, 3, 2, 1]
    assert row["title"].startswith("7 new ")
    assert row["body"].endswith("+ 4 more")


def test_pages_past_the_1000_row_cap():
    db = FakeDB("oncology", _confs(2300))
    f.fire_alerts(db)
    assert len(db.conf_queries) == 3
    assert len(db.inserts[0]["conference_ids"]) == 2300
    assert db.inserts[0]["title"].startswith("2300 new ")


def test_non_clinical_excluded_for_clinical_specialty():
    db = FakeDB("oncology", _confs(2))
    f.fire_alerts(db)
    assert ("eq", "is_non_clinical", False) in db.conf_queries[0]
    assert ("eq", "archived", False) in db.conf_queries[0]


def test_non_clinical_kept_for_leadership_management():
    db = FakeDB("leadership-management", _confs(2))
    f.fire_alerts(db)
    assert not any(c[1] == "is_non_clinical" for c in db.conf_queries[0])


def test_dry_run_writes_nothing():
    db = FakeDB("oncology", _confs(2))
    f.fire_alerts(db, dry_run=True)
    assert db.inserts == [] and db.updates == []


def test_no_matches_no_insert():
    db = FakeDB("oncology", [])
    f.fire_alerts(db)
    assert db.inserts == []


def test_cleanup_classifier():
    from tools import cleanup_stale_notifications as c
    live = {"event a", "event b"}
    assert c.classify("Events Search and Views Navigation, X + 3 more", live) == "junk"
    assert c.classify("Gone One, Gone Two + 4 more", live) == "dead"
    assert c.classify("Gone One, Event  A", live) is None
    assert c.classify("", live) is None


def test_cleanup_matches_event_names_that_contain_a_comma():
    from tools import cleanup_stale_notifications as c
    live = {"update in medicine, surgery and oncology", "event b"}
    body = "Update in Medicine, Surgery and Oncology, Gone One + 2 more"
    assert c.body_names(body, live) == ["update in medicine, surgery and oncology", "gone one"]
    assert c.classify(body, live) is None                        # a live name (with its comma) is not dead
    assert c.classify("Update in Medicine, Gone One", live) == "dead"
    assert c.classify("Gone One, Gone Two", live) == "dead"
