"""Description fixer — the nightly fill of EMPTY / stub descriptions, routed through round C (TICKET_DESCRIPTIONS owner update 2,
FV-B M5).

fix_description(row, page_text, llm_call) is what remediator/runner.py calls for a description gap (NULL or < 60 chars). It no
longer writes anything through the runner's generic patch:
  1. a row coded 'blanked_wrong_info' or deliberately blanked is never refilled; with < MIN_FILL_BUDGET_S (120 s) left in the
     source budget nothing is started; at most DESCRIPTION_FILL_MAX (default 5) fills are attempted per source per night;
  2. memory (N5): a row whose stored desc_fingerprint equals its stored page fingerprint was already decided and is skipped, so is
     one whose page was refused / had no usable text within the last STORED_FAILURE_DAYS. A FAILED earlier attempt ('left:<code>')
     follows description_store.retry_state, the retry rule shared with the scrape hook and the batch: skipped while it waits for
     its cooldown (DESCRIPTION_RETRY_COOLDOWN_HOURS, default 20) or after 3 tries, retried when the page changed or the cooldown
     has passed;
  3. the event's page is the stored main text (description_store) when there is one, else description_pages.get_event_page with NO
     browser (the renderer returns None: no headless Chromium, no default_browser), the fresh read is stored. Under
     REMEDIATOR_SAFE_FETCH=1 and for community source 1000 nothing is fetched at all (stored text only, else skipped; N6);
  4. description_rewrite.process_row(force=True) with description_rewrite.make_llm() (the description chain, thinking off; NOT the
     remediator's general KIMI chain - `llm_call` is ignored) writes the draft, checks it against the page and fixes it in code; the
     AI is closed once the source budget (minus a margin) is used up. Time boxes (FV-E2): each AI call is
     cut off at min(45 s, time left before the margin) (the whole model chain of that call), a second call of one fill is never
     started with < 60 s left, and once the source's fills used more than DESCRIPTION_FILL_MAX_SECONDS (default 180) no further
     fill starts that night;
  5. only an action 'rewritten' is written, through description_backup.write_with_backup (run_id nightly-fill-<date>, 30-day
     backup, compare-and-swap on the old text) and then mark_decided. Blank / left / unchanged_ok write nothing but are marked
     decided like the batch does: a failure (action 'left', or a blank carrying a failure code, transient or not) through
     description_store.record_failure ('left:<code>:forced' at the current page fingerprint, desc_attempts + 1: the fill always
     runs force=True), a success
     (unchanged_ok / a blank with no code) at the current fingerprint with desc_attempts 0. One database client per process (N8).
It always returns (None, None): the runner has nothing left to patch (the fill is already stored, with its backup).

Queued rows (ticket E4, owner update 3): tools/description_safety_net.py blanks a live description that fails the positive check
(description_quality.describes_event) with code 'empty' (NOT 'blanked': that one is never refilled) and flags it
(description_store.flag_for_rewrite -> desc_outcome 'flagged:not_description', desc_fingerprint NULL). Such a row is picked up here:
the detector reports a NULL description as a gap, `is_deliberately_blank` is False for code 'empty', and `is_queued(sp)` makes
`_remembered` False, so a page fingerprint that was decided before ('remembered') cannot make the fill skip it. Its failed
attempts then follow the same retry rule as any fill ('left:<code>:forced', cooldown, 3 tries). The cap (DESCRIPTION_FILL_MAX per
source per night) and the source budget are unchanged: queued rows share them with every other empty description.
"""

from __future__ import annotations
import logging
import os
import re
import time
from datetime import datetime, timezone
from typing import Callable, List, Optional, Tuple

from description_boilerplate import is_boilerplate

logger = logging.getLogger(__name__)

_NAV_LEAK_RE = re.compile(
    r"(T \+44|W rcog\.org\.uk|Registered charity|Disclaimer:|Cookies:|"
    r"Join the conversation|Privacy Policy|Skip to main content|Log in / Register|"
    r"Limitations of use|@RC[A-Za-z]+|MyRCR|Copyright)",
)
# Mirrors remediator/audit.py check_description's nav-leak phrases.
_AUDIT_PHRASES = ("register now", "login", "menu", "cookie policy",
                  "javascript is required")
