"""Batch runner for the description rewrite (TICKET_DESCRIPTIONS owner update 2, round C, ticket C3).

One entry point, `run_batch(client, rows, ...)`, used by tools/description_trial.py, tools/rewrite_descriptions.py and the
remediator's capped nightly batch. It does, for a list of live conference rows:

  Phase 1  pages      stored text (description_store) is used when the row has one; the rest are read with
                      description_pages.get_event_page in a thread pool GROUPED BY HOST (one thread per host, at most
                      `workers` hosts at once, no browser). Rows whose read is fetch_failed / no_usable_text are then retried
                      with the browser, `browsers` lanes at once (env DESCRIPTION_BROWSERS, default 3, 1-4), each lane its own
                      PageBrowser and thread, rows grouped by host (one host = one browser at a time), browser-only (the plain
                      fetch that failed is not repeated; FV-H). With apply=True every read is saved with
                      description_store.save_page THE MOMENT IT IS FINAL (after the plain read when no retry follows, right after
                      each retry), so a stopped run keeps every page read so far and a re-run reuses the stored ok text; a dry
                      run never writes anything, not even event_page_text. A progress line is logged every 25 rows per phase.
  Phase 2  decide     description_rewrite.process_row on a pool of 5-8 workers behind ONE shared rate limiter (`rpm` AI calls per
                      minute across all threads), the nightly AI budget (`max_calls`, `max_minutes`) and a queue
                      (`queue_order`). Rows the budget did not reach are left untouched and reported as carried over.
                      Every write (description_backup.write_with_backup, mark_decided) happens in the MAIN thread.

Decision policy per row (identical to the scrape-time ticket C4)
  1. page: stored text when the row has one (a stored row whose last read failed but has an older good main_text still counts);
     else the page is read and saved.
  2. stored.desc_fingerprint == current fingerprint and desc_outcome not 'flagged:*' / 'queued:*' / 'left:*' -> 'remembered': skipped, zero AI.
  3. stored.desc_fingerprint set and != current fingerprint                             -> process_row(force=True)   ('page_changed').
  3b. desc_outcome 'left:<code>' (a failed attempt) follows description_store.retry_state, the rule shared with the scrape hook
     and the nightly fill: page changed -> 'page_changed' (force); same page, < 3 tries and the cooldown
     (DESCRIPTION_RETRY_COOLDOWN_HOURS, default 20) has passed -> 'retry' (force = whether the failed attempt was forced,
     'left:<code>:forced', FV-E2); same page inside the cooldown -> 'waiting' (zero AI); 3 tries at this page text ->
     'gave_up' (zero AI until the page changes or DESCRIPTION_GAVE_UP_DAYS, default 14, pass: then 'retry' with its attempts
     reset).
  4. desc_fingerprint NULL: 'flagged:*' / 'queued:*' -> force=True; otherwise process_row(force=False) (description_rewrite.assess shortcut: an
     OK text costs zero AI).
  5. After the decision: rewritten -> write_with_backup(new_quality='rewritten'); blank -> write_with_backup(new_text=None,
     new_quality='blanked'); then mark_decided(fingerprint=<current fp>, outcome=<action>) (desc_attempts reset to 0) - EXCEPT
     a failure (action 'left', or a blank that carries a failure code): description_store.record_failure ('left:<code>' at the
     current fingerprint, desc_attempts + 1, desc_decided_at now), transient or not. A compare-and-swap miss is
     'skipped_changed' and is not marked decided.
  5b. A rewrite that equals the stored text (whitespace-normalised) is not written (write_with_backup refuses old == new): it is
     reported 'unchanged_ok' / applied 'kept' and marked decided 'unchanged_ok' at the current fingerprint (FV-E2), so it is not
     retried every night.
  5c. Community rows (source 1000) and every row of a safe-fetch run (REMEDIATOR_SAFE_FETCH=1) use their STORED text only: with
     none they are reported action 'skipped' (reason 'community_stored_only' / 'safe_fetch_stored_only') and nothing is fetched
     (a user-submitted URL is never read by httpx or a headless browser).
  6. In-run memo: rows with the same (fingerprint, conference_name) reuse the first rewritten text without a second AI call.

read_only=True (full-run read phase, ticket E4): phase 1 only. The same stored-text reuse, host-grouped httpx reads and parallel browser
retry as above (and, with apply=True, the same save_page), then every row is reported as action 'read' (page_outcome / page_detail /
code from the page result, applied 'stored' | 'reused' | 'dry_run' | 'skipped' | 'carried'); NO AI model is built or called, no
description is decided or written, nothing is marked decided.

Level 2 decisions (recorded 2026-12-06): default 30 AI calls / minute and 6 workers (clamped 5-8); a stored refused / no_usable_text
read younger than STORED_FAILURE_DAYS (7) is not read again; rows coded blanked_wrong_info are never processed.
"""
from __future__ import annotations

import inspect
import logging
import os
import threading
import time
from collections import Counter, defaultdict, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Deque, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlparse

import description_store as store_mod

logger = logging.getLogger(__name__)

