#!/usr/bin/env python3
"""Contract PRE-FLIGHT (Brief F trial): run the REAL scraper path for the named sources with the data contract on and
`--recheck-all` semantics, against real live pages and the real production rows, with EVERY database write intercepted.

    cd medconf-scraper && ./.venv/bin/python -m tools.contract_preflight --sources 74
    ./.venv/bin/python -m tools.contract_preflight --sources 14,17,74 --max-rows-per-source 40 --limit-seconds-per-source 900
        [--out reports/accuracy/preflight_<stamp>]   (a path PREFIX: <out>.md / <out>.json / <out>.jsonl; relative paths are
                                                      resolved against the repository root, not the working directory)
        [--no-descriptions]                          (do not mirror the nightly DESCRIPTION_AT_SCRAPE=1)
        [--production-schema]                        (do not assume migration 20261208000000; default assumes it, as at trial time)

WHAT IT DOES. `scraper.scrape_source(source, recheck_all=True)` runs unchanged: real listing walk, real detail fetches, the
real extractors and (as configured) the real LLM chain, `data_contract.check_*`, `database.insert_conference / update_conference /
replace_pricing_tiers / replace_course_sessions / unarchive_conference / mark_detail_read / publish_description ...` and the
quarantine copies. Only the Supabase CLIENT underneath is replaced: reads go to production, writes are caught. The report shows,
per source and per rule, what the trial WOULD write, remove and quarantine - before any real write.

HOW A WRITE IS IMPOSSIBLE (three independent layers, none of them depends on the code under test being well behaved):
  1. `supabase.create_client` is replaced BEFORE any scraper module is imported, so every client the process ever builds (the
     database module's, accuracy_store's, a tool's own) is a `ReadOnlyClient`: `.table()` hands out a table object whose
     insert / update / upsert / delete raise `WriteBlocked`; `.rpc()`, `.schema()`, `.storage`, `.auth`, ... all raise.
  2. A TRANSPORT GUARD on the underlying httpx session refuses every request whose method is not GET / HEAD, so even a call
     that somehow reached the real postgrest builders would die before leaving the machine.
  3. `database.supabase` is a `RecordingClient` on top of the read-only client. Its write builders never touch the underlying
     client at all: they record the operation, answer with the rows the write would have produced (what PostgREST returns:
     new rows with ids, matched rows for an update / delete, evaluated by replaying the same filters as a real SELECT) and
     keep an in-memory would-be state. `data_quarantine` is simulated entirely in memory (reads included), so the report
     shows the copies a real run would make even where the production holding table is missing (that is reported as a
     prerequisite warning).
The would-be state is per recorder, not shared between sources, and a second write to the same row inside one run sees the
first one's effect only in the diff, not in later reads (reads always return production).

LIMITS (honest): archival sweeps (`archive_*`, `close_passed_abstract_deadlines`) and `scraper_logs` are not part of the contract
and are not simulated; the 30 % flags use the source's stored live rows as denominators (and the rows actually touched).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent          # medconf-scraper/
REPO = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LOSS_FLAG = 0.30                       # a source that would lose more than this share of prices / events / descriptions
EXAMPLES = 10
# FW8 (owner rule 2026-12-09): database.STORED_TIERS_KEPT_UNCONFIRMED - the stored tiers of a conference were kept unchanged
# because tonight's read was not complete / the check was unsure (detail "conditions=a,b; stored=N; new_not_written=M; ...")
KEPT_UNCONFIRMED = "stored_tiers_kept_unconfirmed"
# FW10: database.STORED_PRICE_STILL_ON_PAGE - one of the conditions: a read that looked complete would have dropped a stored
# price tonight's pages still show (detail "...; stored_price_still_on_page=N; stored_price_still_on_page_labels=a | b")
STILL_ON_PAGE = "stored_price_still_on_page"
BOOKKEEPING = frozenset({"updated_at", "last_seen_at", "last_detail_at", "last_detail_attempt_at", "last_detail_outcome", "gone_on", "cancel_notice",
                         "detail_hash", "listing_hash", "remediation_attempted_at", "description_checked_at", "field_evidence"})
DESCRIPTION_COLUMNS = frozenset({"description", "description_quality"})
FILTER_NAMES = frozenset({"eq", "neq", "is_", "in_", "lt", "lte", "gt", "gte", "or_", "like", "ilike", "filter", "match",
                          "order", "range", "limit", "not_", "select", "contains", "overlaps", "cs", "cd", "ov"})
TRACKED_TABLES = frozenset({"conferences", "pricing_tiers", "course_sessions", "course_centres"})
SIM_TABLE = "data_quarantine"


class WriteBlocked(RuntimeError):
    """A write (insert / update / upsert / delete / rpc / non-GET request) reached the read-only layer."""


# ======================================================================================================================
# Layer 1 + 2: the read-only client and the transport guard
# ======================================================================================================================
_WRITE_METHODS = ("insert", "update", "upsert", "delete")
_READ_HTTP = ("GET", "HEAD")


def transport_guard(request) -> None:
    """httpx request hook: nothing but GET / HEAD leaves this process."""
    if str(getattr(request, "method", "")).upper() not in _READ_HTTP:
        raise WriteBlocked(f"contract_preflight: {request.method} {getattr(request, 'url', '')} refused (read-only run)")


def install_transport_guard(client) -> bool:
    """Add transport_guard to the client's postgrest httpx session (idempotent). True when installed."""
    try:
        hooks = client.postgrest.session.event_hooks["request"]
    except Exception:  # noqa: BLE001
        return False
    if transport_guard not in hooks:
        hooks.append(transport_guard)
    return True


class _ReadOnlyTable:
    def __init__(self, inner, name: str):
        self._inner, self._name = inner, name

    def select(self, *a, **k):
        return self._inner.select(*a, **k)

    def __getattr__(self, name):
        if name in _WRITE_METHODS:
            def _blocked(*a, **k):
                raise WriteBlocked(f"contract_preflight: {name} on {self._name!r} refused (read-only run)")
            return _blocked
        if name.startswith("_"):
            raise AttributeError(name)
        raise WriteBlocked(f"contract_preflight: {self._name}.{name} is not available on the read-only client")


class ReadOnlyClient:
    """A Supabase client that can only read: `.table(x).select(...)` (and its filters) pass through to the real client."""

    def __init__(self, inner):
        object.__setattr__(self, "_inner", inner)
        object.__setattr__(self, "transport_guarded", install_transport_guard(inner))

    def table(self, name):
        return _ReadOnlyTable(self._inner.table(name), name)

    from_ = table

    def rpc(self, name, *a, **k):
        raise WriteBlocked(f"contract_preflight: rpc {name!r} refused (read-only run)")

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        raise WriteBlocked(f"contract_preflight: client.{name} is not available on the read-only client")


def guard_create_client(real_create: Callable) -> Callable:
    """A create_client replacement: every client it builds is a ReadOnlyClient."""
    def guarded(*a, **k):
        c = real_create(*a, **k)
        return c if isinstance(c, (ReadOnlyClient, RecordingClient)) else ReadOnlyClient(c)
    guarded.__wrapped_by_preflight__ = True
    return guarded


# ======================================================================================================================
# Layer 3: the recording client
# ======================================================================================================================
def _ns(data):
    return SimpleNamespace(data=data, count=None)


def _safe(v: Any) -> Any:
    try:
        import quarantine
        return quarantine.json_safe(v)
    except Exception:  # noqa: BLE001
        return str(v)


def _clip(v: Any, n: int = 300) -> Any:
    v = _safe(v)
    if isinstance(v, str) and len(v) > n:
        return v[:n] + "..."
    if isinstance(v, (dict, list)):
        s = json.dumps(v, default=str, ensure_ascii=False)
        return v if len(s) <= n * 3 else s[:n * 3] + "..."
    return v