_CHROME_RE = re.compile(
    r"become a member|contact us|skip to|log ?in|sign ?in|sign ?up|my account|"
    r"cookies?\b|consent|privacy|terms (?:and|&|of)|accept all|"
    r"all rights reserved|subscribe to|newsletter|follow us|site ?map|"
    r"what we do|sustainability|accessibility statement|back to top|read more",
    re.I,
)
_STRONG_CHROME_RE = re.compile(
    r"become a member|contact us|skip to|back to (?:the )?(?:event|home|top|list)|"
    r"find out more|continue back|log ?in\b|sign ?in\b|my account", re.I)
_BREADCRUMB_RE = re.compile(r"\S\s*(?:>|›|»|/)\s*\S+\s*(?:>|›|»)\s*\S")
_FIRST_SENT_RE = re.compile(r"cookie|privacy|terms", re.I)

def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


def _is_clean(c: str) -> bool:
    """True only for a genuine prose candidate (no chrome, nav or cookie text)."""
    c = _norm(c)
    if not c or len(c) < 50 or len(c) > 700:
        return False
    if is_boilerplate(c):  # shared site-wide reject list (scraped AND LLM output)
        return False
    low = c.lower()
    if any(p in low for p in _AUDIT_PHRASES) or _NAV_LEAK_RE.search(c):
        return False
    if _BREADCRUMB_RE.search(c) or " > " in c:
        return False
    if _STRONG_CHROME_RE.search(c):
        return False
    first = re.split(r"(?<=[.!?])\s", c, maxsplit=1)[0]
    if _FIRST_SENT_RE.search(first):
        return False
    if len(_CHROME_RE.findall(c)) >= 2:
        return False
    words = c.split()
    if len(words) < 10:
        return False
    # Mostly capitalised link text (nav strips) is not prose.
    alpha_words = [w for w in words if w[:1].isalpha()]
    if alpha_words and sum(1 for w in alpha_words if w[0].isupper()) / len(alpha_words) > 0.5:
        return False
    alphas = [ch for ch in c if ch.isalpha()]
    if alphas and sum(1 for ch in alphas if ch.isupper()) / len(alphas) > 0.5:
        return False
    # Prose needs sentence punctuation.
    return bool(re.search(r"[.!?](\s|$)", c))


def is_deliberately_blank(row: dict) -> bool:
    """A NULL description that a quality gate / rewrite already checked and blanked on purpose."""
    return (not (row.get("description") or "").strip()
            and row.get("description_quality") in ("blanked", "blanked_wrong_info"))


def _own_society(row: dict) -> Optional[str]:
    """The row's own organiser (source society code): row['_society'] when set, else the cached lookup
    database.py uses. None on any failure."""
    if row.get("_society"):
        return row["_society"]
    try:
        import database
        return database._society_for(row.get("source_id"))
    except Exception:  # noqa: BLE001
        return None


MIN_FILL_BUDGET_S = 120.0    # do not start a fill with less than this left in the source budget (N5; was 60)
FILL_MAX_DEFAULT = 5         # fills attempted per source per night (Level 2 decision, FV-C2)
FILL_AI_MARGIN_S = 20.0      # the AI is closed this long before the source budget ends
FILL_CALL_MAX_S = 45.0       # one AI call (the whole model chain) never runs longer than this
FILL_SECOND_CALL_MIN_S = 60.0    # a second AI call of the same fill needs at least this much time left
FILL_MAX_SECONDS_DEFAULT = 180.0  # fills of one source may use this much wall time per night (then they stop)
COMMUNITY_SOURCE_ID = 1000
FILL_RUN_PREFIX = "nightly-fill-"
TRANSIENT_CODES = ("timeout", "empty_answer", "rate_limited", "llm_error", "fetch_failed")   # = description_batch / _scrape
_LLM = None                  # description_rewrite.make_llm(), built once per process (thread-safe, see its docstring)
_CLIENT = None               # one service-role client per process (N8b)
_FILL_COUNTS: dict = {}      # (source_id, utc date) -> fills attempted in this process
_FILL_SECONDS: dict = {}     # (source_id, utc date) -> wall seconds the fills of this process used