DEFAULT_RPM = 30
DEFAULT_WORKERS = 6
MIN_WORKERS, MAX_WORKERS = 5, 8
NEW_EVENT_DAYS = 3
STORED_FAILURE_DAYS = 7
TRANSIENT_CODES = ("timeout", "empty_answer", "rate_limited", "llm_error", "fetch_failed")
BROWSER_RETRY_OUTCOMES = ("fetch_failed", "no_usable_text")
EXCLUDED_QUALITY = ("blanked_wrong_info",)
FORCE_PREFIXES = ("flagged:", "queued:")
NOT_DUE_DECISIONS = ("remembered", "waiting", "gave_up")     # zero AI, nothing written
COMMUNITY_SOURCE_ID = 1000
DEFAULT_BROWSERS = 3
MIN_BROWSERS, MAX_BROWSERS = 1, 4
PROGRESS_EVERY = 25


# ---------------------------------------------------------------- settings

def _env_num(name: str, cast=int) -> Optional[float]:
    v = os.environ.get(name, "").strip()
    if not v:
        return None
    try:
        return cast(v)
    except ValueError:
        return None


def clamp_workers(n: Optional[int]) -> int:
    return max(MIN_WORKERS, min(MAX_WORKERS, int(n if n is not None else DEFAULT_WORKERS)))


def resolve_browsers(n: Optional[int] = None) -> int:
    """How many browsers retry pages at once (env DESCRIPTION_BROWSERS, default 3, clamped 1-4)."""
    v = n if n is not None else _env_num("DESCRIPTION_BROWSERS")
    return max(MIN_BROWSERS, min(MAX_BROWSERS, int(v if v is not None else DEFAULT_BROWSERS)))


def resolve_rpm(rpm: Optional[int] = None) -> int:
    return max(1, int(rpm if rpm is not None else (_env_num("DESCRIPTION_RPM") or DEFAULT_RPM)))


def resolve_max_calls(v: Optional[int] = None) -> Optional[int]:
    return v if v is not None else _env_num("DESCRIPTION_MAX_CALLS")


def resolve_max_minutes(v: Optional[float] = None) -> Optional[float]:
    return v if v is not None else _env_num("DESCRIPTION_MAX_MINUTES", float)


# ---------------------------------------------------------------- rate limiter