def _empty(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


class _RecQuery:
    """A write (or a simulated read of data_quarantine / an rpc): collects its filters, acts on execute()."""

    def __init__(self, rec: "Recorder", table: str, op: str, payload: Any = None, kw: Optional[dict] = None):
        self._rec, self.table, self.op, self.payload, self.kw = rec, table, op, payload, kw or {}
        self.filters: List[tuple] = []

    @property
    def not_(self):
        self.filters.append(("not_", (), {}))
        return self

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        if name == "execute":
            raise AttributeError(name)

        def add(*a, **k):
            self.filters.append((name, a, k))
            return self
        return add

    def execute(self):
        return self._rec.execute(self)

    def filter_value(self, col: str, names=("eq", "in_")):
        for n, a, _k in self.filters:
            if n in names and a and a[0] == col:
                return a[1] if len(a) > 1 else None
        return None


class _RecTable:
    def __init__(self, rec: "Recorder", name: str):
        self._rec, self._name = rec, name

    def select(self, *a, **k):
        if self._name == SIM_TABLE:
            return _RecQuery(self._rec, self._name, "sim_select")
        return self._rec.base.table(self._name).select(*a, **k)

    def insert(self, payload, **k):
        return _RecQuery(self._rec, self._name, "insert", payload, k)

    def upsert(self, payload, **k):
        return _RecQuery(self._rec, self._name, "upsert", payload, k)

    def update(self, payload, **k):
        return _RecQuery(self._rec, self._name, "update", payload, k)

    def delete(self, **k):
        return _RecQuery(self._rec, self._name, "delete", None, k)


class RecordingClient:
    """What database.supabase is during the pre-flight. Reads -> the read-only client (production); writes -> recorded."""

    def __init__(self, base: ReadOnlyClient):
        object.__setattr__(self, "recorder", Recorder(base))

    @property
    def base(self):
        return self.recorder.base

    def table(self, name):
        return _RecTable(self.recorder, name)

    from_ = table

    def rpc(self, name, params=None, *a, **k):
        return _RecQuery(self.recorder, str(name), "rpc", params or {})

    def __getattr__(self, name):
        if name.startswith("_") or name == "recorder":
            raise AttributeError(name)
        raise WriteBlocked(f"contract_preflight: client.{name} is not available on the recording client")


class Recorder:
    """The would-be writes of one run: ops, a would-be row state, and the in-memory data_quarantine."""

    def __init__(self, base: ReadOnlyClient):
        self.base = base
        self.lock = threading.RLock()
        self._ids: Dict[str, int] = defaultdict(int)
        self._qid = 0
        self.current: Dict[str, Any] = {}              # the row the scraper is working on (set by the run wrapper)
        self.reset()

    def reset(self) -> None:
        with self.lock:
            self.ops: List[Dict[str, Any]] = []
            self.state: Dict[tuple, Optional[Dict[str, Any]]] = {}
            self.before: Dict[tuple, Optional[Dict[str, Any]]] = {}
            self.quarantine: Dict[int, Dict[str, Any]] = {}
            self.unsimulated = 0
            self.blocked_attempts: List[str] = []
            self._title_cache: Dict[Any, Optional[str]] = {}

    # ---- ids
    def _new_id(self, table: str):
        self._ids[table] += 1
        n = self._ids[table]
        return f"preflight-session-{n}" if table == "course_sessions" else -n

    # ---- main entry
    def execute(self, q: _RecQuery):
        with self.lock:
            if q.op == "sim_select":
                return _ns(self._sim_select(q))
            if q.op == "rpc":
                self._record({"table": q.table, "op": "rpc", "params": _clip(q.payload)})
                return _ns([])
            if q.table == SIM_TABLE:
                return _ns(self._quarantine_op(q))
            if q.op in ("insert", "upsert"):
                return _ns(self._insert(q))
            if q.op == "update":
                return _ns(self._update(q))
            if q.op == "delete":
                return _ns(self._delete(q))
            raise WriteBlocked(f"contract_preflight: unknown operation {q.op!r}")

    def _record(self, op: Dict[str, Any]) -> Dict[str, Any]:
        op["seq"] = len(self.ops) + 1
        op["row"] = dict(self.current) if self.current else None
        self.ops.append(op)
        return op

    # ---- data_quarantine (fully simulated)
    def _sim_select(self, q: _RecQuery) -> List[Dict[str, Any]]:
        rows = list(self.quarantine.values())
        for n, a, _k in q.filters:
            if n == "eq" and len(a) == 2:
                rows = [r for r in rows if str(r.get(a[0])) == str(a[1])]
            elif n == "in_" and len(a) == 2:
                rows = [r for r in rows if r.get(a[0]) in list(a[1])]
            elif n == "is_" and len(a) == 2 and a[1] == "null":
                rows = [r for r in rows if r.get(a[0]) is None]
        return [copy.deepcopy(r) for r in rows]

    def _quarantine_op(self, q: _RecQuery) -> List[Dict[str, Any]]:
        if q.op in ("insert", "upsert"):
            out = []
            for it in (q.payload if isinstance(q.payload, list) else [q.payload]):
                self._qid += 1
                row = {**copy.deepcopy(it), "id": self._qid}
                self.quarantine[self._qid] = row
                out.append(copy.deepcopy(row))
            return out
        ids = q.filter_value("id", ("in_", "eq"))
        ids = [ids] if ids is not None and not isinstance(ids, (list, tuple, set)) else list(ids or [])
        if q.op == "update":
            for i in ids:
                if i in self.quarantine:
                    self.quarantine[i].update(copy.deepcopy(q.payload))
            return [{"id": i} for i in ids if i in self.quarantine]
        for i in ids:
            self.quarantine.pop(i, None)
        return [{"id": i} for i in ids]

    # ---- the three tracked tables and the rest
    def _insert(self, q: _RecQuery) -> List[Dict[str, Any]]:
        items = q.payload if isinstance(q.payload, list) else [q.payload]
        rows = []
        for it in items:
            row = copy.deepcopy(it)
            if "id" not in row:
                row["id"] = self._new_id(q.table)
            self.state[(q.table, row["id"])] = row
            self.before.setdefault((q.table, row["id"]), None)
            rows.append(row)
        self._record({"table": q.table, "op": q.op, "rows": [_safe(r) for r in rows]})
        return copy.deepcopy(rows)

    def _matched(self, q: _RecQuery) -> Optional[List[Dict[str, Any]]]:
        """The rows an update / delete would touch: the same filters replayed as a real SELECT (None = could not tell)."""
        if q.table not in TRACKED_TABLES:
            return None
        try:
            sel = self.base.table(q.table).select("*")
            for n, a, k in q.filters:
                sel = sel.not_ if n == "not_" else getattr(sel, n)(*a, **k)
            return list(sel.execute().data or [])
        except WriteBlocked:
            raise
        except Exception:  # noqa: BLE001
            return None

    def _target_rows(self, q: _RecQuery) -> List[Dict[str, Any]]:
        ids = q.filter_value("id")
        id_list = [ids] if ids is not None and not isinstance(ids, (list, tuple, set)) else list(ids or [])
        fake = [i for i in id_list if (isinstance(i, str) and i.startswith("preflight-")) or (isinstance(i, int) and i < 0)]
        rows: List[Dict[str, Any]] = []
        real_ids = [i for i in id_list if i not in fake]
        if id_list and not real_ids:
            matched: Optional[List[Dict[str, Any]]] = []
        else:
            matched = self._matched(q)
        if matched is None:
            if q.table in TRACKED_TABLES:
                self.unsimulated += 1                    # a tracked table whose filters could not be replayed
            matched = [{"id": i} for i in real_ids] or [{"id": None}]
        for r in matched:
            key = (q.table, r.get("id"))
            if key in self.state and self.state[key] is None:
                continue                                        # already deleted earlier in this run
            rows.append(r)
        for i in fake:
            rows.append(dict(self.state.get((q.table, i)) or {"id": i}))
        return rows

    def _update(self, q: _RecQuery) -> List[Dict[str, Any]]:
        payload = copy.deepcopy(q.payload or {})
        bookkeeping_only = q.table == "conferences" and set(payload) <= BOOKKEEPING
        if bookkeeping_only:
            cid = q.filter_value("id")
            targets = [{"id": cid}] if cid is not None and not isinstance(cid, (list, tuple)) else (
                [{"id": i} for i in (cid or [])] or [{"id": None}])
        else:
            targets = self._target_rows(q)
        out, diffs = [], []
        for r in targets:
            key = (q.table, r.get("id"))
            prev = self.state.get(key)
            if prev is None:
                prev = dict(r)
                self.before.setdefault(key, dict(r))
            new = {**prev, **payload}
            if not bookkeeping_only:
                self.state[key] = new
                diff = {c: [_clip(prev.get(c)), _clip(v)] for c, v in payload.items() if prev.get(c) != v}
            else:
                diff = {}
            diffs.append({"id": r.get("id"), "diff": diff})
            out.append(new)
        self._record({"table": q.table, "op": "update", "payload": {c: _clip(v) for c, v in payload.items()},
                      "filters": [[n, [_clip(x) for x in a]] for n, a, _k in q.filters], "targets": diffs,
                      "bookkeeping_only": bookkeeping_only, "matched": len(targets)})
        return copy.deepcopy(out)

    def _delete(self, q: _RecQuery) -> List[Dict[str, Any]]:
        targets = self._target_rows(q)
        for r in targets:
            key = (q.table, r.get("id"))
            self.before.setdefault(key, dict(r))
            self.state[key] = None
        self._record({"table": q.table, "op": "delete", "filters": [[n, [_clip(x) for x in a]] for n, a, _k in q.filters],
                      "removed": [_safe(r) for r in targets]})
        return copy.deepcopy(targets)

    # ---- lookups for the report
    def title_of(self, cid: Any, fallback: Optional[str] = None) -> Optional[str]:
        if cid in self._title_cache:
            return self._title_cache[cid]
        row = self.state.get(("conferences", cid)) or self.before.get(("conferences", cid))
        title = (row or {}).get("conference_name")
        if title is None and isinstance(cid, int) and cid > 0:
            try:
                rows = self.base.table("conferences").select("id,conference_name").eq("id", cid).limit(1).execute().data
                title = rows[0].get("conference_name") if rows else None
            except Exception:  # noqa: BLE001
                title = None
        self._title_cache[cid] = title or fallback
        return self._title_cache[cid]


# ======================================================================================================================
# Installing the layers into the process
# ======================================================================================================================
class Patches:
    """Collects monkeypatches so a run (or a test) can undo them."""

    def __init__(self):
        self._undo: List[Callable[[], None]] = []

    def set(self, obj, name: str, value) -> None:
        old = getattr(obj, name)
        setattr(obj, name, value)
        self._undo.append(lambda: setattr(obj, name, old))

    def undo(self) -> None:
        while self._undo:
            self._undo.pop()()


def install_client_guard(patches: Optional[Patches] = None) -> Patches:
    """Replace supabase.create_client (BEFORE the scraper modules are imported) so every client built later is read-only."""
    patches = patches or Patches()
    import supabase as sb_mod
    if not getattr(sb_mod.create_client, "__wrapped_by_preflight__", False):
        patches.set(sb_mod, "create_client", guard_create_client(sb_mod.create_client))
    return patches


def install_recording(database_module, patches: Patches) -> RecordingClient:
    """Make database.supabase a RecordingClient over a read-only base (wrapping an already built raw client if needed)."""
    base = database_module.supabase
    if isinstance(base, RecordingClient):
        base = base.base
    if not isinstance(base, ReadOnlyClient):
        base = ReadOnlyClient(base)
    rec = RecordingClient(base)
    patches.set(database_module, "supabase", rec)
    return rec


MIGRATION_PROBES = ("_organiser_column_exists", "_detail_columns_exist", "_description_quality_column_exists")


def assume_migration(database_module, patches: Patches) -> List[str]:
    """Answer the three schema probes of database.py with True: the trial runs AFTER migration 20261208000000, so the pre-flight
    shows what a run on the migrated schema writes (organiser_name, last_detail_*, detail_hash). The holding table is simulated
    in memory anyway. What production has today is reported separately under 'Prerequisites'."""
    for name in MIGRATION_PROBES:
        patches.set(database_module, name, lambda: True)
    return list(MIGRATION_PROBES)


# ======================================================================================================================
# The run: the real scraper path, instrumented
# ======================================================================================================================
_ID_IN_LABEL = re.compile(r"(?:\bid|\bconference|\bcourse)=(-?\d+)")
_UNCHANGED_OUTCOMES = {"unchanged", "archived_no_future", "archived_duplicate"}
_FAILED_OUTCOMES = {"failed", "invalid", "db_error", "error_page", "error_page_skipped"}


class RunHooks:
    """Per-source instrumentation of scraper.py / database.py (patched for the duration of one source)."""

    def __init__(self, rec: RecordingClient, max_rows: Optional[int], limit_seconds: Optional[float]):
        self.rec, self.max_rows, self.limit_seconds = rec, max_rows, limit_seconds
        self.reads: List[Dict[str, Any]] = []
        self.rejections: List[Dict[str, Any]] = []
        self.runs: List[Any] = []
        self.capped = 0
        self.time_capped = 0
        self.started = time.monotonic()
        self.patches = Patches()

    def install(self, scraper, database) -> None:
        orig_detail = scraper._detail_and_write
        hooks = self

        def detail(*a, **k):
            shell = a[2] if len(a) > 2 else k.get("shell") or {}
            existing = a[5] if len(a) > 5 else k.get("existing")
            title = (existing or {}).get("conference_name") or (shell or {}).get("title")
            if hooks.max_rows is not None and len(hooks.reads) >= hooks.max_rows:
                hooks.capped += 1
                return "preflight_capped"
            if hooks.limit_seconds is not None and time.monotonic() - hooks.started >= hooks.limit_seconds:
                hooks.time_capped += 1
                return "preflight_time_capped"
            hooks.rec.recorder.current = {"id": (existing or {}).get("id"), "title": str(title or "?")[:80]}
            t0 = time.monotonic()
            outcome = "exception"
            try:
                outcome = orig_detail(*a, **k)
                return outcome
            finally:
                hooks.reads.append({"id": (existing or {}).get("id"), "title": str(title or "?")[:80], "outcome": outcome,
                                    "seconds": round(time.monotonic() - t0, 2), "new": not existing})
                hooks.rec.recorder.current = {}
        self.patches.set(scraper, "_detail_and_write", detail)

        orig_cls = scraper._ContractRun

        class _Capturing(orig_cls):                                   # noqa: N801 - keeps the real class's behaviour
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                hooks.runs.append(self)
        _Capturing.__name__ = orig_cls.__name__
        self.patches.set(scraper, "_ContractRun", _Capturing)

        orig_log = database._log_rejection

        def log_rejection(ctx, source_id, label, table, field, code, detail=""):
            m = _ID_IN_LABEL.search(str(label))
            hooks.rejections.append({"conference_id": int(m.group(1)) if m else None, "table": table, "field": field,
                                     "code": code, "detail": str(detail)[:300], "label": str(label)[:160], "used": False})
            return orig_log(ctx, source_id, label, table, field, code, detail)
        self.patches.set(database, "_log_rejection", log_rejection)

    def uninstall(self) -> None:
        self.patches.undo()


def _paged(make_query) -> List[Dict[str, Any]]:
    out, offset, page = [], 0, 1000
    while True:
        batch = make_query().order("id").range(offset, offset + page - 1).execute().data or []
        out += batch
        if len(batch) < page:
            return out
        offset += page


def read_baseline(base: ReadOnlyClient, sid: int) -> Dict[str, Any]:
    """The source's stored live rows: events, tiers and descriptions (the denominators of the 30 % flags)."""
    live = _paged(lambda: base.table("conferences").select("id,conference_name,description,archived").eq("source_id", sid)
                  .eq("archived", False))
    ids = [r["id"] for r in live]
    tiers = 0
    tier_rows: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for i in range(0, len(ids), 150):
        chunk = ids[i:i + 150]
        got = _paged(lambda: base.table("pricing_tiers").select("id,conference_id,tier_label,price_gbp,currency,is_early_bird,session_id")
                     .in_("conference_id", chunk))
        for t in got:
            tier_rows[t["conference_id"]].append(t)
            tiers += 1
    return {"live_events": len(live), "live_with_description": sum(1 for r in live if not _empty(r.get("description"))),
            "stored_tiers": tiers, "tiers_by_conference": dict(tier_rows), "ids": ids}


def probe_prerequisites(base: ReadOnlyClient, database) -> Dict[str, Any]:
    """What the real run needs in production (read-only probes). A False here would fail or change a real run."""
    out: Dict[str, Any] = {}
    try:
        base.table("data_quarantine").select("id").limit(1).execute()
        out["data_quarantine_table"] = True
    except Exception as e:  # noqa: BLE001
        out["data_quarantine_table"] = False
        out["data_quarantine_error"] = f"{type(e).__name__}: {str(e)[:120]}"
    for name, fn in (("organiser_name_column", database._organiser_column_exists),
                     ("detail_columns (last_detail_attempt_at, last_detail_outcome, detail_hash)", database._detail_columns_exist),
                     ("description_quality_column", database._description_quality_column_exists)):
        try:
            out[name] = bool(fn())
        except Exception as e:  # noqa: BLE001
            out[name] = False
            out[name + "_error"] = f"{type(e).__name__}: {e}"[:120]
    try:
        out["conferences_country_column"] = bool(database._country_column_exists("conferences"))
    except Exception:  # noqa: BLE001
        out["conferences_country_column"] = False
    return out


def run_source(source_id: int, rec_client: RecordingClient, *, max_rows: Optional[int] = None,
               limit_seconds: Optional[float] = None, scraper=None, database=None, data_contract=None) -> Dict[str, Any]:
    """Scrape ONE source through the real path (contract on, --recheck-all) and return its analysed report dict."""
    if scraper is None:
        import scraper as scraper  # noqa: PLW0127
    if database is None:
        import database as database  # noqa: PLW0127
    if data_contract is None:
        import data_contract as data_contract  # noqa: PLW0127
    rec = rec_client.recorder
    rec.reset()
    database.reset_contract_stats()
    database.reset_source_facts_cache()
    hooks = RunHooks(rec_client, max_rows, limit_seconds)
    hooks.install(scraper, database)
    started = time.monotonic()
    report: Dict[str, Any] = {"source_id": source_id, "flags": [], "error": None}
    summary: Dict[str, Any] = {}
    try:
        sources = database.get_active_sources()
        target = next((s for s in sources if s["id"] == source_id), None)
        if target is None:
            report["error"] = f"source {source_id} is not among the active sources"
            report["status"] = "not_found"
            return report
        report["source_name"] = target.get("source_name")
        report["base_url"] = target.get("base_url")
        base = rec.base
        baseline = read_baseline(base, source_id)
        summary = scraper.scrape_source(target, recheck_all=True)
        summary = scraper.finish_shape(summary)
        report["status"] = summary.get("status")
        report["error_details"] = summary.get("error_details")
        report["summary"] = {k: summary.get(k) for k in ("conferences_found", "conferences_inserted", "conferences_updated",
                                                         "errors_encountered")}
        report["seconds"] = round(time.monotonic() - started, 1)
        analyse(report, rec, hooks, baseline, database.contract_stats().get(source_id, {}))
    except Exception as e:  # noqa: BLE001
        import traceback
        report["status"] = report.get("status") or "preflight_error"
        report["error"] = f"{type(e).__name__}: {e}"
        report["traceback"] = traceback.format_exc()[-3000:]
        print(f"[preflight] source {source_id} analysis error:\n{report['traceback']}", flush=True)
        report["seconds"] = round(time.monotonic() - started, 1)
    finally:
        hooks.uninstall()
    return report


# ======================================================================================================================
# Analysis: ops + quarantine copies + rejection details -> the per-source report
# ======================================================================================================================
def _category(old: Any, proposed: Any, written: Any) -> str:
    if _empty(old):
        return "refused_new" if _empty(written) else "set"
    if _empty(written):
        return "removed"
    if written == old:
        return "kept"
    try:
        if float(written) == float(old) and not isinstance(old, bool) and not isinstance(written, bool):
            return "kept"
    except (TypeError, ValueError):
        pass
    return "changed"


def _tier_key(t: Dict[str, Any]) -> tuple:
    return (str(t.get("tier_label") or "").strip().lower(), round(float(t.get("price_gbp") or 0), 2),
            str(t.get("currency") or ""), bool(t.get("is_early_bird")))


def _tier_view(t: Dict[str, Any]) -> Dict[str, Any]:
    return {"label": t.get("tier_label"), "price": t.get("price_gbp"), "currency": t.get("currency"),
            "early_bird": bool(t.get("is_early_bird"))}


def _detail_for(hooks: RunHooks, cid, table: str, field, code: str, label_hint: Optional[str] = None) -> str:
    for r in hooks.rejections:
        if r["used"] or r["table"] != table or r["code"] != code or r["field"] != field:
            continue
        if r["conference_id"] is not None and cid is not None and r["conference_id"] != cid:
            continue
        if label_hint and label_hint[:20].lower() not in r["label"].lower():
            continue
        r["used"] = True
        return r["detail"]
    return ""


def _flag_detail(detail: str) -> Dict[str, Any]:
    """FW8: parse a stored_tiers_kept_unconfirmed detail ("conditions=a,b; stored=N; new_not_written=M; k=v")."""
    out: Dict[str, Any] = {}
    for part in str(detail or "").split(";"):
        k, sep, v = part.strip().partition("=")
        if not sep:
            continue
        if k == "conditions":
            out[k] = [c for c in v.split(",") if c]
        else:
            out[k] = int(v) if v.isdigit() else v
    return out


def _add_example(bucket: List[dict], ex: dict) -> None:
    if len(bucket) < EXAMPLES:
        bucket.append(ex)


def analyse(report: Dict[str, Any], rec: Recorder, hooks: RunHooks, baseline: Dict[str, Any], stats: Dict[str, int]) -> None:
    sid = report["source_id"]
    ops = rec.ops
    qrows = sorted(rec.quarantine.values(), key=lambda r: r["id"])

    # ---- reads
    outcomes = Counter(r["outcome"] for r in hooks.reads)
    cx = hooks.runs[-1] if hooks.runs else None
    cx_stats = cx.stats() if cx is not None else {}
    degraded = {k[len("degraded_"):]: v for k, v in (cx_stats.get("detail_outcomes") or {}).items() if k.startswith("degraded_")}
    report["reads"] = {
        "rows_read": len(hooks.reads),
        "unchanged": sum(v for k, v in outcomes.items() if k in _UNCHANGED_OUTCOMES),
        "written": outcomes.get("written", 0),
        "blocked": outcomes.get("blocked", 0),
        "failed": sum(v for k, v in outcomes.items() if k in _FAILED_OUTCOMES),
        "rejected_new_rows": outcomes.get("rejected", 0),
        "deferred": (int(cx_stats.get("freshness_deferred") or 0) + int(cx_stats.get("ai_deferred") or 0)
                     + hooks.capped + hooks.time_capped),
        "capped_by_preflight": {"max_rows": hooks.capped, "time": hooks.time_capped},
        "outcome_codes": dict(outcomes),
        "new_rows_read": sum(1 for r in hooks.reads if r["new"]),
    }
    report["degraded_reads"] = {"thin_page": degraded.get("thin_page", 0), "not_this_event": degraded.get("not_this_event", 0),
                                "challenge": sum(v for k, v in degraded.items() if k.startswith("challenge")),
                                "all": degraded}
    report["freshness"] = {k: cx_stats.get(k) for k in ("freshness_due", "freshness_done", "freshness_failed",
                                                         "freshness_deferred", "freshness_unreadable", "ai_calls", "ai_limit",
                                                         "ai_deferred", "layout_unknown") if k in cx_stats}
    report["slowest_reads"] = sorted(hooks.reads, key=lambda r: -r["seconds"])[:5]

    # ---- writes by table / op
    by_table = Counter()
    for o in ops:
        by_table[f"{o['table']}.{o['op']}" + (".bookkeeping" if o.get("bookkeeping_only") else "")] += (
            len(o.get("rows") or []) or len(o.get("removed") or []) or max(1, len(o.get("targets") or [])))
    report["would_write"] = dict(sorted(by_table.items()))
    report["unsimulated_cas_ops"] = rec.unsimulated

    # ---- conference field changes (diffs of conferences updates / inserts), per field
    fields: Dict[str, Counter] = defaultdict(Counter)
    field_examples: Dict[str, List[dict]] = defaultdict(list)
    spec: List[Dict[str, Any]] = []
    organiser: List[Dict[str, Any]] = []
    unarchive: List[Dict[str, Any]] = []
    desc = {"published": 0, "blanked": 0, "changed": 0, "examples": []}
    evidence_of: Dict[tuple, str] = {}
    new_rows: List[Dict[str, Any]] = []
    for o in ops:
        if o["table"] != "conferences":
            continue
        if o["op"] in ("insert", "upsert"):
            for row in o["rows"]:
                cid = row.get("id")
                new_rows.append({"id": cid, "title": row.get("conference_name"), "start_date": row.get("start_date")})
                fe = row.get("field_evidence") or {}
                for f, v in row.items():
                    if f in BOOKKEEPING or f in DESCRIPTION_COLUMNS or _empty(v) or f == "id":
                        continue
                    fields[f]["set"] += 1
                    _add_example(field_examples[f], {"conference_id": cid, "title": row.get("conference_name"), "field": f,
                                                    "old": None, "new": _clip(v), "reason": "new_row",
                                                    "evidence": _clip((fe.get(f) or {}).get("text"), 200)})
                if row.get("specialty"):
                    spec.append({"id": cid, "title": row.get("conference_name"), "from": None, "to": row["specialty"]})
                if row.get("organiser_name"):
                    organiser.append({"id": cid, "title": row.get("conference_name"), "organiser_name": row["organiser_name"]})
            continue
        if o["op"] != "update" or o.get("bookkeeping_only"):
            continue
        payload = o.get("payload") or {}
        fe = payload.get("field_evidence")
        for tgt in o.get("targets") or []:
            cid, diff = tgt.get("id"), tgt.get("diff") or {}
            title = rec.title_of(cid)
            if isinstance(fe, dict):
                for f, v in fe.items():
                    evidence_of[(cid, f)] = (v or {}).get("text") if isinstance(v, dict) else str(v)
            for f, (old, new) in diff.items():
                if f in DESCRIPTION_COLUMNS:
                    if f == "description":
                        if _empty(new) and not _empty(old):
                            desc["blanked"] += 1
                        elif _empty(old):
                            desc["published"] += 1
                        else:
                            desc["changed"] += 1
                        _add_example(desc["examples"], {"conference_id": cid, "title": title, "old": old, "new": new})
                    continue
                if f in BOOKKEEPING:
                    continue
                cat = _category(old, new, new)
                if cat == "set":
                    pass
                elif cat == "kept":
                    continue
                fields[f][cat] += 1
                _add_example(field_examples[f], {"conference_id": cid, "title": title, "field": f, "old": old, "new": new,
                                                "reason": "update", "evidence": _clip(evidence_of.get((cid, f)), 200)})
                if f == "specialty":
                    spec.append({"id": cid, "title": title, "from": old, "to": new})
                if f == "organiser_name" and not _empty(new):
                    organiser.append({"id": cid, "title": title, "organiser_name": new})
                if f == "archived" and new is False:
                    unarchive.append({"id": cid, "title": title})
    report["fields"] = {f: dict(c) for f, c in sorted(fields.items())}
    report["field_examples"] = {f: v for f, v in field_examples.items()}
    report["specialty_changes"] = {"count": len(spec), "pairs": Counter(f"{s['from']} -> {s['to']}" for s in spec).most_common(20),
                                   "examples": spec[:EXAMPLES], "all": spec}
    report["organiser_name_set"] = {"count": len(organiser), "examples": organiser[:EXAMPLES], "all": organiser}
    report["new_rows"] = {"count": len(new_rows), "examples": new_rows[:EXAMPLES]}
    report["descriptions"] = desc

    # ---- quarantine copies by reason (what the contract would remove / replace / refuse)
    reasons: Dict[str, Dict[str, Any]] = {}
    for q in qrows:
        code = q.get("reason_code")
        r = reasons.setdefault(code, {"conferences": Counter(), "pricing_tiers": Counter(), "course_sessions": Counter(),
                                      "examples": []})
        cid = q.get("conference_id")
        nv = q.get("new_value")
        if q["table_name"] == "conferences":
            if q.get("field") is None:
                cat = "row_refused"
                r["conferences"][cat] += 1
                prop = (nv or {}).get("proposed_row") if isinstance(nv, dict) else None
                _add_example(r["examples"], {"table": "conferences", "category": cat, "conference_id": cid,
                                             "title": (prop or {}).get("conference_name") or rec.title_of(cid), "field": None,
                                             "old": None, "new": None,
                                             "detail": _detail_for(hooks, cid, "conferences", None, code)})
                continue
            proposed = nv.get("proposed") if isinstance(nv, dict) else None
            written = nv.get("written") if isinstance(nv, dict) else None
            cat = _category(q.get("old_value"), proposed, written)
            r["conferences"][cat] += 1
            detail = _detail_for(hooks, cid, "conferences", q.get("field"), code)
            _add_example(r["examples"], {"table": "conferences", "category": cat, "conference_id": cid,
                                         "title": rec.title_of(cid), "field": q.get("field"), "old": _clip(q.get("old_value")),
                                         "new": _clip(written), "proposed": _clip(proposed), "detail": detail,
                                         "evidence": _clip(evidence_of.get((cid, q.get("field"))), 200)})
        elif q["table_name"] == "pricing_tiers" and (isinstance(q.get("old_value"), list) or q.get("field") == "pricing_tiers"):
            # the mass-change brake held a whole price set (old_value = the stored set, new_value.proposed = the new set)
            old = q.get("old_value") if isinstance(q.get("old_value"), list) else []
            prop = (nv or {}).get("proposed") if isinstance(nv, dict) else None
            r["pricing_tiers"]["set_held_by_brake"] += 1
            _add_example(r["examples"], {"table": "pricing_tiers", "category": "set_held_by_brake", "conference_id": cid,
                                         "title": rec.title_of(cid), "field": "tier set",
                                         "old": _clip([_tier_view(t) for t in old if isinstance(t, dict)]),
                                         "new": _clip([_tier_view(t) for t in (prop or []) if isinstance(t, dict)]),
                                         "detail": code})
        elif q["table_name"] == "pricing_tiers":
            old = q.get("old_value")
            tier = old if isinstance(old, dict) else (nv if isinstance(nv, dict) else {})
            cat = "stored_tier_removed" if old else ("field_refused" if q.get("field") else "proposal_refused")
            r["pricing_tiers"][cat] += 1
            detail = _detail_for(hooks, cid, "pricing_tiers", q.get("field"), code, str(tier.get("tier_label") or "") or None)
            _add_example(r["examples"], {"table": "pricing_tiers", "category": cat, "conference_id": cid,
                                         "title": rec.title_of(cid), "field": q.get("field") or "tier",
                                         "old": _clip(_tier_view(old)) if old else None,
                                         "new": None if old else _clip(_tier_view(tier) if tier.get("tier_label") else tier),
                                         "detail": detail})
        else:
            old = q.get("old_value")
            cat = "stored_session_removed" if old else "session_refused"
            r["course_sessions"][cat] += 1
            _add_example(r["examples"], {"table": "course_sessions", "category": cat, "conference_id": cid,
                                         "title": rec.title_of(cid), "field": "session",
                                         "old": _clip((old or {}).get("start_date") if isinstance(old, dict) else None),
                                         "new": None, "detail": _detail_for(hooks, cid, "course_sessions", None, code)})
    report["reasons"] = {code: {"conferences": dict(v["conferences"]), "pricing_tiers": dict(v["pricing_tiers"]),
                                "course_sessions": dict(v["course_sessions"]), "examples": v["examples"]}
                         for code, v in sorted(reasons.items(), key=lambda kv: str(kv[0]))}
    report["contract_stats"] = dict(sorted(stats.items(), key=lambda kv: -kv[1]))
    report["quarantine_copies"] = len(qrows)

    # ---- un-archive candidates (the reason is the quarantine copy of the archived flag)
    reason_of = {q["conference_id"]: q["reason_code"] for q in qrows if q["table_name"] == "conferences" and q.get("field") == "archived"}
    for u in unarchive:
        u["reason"] = reason_of.get(u["id"])
    report["unarchive_candidates"] = {"count": len(unarchive), "examples": unarchive[:EXAMPLES], "all": unarchive}

    # ---- tiers before -> after per event
    removed_ids: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    added: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    touched: set = set()
    for o in ops:
        if o["table"] != "pricing_tiers":
            continue
        if o["op"] == "delete":
            for t in o["removed"]:
                removed_ids[t.get("conference_id")].append(t)
                touched.add(t.get("conference_id"))
        elif o["op"] in ("insert", "upsert"):
            for t in o["rows"]:
                added[t.get("conference_id")].append(t)
                touched.add(t.get("conference_id"))
    # a deleted course session takes its tiers with it in the database (ON DELETE CASCADE); the recorder sees only the
    # session delete, so those tiers are counted as removed here (dry run 18 Dec: ATLS 502 looked doubled)
    gone_sessions = {str(r.get("id")) for o in ops if o["table"] == "course_sessions" and o["op"] == "delete"
                     for r in (o.get("removed") or []) if r.get("id") is not None}
    if gone_sessions:
        for cid, ts in baseline["tiers_by_conference"].items():
            seen_ids = {t.get("id") for t in removed_ids.get(cid, [])}
            for t in ts:
                if t.get("session_id") is not None and str(t["session_id"]) in gone_sessions and t.get("id") not in seen_ids:
                    removed_ids[cid].append(t)
                    touched.add(cid)
    tier_reason = {str(q["row_id"]): q["reason_code"] for q in qrows if q["table_name"] == "pricing_tiers" and q.get("old_value")}
    events = []
    before_touched = after_touched = 0
    base_tiers = baseline["tiers_by_conference"]
    for cid in sorted(touched, key=lambda x: (x is None, x)):
        before = list(base_tiers.get(cid, [])) if isinstance(cid, int) and cid > 0 else []
        gone = {t.get("id") for t in removed_ids.get(cid, [])}
        after = [t for t in before if t.get("id") not in gone] + added.get(cid, [])
        before_touched += len(before)
        after_touched += len(after)
        if sorted(map(_tier_key, before)) == sorted(map(_tier_key, after)):
            continue
        events.append({"conference_id": cid, "title": rec.title_of(cid), "before": [_tier_view(t) for t in before],
                       "after": [_tier_view(t) for t in after],
                       "removed_reasons": sorted({tier_reason.get(str(t.get("id")), "?") for t in removed_ids.get(cid, [])}),
                       "removed": [dict(_tier_view(t), reason=tier_reason.get(str(t.get("id")), "?"))
                                   for t in removed_ids.get(cid, [])]})
    # FW8: every removed or replaced stored price with its reason (JSON; the JSONL carries the quarantine copies too). A delete
    # without a copy is the same-prices / new-evidence swap of database.replace_pricing_tiers (nothing a reader sees changes)
    removed_prices = [dict(_tier_view(t), conference_id=cid, title=rec.title_of(cid), tier_id=t.get("id"),
                           reason=tier_reason.get(str(t.get("id")), "no_copy_same_prices_new_evidence"))
                      for cid, ts in sorted(removed_ids.items(), key=lambda kv: (kv[0] is None, kv[0])) for t in ts]
    stored = baseline["stored_tiers"]
    net_after = stored - sum(len(v) for k, v in removed_ids.items() if k in base_tiers) \
        + sum(len(v) for k, v in added.items() if k in base_tiers)
    report["tiers"] = {
        "stored_total": stored, "after_total": net_after,
        "touched_before": before_touched, "touched_after": after_touched,
        "removed_rows": sum(len(v) for v in removed_ids.values()), "added_rows": sum(len(v) for v in added.values()),
        "events_changed": len(events), "examples": events[:EXAMPLES], "all": events,
        "removed_prices": removed_prices,
    }
    # pricing dry run (18 Dec 2026): how many of the source's live events show a price now and would after this run
    after_sets = {e["conference_id"]: e["after"] for e in events}
    priced_before = {cid for cid, ts in base_tiers.items() if ts}
    priced_after = {cid for cid in set(base_tiers) | set(after_sets)
                    if (after_sets[cid] if cid in after_sets else base_tiers.get(cid))}
    report["tiers"].update({"live_events": len(baseline.get("ids") or []), "priced_events_before": len(priced_before),
                            "priced_events_after": len(priced_after)})

    # ---- FW8: stored tiers kept unconfirmed (flags, nothing removed: re-read next run)
    kept_unconfirmed = []
    for r_ in hooks.rejections:
        if r_["code"] != KEPT_UNCONFIRMED:
            continue
        d = _flag_detail(r_["detail"])
        kept_unconfirmed.append({"conference_id": r_["conference_id"], "title": rec.title_of(r_["conference_id"]),
                                 "stored": d.get("stored"), "new_not_written": d.get("new_not_written"),
                                 "conditions": d.get("conditions", []), "detail": r_["detail"],
                                 # FW10: the stored prices tonight's pages still show but the kept set dropped
                                 "still_on_page": d.get(STILL_ON_PAGE + "_labels") or ""})
    report["stored_tiers_kept_unconfirmed"] = {
        "conferences": len(kept_unconfirmed), "stored_tiers": sum(int(k["stored"] or 0) for k in kept_unconfirmed),
        "conditions": dict(Counter(c for k in kept_unconfirmed for c in k["conditions"]).most_common()),
        "examples": kept_unconfirmed[:EXAMPLES], "all": kept_unconfirmed,
    }

    # ---- course sessions
    sess_removed = sum(len(o["removed"]) for o in ops if o["table"] == "course_sessions" and o["op"] == "delete")
    sess_added = sum(len(o["rows"]) for o in ops if o["table"] == "course_sessions" and o["op"] in ("insert", "upsert"))
    report["sessions"] = {"removed_rows": sess_removed, "added_rows": sess_added}

    # ---- the 30 % flags
    live = baseline["live_events"]
    flags: List[str] = []
    t = report["tiers"]
    for label, lost, total in (("prices (all stored tiers of the source)", max(0, stored - net_after), stored),
                               ("prices (of the events the run touched)", max(0, before_touched - after_touched), before_touched)):
        if total and lost / total > LOSS_FLAG:
            flags.append(f"would lose {lost}/{total} = {lost / total:.0%} of {label}")
    refused_rows = {q.get("conference_id") for q in qrows if q["table_name"] == "conferences" and q.get("field") is None
                    and isinstance(q.get("conference_id"), int) and q["conference_id"] > 0}
    report["events"] = {"live_stored": live, "existing_rows_refused_whole": len(refused_rows),
                        "new_rows_refused": outcomes.get("rejected", 0)}
    if live and len(refused_rows) / live > LOSS_FLAG:
        flags.append(f"would refuse {len(refused_rows)}/{live} = {len(refused_rows) / live:.0%} of its live events")
    d_before = baseline["live_with_description"]
    report["descriptions"]["stored_with_description"] = d_before
    if d_before and desc["blanked"] / d_before > LOSS_FLAG:
        flags.append(f"would blank {desc['blanked']}/{d_before} = {desc['blanked'] / d_before:.0%} of its descriptions")
    rd = report["reads"]
    unreadable = rd["blocked"] + rd["failed"] + sum(report["degraded_reads"][k] for k in ("thin_page", "not_this_event", "challenge"))
    if rd["rows_read"] and unreadable / rd["rows_read"] > LOSS_FLAG:
        flags.append(f"{unreadable}/{rd['rows_read']} = {unreadable / rd['rows_read']:.0%} of the reads were blocked / failed / degraded "
                     f"(the stored rows were kept, but the source is mostly unreadable from here)")
    if report.get("status") not in ("success", "partial"):
        flags.append(f"run status {report.get('status')!r}: {report.get('error_details')}")
    report["flags"] = flags
    report["ops"] = ops
    report["quarantine"] = qrows


# ======================================================================================================================
# Rendering
# ======================================================================================================================
def _md_cell(v: Any, n: int = 90) -> str:
    s = str(_clip(v, n)) if not isinstance(v, str) else (v if len(v) <= n else v[:n] + "...")
    return s.replace("|", "\\|").replace("\n", " ")


def render_markdown(result: Dict[str, Any]) -> str:
    L: List[str] = []
    L.append(f"# Contract pre-flight {result['stamp']}")
    L.append("")
    L.append(f"Read-only trial of the real scraper path (data contract ON, `--recheck-all`) for source(s) "
             f"{', '.join(str(s['source_id']) for s in result['sources'])}. Contract version `{result.get('contract_version')}`. "
             f"**Nothing was written to production**: {result['write_guard']}")
    L.append("")
    pre = result.get("prerequisites") or {}
    L.append("## Prerequisites in production (read-only probes)")
    for k, v in pre.items():
        if not k.endswith("_error"):
            L.append(f"- {k}: {'OK' if v else '**MISSING**'}" + (f" ({pre.get(k + '_error')})" if pre.get(k + '_error') else ""))
    if result.get("assumed_migration_probes"):
        L.append("- The simulation ASSUMES migration 20261208000000 is applied (organiser_name, last_detail_*, detail_hash are "
                 "written as they will be at trial time); `--production-schema` shows today's schema instead.")
    if pre.get("data_quarantine_table") is False:
        L.append("- **data_quarantine is missing: a real contract run would fail closed (QuarantineUnavailable) and write nothing.** "
                 "The copies below come from the in-memory simulation.")
    L.append("")
    L.append("## Summary")
    L.append("")
    L.append("| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for s in result["sources"]:
        r = s.get("reads") or {}
        L.append(f"| {s['source_id']} {_md_cell(s.get('source_name'), 40)} | {s.get('status')} | {r.get('rows_read', '-')} | "
                 f"{r.get('unchanged', '-')} | {r.get('written', '-')} | {r.get('blocked', '-')} | {r.get('failed', '-')} | "
                 f"{r.get('deferred', '-')} | {r.get('rejected_new_rows', '-')} | {s.get('quarantine_copies', '-')} | "
                 f"{len(s.get('flags') or [])} |")
    L.append("")
    for s in result["sources"]:
        try:
            L += _render_source(s)
        except Exception as e:  # noqa: BLE001 - an incomplete source report never loses the whole group's report
            L += [f"## Source {s.get('source_id')} {s.get('source_name') or ''}", "",
                  f"**Report incomplete:** {s.get('error') or ''} (render: {type(e).__name__}: {e})", ""]
    return "\n".join(L) + "\n"


def _render_source(s: Dict[str, Any]) -> List[str]:
    L = [f"## Source {s['source_id']} {s.get('source_name') or ''}", ""]
    if s.get("error"):
        L += [f"**Pre-flight error:** {s['error']}", ""]
        if "reads" not in s:
            return L
    L.append(f"Status `{s.get('status')}` in {s.get('seconds')} s. {s.get('base_url') or ''}")
    if s.get("error_details"):
        L.append(f"Error details: {_md_cell(s['error_details'], 300)}")
    L.append("")
    if s.get("flags"):
        L.append("### FLAGS")
        L += [f"- **{f}**" for f in s["flags"]]
        L.append("")
    r = s["reads"]
    L.append("### Reads")
    L.append(f"rows read {r['rows_read']} (new rows {r['new_rows_read']}) / unchanged {r['unchanged']} / written {r['written']} / "
             f"blocked {r['blocked']} / failed {r['failed']} / new rows refused {r['rejected_new_rows']} / deferred {r['deferred']}"
             + (f" (pre-flight caps: {r['capped_by_preflight']})" if any(r['capped_by_preflight'].values()) else ""))
    d = s["degraded_reads"]
    L.append(f"Degraded own-page reads (stored row kept): thin_page {d['thin_page']}, not_this_event {d['not_this_event']}, "
             f"challenge {d['challenge']}. Outcome codes: {r['outcome_codes']}")
    L.append(f"Would-be writes: {s['would_write']}" + (f" (unsimulated CAS: {s['unsimulated_cas_ops']})" if s.get("unsimulated_cas_ops") else ""))
    L.append("")
    L.append("### Per field (conferences)")
    if s["fields"]:
        L.append("| field | set | changed | removed |")
        L.append("|---|---|---|---|")
        for f, c in s["fields"].items():
            L.append(f"| {f} | {c.get('set', 0)} | {c.get('changed', 0)} | {c.get('removed', 0)} |")
    else:
        L.append("no field would change")
    L.append("")
    L.append("### Per reason code (quarantine copies: values removed / changed / kept / refused)")
    if s["reasons"]:
        L.append("| reason | conferences | pricing_tiers | course_sessions |")
        L.append("|---|---|---|---|")
        for code, v in s["reasons"].items():
            L.append(f"| {code} | {v['conferences'] or ''} | {v['pricing_tiers'] or ''} | {v['course_sessions'] or ''} |")
        L.append("")
        for code, v in s["reasons"].items():
            L.append(f"**{code}** - examples (conference id, title, field, old -> new, evidence / detail)")
            for ex in v["examples"]:
                L.append(f"- [{ex.get('category')}] #{ex.get('conference_id')} {_md_cell(ex.get('title'), 50)} / {ex.get('field')}: "
                         f"{_md_cell(ex.get('old'))} -> {_md_cell(ex.get('new'))}"
                         + (f" (proposed {_md_cell(ex.get('proposed'))})" if ex.get("proposed") not in (None, ex.get("new")) else "")
                         + (f" | {_md_cell(ex.get('detail') or ex.get('evidence'), 140)}" if ex.get("detail") or ex.get("evidence") else ""))
            L.append("")
    else:
        L.append("no quarantine copy would be made")
        L.append("")
    t = s["tiers"]
    L.append("### Tiers")
    L.append(f"stored {t['stored_total']} -> after {t['after_total']} (events touched: {t['touched_before']} -> {t['touched_after']}); "
             f"rows removed {t['removed_rows']}, added {t['added_rows']}; events with a different price list: {t['events_changed']}")
    for e in t["examples"]:
        before = [x["label"] + " " + str(x["price"]) + " " + str(x["currency"]) for x in e["before"]]
        after = [x["label"] + " " + str(x["price"]) + " " + str(x["currency"]) for x in e["after"]]
        L.append(f"- #{e['conference_id']} {_md_cell(e['title'], 50)}: {len(e['before'])} -> {len(e['after'])} "
                 f"(removed because {e['removed_reasons']}) before {_md_cell(before, 160)} after {_md_cell(after, 160)}")
    L.append("")
    if t.get("removed_prices"):
        L.append(f"Every removed / replaced stored price ({len(t['removed_prices'])}; all of them in the .json, the copies in the .jsonl):")
        L += [f"- #{x['conference_id']} {_md_cell(x['title'], 50)}: {_md_cell(x['label'], 60)} {x['price']} {x['currency']} "
              f"- {x['reason']}" for x in t["removed_prices"][:50]]
        if len(t["removed_prices"]) > 50:
            L.append(f"- ... {len(t['removed_prices']) - 50} more in the .json")
        L.append("")
    ku = s.get("stored_tiers_kept_unconfirmed") or {}
    L.append(f"### Stored tiers kept unconfirmed (FW8: nothing removed, re-read next run): {ku.get('conferences', 0)} events, "
             f"{ku.get('stored_tiers', 0)} stored tiers")
    if ku.get("conferences"):
        L.append(f"Conditions: {ku['conditions']}")
        L += [f"- #{x['conference_id']} {_md_cell(x['title'], 50)}: {x['stored']} kept, {x['new_not_written']} new not written "
              f"({', '.join(x['conditions'])})"
              + (f"; still on the page: {_md_cell(x['still_on_page'], 200)}" if x.get("still_on_page") else "")
              for x in ku["examples"]]
    L.append("")
    sp = s["specialty_changes"]
    L.append(f"### Specialty from -> to ({sp['count']})")
    L += [f"- {p}: {n}" for p, n in sp["pairs"][:10]]
    L += [f"  - #{x['id']} {_md_cell(x['title'], 50)}: {x['from']} -> {x['to']}" for x in sp["examples"]]
    L.append("")
    o = s["organiser_name_set"]
    L.append(f"### organiser_name set ({o['count']})")
    L += [f"- #{x['id']} {_md_cell(x['title'], 50)}: {x['organiser_name']}" for x in o["examples"]]
    L.append("")
    u = s["unarchive_candidates"]
    L.append(f"### Un-archive candidates ({u['count']})")
    L += [f"- #{x['id']} {_md_cell(x['title'], 60)} ({_md_cell(x.get('reason'), 80)})" for x in u["examples"]]
    L.append("")
    dsc = s["descriptions"]
    L.append(f"### Descriptions: published {dsc['published']}, changed {dsc['changed']}, blanked {dsc['blanked']} "
             f"(stored with a description: {dsc.get('stored_with_description')})")
    ses = s["sessions"]
    L.append(f"### Course sessions: removed {ses['removed_rows']}, added {ses['added_rows']}; new events {s['new_rows']['count']}; "
             f"events refused whole {s['events']['existing_rows_refused_whole']} of {s['events']['live_stored']} live")
    L.append("")
    return L


def write_reports(result: Dict[str, Any], prefix: Path) -> Dict[str, str]:
    prefix.parent.mkdir(parents=True, exist_ok=True)
    md, js, jl = Path(f"{prefix}.md"), Path(f"{prefix}.json"), Path(f"{prefix}.jsonl")
    slim = copy.deepcopy(result)
    for s in slim["sources"]:
        s.pop("ops", None)
        s.pop("quarantine", None)
    js.write_text(json.dumps(slim, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    md.write_text(render_markdown(result), encoding="utf-8")
    with jl.open("w", encoding="utf-8") as fh:
        for s in result["sources"]:
            for o in s.get("ops") or []:
                fh.write(json.dumps({"source_id": s["source_id"], "kind": "write", **o}, default=str, ensure_ascii=False) + "\n")
            for q in s.get("quarantine") or []:
                fh.write(json.dumps({"source_id": s["source_id"], "kind": "quarantine", **q}, default=str, ensure_ascii=False) + "\n")
    return {"md": str(md), "json": str(js), "jsonl": str(jl)}


def console_summary(result: Dict[str, Any]) -> str:
    out = []
    for s in result["sources"]:
        r = s.get("reads") or {}
        out.append(f"source {s['source_id']} {s.get('source_name') or ''}: status={s.get('status')} "
                   f"read={r.get('rows_read')} unchanged={r.get('unchanged')} written={r.get('written')} blocked={r.get('blocked')} "
                   f"failed={r.get('failed')} deferred={r.get('deferred')} new_refused={r.get('rejected_new_rows')} "
                   f"quarantine_copies={s.get('quarantine_copies')} seconds={s.get('seconds')}")
        if s.get("error"):
            out.append(f"  ERROR: {s['error']}")
        if s.get("tiers"):
            t = s["tiers"]
            out.append(f"  tiers: stored {t['stored_total']} -> {t['after_total']} (events changed {t['events_changed']}); "
                       f"descriptions: {s['descriptions']['published']} published / {s['descriptions']['blanked']} blanked; "
                       f"un-archive {s['unarchive_candidates']['count']}; organiser_name {s['organiser_name_set']['count']}; "
                       f"specialty changes {s['specialty_changes']['count']}")
            ku = s.get("stored_tiers_kept_unconfirmed") or {}
            out.append(f"  stored tiers kept unconfirmed: {ku.get('conferences', 0)} events / {ku.get('stored_tiers', 0)} tiers "
                       f"{ku.get('conditions') or ''}")
            out.append(f"  would-be writes: {s['would_write']}")
            out.append(f"  reasons: { {k: v for k, v in (s.get('contract_stats') or {}).items()} }")
        for f in s.get("flags") or []:
            out.append(f"  FLAG: {f}")
    return "\n".join(out)


# ======================================================================================================================
# CLI
# ======================================================================================================================
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Read-only contract pre-flight: what would the data-contract trial write?")
    ap.add_argument("--sources", required=True, help="comma-separated source ids, e.g. 14,17,74")
    ap.add_argument("--out", help="report path prefix (default reports/accuracy/preflight_<stamp>; relative = repo root)")
    ap.add_argument("--max-rows-per-source", type=int, help="stop reading detail pages after N rows per source")
    ap.add_argument("--limit-seconds-per-source", type=float, help="stop reading detail pages after N seconds per source")
    ap.add_argument("--no-descriptions", action="store_true", help="do not mirror the nightly DESCRIPTION_AT_SCRAPE=1")
    ap.add_argument("--production-schema", action="store_true",
                    help="do NOT assume migration 20261208000000 is applied (default: assume it is, as at trial time; the "
                         "report still lists what production has today)")
    ap.add_argument("--no-brake", action="store_true",
                    help="dry run: the mass-change brake holds nothing, so every change the run would propose is shown "
                         "(nothing is written either way)")
    args = ap.parse_args(argv)
    try:
        ids = [int(x) for x in args.sources.split(",") if x.strip()]
    except ValueError:
        print("--sources must be a comma-separated list of integers", file=sys.stderr)
        return 2
    if not ids:
        print("--sources is empty", file=sys.stderr)
        return 2

    os.environ["DATA_CONTRACT_SOURCES"] = ",".join(str(i) for i in ids)         # the one switch, for this process only
    if not args.no_descriptions:
        os.environ.setdefault("DESCRIPTION_AT_SCRAPE", "1")                      # as the nightly workflow
        os.environ.setdefault("DESCRIPTION_SCRAPE_MAX_SECONDS", "300")
    patches = install_client_guard()                                              # BEFORE any scraper module is imported
    try:
        from config import validate_config
        validate_config()
        import data_contract
        data_contract.validate_switch()
        import database
        import scraper
        if args.no_brake:
            patches.set(database, "BRAKE_MIN_ROWS", 10 ** 9)   # nothing is ever "more than the limit": no change held
        rec_client = install_recording(database, patches)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        database.set_run_id(f"preflight-{stamp}")
        prereq = probe_prerequisites(rec_client.base, database)           # what production has TODAY (before the assumptions)
        assumed = [] if args.production_schema else assume_migration(database, patches)
        result: Dict[str, Any] = {
            "stamp": stamp, "contract_version": data_contract.CONTRACT_VERSION, "sources": [], "prerequisites": prereq,
            "write_guard": ("ReadOnlyClient (writes and rpc raise WriteBlocked) + httpx GET/HEAD-only transport guard "
                            f"(installed: {rec_client.base.transport_guarded}) + RecordingClient (writes recorded, never sent)."),
            "assumed_migration_probes": assumed,
            "env": {k: os.environ.get(k) for k in ("DATA_CONTRACT_SOURCES", "AI_CALLS_RECHECK", "DESCRIPTION_AT_SCRAPE")},
            "brake": "off (--no-brake)" if args.no_brake else "on",
        }
        for sid in ids:
            print(f"[preflight] source {sid} ...", flush=True)
            result["sources"].append(run_source(sid, rec_client, max_rows=args.max_rows_per_source,
                                                limit_seconds=args.limit_seconds_per_source,
                                                scraper=scraper, database=database, data_contract=data_contract))
        prefix = Path(args.out) if args.out else Path("reports/accuracy") / f"preflight_{stamp}"
        if not prefix.is_absolute():
            prefix = REPO / prefix
        for ext in (".md", ".json", ".jsonl"):
            if prefix.name.endswith(ext):
                prefix = prefix.with_name(prefix.name[:-len(ext)])
        paths = write_reports(result, prefix)
        print(console_summary(result))
        print("reports:", paths)
        return 0
    finally:
        patches.undo()


if __name__ == "__main__":
    sys.exit(main())