def fill_max() -> int:
    try:
        return max(0, int(os.environ.get("DESCRIPTION_FILL_MAX", FILL_MAX_DEFAULT)))
    except ValueError:
        return FILL_MAX_DEFAULT


def fill_max_seconds() -> float:
    try:
        return max(0.0, float(os.environ.get("DESCRIPTION_FILL_MAX_SECONDS", FILL_MAX_SECONDS_DEFAULT)))
    except ValueError:
        return FILL_MAX_SECONDS_DEFAULT


def reset_fill_counts() -> None:
    _FILL_COUNTS.clear()
    _FILL_SECONDS.clear()


def _no_browser(_url: str):
    """The fill's page renderer: never starts a browser (description_pages then reports the httpx failure honestly)."""
    return None


def _safe_mode(row: dict) -> bool:
    """Safe-fetch run (REMEDIATOR_SAFE_FETCH=1) or a user-submitted community row: nothing may be fetched by the fill."""
    try:
        import safe_fetch
        if safe_fetch.enabled():
            return True
    except Exception:  # noqa: BLE001 - cannot tell: be safe
        return True
    return row.get("source_id") == COMMUNITY_SOURCE_ID


def _fill_client():
    """The service-role client for the backup / store writes (created once per process), or None (then nothing is written)."""
    global _CLIENT
    if _CLIENT is not None:
        return _CLIENT
    try:
        from supabase import create_client
        _CLIENT = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
        return _CLIENT
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description fill: no database client ({type(e).__name__}); nothing written")
        return None


def _deadline_llm(llm, deadline: Optional[float]):
    """`llm` bounded by `deadline` (epoch seconds; the source budget minus the AI margin), FV-E2:
      * no call starts once the deadline has passed (answers 'timeout' without calling the AI);
      * every call is cut off at min(FILL_CALL_MAX_S, time left): the remaining time is its hard timeout, so one call (a whole
        model chain with back-offs) cannot run past the budget;
      * a second call of the same fill is not started with less than FILL_SECOND_CALL_MIN_S left."""
    if deadline is None:
        return llm
    started = [0]

    def call(prompt):
        from description_rewrite import LLMReply
        left = deadline - time.time()
        if left <= 0 or (started[0] >= 1 and left < FILL_SECOND_CALL_MIN_S):
            return LLMReply(None, error="timeout")
        started[0] += 1
        cap = min(FILL_CALL_MAX_S, left)
        try:
            from vision import call_with_hard_timeout
            return call_with_hard_timeout(lambda: llm(prompt), cap)
        except TimeoutError:
            logger.warning(f"description fill: AI call cut off at {cap:.0f}s")
            return LLMReply(None, error="timeout")
    return call


def _fill_llm():
    global _LLM
    if _LLM is None:
        import description_rewrite
        _LLM = description_rewrite.make_llm()
    return _LLM


def _source_budget_left() -> Optional[float]:
    try:
        from remediator.explorer import get_source_deadline
        d = get_source_deadline()
        return None if d is None else d - time.time()
    except Exception:  # noqa: BLE001
        return None


def _tier_prices(client, rid) -> Optional[list]:
    try:
        rows = client.table("pricing_tiers").select("price_gbp").eq("conference_id", rid).execute().data
        return _floats(rows) or None
    except Exception:  # noqa: BLE001
        return None


