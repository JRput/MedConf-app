"""In-memory stand-in for the Supabase client, shared by test_quarantine.py / test_database_contract.py / test_restore_quarantine.py.

Supports exactly what database.py / quarantine.py / tools/restore_quarantine.py send: select / insert / update / delete / upsert,
eq / neq / is_ / in_ / lt / lte / gt / gte / or_ (the two `a.is.null,a.op.v` shapes) / not_.is_, order / range / limit, rpc through
registered handlers. `absent` = tables that raise (migration not applied); `missing_columns` = {table: {col}} that raise a
42703-style error when selected or written.
"""
from __future__ import annotations

import copy
import datetime as dt
from types import SimpleNamespace


def _norm(v):
    if isinstance(v, bool):
        return str(v).lower()
    return v


class _Err(Exception):
    def __init__(self, msg, code=""):
        super().__init__(msg)
        self.code = code


class Query:
    def __init__(self, db, name):
        self.db, self.name = db, name
        self.op, self.payload = "select", None
        self.cols = "*"
        self.conds = []              # callables(row) -> bool
        self._order, self._range, self._limit = None, None, None
        self._neg = False

    # -- builders
    def select(self, cols="*", **_k):
        self.op, self.cols = "select", cols
        return self

    def insert(self, payload, **_k):
        self.op, self.payload = "insert", payload
        return self

    def upsert(self, payload, **_k):
        self.op, self.payload = "insert", payload
        return self

    def update(self, payload, **_k):
        self.op, self.payload = "update", payload
        return self

    def delete(self):
        self.op = "delete"
        return self

    @property
    def not_(self):
        self._neg = True
        return self

    def _add(self, fn):
        if self._neg:
            self._neg = False
            f0 = fn
            fn = lambda r, f0=f0: not f0(r)  # noqa: E731
        self.conds.append(fn)
        return self

    def eq(self, col, val):
        return self._add(lambda r: _norm(r.get(col)) == _norm(val) or str(_norm(r.get(col))) == str(_norm(val)))

    def neq(self, col, val):
        return self._add(lambda r: _norm(r.get(col)) != _norm(val))

    def is_(self, col, val):
        return self._add(lambda r: (r.get(col) is None) if val == "null" else (r.get(col) is val))

    def in_(self, col, vals):
        vals = list(vals)
        return self._add(lambda r: r.get(col) in vals)

    def lt(self, col, val):
        return self._add(lambda r: r.get(col) is not None and str(r.get(col)) < str(val))

    def lte(self, col, val):
        return self._add(lambda r: r.get(col) is not None and str(r.get(col)) <= str(val))

    def gt(self, col, val):
        return self._add(lambda r: r.get(col) is not None and str(r.get(col)) > str(val))

    def gte(self, col, val):
        return self._add(lambda r: r.get(col) is not None and str(r.get(col)) >= str(val))

    def or_(self, expr):
        parts = []
        for chunk in expr.split(","):
            col, op, val = chunk.split(".", 2)
            parts.append((col, op, val))

        def test(r):
            for col, op, val in parts:
                if op == "is" and val == "null" and r.get(col) is None:
                    return True
                if op == "neq" and r.get(col) != val:
                    return True
                if op == "lt" and r.get(col) is not None and str(r.get(col)) < val:
                    return True
            return False
        return self._add(test)

    def order(self, col, desc=False, **_k):
        self._order = (col, desc)
        return self

    def range(self, a, b):
        self._range = (a, b)
        return self

    def limit(self, n):
        self._limit = n
        return self

    # -- run
    def execute(self):
        db = self.db
        if self.name in db.absent:
            raise _Err(f'relation "public.{self.name}" does not exist', "42P01")
        rows = db.tables.setdefault(self.name, [])
        miss = db.missing_columns.get(self.name, set())
        if miss:
            wanted = set(c.strip() for c in self.cols.split(",")) if self.op == "select" else set((self.payload or {}).keys()) \
                if isinstance(self.payload, dict) else set()
            if wanted & miss:
                raise _Err(f"column {sorted(wanted & miss)[0]} does not exist", "42703")
        db.log.append((self.op, self.name, copy.deepcopy(self.payload), len(self.conds)))
        if self.op == "insert":
            if self.name in db.fail_insert:
                raise _Err(f"insert into {self.name} refused")
            items = self.payload if isinstance(self.payload, list) else [self.payload]
            out = []
            for it in items:
                row = copy.deepcopy(it)
                if "id" not in row:
                    db.seq[self.name] = db.seq.get(self.name, 0) + 1
                    row["id"] = db.seq[self.name]
                if self.name == "data_quarantine":
                    row.setdefault("removed_at", db.now.isoformat())
                    row.setdefault("restored_at", None)
                rows.append(row)
                out.append(copy.deepcopy(row))
            return SimpleNamespace(data=out)
        hit = [r for r in rows if all(c(r) for c in self.conds)]
        if self.op == "update":
            for r in hit:
                r.update(copy.deepcopy(self.payload))
            return SimpleNamespace(data=copy.deepcopy(hit))
        if self.op == "delete":
            for r in hit:
                rows.remove(r)
            return SimpleNamespace(data=copy.deepcopy(hit))
        out = [copy.deepcopy(r) for r in hit]
        if self._order:
            col, desc = self._order
            out.sort(key=lambda r: (r.get(col) is None, r.get(col)), reverse=desc)
        if self._range:
            a, b = self._range
            out = out[a:b + 1]
        if self._limit is not None:
            out = out[: self._limit]
        if self.cols not in ("*", "") and "(" not in self.cols:
            names = [c.strip() for c in self.cols.split(",")]
            out = [{n: r.get(n) for n in names} for r in out]
        return SimpleNamespace(data=out)


class FakeSB:
    def __init__(self, tables=None, absent=(), missing_columns=None, fail_insert=()):
        self.tables = {k: [copy.deepcopy(r) for r in v] for k, v in (tables or {}).items()}
        self.seq = {k: max([r["id"] for r in v if isinstance(r.get("id"), int)] or [0]) for k, v in self.tables.items()}
        self.absent, self.fail_insert = set(absent), set(fail_insert)
        self.missing_columns = {k: set(v) for k, v in (missing_columns or {}).items()}
        self.log = []
        self.rpcs = {}
        self.rpc_log = []
        self.now = dt.datetime(2026, 12, 8, 12, 0, tzinfo=dt.timezone.utc)

    def table(self, name):
        return Query(self, name)

    def rpc(self, name, args):
        self.rpc_log.append((name, copy.deepcopy(args)))
        fn = self.rpcs.get(name)
        if fn is None:
            raise _Err(f"Could not find the function public.{name}", "PGRST202")
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=fn(args)))

    # convenience for assertions
    def writes(self, table=None, op=None):
        return [w for w in self.log if w[0] in ("insert", "update", "delete") and (table is None or w[1] == table)
                and (op is None or w[0] == op)]


def test_the_fake_filters_and_updates():
    sb = FakeSB({"t": [{"id": 1, "a": None, "b": "x"}, {"id": 2, "a": 5, "b": "y"}]})
    assert [r["id"] for r in sb.table("t").select("*").is_("a", "null").execute().data] == [1]
    assert sb.table("t").update({"b": "z"}).eq("id", 2).eq("a", 5).execute().data[0]["b"] == "z"
    assert sb.table("t").update({"b": "q"}).eq("id", 2).eq("a", 6).execute().data == []
    assert [r["id"] for r in sb.table("t").select("id").not_.is_("a", "null").execute().data] == [2]
    assert sb.table("t").delete().in_("id", [1]).execute().data[0]["id"] == 1
