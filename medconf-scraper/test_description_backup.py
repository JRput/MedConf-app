"""description_backup: backup before write, CAS miss, restore CAS. Fake in-memory Supabase client."""
import description_backup as db


class FakeQ:
    def __init__(self, c, t):
        self.c, self.t, self.op, self.f, self.payload = c, t, "select", [], None

    def select(self, *_): return self
    def insert(self, p): self.op, self.payload = "insert", p; return self
    def update(self, p): self.op, self.payload = "update", p; return self
    def delete(self): self.op = "delete"; return self
    def eq(self, k, v): self.f.append(lambda r: r.get(k) == v); return self
    def is_(self, k, v): self.f.append(lambda r: r.get(k) is None); return self
    def in_(self, k, vs): self.f.append(lambda r: r.get(k) in vs); return self
    def lt(self, k, v): self.f.append(lambda r: r.get(k) is not None and r.get(k) < v); return self

    def execute(self):
        rows = self.c.tables[self.t]
        self.c.log.append((self.t, self.op))
        if self.op == "insert":
            row = dict(self.payload, id=len(rows) + 1, restored_at=None)
            rows.append(row)
            return type("R", (), {"data": [row]})
        hit = [r for r in rows if all(f(r) for f in self.f)]
        if self.op == "update":
            for r in hit:
                r.update(self.payload)
        elif self.op == "delete":
            for r in hit:
                rows.remove(r)
        return type("R", (), {"data": [dict(r) for r in hit]})


class FakeClient:
    def __init__(self, confs):
        self.tables = {"conferences": confs, "description_backups": []}
        self.log = []

    def table(self, t): return FakeQ(self, t)


def mk(desc="old text", q="too_thin"):
    return FakeClient([{"id": 1, "description": desc, "description_quality": q}])


def test_backup_inserted_before_conference_update():
    c = mk()
    assert db.write_with_backup(c, 1, old_text="old text", new_text="New text.", new_quality="ok", run_id="r1", reason="x")
    order = [op for t, op in c.log if op in ("insert", "update")]
    assert order == ["insert", "update"]
    b = c.tables["description_backups"][0]
    assert (b["old_description"], b["old_quality"], b["new_description"], b["run_id"]) == ("old text", "too_thin", "New text.", "r1")
    conf = c.tables["conferences"][0]
    assert conf["description"] == "New text." and conf["description_quality"] == "rewritten" and conf["description_checked_at"]


def test_cas_miss_returns_false_and_drops_backup():
    c = mk(desc="edited meanwhile")
    assert not db.write_with_backup(c, 1, old_text="old text", new_text="N.", new_quality="ok", run_id="r1", reason="x")
    assert c.tables["conferences"][0]["description"] == "edited meanwhile"
    assert c.tables["description_backups"] == []


def test_null_old_text_cas():
    c = mk(desc=None, q=None)
    assert db.write_with_backup(c, 1, old_text=None, new_text="N.", new_quality="ok", run_id="r", reason="x")
    assert c.tables["description_backups"][0]["old_description"] is None


def test_blank_write():
    c = mk()
    assert db.write_with_backup(c, 1, old_text="old text", new_text=None, new_quality="blanked", run_id="r", reason="no_source_text")
    assert c.tables["conferences"][0]["description"] is None


def test_backup_failure_leaves_row_untouched():
    c = mk()
    orig = c.table

    def boom(t):
        q = orig(t)
        if t == "description_backups":
            q.execute = lambda: (_ for _ in ()).throw(RuntimeError("down"))
        return q
    c.table = boom
    assert not db.write_with_backup(c, 1, old_text="old text", new_text="N.", new_quality="ok", run_id="r", reason="x")
    assert c.tables["conferences"][0]["description"] == "old text"


def test_restore_dry_run_then_apply():
    c = mk()
    db.write_with_backup(c, 1, old_text="old text", new_text="New.", new_quality="ok", run_id="r1", reason="x")
    d = db.restore(c, run_id="r1")
    assert d["would_restore"] == 1 and c.tables["conferences"][0]["description"] == "New."
    a = db.restore(c, run_id="r1", dry_run=False)
    assert a["restored"] == 1
    conf = c.tables["conferences"][0]
    assert conf["description"] == "old text" and conf["description_quality"] == "too_thin"
    assert c.tables["description_backups"][0]["restored_at"]
    assert db.restore(c, run_id="r1", dry_run=False)["candidates"] == 0     # not restored twice


def test_restore_skips_rows_edited_since():
    c = mk()
    db.write_with_backup(c, 1, old_text="old text", new_text="New.", new_quality="ok", run_id="r1", reason="x")
    c.tables["conferences"][0]["description"] = "Owner edit"
    a = db.restore(c, run_id="r1", dry_run=False)
    assert a["restored"] == 0 and a["skipped_changed"] == 1
    assert c.tables["conferences"][0]["description"] == "Owner edit"


def test_restore_blanked_row_and_ids_filter():
    c = FakeClient([{"id": 1, "description": "a", "description_quality": "x"}, {"id": 2, "description": "b", "description_quality": "x"}])
    db.write_with_backup(c, 1, old_text="a", new_text=None, new_quality="blanked", run_id="r", reason="r")
    db.write_with_backup(c, 2, old_text="b", new_text="B2.", new_quality="ok", run_id="r", reason="r")
    r = db.restore(c, ids=[1], dry_run=False)
    assert r["restored"] == 1
    assert c.tables["conferences"][0]["description"] == "a" and c.tables["conferences"][1]["description"] == "B2."


def test_restore_requires_selector():
    import pytest
    with pytest.raises(ValueError):
        db.restore(mk())


def test_purge_expired():
    c = mk()
    c.tables["description_backups"] += [{"id": 1, "expires_at": "2020-01-01T00:00:00+00:00"}, {"id": 2, "expires_at": "2999-01-01T00:00:00+00:00"}]
    assert db.purge_expired(c)["expired"] == 1 and len(c.tables["description_backups"]) == 2
    assert db.purge_expired(c, dry_run=False)["deleted"] == 1 and len(c.tables["description_backups"]) == 1