def fix_description(
    row: dict,
    page_text: str,
    llm_call: Callable[[str], Optional[str]],
    *,
    client=None,
    store=None,
    page_getter=None,
    llm=None,
    writer=None,
    run_id: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """Fill ONE empty / stub description through round C (see the module docstring). `page_text` and `llm_call` are the
    runner's generic inputs and are not used. Returns (None, None) always: a rewritten text has already been written (with its
    backup) and nothing else is ever written."""
    rid = row.get("id")
    if rid is None:
        return None, None
    if is_deliberately_blank(row) or row.get("description_quality") == "blanked_wrong_info":
        logger.info(f"description fill: {rid} deliberately blanked, not refilled")
        return None, None
    left = _source_budget_left()
    if left is not None and left < MIN_FILL_BUDGET_S:
        logger.info(f"description fill: {left:.0f}s of source budget left, {rid} skipped")
        return None, None
    client = client if client is not None else _fill_client()
    if client is None:
        return None, None
    deadline = None if left is None else time.time() + max(0.0, left - FILL_AI_MARGIN_S)
    try:
        return _fill(row, rid, client, store, page_getter, llm, writer, run_id, deadline)
    except Exception as e:  # noqa: BLE001 - a failed fill must never fail the remediator row
        logger.warning(f"description fill: {rid} failed: {type(e).__name__}: {e}")
        return None, None


def _fill(row, rid, client, store, page_getter, llm, writer, run_id, deadline=None):
    import description_rewrite
    if store is None:
        import description_store as store
    if writer is None:
        from description_backup import write_with_backup as writer
    if page_getter is None:
        from description_pages import get_event_page as page_getter
    src = {"id": row.get("source_id"), "society": _own_society(row)}
    try:
        sp = store.load_strict(client, [rid]).get(rid)
    except Exception as e:  # noqa: BLE001 - L2: an unreadable decision is not 'never decided': skip this row this run
        logger.warning(f"description fill: {rid} stored decision could not be read ({type(e).__name__}), skipped")
        return None, None
    if is_queued(sp):
        logger.info(f"description fill: {rid} is queued for a rewrite ({sp.desc_outcome})")
    if _remembered(sp):                                 # N5: decided at this page fingerprint / failed and waiting or given up
        logger.info(f"description fill: {rid} already decided at this page fingerprint (or failed: cooldown / 3 tries), skipped")
        return None, None
    page = store.as_page_result(sp)
    if page is None:
        if _stored_failure_is_fresh(sp):                # refused / no usable text, read recently: not read again
            logger.info(f"description fill: {rid} page read failed recently ({sp.outcome}), skipped")
            return None, None
        if _safe_mode(row):                             # N6: no fetch of a user-submitted / safe-mode URL by the fill
            logger.info(f"description fill: {rid} has no stored page text and safe mode forbids a fetch, skipped")
            return None, None
    key = (row.get("source_id"), datetime.utcnow().date().isoformat())
    if _FILL_COUNTS.get(key, 0) >= fill_max():          # N5: per source per night
        logger.info(f"description fill: source {key[0]} reached DESCRIPTION_FILL_MAX={fill_max()}, {rid} left for tomorrow")
        return None, None
    if _FILL_SECONDS.get(key, 0.0) > fill_max_seconds():    # FV-E2: the fills already used their share of the source budget
        logger.info(f"description fill: source {key[0]} fills used {_FILL_SECONDS[key]:.0f}s "
                    f"(> DESCRIPTION_FILL_MAX_SECONDS={fill_max_seconds():.0f}), {rid} left for tomorrow")
        return None, None
    _FILL_COUNTS[key] = _FILL_COUNTS.get(key, 0) + 1
    t_fill = time.time()
    try:
        return _fill_counted(row, rid, client, store, page_getter, llm, writer, run_id, deadline, sp, page, src)
    finally:
        _FILL_SECONDS[key] = _FILL_SECONDS.get(key, 0.0) + (time.time() - t_fill)


def _fill_counted(row, rid, client, store, page_getter, llm, writer, run_id, deadline, sp, page, src):
    import description_rewrite
    import description_store
    if page is None:                                    # nothing stored: read the event's own page once (httpx only) and keep it
        page = page_getter(row, source=src, browser=_no_browser)
        try:
            store.save_page(client, rid, page, previous=sp)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"description fill: page of {rid} not stored: {type(e).__name__}")
    stored_page = bool(getattr(page, "how", "") and str(page.how).startswith("stored"))
    cur_fp = (sp.fingerprint if stored_page and sp is not None
              else (store.fingerprint(getattr(page, "text", None)) if getattr(page, "outcome", None) == "ok" else None))
    model = llm if llm is not None else _fill_llm()
    res = description_rewrite.process_row(row, page=page, llm=_deadline_llm(model, deadline),
                                          prices=_tier_prices(client, rid), force=True, source=src)
    if res.action != "rewritten" or not res.new_text:
        logger.info(f"description fill: {rid} not written ({res.action}, {res.reason})")
        _mark_unwritten(store, client, rid, res, cur_fp, sp)
        return None, None
    if description_store.same_text(row.get("description"), res.new_text):
        # the text is the one already stored: the writer refuses old == new; decide it (a success) instead of retrying every night
        logger.info(f"description fill: {rid} rewrite equals the stored text, decided unchanged_ok")
        store.mark_decided(client, rid, fingerprint=cur_fp, outcome="unchanged_ok")
        return None, None
    run_id = run_id or f"{FILL_RUN_PREFIX}{datetime.utcnow().date().isoformat()}"
    if not writer(client, rid, old_text=row.get("description"), new_text=res.new_text, new_quality="rewritten",
                  run_id=run_id, reason=res.reason or "rewritten"):
        logger.info(f"description fill: {rid} not written (compare-and-swap / backup / protected row)")
        return None, None
    store.mark_decided(client, rid, fingerprint=cur_fp, outcome="rewritten")
    logger.info(f"description fill: {rid} written ({run_id}, {res.model}, {res.tokens} tokens)")
    return None, None


