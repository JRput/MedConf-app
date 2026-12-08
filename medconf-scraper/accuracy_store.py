"""The ONLY writer for the Brief F measurement tables (F5 / F6 / F9 data side).

Tables written here (service-only, RLS on, created by migration 20261208000000):

  field_checks(run_id, checked_at, conference_id, source_id, field, verdict, stored_value, page_value, detail, method)
  contradiction_runs(run_id, run_at, reason_code, source_id, count, row_ids int[])
  source_shape_runs(run_id, run_at, source_id, shells, details_parsed, details_failed, sessions_parsed,
                    header_signatures text[], fields_filled jsonb, stats jsonb, alarms text[])
  source_health(source_id, run_date, rag, payload jsonb, updated_at)          upsert on (source_id, run_date)

This module never touches conferences / pricing_tiers / course_sessions (or any other table) for writing; an attempt
to write a table that is not listed above raises ValueError. It also hosts the shared read helpers used by the four
CLIs (paged reads past the PostgREST 1000-row cap, missing-table detection).

Graceful degradation: when a table does not exist yet (migration not applied) every write is logged once and skipped
(`Store.skipped_tables` records it) and every read returns []. A dry run (`Store(dry_run=True)`) writes nothing at all
and only counts what it would have written (`Store.would_write`).
"""
from __future__ import annotations

import logging
import os
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

logger = logging.getLogger("accuracy_store")

MEASUREMENT_TABLES = ("field_checks", "contradiction_runs", "source_shape_runs", "source_health")
PAGE = 1000          # PostgREST row cap
BATCH = 500          # rows per insert call
VERDICTS = ("match", "mismatch", "unverifiable")
RAGS = ("red", "amber", "green", "grey")
MAX_TEXT = 300       # stored_value / page_value / detail are clipped (no page dumps in the table)
MAX_ROW_IDS = 2000   # contradiction_runs.row_ids cap (count keeps the true number)

_SCRAPER_DIR = Path(__file__).resolve().parent


# --------------------------------------------------------------------- connection helpers

def get_client():
    """Service-role client from the environment (same pattern as the other cron scripts)."""
    try:
        from dotenv import load_dotenv
        load_dotenv(_SCRAPER_DIR / ".env")
    except ImportError:  # pragma: no cover
        pass
    from supabase import create_client
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_run_id(prefix: str = "run") -> str:
    return f"{prefix}-{utcnow().strftime('%Y%m%dT%H%M%SZ')}"


def is_missing_schema(exc: BaseException) -> bool:
    """True when a Supabase/PostgREST error means a table or column does not exist (migration not applied)."""
    text = f"{getattr(exc, 'code', '')} {exc}"
    return any(m in text for m in (
        "PGRST205", "PGRST204", "42P01", "42703", "does not exist", "Could not find the table",
        "Could not find the '", "schema cache"))


def clip(v: Any, n: int = MAX_TEXT) -> Optional[str]:
    if v is None:
        return None
    s = str(v).replace("\x00", "").strip()
    return s[:n] if s else None


# --------------------------------------------------------------------- paged reads

def fetch_all(client, table: str, cols: str = "*", *, order: str = "id", filters: Sequence[tuple] = (),
              missing_ok: bool = True, max_rows: Optional[int] = None) -> list[dict]:
    """Read every row (paged by PAGE). `filters` = [(op, column, value)] with op in
    eq|neq|gt|gte|lt|lte|in|is. A missing table/column returns [] when missing_ok (logged), else raises."""
    rows: list[dict] = []
    start = 0
    while True:
        q = client.table(table).select(cols)
        for op, col, val in filters:
            if op == "in":
                q = q.in_(col, list(val))
            elif op == "is":
                q = q.is_(col, val)
            else:
                q = getattr(q, op)(col, val)
        if order:
            q = q.order(order)
        try:
            batch = q.range(start, start + PAGE - 1).execute().data or []
        except Exception as e:  # noqa: BLE001
            if missing_ok and is_missing_schema(e):
                logger.warning("read skipped: %s (%s) missing: %s", table, cols[:60], str(e)[:120])
                return []
            raise
        rows += batch
        if len(batch) < PAGE or (max_rows is not None and len(rows) >= max_rows):
            return rows if max_rows is None else rows[:max_rows]
        start += PAGE


# --------------------------------------------------------------------- the writer