class RateLimiter:
    """Sliding-window limiter shared by every thread: at most `rpm` acquisitions in any `window_s` seconds."""

    def __init__(self, rpm: int, window_s: float = 60.0, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.rpm = max(1, int(rpm))
        self.window = float(window_s)
        self._clock, self._sleep = clock, sleep
        self._lock = threading.Lock()
        self._stamps: Deque[float] = deque()
        self._not_before = 0.0

    def acquire(self) -> float:
        """Block until a slot is free; returns the seconds waited."""
        t_in = self._clock()
        while True:
            with self._lock:
                now = self._clock()
                while self._stamps and now - self._stamps[0] >= self.window:
                    self._stamps.popleft()
                wait_s = 0.0
                if now < self._not_before:
                    wait_s = self._not_before - now
                elif len(self._stamps) >= self.rpm:
                    wait_s = self.window - (now - self._stamps[0])
                if wait_s <= 0:
                    self._stamps.append(now)
                    return now - t_in
            self._sleep(min(max(wait_s, 0.001), 1.0))

    def penalise(self, seconds: float) -> None:
        """A 429 came back: nobody may start a call for `seconds`."""
        with self._lock:
            self._not_before = max(self._not_before, self._clock() + seconds)


class _Counter:
    def __init__(self):
        self._lock = threading.Lock()
        self.calls = 0

    def add(self, n: int = 1) -> int:
        with self._lock:
            self.calls += n
            return self.calls


class _Hooks:
    """The shared limiter wired into description_rewrite.make_llm (FV-B M4): `before_request` takes one limiter slot and
    counts one call for the budget per HTTP ATTEMPT (first try, 429 retry, next model), `on_rate_limited` penalises the
    limiter on the first 429 of a row call. The row being served is tracked per thread (make_llm calls the hooks on the
    calling thread)."""

    def __init__(self, limiter: RateLimiter, counter: _Counter):
        self.limiter, self.counter = limiter, counter
        self.local = threading.local()

    def before_request(self) -> None:
        waited = self.limiter.acquire()
        self.counter.add()
        rl = getattr(self.local, "row", None)
        if rl is not None:
            rl.wait_seconds += waited

    def on_rate_limited(self) -> None:
        rl = getattr(self.local, "row", None)
        if rl is None or not rl.rate_limited:
            self.limiter.penalise(10.0)
        if rl is not None:
            rl.rate_limited = True


class _RowLLM:
    """The llm handed to process_row for ONE row. Injected llm (tests): waits for the shared limiter once per call and counts
    the call for the budget. Production llm (`hooks` given: make_llm built with the limiter hooks): the hooks take the slots
    per HTTP attempt, so this wrapper only times the AI part (excluding the waits)."""

    def __init__(self, llm, limiter: RateLimiter, counter: _Counter, hooks: Optional[_Hooks] = None):
        self._llm, self._limiter, self._counter, self._hooks = llm, limiter, counter, hooks
        self.ai_seconds = 0.0
        self.wait_seconds = 0.0
        self.rate_limited = False

    def __call__(self, prompt: str):
        if self._hooks is None:
            self.wait_seconds += self._limiter.acquire()
            self._counter.add()
            t = time.time()
            try:
                reply = self._llm(prompt)
            finally:
                self.ai_seconds += time.time() - t
            if getattr(reply, "error", None) == "rate_limited":
                self._limiter.penalise(10.0)
            return reply
        self._hooks.local.row = self
        self.rate_limited = False
        w0, t = self.wait_seconds, time.time()
        try:
            return self._llm(prompt)
        finally:
            self.ai_seconds += max(0.0, time.time() - t - (self.wait_seconds - w0))
            self._hooks.local.row = None


def _build_llm(DR, hooks: _Hooks):
    """make_llm wired to the shared limiter (one slot per HTTP attempt). Falls back to a plain make_llm (and per-call slots)
    when the installed description_rewrite does not take the hook arguments."""
    try:
        return DR.make_llm(before_request=hooks.before_request, on_rate_limited=hooks.on_rate_limited), True
    except TypeError:
        return DR.make_llm(), False


# ---------------------------------------------------------------- report

@dataclass
class RowReport:
    id: int
    title: str = ""
    source: Optional[str] = None
    url: Optional[str] = None
    page_outcome: Optional[str] = None
    page_detail: Optional[str] = None
    page_how: Optional[str] = None
    stored_text: bool = False          # the stored text was used (no page read this run)
    decision: str = ""                 # remembered | waiting | gave_up | retry | page_changed | flagged | forced | check | memo | carried
    action: str = ""                   # rewritten | unchanged_ok | blank | left | remembered | carried
    reason: str = ""
    code: Optional[str] = None
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0
    page_seconds: float = 0.0
    browser_seconds: float = 0.0       # of page_seconds, the browser retry (FV-H)
    ai_seconds: float = 0.0
    wait_seconds: float = 0.0
    applied: str = ""                  # written | nulled | kept | skipped_changed | dry_run | carried | remembered | error
    old_text: Optional[str] = None
    new_text: Optional[str] = None
    model: Optional[str] = None
    host: str = ""
    issues: List[Any] = field(default_factory=list)

    @property
    def tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class BatchReport:
    run_id: str = ""
    apply: bool = False
    workers: int = DEFAULT_WORKERS
    rpm: int = DEFAULT_RPM
    browsers: int = 1                  # browsers that retried pages at once (FV-H)
    max_calls: Optional[int] = None
    max_minutes: Optional[float] = None
    rows: List[RowReport] = field(default_factory=list)
    totals: Dict[str, Any] = field(default_factory=dict)
    unreadable: List[int] = field(default_factory=list)     # L2: rows whose stored decision could not be read: skipped this run

    def finalise(self, wall: float, phase1: float, phase2: float, budget_stop: Optional[str]) -> None:
        r = self.rows
        self.totals = {
            "rows": len(r),
            "actions": dict(Counter(x.action for x in r)),
            "codes": dict(Counter(x.code for x in r if x.code)),
            "applied": dict(Counter(x.applied for x in r)),
            "calls": sum(x.calls for x in r),
            "prompt_tokens": sum(x.prompt_tokens for x in r),
            "completion_tokens": sum(x.completion_tokens for x in r),
            "tokens": sum(x.tokens for x in r),
            "wall_seconds": round(wall, 1),
            "phase1_seconds": round(phase1, 1),
            "phase2_seconds": round(phase2, 1),
            "page_seconds": round(sum(x.page_seconds for x in r), 1),
            "ai_seconds": round(sum(x.ai_seconds for x in r), 1),
            "remembered": sum(1 for x in r if x.action == "remembered"),
            "waiting_for_cooldown": sum(1 for x in r if x.decision == "waiting"),
            "gave_up": sum(1 for x in r if x.decision == "gave_up"),
            "carried_over": sum(1 for x in r if x.action == "carried"),
            "stored_text_rows": sum(1 for x in r if x.stored_text),
            "pages_read": sum(1 for x in r if not x.stored_text and x.page_outcome is not None and x.action != "carried"),
            "budget_stop": budget_stop,
            "store_unreadable": len(self.unreadable),
        }

    def as_dict(self) -> Dict[str, Any]:
        return {"run_id": self.run_id, "apply": self.apply, "workers": self.workers, "rpm": self.rpm,
                "browsers": self.browsers, "max_calls": self.max_calls, "max_minutes": self.max_minutes, "totals": self.totals,
                "rows": [{**asdict(x), "tokens": x.tokens} for x in self.rows]}


# ---------------------------------------------------------------- queue

def _ts(v) -> Optional[datetime]:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _date(v) -> Optional[date]:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def _flagged(sp) -> bool:
    """desc_outcome 'flagged:*' (fact check) or 'queued:*' (scrape time): due for a forced rewrite regardless of the fingerprint."""
    return bool(sp is not None and (sp.desc_outcome or "").startswith(FORCE_PREFIXES))


def _never_decided(sp) -> bool:
    return sp is None or sp.desc_fingerprint is None


def queue_order(rows: Iterable[dict], stored: Dict[int, Any], today: Optional[date] = None,
                now: Optional[datetime] = None) -> List[dict]:
    """Flagged or never-decided rows of events created in the last 3 days first; then future events by start_date (soonest
    first); then past events (most recent first) and undated ones. Ties by id."""
    now = now or datetime.now(timezone.utc)
    today = today or now.date()
    cutoff = now - timedelta(days=NEW_EVENT_DAYS)
    far = date.max

    def key(r: dict):
        sp = stored.get(r["id"])
        sd = _date(r.get("start_date"))
        created = _ts(r.get("created_at"))
        if (_flagged(sp) or _never_decided(sp)) and created is not None and created >= cutoff:
            return (0, (sd or far).toordinal(), r["id"])
        if sd is not None and sd >= today:
            return (1, sd.toordinal(), r["id"])
        if sd is not None:
            return (2, -sd.toordinal(), r["id"])
        return (3, 0, r["id"])

    return sorted(rows, key=key)


# ---------------------------------------------------------------- helpers

def host_of(row: dict) -> str:
    u = row.get("source_url") or row.get("booking_url") or row.get("organiser_url") or ""
    h = (urlparse(u).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def _no_browser(_url: str):
    """Phase-1 renderer: never launches the browser (rows needing it are retried with the browsers afterwards)."""
    return None


def decide(sp, cur_fp: Optional[str], forced: bool = False, now: Optional[datetime] = None) -> Tuple[str, bool]:
    """(decision, force) by the policy steps 2-4."""
    if forced:
        return "forced", True
    if _flagged(sp):
        return "flagged", True
    state = store_mod.retry_state(sp, cur_fp, now)
    if state == store_mod.DUE_CHANGED:
        return "page_changed", True
    if state in (store_mod.DUE_LEGACY, store_mod.DUE_COOLDOWN, store_mod.DUE_REVIVED):
        return "retry", store_mod.was_forced(sp)         # a failed forced attempt is retried forced (FV-E2)
    if state == store_mod.WAITING:
        return "waiting", False
    if state == store_mod.GAVE_UP:
        return "gave_up", False
    if sp is not None and sp.desc_fingerprint and cur_fp:
        if sp.desc_fingerprint == cur_fp:
            return "remembered", False
        return "page_changed", True
    return "check", False


@dataclass
class _Item:
    row: dict
    src: dict
    sp: Any = None
    page: Any = None
    stored_text: bool = False
    page_seconds: float = 0.0
    browser_seconds: float = 0.0
    settled: bool = False              # the read is final and (apply=True) already saved
    cur_fp: Optional[str] = None
    decision: str = "check"
    force: bool = False
    need_ai: bool = False
    prices: Optional[List[float]] = None
    host: str = ""
    read: bool = False                 # the page was fetched this run (so it is to be saved)
    saved: bool = False                # the page read was stored (apply=True: description_store.save_page returned a result)
    skip_reason: Optional[str] = None  # community / safe-fetch row without stored text: never fetched


def _stored_only_reason(row: dict) -> Optional[str]:
    """Why this row's page must never be fetched (a user-submitted community URL, or a safe-fetch run), else None."""
    if row.get("source_id") == COMMUNITY_SOURCE_ID:
        return "community_stored_only"
    try:
        import safe_fetch
        if safe_fetch.enabled():
            return "safe_fetch_stored_only"
    except Exception:  # noqa: BLE001 - cannot tell: be safe
        return "safe_fetch_stored_only"
    return None


FAILED_READ_OUTCOMES = ("refused", "no_usable_text", "fetch_failed")


def _failed_read(sp) -> bool:
    """The stored page read of this row failed (a refusal, no usable text, a failed fetch): a run with reread_failed reads it again."""
    return sp is not None and sp.outcome in FAILED_READ_OUTCOMES


def _fresh_failure(sp, now: datetime) -> bool:
    if sp is None or sp.main_text or sp.outcome not in ("refused", "no_usable_text"):
        return False
    t = _ts(sp.fetched_at)
    return t is not None and now - t < timedelta(days=STORED_FAILURE_DAYS)


def _accepts(fn: Callable, name: str) -> bool:
    try:
        ps = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    return name in ps or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in ps.values())


class _Progress:
    """One log line every PROGRESS_EVERY rows (and at the end): rows done / total, ok / failed, elapsed. Thread-safe."""

    def __init__(self, label: str, total: int, every: int = PROGRESS_EVERY):
        self.label, self.total, self.every = label, total, every
        self.done = self.ok = self.failed = 0
        self.t0 = time.time()
        self._lock = threading.Lock()

    def tick(self, ok: bool) -> None:
        with self._lock:
            self.done += 1
            self.ok += 1 if ok else 0
            self.failed += 0 if ok else 1
            line = self.done % self.every == 0 or self.done == self.total
            msg = (f"description batch {self.label}: {self.done} / {self.total} rows done, {self.ok} ok, {self.failed} failed, "
                   f"{time.time() - self.t0:.0f} s elapsed")
        if line:
            logger.info(msg)


# ---------------------------------------------------------------- the runner

def load_stored_strict(store, client, ids) -> Tuple[Dict[int, Any], set]:
    """(stored, unread_ids): the stored page / decision rows read chunk by chunk with `store.load_strict` (a database error RAISES
    there). The ids of a chunk that could not be read come back in `unread_ids` and are NOT in `stored`: the caller must skip
    those rows (an unreadable decision is not 'never decided'; no AI call, no write)."""
    ids = list(dict.fromkeys(int(i) for i in ids))
    stored: Dict[int, Any] = {}
    unread: set = set()
    step = int(getattr(store, "CHUNK", 200) or 200)
    for i in range(0, len(ids), step):
        chunk = ids[i:i + step]
        try:
            stored.update(store.load_strict(client, chunk))
        except Exception as e:  # noqa: BLE001
            logger.warning("description batch: stored rows of %d ids could not be read: %s", len(chunk), type(e).__name__)
            unread.update(chunk)
    return stored, unread


def run_batch(client, rows: Iterable[dict], *, sources: Dict[Any, dict], apply: bool, run_id: str,
              workers: Optional[int] = DEFAULT_WORKERS, rpm: Optional[int] = None,
              max_calls: Optional[int] = None, max_minutes: Optional[float] = None, llm=None, browser=None,
              browsers: Optional[int] = None, browser_factory: Optional[Callable[[], Any]] = None,
              prices_by_conf: Optional[Dict[int, List[float]]] = None, force_ids: Iterable[int] = (),
              page_getter: Optional[Callable] = None, process: Optional[Callable] = None,
              writer: Optional[Callable] = None, store=None, today: Optional[date] = None,
              now: Optional[datetime] = None, limiter: Optional[RateLimiter] = None,
              read_only: bool = False, reread_failed: bool = False) -> BatchReport:
    """Process `rows` (live conference dicts). See the module docstring. Never raises for one bad row.
    `read_only=True`: phase 1 (the page reads) only; no AI model is built or called and nothing is decided.
    `reread_failed=True` (full run, FV-G): a row whose stored page read failed (refused / no_usable_text / fetch_failed) is read
    again even inside the recent-failure window, so a page-read fix reaches it; stored ok text is still reused and a row that is
    never fetched (community / safe-fetch) keeps what is stored.
    Browser retry (FV-H): `browser` = one shared renderer (one lane); otherwise `browsers` lanes (env DESCRIPTION_BROWSERS, default 3,
    1-4), each with its own browser from `browser_factory` (default: a fresh description_pages.PageBrowser), rows grouped by host so one
    host is read by one browser at a time. Every read is saved the moment it is final (apply=True), so a stopped run keeps its reads."""
    import description_rewrite as DR
    if store is None:
        import description_store as store
    if page_getter is None:
        from description_pages import get_event_page as page_getter
    process = process or DR.process_row
    if writer is None:
        from description_backup import write_with_backup as writer
    workers = clamp_workers(workers)
    rpm = resolve_rpm(rpm)
    max_calls = resolve_max_calls(max_calls)
    max_minutes = resolve_max_minutes(max_minutes)
    limiter = limiter or RateLimiter(rpm)
    counter = _Counter()
    prices_by_conf = prices_by_conf or {}
    force_ids = {int(i) for i in force_ids}
    now = now or datetime.now(timezone.utc)
    t0 = time.time()
    deadline = t0 + max_minutes * 60 if max_minutes is not None else None
    lanes = 1 if browser is not None else resolve_browsers(browsers)
    report = BatchReport(run_id=run_id, apply=apply, workers=workers, rpm=rpm, browsers=lanes, max_calls=max_calls, max_minutes=max_minutes)

    def time_up() -> bool:
        return deadline is not None and time.time() >= deadline

    rows = [r for r in rows if r.get("description_quality") not in EXCLUDED_QUALITY]
    stored, unread = load_stored_strict(store, client, [r["id"] for r in rows])
    if unread:       # L2: a row whose stored decision cannot be read is NOT treated as never decided: skipped this run
        logger.warning("description batch: stored decisions of %d row(s) could not be read; skipped this run", len(unread))
        report.unreadable = sorted(unread)
        rows = [r for r in rows if r["id"] not in unread]
    ordered = queue_order(rows, stored, today=today, now=now)

    items: List[_Item] = []
    for r in ordered:
        sid = r.get("source_id")
        src = sources.get(sid) or {"id": sid}
        sp = stored.get(r["id"])
        row = {**r, "_society": src.get("society")} if src.get("society") else dict(r)
        items.append(_Item(row=row, src=src, sp=sp, prices=prices_by_conf.get(r["id"]), host=host_of(r)))

    # ---- phase 1: pages
    p1 = time.time()
    to_read: List[_Item] = []
    for it in items:
        sp = it.sp
        again = reread_failed and _failed_read(sp) and not _stored_only_reason(it.row)
        pr = None if again else store.as_page_result(sp)
        if pr is not None:
            it.page, it.stored_text = pr, True
            it.cur_fp = sp.fingerprint or _fingerprint(store, sp.main_text)
        elif _fresh_failure(sp, now) and not again:
            from description_pages import PageResult
            it.page = PageResult(sp.outcome, None, sp.url, f"stored:{sp.how}", sp.detail)
            it.stored_text = True
        elif _stored_only_reason(it.row):
            it.skip_reason = _stored_only_reason(it.row)       # never fetched: reported as skipped
        else:
            to_read.append(it)

    by_host: Dict[str, List[_Item]] = defaultdict(list)
    for it in to_read:
        by_host[it.host].append(it)

    save_lock = threading.Lock()

    def settle(it: _Item) -> None:
        """The read of `it` is final: save it now (apply=True) so a stopped run keeps it, and fix the fingerprint the decision uses.
        Called from the host / browser threads; the store is written under one lock."""
        if it.settled or it.page is None:
            return
        pg = it.page
        with save_lock:
            if it.settled:
                return
            it.settled = True
            if apply:
                try:
                    res = store.save_page(client, it.row["id"], pg, previous=it.sp)
                except Exception as e:  # noqa: BLE001 - one failed save never stops the run; the row is read again next time
                    logger.warning(f"description batch: row {it.row['id']} page not saved: {type(e).__name__}: {e}")
                    res = None
                if res is not None:
                    it.saved = True
                    it.sp = res.stored
                    it.cur_fp = res.stored.fingerprint if pg.outcome == "ok" else (it.sp.fingerprint if it.sp else None)
                    return
            it.cur_fp = _fingerprint(store, pg.text) if pg.outcome == "ok" and pg.text else (
                it.sp.fingerprint if it.sp is not None else None)

    read_progress = _Progress("page read", len(to_read))

    def read_host(group: List[_Item]) -> None:
        for it in group:
            if time_up():
                return
            t = time.time()
            it.page = page_getter(it.row, source=it.src, browser=_no_browser)
            it.page_seconds = time.time() - t
            it.read = True
            if it.page.outcome not in BROWSER_RETRY_OUTCOMES:
                settle(it)                                # final: no browser retry will follow
            read_progress.tick(it.page.outcome == "ok")

    if by_host:
        with ThreadPoolExecutor(max_workers=max(1, min(workers, len(by_host))), thread_name_prefix="desc-host") as ex:
            list(ex.map(read_host, by_host.values()))

    # browser retry: rows whose plain read failed, `lanes` browsers at once, rows grouped by host (one host = one browser at a time).
    # The plain fetch already failed, so the retry is browser-only (http_first=False) when the page getter supports it.
    retry_items = [it for it in to_read if it.page is not None and it.page.outcome in BROWSER_RETRY_OUTCOMES]
    if retry_items and not time_up():
        groups: Dict[str, List[_Item]] = defaultdict(list)
        for it in retry_items:
            groups[it.host].append(it)
        queue: Deque[List[_Item]] = deque(sorted(groups.values(), key=len, reverse=True))     # longest host first: even lanes
        qlock = threading.Lock()
        n_lanes = 1 if browser is not None else max(1, min(lanes, len(queue)))
        browser_only = _accepts(page_getter, "http_first")
        retry_progress = _Progress("browser retry", len(retry_items))

        def make_browser():
            if browser is not None:
                return browser, False
            if browser_factory is not None:
                return browser_factory(), True
            from description_pages import PageBrowser
            return PageBrowser(), True

        def retry_one(it: _Item, br) -> None:
            t = time.time()
            kw = {"http_first": False} if browser_only else {}
            try:
                it.page = page_getter(it.row, source=it.src, browser=br, **kw)
            except Exception as e:  # noqa: BLE001 - keep the first read
                logger.warning(f"description batch: browser retry of row {it.row['id']} failed: {type(e).__name__}: {e}")
            spent = time.time() - t
            it.page_seconds += spent
            it.browser_seconds += spent
            settle(it)
            retry_progress.tick(it.page.outcome == "ok")

        def lane() -> None:
            try:
                br, owned = make_browser()
            except Exception as e:  # noqa: BLE001
                logger.warning(f"description batch: browser unavailable ({type(e).__name__}); no retries from this lane")
                return
            try:
                while True:
                    with qlock:
                        grp = queue.popleft() if queue else None
                    if grp is None:
                        return
                    for it in grp:
                        if time_up():
                            return
                        retry_one(it, br)
            except Exception as e:  # noqa: BLE001
                logger.warning(f"description batch: a browser lane stopped: {type(e).__name__}: {e}")
            finally:
                if owned and hasattr(br, "close"):
                    try:
                        br.close()
                    except Exception:  # noqa: BLE001
                        pass

        with ThreadPoolExecutor(max_workers=n_lanes, thread_name_prefix="desc-browser") as ex:
            for f in [ex.submit(lane) for _ in range(n_lanes)]:
                f.result()

    for it in to_read:                                    # rows not yet final (no retry ran / the budget ended): save the first read
        settle(it)
    phase1 = time.time() - p1

    if read_only:
        stop = "minutes" if (time_up() and any(i.page is None and not i.skip_reason for i in items)) else None
        report.rows = [_read_only_row(i, apply, DR) for i in items]
        report.finalise(time.time() - t0, phase1, 0.0, stop)
        return report

    # ---- phase 2: decide + write
    p2 = time.time()
    for it in items:
        if it.page is None or it.skip_reason:
            continue
        it.decision, it.force = decide(it.sp, it.cur_fp, it.row["id"] in force_ids, now)
        text = (it.page.text or "") if it.page.outcome == "ok" else ""
        if it.page.outcome == "ok" and text.strip() and it.decision not in NOT_DUE_DECISIONS:
            it.need_ai = it.force or DR.assess(it.row, text[:DR.MAX_SOURCE_CHARS], it.prices) is not None

    hooks = _Hooks(limiter, counter)
    shared_slots = False                   # True once llm was built with the limiter hooks (slots per HTTP attempt)
    if llm is None and any(i.need_ai for i in items):
        llm, shared_slots = _build_llm(DR, hooks)

    def row_llm() -> _RowLLM:
        return _RowLLM(llm, limiter, counter, hooks if shared_slots else None)

    budget_stop: Optional[str] = None
    pending: Deque[_Item] = deque(items)
    inflight: Dict[Any, Tuple[_Item, _RowLLM]] = {}
    seen_keys: Dict[Tuple[str, str], _Item] = {}
    memo: Dict[Tuple[str, str], Any] = {}
    dups: List[Tuple[Tuple[str, str], _Item]] = []

    def report_row(it: _Item) -> RowReport:
        pg = it.page
        return RowReport(
            id=it.row["id"], title=it.row.get("conference_name") or "", source=it.src.get("society") or it.src.get("source_name"),
            url=getattr(pg, "url", None), page_outcome=getattr(pg, "outcome", None), page_detail=getattr(pg, "detail", None),
            page_how=getattr(pg, "how", None), stored_text=it.stored_text, decision=it.decision, page_seconds=round(it.page_seconds, 2),
            browser_seconds=round(it.browser_seconds, 2),
            old_text=it.row.get("description"), host=it.host)

    def carry(it: _Item) -> None:
        rr = report_row(it) if it.page is not None else RowReport(id=it.row["id"], title=it.row.get("conference_name") or "",
                                                                  source=it.src.get("society"), host=it.host, old_text=it.row.get("description"))
        rr.decision, rr.action, rr.reason, rr.applied = "carried", "carried", "carried_to_next_run", "carried"
        report.rows.append(rr)

    def finish(it: _Item, res, rl: Optional[_RowLLM]) -> None:
        rr = report_row(it)
        rr.action, rr.reason, rr.code = res.action, res.reason, res.code
        rr.calls, rr.prompt_tokens, rr.completion_tokens = res.calls, res.prompt_tokens, res.completion_tokens
        rr.seconds = round(res.seconds, 2)
        rr.new_text = res.new_text if res.action == "rewritten" else None
        rr.model = res.model
        rr.issues = [a.get("issues") for a in (res.checks or {}).get("attempts", []) if a.get("issues")]
        if rl is not None:
            rr.ai_seconds, rr.wait_seconds = round(rl.ai_seconds, 2), round(rl.wait_seconds, 2)
        if getattr(res.page, "url", None):
            rr.url = res.page.url
        rr.applied = _apply(it, res, rr)
        report.rows.append(rr)

    def _apply(it: _Item, res, rr: RowReport) -> str:
        cid = it.row["id"]
        old = it.row.get("description")
        if res.action == "rewritten" and store_mod.same_text(old, res.new_text):
            # the AI returned the stored text: nothing to write (the writer refuses old == new); decided, not skipped_changed
            rr.action, rr.reason, rr.new_text = "unchanged_ok", "same_text_as_stored", None
            if apply:
                try:
                    _mark(it, rr)
                except Exception as e:  # noqa: BLE001
                    logger.warning(f"description batch: row {cid} not marked: {type(e).__name__}: {e}")
                    return "error"
            return "kept"
        writes = res.action in ("rewritten", "blank")
        if not apply:
            return "dry_run" if writes else "kept"
        try:
            applied = "kept"
            if res.action == "rewritten":
                ok = writer(client, cid, old_text=old, new_text=res.new_text, new_quality="rewritten", run_id=run_id,
                            reason=res.reason or "rewritten")
                applied = "written" if ok else "skipped_changed"
            elif res.action == "blank":
                if old is None:
                    applied = "kept"
                else:
                    ok = writer(client, cid, old_text=old, new_text=None, new_quality="blanked", run_id=run_id,
                                reason=res.reason or "blank")
                    applied = "nulled" if ok else "skipped_changed"
            if applied != "skipped_changed":
                _mark(it, res)
            return applied
        except Exception as e:  # noqa: BLE001
            logger.warning(f"description batch: row {cid} write failed: {type(e).__name__}: {e}")
            return "error"

    def _mark(it: _Item, res) -> None:
        cid = it.row["id"]
        if res.action == "left" or (res.action == "blank" and res.code):
            # a failed attempt (transient or not): 'left:<code>' at the current fingerprint, attempts + 1 (the retry rule
            # shared with the scrape hook and the nightly fill); 'ai_not_budgeted' is not an attempt and writes nothing
            store_mod.record_failure(client, cid, fingerprint=it.cur_fp, code=res.code or "left", previous=it.sp, store=store,
                                     forced=it.force)
        else:
            store.mark_decided(client, cid, fingerprint=it.cur_fp, outcome=res.action)

    def run_one(it: _Item, rl: Optional[_RowLLM]):
        return process(it.row, page=it.page, llm=rl, prices=it.prices, force=it.force, source=it.src)

    def budget_used_up(extra_inflight: int) -> str:
        """'' (go), 'wait' (in-flight calls may still use the budget) or 'stop'."""
        if max_calls is None:
            return ""
        if counter.calls >= max_calls:
            return "stop"
        if counter.calls + 2 * extra_inflight >= max_calls and extra_inflight > 0:
            return "wait"
        return ""

    def handle_done(done) -> None:
        for f in done:
            it, rl = inflight.pop(f)
            try:
                res = f.result()
            except Exception as e:  # noqa: BLE001
                logger.warning(f"description batch: row {it.row['id']} crashed: {type(e).__name__}: {e}")
                res = DR.RewriteResult("left", None, f"left:crash:{e}"[:200], it.page, code="llm_error")
            finish(it, res, rl)
            key = (it.cur_fp or "", it.row.get("conference_name") or "")
            if it.cur_fp and res.action == "rewritten":
                memo[key] = res

    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="desc-ai")
    try:
        while pending or inflight:
            progressed = False
            while pending and len(inflight) < workers:
                it = pending[0]
                if time_up():
                    budget_stop = budget_stop or "minutes"
                    while pending:
                        carry(pending.popleft())
                    break
                if it.skip_reason:                        # community / safe-fetch row with no stored text: never fetched
                    pending.popleft()
                    rr = RowReport(id=it.row["id"], title=it.row.get("conference_name") or "", source=it.src.get("society"),
                                   host=it.host, old_text=it.row.get("description"), decision="skipped", action="skipped",
                                   reason=it.skip_reason, applied="skipped")
                    report.rows.append(rr)
                    progressed = True
                    continue
                if it.page is None:                       # never read (the time budget ended phase 1)
                    pending.popleft()
                    carry(it)
                    progressed = True
                    continue
                if it.decision in NOT_DUE_DECISIONS:
                    pending.popleft()
                    rr = report_row(it)
                    rr.action, rr.applied = "remembered", "remembered"
                    rr.reason = {"waiting": "waiting_for_cooldown", "gave_up": "gave_up_after_3_tries"}.get(it.decision, "same_fingerprint")
                    report.rows.append(rr)
                    progressed = True
                    continue
                if not it.need_ai:                        # code only, quick: run inline in the main thread
                    pending.popleft()
                    finish(it, run_one(it, None), None)
                    progressed = True
                    continue
                state = budget_used_up(len(inflight))
                if state == "stop":
                    budget_stop = budget_stop or "calls"
                    pending.popleft()
                    carry(it)
                    progressed = True
                    continue
                if state == "wait":
                    break
                key = (it.cur_fp or "", it.row.get("conference_name") or "")
                if it.cur_fp and key in seen_keys:
                    pending.popleft()
                    dups.append((key, it))
                    progressed = True
                    continue
                pending.popleft()
                if it.cur_fp:
                    seen_keys[key] = it
                rl = row_llm()
                inflight[pool.submit(run_one, it, rl)] = (it, rl)
                progressed = True
            if inflight:
                done, _ = wait(list(inflight), return_when=FIRST_COMPLETED)
                handle_done(done)
            elif not progressed and not pending:
                break
    finally:
        pool.shutdown(wait=True)

    # duplicates of an in-run (fingerprint, name): reuse the first rewritten text; otherwise process them like any row
    for key, it in dups:
        first = memo.get(key)
        if first is not None:
            try:
                bad = DR.validate(first.new_text, it.row, it.prices)
            except Exception:  # noqa: BLE001
                bad = ["validate crashed"]
            if not bad:
                res = DR.RewriteResult("rewritten", first.new_text, f"memo:{first.reason}", it.page, model=first.model)
                it.decision = "memo"
                finish(it, res, None)
                continue
        if time_up():
            budget_stop = budget_stop or "minutes"
            carry(it)
            continue
        state = budget_used_up(0)
        if state == "stop":
            budget_stop = budget_stop or "calls"
            carry(it)
            continue
        rl = row_llm()
        finish(it, run_one(it, rl), rl)
    phase2 = time.time() - p2

    order = {i.row["id"]: n for n, i in enumerate(items)}
    report.rows.sort(key=lambda x: order.get(x.id, 0))
    report.finalise(time.time() - t0, phase1, phase2, budget_stop)
    return report