def _mark_unwritten(store, client, rid, res, cur_fp, sp=None) -> None:
    """Same memory rule as description_batch._mark: a failed attempt (action 'left', a blank that carries a failure code, or a
    'rewritten' with no text) is recorded with description_store.record_failure ('left:<code>' at the current page
    fingerprint, attempts + 1); a success (unchanged_ok, a blank with no code) is decided at the fingerprint."""
    try:
        import description_store
        if res.action == "left" or (res.action == "blank" and res.code) or res.action == "rewritten":
            code = res.code or ("empty" if res.action == "rewritten" else "left")
            description_store.record_failure(client, rid, fingerprint=cur_fp, code=code, previous=sp, store=store, forced=True)
        else:                                           # 'blank' with no failure code / 'unchanged_ok'
            store.mark_decided(client, rid, fingerprint=cur_fp, outcome=res.action)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description fill: {rid} decision not recorded: {type(e).__name__}")


def _stored_failure_is_fresh(sp) -> bool:
    try:
        import description_batch
        return description_batch._fresh_failure(sp, datetime.now(timezone.utc))
    except Exception:  # noqa: BLE001
        return False


# ── Capped nightly rewrite (TICKET_DESCRIPTIONS Fix 5) ───────────────────────────
# Behind DESCRIPTION_REWRITE=1 (default OFF until the owner approves the sample). Runs the SAME
# function as tools/rewrite_descriptions.py (description_rewrite.process_row) on a capped batch of
# the source's rows that fail the shared quality check, new / changed rows first.

REWRITE_CAP_DEFAULT = 5          # rows per source per night (Level 2 decision, 2026-12-05)


def rewrite_enabled() -> bool:
    return os.environ.get("DESCRIPTION_REWRITE", "").strip() == "1"


def rewrite_cap() -> int:
    try:
        return max(0, int(os.environ.get("DESCRIPTION_REWRITE_CAP", REWRITE_CAP_DEFAULT)))
    except ValueError:
        return REWRITE_CAP_DEFAULT


def _floats(prices) -> list:
    """Tier prices as plain floats (accepts floats or {'price_gbp': ...} tier dicts)."""
    out = []
    for t in prices or []:
        v = t.get("price_gbp") if isinstance(t, dict) else t
        if v is not None:
            out.append(float(v))
    return out


QUEUED_PREFIXES = ("flagged:", "queued:")     # description_store.flag_for_rewrite / the scrape hook's queue marker