class Store:
    """Insert/upsert helpers for the four measurement tables. One instance per CLI run."""

    def __init__(self, client=None, dry_run: bool = False, batch: int = BATCH):
        self.client = client
        self.dry_run = dry_run
        self.batch = batch
        self.written: Counter = Counter()        # table -> rows written
        self.would_write: Counter = Counter()    # table -> rows a dry run would write
        self.skipped_tables: set[str] = set()    # tables that do not exist yet

    # ---- low level
    def _guard(self, table: str) -> None:
        if table not in MEASUREMENT_TABLES:
            raise ValueError(f"accuracy_store may only write {MEASUREMENT_TABLES}, not {table!r}")

    def _write(self, table: str, rows: list[dict], *, upsert_on: Optional[str] = None) -> int:
        self._guard(table)
        if not rows:
            return 0
        if self.dry_run or self.client is None:
            self.would_write[table] += len(rows)
            return 0
        if table in self.skipped_tables:
            return 0
        n = 0
        for i in range(0, len(rows), self.batch):
            chunk = rows[i:i + self.batch]
            try:
                q = self.client.table(table)
                q = q.upsert(chunk, on_conflict=upsert_on) if upsert_on else q.insert(chunk)
                q.execute()
                n += len(chunk)
            except Exception as e:  # noqa: BLE001
                if is_missing_schema(e):
                    logger.warning("table %s does not exist yet (migration not applied): %d row(s) skipped",
                                   table, len(rows) - i)
                    self.skipped_tables.add(table)
                    break
                raise
        self.written[table] += n
        return n

    # ---- field_checks
    @staticmethod
    def field_check_row(run_id: str, conference_id: int, source_id: Optional[int], field: str, verdict: str,
                        stored_value: Any = None, page_value: Any = None, detail: Any = None,
                        method: Optional[str] = None, checked_at: Optional[datetime] = None) -> dict:
        if verdict not in VERDICTS:
            raise ValueError(f"bad verdict {verdict!r}")
        return {"run_id": run_id, "checked_at": (checked_at or utcnow()).isoformat(),
                "conference_id": conference_id, "source_id": source_id, "field": field, "verdict": verdict,
                "stored_value": clip(stored_value), "page_value": clip(page_value), "detail": clip(detail),
                "method": clip(method, 40)}

    def insert_field_checks(self, rows: Iterable[dict]) -> int:
        return self._write("field_checks", list(rows))

    # ---- contradiction_runs
    @staticmethod
    def contradiction_row(run_id: str, reason_code: str, source_id: Optional[int], count: int,
                          row_ids: Sequence[int] = (), run_at: Optional[datetime] = None) -> dict:
        ids = sorted({int(i) for i in row_ids})[:MAX_ROW_IDS]
        return {"run_id": run_id, "run_at": (run_at or utcnow()).isoformat(), "reason_code": reason_code,
                "source_id": source_id, "count": int(count), "row_ids": ids}

    def insert_contradiction_runs(self, rows: Iterable[dict]) -> int:
        return self._write("contradiction_runs", list(rows))

    # ---- source_shape_runs
    @staticmethod
    def shape_row(run_id: str, source_id: int, snapshot: dict, alarms: Sequence[str] = (),
                  run_at: Optional[datetime] = None) -> dict:
        return {"run_id": run_id, "run_at": (run_at or utcnow()).isoformat(), "source_id": int(source_id),
                "shells": int(snapshot.get("shells") or 0), "details_parsed": int(snapshot.get("details_parsed") or 0),
                "details_failed": int(snapshot.get("details_failed") or 0),
                "sessions_parsed": int(snapshot.get("sessions_parsed") or 0),
                "header_signatures": sorted(snapshot.get("header_signatures") or []),
                "fields_filled": dict(snapshot.get("fields_filled") or {}),
                "stats": dict(snapshot.get("stats") or {}), "alarms": list(alarms)}

    def insert_shape_run(self, row: dict) -> int:
        return self._write("source_shape_runs", [row])

    # ---- source_health
    @staticmethod
    def health_row(source_id: int, run_date: date, rag: str, payload: dict,
                   updated_at: Optional[datetime] = None) -> dict:
        if rag not in RAGS:
            raise ValueError(f"bad rag {rag!r}")
        return {"source_id": int(source_id), "run_date": run_date.isoformat(), "rag": rag, "payload": payload,
                "updated_at": (updated_at or utcnow()).isoformat()}

    def upsert_source_health(self, rows: Iterable[dict]) -> int:
        return self._write("source_health", list(rows), upsert_on="source_id,run_date")


# --------------------------------------------------------------------- shared readers (read-only)

def latest_contradiction_run(client, before_run_id: Optional[str] = None) -> tuple[Optional[str], list[dict]]:
    """(run_id, rows) of the most recent contradiction run (optionally the latest one that is not `before_run_id`).
    ([None, []]) when the table is missing or empty."""
    try:
        q = client.table("contradiction_runs").select("run_id,run_at").order("run_at", desc=True).limit(50)
        if before_run_id:
            q = q.neq("run_id", before_run_id)
        head = q.execute().data or []
    except Exception as e:  # noqa: BLE001
        if is_missing_schema(e):
            return None, []
        raise
    if not head:
        return None, []
    run_id = head[0]["run_id"]
    rows = fetch_all(client, "contradiction_runs", "*", filters=[("eq", "run_id", run_id)])
    return run_id, rows


def shape_history(client, source_id: int, n: int = 7, exclude_run_id: Optional[str] = None) -> list[dict]:
    """The last `n` source_shape_runs rows of a source, newest first ([] when the table is missing)."""
    try:
        q = (client.table("source_shape_runs").select("*").eq("source_id", source_id)
             .order("run_at", desc=True).limit(n + 1))
        rows = q.execute().data or []
    except Exception as e:  # noqa: BLE001
        if is_missing_schema(e):
            return []
        raise
    if exclude_run_id:
        rows = [r for r in rows if r.get("run_id") != exclude_run_id]
    return rows[:n]


def mismatch_row_ids(client, since: datetime, *, source_ids: Optional[Sequence[int]] = None) -> dict[int, list[int]]:
    """{source_id: [conference_id,...]} of rows with a `mismatch` verdict since `since` (for the freshness
    queue: a mismatch means the row is re-read next night). {} when the table is missing."""
    filters: list[tuple] = [("eq", "verdict", "mismatch"), ("gte", "checked_at", since.isoformat())]
    if source_ids:
        filters.append(("in", "source_id", list(source_ids)))
    out: dict[int, set] = {}
    for r in fetch_all(client, "field_checks", "conference_id,source_id", filters=filters):
        if r.get("conference_id") is not None:
            out.setdefault(r.get("source_id"), set()).add(r["conference_id"])
    return {k: sorted(v) for k, v in out.items()}