def _read_only_row(it: "_Item", apply: bool, DR) -> RowReport:
    """The report row of one item in a read_only run (nothing decided): the page result, how it was obtained, and what happened to it."""
    pg = it.page
    rr = RowReport(id=it.row["id"], title=it.row.get("conference_name") or "", source=it.src.get("society") or it.src.get("source_name"),
                   host=it.host, old_text=it.row.get("description"), decision="read", stored_text=it.stored_text,
                   page_seconds=round(it.page_seconds, 2), browser_seconds=round(it.browser_seconds, 2))
    if it.skip_reason:
        rr.action, rr.reason, rr.applied = "skipped", it.skip_reason, "skipped"
        return rr
    if pg is None:                                       # never read: the time budget ended phase 1
        rr.action, rr.reason, rr.applied = "carried", "carried_to_next_run", "carried"
        return rr
    rr.url, rr.page_outcome, rr.page_detail, rr.page_how = pg.url, pg.outcome, pg.detail, pg.how
    rr.action, rr.reason = "read", pg.outcome
    if pg.outcome != "ok":
        rr.code = DR._PAGE_CODE.get(pg.outcome, "fetch_failed")
    if it.stored_text:
        rr.applied = "reused"
    elif apply:
        rr.applied = "stored" if it.saved else "not_stored"
    else:
        rr.applied = "dry_run"
    return rr


def _fingerprint(store, text: Optional[str]) -> Optional[str]:
    fn = getattr(store, "fingerprint", None)
    if fn is None:
        import description_store
        fn = description_store.fingerprint
    return fn(text)