def is_queued(sp) -> bool:
    """The stored decision asks for a rewrite regardless of the page fingerprint: 'flagged:*' (fact check, safety net) or 'queued:*'."""
    return bool(sp is not None and (sp.desc_outcome or "").startswith(QUEUED_PREFIXES))


def _due_by_store(sp) -> bool:
    """The stored decision says this row is due although its text may pass the check: flagged / queued, or its page
    fingerprint moved since the last decision."""
    if sp is None:
        return False
    if is_queued(sp):
        return True
    import description_store
    if description_store.failed(sp):
        return description_store.is_due(sp, sp.fingerprint)
    return bool(sp.desc_fingerprint and sp.fingerprint and sp.desc_fingerprint != sp.fingerprint)


def _remembered(sp, now=None) -> bool:
    """Zero AI for this row: decided at this page fingerprint, or a failed attempt (description_store.retry_state) that is
    waiting for its cooldown or has used its 3 tries."""
    if sp is None:
        return False
    import description_store
    if description_store.failed(sp):
        return not description_store.is_due(sp, sp.fingerprint, now)
    return bool(sp.desc_fingerprint and sp.fingerprint and sp.desc_fingerprint == sp.fingerprint and not is_queued(sp))


def select_rewrite_rows(conferences: List[dict], prices_by_conf: dict, cap: int, stored: Optional[dict] = None) -> List[dict]:
    """Rows due a rewrite, at most `cap`: description_rewrite.assess says the text must be (re)written (missing, broken,
    junk, copied, thin ...), or the stored decision says so (flagged / queued / page fingerprint changed). Rows whose
    fingerprint was already decided are skipped. Order: description_batch.queue_order (new events, then upcoming)."""
    from description_rewrite import assess
    import description_batch
    stored = stored or {}
    due = []
    for r in conferences:
        if is_deliberately_blank(r) or r.get("description_quality") in description_batch.EXCLUDED_QUALITY:
            continue
        sp = stored.get(r["id"])
        if _remembered(sp):
            continue
        if _due_by_store(sp) or assess(r, None, _floats(prices_by_conf.get(r["id"]))) is not None:
            due.append(r)
    return description_batch.queue_order(due, stored)[:cap]


MIN_ROW_BUDGET_S = 60.0     # do not start the batch with less than this left in the source budget


def _write_code(patch, row: dict, code: str) -> None:
    """Record description_quality / description_checked_at (compare-and-swap through the same patch fn).
    Feature-detected: skipped when the row carries no description_quality column (migration not applied)."""
    if "description_quality" not in row:
        return
    try:
        patch(row["id"], "description_quality", code, expected=row.get("description_quality"))
        patch(row["id"], "description_checked_at", datetime.utcnow().isoformat(),
              expected=row.get("description_checked_at"))
    except Exception as e:  # noqa: BLE001 - the code is bookkeeping; never lose the batch
        logger.warning(f"description rewrite: quality code not written for {row.get('id')}: {e}")


def record_fill(patch, row: dict) -> None:
    """The fill-empty fixer wrote a checked text: code it 'ok' (feature-detected, same CAS patch fn)."""
    _write_code(patch, row, "ok")


def rewrite_batch(conferences: List[dict], prices_by_conf: dict, patch: Callable[..., bool], *,
                  llm=None, fetch=None, stop: Callable[[], bool] = lambda: False,
                  cap: Optional[int] = None, robots_ok=None, time_left: Optional[Callable[[], Optional[float]]] = None,
                  pace: Optional[Callable[[str], None]] = None, page_getter=None,
                  client=None, writer=None, run_id: Optional[str] = None, store=None, workers: Optional[int] = None) -> List[dict]:
    """Rewrite up to `cap` due rows with description_batch.run_batch (the same runner as tools/rewrite_descriptions.py and the
    trial: stored page text, fingerprint memory, rate limiter, AI budget DESCRIPTION_MAX_CALLS / DESCRIPTION_MAX_MINUTES /
    DESCRIPTION_RPM). `patch(conference_id, "description_quality", value, expected=old)` is the runner's compare-and-swap write
    for the bookkeeping code. Returns one log dict per row handled. Never raises.
    action 'rewritten' -> the checked text is written (code 'rewritten' by write_with_backup); 'blank' -> NULL (code
    'blanked'); 'left' -> untouched (a kept non-junk text is coded with its reason); 'unchanged_ok' -> coded 'ok'; 'remembered'
    / 'carried' -> nothing. Rows already deliberately blanked are never selected. Does not start with fewer than
    MIN_ROW_BUDGET_S left in the source budget. Every write goes through description_backup.write_with_backup."""
    from description_rewrite import row_fails_check
    import description_batch
    cap = rewrite_cap() if cap is None else cap
    if cap <= 0 or stop():
        return []
    if writer is None:
        from description_backup import write_with_backup as writer
        if client is None:
            try:
                from supabase import create_client
                client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
            except Exception as e:  # noqa: BLE001
                logger.warning(f"description rewrite: no database client for backups ({type(e).__name__}); batch skipped")
                return []
    if store is None:
        import description_store as store
    stored, unread = description_batch.load_stored_strict(store, client, [r["id"] for r in conferences])
    if unread:       # L2: rows whose stored decision cannot be read are skipped this run (not treated as never decided)
        logger.warning(f"description rewrite: stored decisions of {len(unread)} row(s) could not be read; skipped this run")
        conferences = [r for r in conferences if r["id"] not in unread]
    batch = select_rewrite_rows(conferences, prices_by_conf, cap, stored)
    if not batch:
        return []
    run_id = run_id or f"nightly-{datetime.utcnow().date().isoformat()}"
    if time_left is None:
        try:
            from remediator.explorer import get_source_deadline
            time_left = lambda: (None if get_source_deadline() is None else get_source_deadline() - time.time())  # noqa: E731
        except Exception:  # noqa: BLE001
            time_left = lambda: None  # noqa: E731
    left = time_left()
    if left is not None and left < MIN_ROW_BUDGET_S:
        logger.info(f"description rewrite: {left:.0f}s of source budget left, skipping the batch")
        return []
    max_minutes = None if left is None else max(0.0, (left - 20.0) / 60.0)
    if page_getter is None and (fetch is not None or robots_ok is not None):
        def page_getter(row, *, source=None, browser=None):  # noqa: E306
            from description_pages import get_event_page
            return get_event_page(row, source=source, browser=browser, robots_ok=robots_ok, fetch=fetch)
    if page_getter is not None and pace is not None:
        _inner = page_getter

        def page_getter(row, *, source=None, browser=None):  # noqa: E306
            if row.get("source_url"):
                pace(row["source_url"])
            return _inner(row, source=source, browser=browser)
    sources = {}
    for r in batch:
        sid = r.get("source_id")
        sources.setdefault(sid, {"id": sid, "society": _own_society(r)})
    prices = {r["id"]: _floats(prices_by_conf.get(r["id"])) for r in batch}
    kw = {}
    if llm is not None:
        kw["llm"] = llm
    if page_getter is not None:
        kw["page_getter"] = page_getter
    report = description_batch.run_batch(client, batch, sources=sources, apply=True, run_id=run_id, workers=workers,
                                         max_minutes=max_minutes, prices_by_conf=prices, writer=writer, store=store, **kw)
    by_id = {r["id"]: r for r in batch}
    log: List[dict] = []
    for rr in report.rows:
        r = by_id[rr.id]
        reason = row_fails_check(r, prices.get(rr.id))
        applied = "left" if (rr.applied == "kept" and rr.action == "left") else rr.applied
        entry = {"id": rr.id, "url": rr.url, "how": rr.page_how, "page_outcome": rr.page_outcome, "model": rr.model,
                 "tokens": rr.tokens, "action": rr.action, "reason": rr.reason, "calls": rr.calls, "code": rr.code,
                 "decision": rr.decision, "check": reason, "applied": applied}
        if rr.action == "unchanged_ok":
            _write_code(patch, r, "ok")
        elif rr.action == "left" and (rr.reason or "").startswith("kept") and reason:
            _write_code(patch, r, reason)
        logger.info(f"description rewrite {entry}")
        log.append(entry)
    return log
