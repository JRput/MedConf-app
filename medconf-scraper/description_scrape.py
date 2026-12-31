"""Descriptions at scrape time (TICKET_DESCRIPTIONS owner update 2, round C, ticket C4).

scraper.py already reads every event's page. After it has written the row, `on_detail()` is handed that same
HTML and does two things:

  1. ALWAYS (unless DESCRIPTION_PAGE_STORE=0): turn the HTML into the event's own main text (description_pages.
     page_for_scrape) and store it with its fingerprint (description_store.save_page). Nothing is fetched again.
  2. Only with DESCRIPTION_AT_SCRAPE=1 (default OFF, so nightly CI only stores page text): decide and write the
     description in the same pass.

Decision per slow-path row (`kind` is what the run report shows):
  new        the row was just inserted                         -> process_row(force=True)
  changed    stored desc_fingerprint != current fingerprint     -> process_row(force=True)
  unchanged  desc_fingerprint == current fingerprint            -> no AI, nothing written
             (a 'flagged:*' / 'queued:*' desc_outcome is never "unchanged": it is due)
  failed     desc_outcome 'left:<code>' (a failed attempt) follows description_store.retry_state - the rule shared with
             description_batch and the nightly fill (owner 2026-12-06): page changed -> 'changed'; same page, < 3 tries and
             the cooldown (DESCRIPTION_RETRY_COOLDOWN_HOURS, default 20) passed -> 'broken' (force = whether the failed attempt
             was forced: 'left:<code>:forced', FV-E2); same page inside the cooldown -> 'waiting' (no AI); 3 tries at this page
             text -> 'gave_up' (no AI until the page changes or DESCRIPTION_GAVE_UP_DAYS, default 14, pass: then tried again with
             its attempts reset)
  broken     desc_fingerprint NULL, not flagged/queued          -> process_row(force=False): an OK text costs no AI
             (marked decided 'unchanged_ok', like the batch); a broken or missing text is rewritten by one AI call
  flagged / queued rows (desc_fingerprint NULL) -> process_row(force=True)
Writes go through description_backup.write_with_backup (backup first, compare-and-swap on the old text):
rewritten -> new_quality 'rewritten'; blank -> new_text None, new_quality 'blanked'. Then mark_decided(current
fingerprint, outcome) (desc_attempts back to 0); a failed attempt (action 'left', or a blank that carries a failure code,
transient or not) goes through description_store.record_failure: 'left:<code>' at the current fingerprint, desc_attempts + 1.
At most DESCRIPTION_SCRAPE_MAX_AI (default 40) rows per source run reach the AI; the rest are marked
'queued:<kind>' (fingerprint None) for the nightly queue. The AI also stops for the rest of a source run when its
accumulated AI time reaches DESCRIPTION_SCRAPE_MAX_SECONDS (default 600) or after 3 consecutive transient failures
(timeout / empty answer / rate limit / llm error): the remaining rows are queued the same way (FV-B M3).
A failure code on a blank is recorded as a failed attempt too (the hard junk itself is still blanked) - the same as
description_batch (FV-B M1; tests run both paths over the same rows). 'queued:*' / ai_not_budgeted are not attempts.
A rewrite that equals the stored text (whitespace-normalised) is not written (the writer refuses old == new): it is marked
decided 'unchanged_ok' at the current fingerprint and counted as already_ok (FV-E2), so it is not retried every night.
Rows coded description_quality 'blanked_wrong_info' are never refilled: the page is stored, nothing else happens (H2).
When the stored row cannot be loaded (database error) the page is NOT saved for that row this run (page_failed): saving it
without the previous row would skip the re-anchor and later make a batch force-rewrite an approved row (FV-E2).
The first scrape read of a row whose stored page came from another read path (the trial's httpx / browser read) does
not count as a page change: the fingerprint is re-anchored to the scrape's text, the outcome is kept, no AI (M6).

No HTML held for the row (shell-only merge, failed capture) = page_failed, nothing stored, no database call.
A page that is not 'ok' never reaches the AI (nothing to write from): process_row(force=False) then only blanks hard
junk or keeps an OK text, and nothing is marked decided (the stored decision stays).

Nothing here may fail a scrape: on_detail() never raises; every database / AI error is logged and counted.
No personal data is logged (ids, titles of public events and counters only).
"""
from __future__ import annotations

import json
import logging
import os
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

logger = logging.getLogger(__name__)

try:  # a broken sibling module must not take the scraper down: on_detail then does nothing
    from description_backup import write_with_backup
    from description_pages import page_for_scrape
    from description_rewrite import assess, make_llm, page_text_for_assess, process_row
    from description_store import load as store_load
    from description_store import mark_decided, record_failure, retry_state, save_page
    import description_store as _store_mod
    _IMPORT_ERROR: Optional[str] = None
except Exception as _e:  # noqa: BLE001
    write_with_backup = page_for_scrape = assess = make_llm = process_row = page_text_for_assess = None  # type: ignore[assignment]
    store_load = mark_decided = save_page = record_failure = retry_state = _store_mod = None  # type: ignore[assignment]
    _IMPORT_ERROR = f"{type(_e).__name__}: {_e}"

DEFAULT_MAX_AI = 40
DEFAULT_MAX_SECONDS = 600.0
BREAKER_FAILURES = 3
PROTECTED_QUALITY = "blanked_wrong_info"
NOT_BUDGETED = "ai_not_budgeted"       # process_row(no_ai=True) needed the AI the caller did not budget: queue the row
TRANSIENT_CODES = ("timeout", "empty_answer", "rate_limited", "llm_error", "fetch_failed")
_TRUE = ("1", "true", "yes", "on")

KINDS = ("new", "changed", "broken", "unchanged", "already_ok", "waiting", "gave_up")
_UNSET = object()          # 'previous stored row not supplied': record_failure reads it


# ---------------------------------------------------------------- switches (read at call time)

def page_store_on() -> bool:
    """Storing the page text is on unless DESCRIPTION_PAGE_STORE is 0 / false / no / off."""
    return os.environ.get("DESCRIPTION_PAGE_STORE", "1").strip().lower() not in ("0", "false", "no", "off")


def at_scrape_on() -> bool:
    """Writing the description at scrape time is OFF unless DESCRIPTION_AT_SCRAPE is 1 / true / yes / on."""
    return os.environ.get("DESCRIPTION_AT_SCRAPE", "").strip().lower() in _TRUE


def max_ai() -> int:
    try:
        return max(0, int(os.environ.get("DESCRIPTION_SCRAPE_MAX_AI", DEFAULT_MAX_AI)))
    except ValueError:
        return DEFAULT_MAX_AI


def max_seconds() -> float:
    """Per source run budget of AI time (DESCRIPTION_SCRAPE_MAX_SECONDS, default 600)."""
    try:
        return max(0.0, float(os.environ.get("DESCRIPTION_SCRAPE_MAX_SECONDS", DEFAULT_MAX_SECONDS)))
    except ValueError:
        return DEFAULT_MAX_SECONDS


# ---------------------------------------------------------------- counters

@dataclass
class DescriptionStats:
    """Counters of one source run (one instance per scrape_source call). Never stored in scraper_logs."""
    new_written: int = 0
    new_failed: int = 0
    changed_rewritten: int = 0
    broken_rewritten: int = 0
    unchanged: int = 0
    already_ok: int = 0
    blanked: int = 0
    queued: int = 0
    waiting: int = 0                                   # failed earlier, inside the retry cooldown: not retried
    gave_up: int = 0                                   # failed 3 times at this page text: not retried until it changes
    fast_skipped: int = 0
    protected: int = 0                                 # coded blanked_wrong_info: page stored, nothing else
    reanchored: int = 0                                # fingerprint re-anchored after a read-path change
    page_stored: int = 0
    page_failed: int = 0
    ai_calls: int = 0
    ai_tokens: int = 0
    ai_seconds: float = 0.0
    ai_rows: int = 0                                   # rows that went to the AI this run (cap counter)
    ai_fail_streak: int = 0                            # consecutive transient AI failures (circuit breaker)
    ai_stop: Optional[str] = None                      # 'breaker' | 'time' once the AI is closed for this run
    left: Counter = field(default_factory=Counter)     # failure code -> rows
    entries: List[Dict[str, Any]] = field(default_factory=list)
    started: float = field(default_factory=time.time)
    llm: Any = None                                    # built on first use (or injected by a test)
    active: bool = False                               # on_detail ran with the page store on

    def left_text(self) -> str:
        return ",".join(f"{k}:{v}" for k, v in sorted(self.left.items())) or "0"

    def line(self, source_id) -> str:
        return (f"descriptions source={source_id}: new_written={self.new_written} new_failed={self.new_failed} "
                f"changed_rewritten={self.changed_rewritten} broken_rewritten={self.broken_rewritten} "
                f"unchanged={self.unchanged} already_ok={self.already_ok} blanked={self.blanked} "
                f"left={self.left_text()} waiting_for_cooldown={self.waiting} gave_up={self.gave_up} queued={self.queued} fast_skipped={self.fast_skipped} "
                f"protected={self.protected} reanchored={self.reanchored} ai_stop={self.ai_stop or '-'} "
                f"page_stored={self.page_stored} page_failed={self.page_failed} ai_calls={self.ai_calls} "
                f"ai_tokens={self.ai_tokens} ai_seconds={self.ai_seconds:.1f}")

    def as_dict(self, source_id) -> Dict[str, Any]:
        return {"source_id": source_id, "at": datetime.now(timezone.utc).isoformat(),
                "at_scrape": at_scrape_on(), "page_store": page_store_on(),
                "new_written": self.new_written, "new_failed": self.new_failed,
                "changed_rewritten": self.changed_rewritten, "broken_rewritten": self.broken_rewritten,
                "unchanged": self.unchanged, "already_ok": self.already_ok, "blanked": self.blanked,
                "left": dict(self.left), "waiting_for_cooldown": self.waiting, "gave_up": self.gave_up, "queued": self.queued, "fast_skipped": self.fast_skipped,
                "protected": self.protected, "reanchored": self.reanchored, "ai_stop": self.ai_stop,
                "page_stored": self.page_stored, "page_failed": self.page_failed, "ai_calls": self.ai_calls,
                "ai_tokens": self.ai_tokens, "ai_seconds": round(self.ai_seconds, 1),
                "wall_seconds": round(time.time() - self.started, 1), "rows": self.entries}


def new_stats() -> DescriptionStats:
    return DescriptionStats()


def report(stats: DescriptionStats, source_id) -> None:
    """Log the one-line summary (only when the page store is on, i.e. there was something to count) and, when
    DESCRIPTION_SCRAPE_REPORT names a file, append the counters + per-row entries as one JSON line. Never raises."""
    try:
        if not page_store_on() or not (stats.active or stats.fast_skipped):
            return
        logger.info(stats.line(source_id))
        path = os.environ.get("DESCRIPTION_SCRAPE_REPORT", "").strip()
        if path:
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(stats.as_dict(source_id), ensure_ascii=False, default=str) + "\n")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_scrape: report failed: {type(e).__name__}: {e}")


# ---------------------------------------------------------------- helpers

def prices_from_tiers(tiers: Optional[Iterable[dict]]) -> Optional[List[float]]:
    """Fee amounts of the tiers just written (for the fee check); None when there are none."""
    out: List[float] = []
    for t in tiers or []:
        try:
            if isinstance(t, dict) and t.get("price_gbp") is not None:
                out.append(float(t["price_gbp"]))
        except (TypeError, ValueError):
            continue
    return out or None


def _default_client():
    from database import supabase
    return supabase


def _fetch_row(client, conference_id: int, fallback: Dict[str, Any]) -> Dict[str, Any]:
    """The row as stored NOW (after the insert/update gate), else the extracted values."""
    try:
        rows = client.table("conferences").select("*").eq("id", conference_id).limit(1).execute().data
        if rows:
            return dict(rows[0])
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_scrape: row {conference_id} re-read failed: {type(e).__name__}: {e}")
    return fallback


def _load_prices(client, conference_id: int) -> Optional[List[float]]:
    try:
        rows = client.table("pricing_tiers").select("price_gbp").eq("conference_id", conference_id).execute().data
        return prices_from_tiers(rows)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_scrape: prices for {conference_id} not loaded: {type(e).__name__}")
        return None


def _needs_ai(row: dict, page, prices, force: bool) -> bool:
    """Will process_row call the AI for this row? (force, or the code-only check says the text must be written)"""
    if force:
        return True
    try:
        return assess(row, page_text_for_assess(page), prices) is not None
    except Exception:  # noqa: BLE001
        return True


def _entry(row: dict, kind: str, action: str, code: Optional[str], calls: int, tokens: int, seconds: float,
           before: bool, after: bool) -> Dict[str, Any]:
    return {"id": row.get("id"), "title": (row.get("conference_name") or "")[:90], "kind": kind, "action": action,
            "code": code, "calls": calls, "tokens": tokens, "seconds": round(seconds, 1),
            "had_description_before": before, "has_description_after": after}


# ---------------------------------------------------------------- the hook

def on_detail(conference_id, *, cleaned: Dict[str, Any], existing: Optional[Dict[str, Any]], html: Optional[str],
              url: Optional[str], source: Optional[Dict[str, Any]], prices: Optional[List[float]],
              stats: DescriptionStats, client=None, llm=None) -> None:
    """Store the page the scraper just read and (DESCRIPTION_AT_SCRAPE=1) decide / write the description.
    `existing` is the row as it was before this write (None = the row was just inserted). Never raises."""
    try:
        _on_detail(conference_id, cleaned, existing, html, url, source, prices, stats, client, llm)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_scrape: id={conference_id} skipped: {type(e).__name__}: {e}")


def _own_words(page, row, cleaned, previous, source):
    """The words a source's own reader took for THIS event (extractors with DESCRIBES_ITS_EVENTS: they know where on a page shared by
    several events each one is described), for when the page as a whole is refused or has no running text. A page of
    a forbidden host stays refused."""
    if getattr(page, "outcome", None) not in ("refused", "no_usable_text") or getattr(page, "detail", None) == "forbidden_host":
        return page
    from description_pages import MIN_HOOK_CHARS, PageResult, clean_plain_text, extractor_class
    sid = row.get("source_id") if row.get("source_id") is not None else (source or {}).get("id")
    if not getattr(extractor_class(sid), "DESCRIBES_ITS_EVENTS", False):
        return page
    said = clean_plain_text((cleaned or {}).get("description") or getattr(previous, "source_text", None) or "")
    if len(said) < MIN_HOOK_CHARS:
        return page
    return PageResult("ok", said, page.url, "scrape:own_words", None)


def _on_detail(conference_id, cleaned, existing, html, url, source, prices, stats, client, llm) -> None:
    if not page_store_on():
        return
    if _IMPORT_ERROR:
        logger.warning(f"description_scrape: disabled, import failed: {_IMPORT_ERROR}")
        return
    if conference_id is None:
        return
    if not (isinstance(html, str) and html.strip()):
        # the scraper held no page for this row (shell-only merge, failed capture): nothing to judge or store,
        # and no database call is made
        stats.active = True
        stats.page_failed += 1
        return
    cid = int(conference_id)
    client = client if client is not None else _default_client()
    stats.active = True
    url = url if isinstance(url, str) and url else (cleaned.get("source_url") or (existing or {}).get("source_url"))

    row = _fetch_row(client, cid, {**(existing or {}), **(cleaned or {}), "id": cid})
    row["id"] = cid
    page = page_for_scrape(row, url, html, source=source)
    try:
        previous = _store_mod.load_strict(client, [cid]).get(cid)
    except Exception as e:  # noqa: BLE001 - cannot tell 'no row' from 'unreadable row': save nothing for this row this run
        logger.warning(f"description_scrape: id={cid} stored row not loaded ({type(e).__name__}); page not saved this run")
        stats.page_failed += 1
        return
    page = _own_words(page, row, cleaned, previous, source)
    saved = save_page(client, cid, page, previous=previous)
    page_ok = getattr(page, "outcome", None) == "ok" and bool((getattr(page, "text", "") or "").strip())
    if saved is not None and page_ok:
        stats.page_stored += 1
    else:
        stats.page_failed += 1
    if saved is None:                              # no stored row (database trouble): no decision either
        return
    protected = row.get("description_quality") == PROTECTED_QUALITY
    stored = saved.stored
    cur_fp = stored.fingerprint if (stored is not None and page_ok) else None
    old_fp = stored.desc_fingerprint if stored is not None else None
    old_outcome = (stored.desc_outcome if stored is not None else None) or ""
    due = old_outcome.startswith(("flagged:", "queued:"))
    is_new = existing is None

    if (not protected and not is_new and page_ok and previous is not None and old_fp and cur_fp and old_fp != cur_fp
            and not due and not _scrape_read(previous.how) and _scrape_read(getattr(page, "how", None))):
        # M6 / N3: the stored fingerprint came from another read path (the trial's httpx / browser text) and the page
        # was just stored from the scrape's own read: the first scrape read of the row is not a page change.
        # Re-anchor, keep the outcome, no AI. This runs whenever the page is stored, whether or not
        # DESCRIPTION_AT_SCRAPE is on (nightly CI stores the page with AT_SCRAPE off; without this the next batch
        # saw page_changed and force-rewrote every approved row).
        mark_decided(client, cid, fingerprint=cur_fp, outcome=old_outcome or "rewritten")
        stats.reanchored += 1
        stats.entries.append(_entry(row, "reanchored", "none", None, 0, 0, 0.0, bool(row.get("description")),
                                    bool(row.get("description"))))
        return
    if not at_scrape_on():
        return
    if protected:
        # the owner coded this row wrong-information: never refilled by an automatic path (page stored above)
        stats.protected += 1
        stats.entries.append(_entry(row, "protected", "protected", None, 0, 0, 0.0, bool(row.get("description")),
                                    bool(row.get("description"))))
        return

    row["_society"] = (source or {}).get("society")
    if prices is None:
        prices = _load_prices(client, cid)

    if not page_ok:
        _without_page(client, cid, row, page, prices, stats, llm, cur_fp, is_new, prev=stored)
        return

    if is_new:
        kind, force = "new", True
    elif old_fp and cur_fp and old_fp != cur_fp:
        kind, force = "changed", True
    elif retry_state(stored, cur_fp) in (_store_mod.WAITING, _store_mod.GAVE_UP):
        # a failed attempt at this page text: inside its cooldown or out of tries - no AI, nothing written
        gave_up = retry_state(stored, cur_fp) == _store_mod.GAVE_UP
        stats.gave_up += gave_up
        stats.waiting += not gave_up
        stats.entries.append(_entry(row, "gave_up" if gave_up else "waiting", "none", None, 0, 0, 0.0,
                                    bool(row.get("description")), bool(row.get("description"))))
        return
    elif _store_mod.failed(stored):
        # a failed attempt that is due again (cooldown passed / legacy / gave up long ago): forced when that attempt was forced
        # (page change, flagged, new event), else an OK text costs no AI
        kind, force = "broken", _store_mod.was_forced(stored)
    elif old_fp and old_fp == cur_fp and not due:
        stats.unchanged += 1
        stats.entries.append(_entry(row, "unchanged", "none", None, 0, 0, 0.0,
                                    bool(row.get("description")), bool(row.get("description"))))
        return
    elif due:
        kind, force = "broken", True
    else:
        kind, force = "broken", False        # becomes 'already_ok' when the stored text passes the code check

    needs_ai = _needs_ai(row, page, prices, force)
    if needs_ai and _ai_closed(stats):
        stats.queued += 1
        mark_decided(client, cid, fingerprint=None, outcome=f"queued:{kind}")
        stats.entries.append(_entry(row, kind, "queued", None, 0, 0, 0.0, bool(row.get("description")),
                                    bool(row.get("description"))))
        return
    if needs_ai:
        stats.ai_rows += 1
        if llm is None:
            llm = stats.llm if stats.llm is not None else _make_llm(stats)
    res = process_row(row, page=page, llm=llm if needs_ai else None, prices=prices, force=force, source=source,
                      no_ai=not needs_ai)
    _account(stats, res)
    if res.code == "rejected_by_check":                          # the only trace of why a page with text got no description
        logger.info(f"description_scrape: id={cid} refused: {'; '.join(res.checks.get('final_issues') or [])[:300]}")
    if needs_ai:
        _track_ai(stats, res)
    _finish(client, cid, row, res, kind, cur_fp, stats, is_new, prev=stored, forced=force)


def _scrape_read(how) -> bool:
    return str(how or "").startswith("scrape")


def _ai_closed(stats: DescriptionStats) -> bool:
    """True when this source run may send no more rows to the AI: row cap, time budget or circuit breaker."""
    if stats.ai_stop is None and stats.ai_seconds >= max_seconds():
        stats.ai_stop = "time"
    return stats.ai_rows >= max_ai() or stats.ai_stop is not None


def _track_ai(stats: DescriptionStats, res) -> None:
    """Circuit breaker: BREAKER_FAILURES transient failures in a row close the AI for the rest of the source run."""
    if getattr(res, "code", None) in TRANSIENT_CODES:
        stats.ai_fail_streak += 1
        if stats.ai_fail_streak >= BREAKER_FAILURES and stats.ai_stop is None:
            stats.ai_stop = "breaker"
            logger.warning(f"description_scrape: {stats.ai_fail_streak} transient AI failures in a row, "
                           f"AI stopped for this source run")
    else:
        stats.ai_fail_streak = 0


def _fail(client, cid, cur_fp, code, prev, forced=False) -> None:
    """Record one failed attempt (description_store.record_failure); `prev` = the stored row the decision was made on;
    `forced` = the attempt ran with force=True (its retry is forced too)."""
    if prev is _UNSET:
        record_failure(client, cid, fingerprint=cur_fp, code=code, forced=forced)
    else:
        record_failure(client, cid, fingerprint=cur_fp, code=code, previous=prev, forced=forced)


def _mark_blank(client, cid, code, cur_fp, kind="broken", prev=_UNSET, forced=False) -> None:
    """After a blank was written: a blank that carries a failure code is a failed attempt ('left:<code>' at the current
    fingerprint, attempts + 1: description_store.record_failure), like the batch; an unbudgeted AI row is queued for the
    nightly queue (not an attempt); a blank with no code is a decision ('blank')."""
    if code == NOT_BUDGETED:
        mark_decided(client, cid, fingerprint=None, outcome=f"queued:{kind}")
    elif code:
        _fail(client, cid, cur_fp, code, prev, forced)
    else:
        mark_decided(client, cid, fingerprint=cur_fp, outcome="blank")


def _make_llm(stats: DescriptionStats):
    stats.llm = make_llm()
    return stats.llm


def _without_page(client, cid, row, page, prices, stats, llm, cur_fp, is_new, prev=_UNSET) -> None:
    """The page could not be read as the event's own text: no AI is possible. process_row only blanks hard junk or
    keeps an OK text; the stored decision (desc_fingerprint / desc_outcome) is left as it is."""
    res = process_row(row, page=page, llm=None, prices=prices, force=False, source=None, no_ai=True)
    _account(stats, res)
    before = after = bool(row.get("description"))
    action, code = res.action, res.code
    if action == "blank":
        if _write(client, cid, row, None, "blanked", res.reason):
            after = False
            stats.blanked += 1
            _mark_blank(client, cid, code, cur_fp, prev=prev)
        else:
            action, code = "left", "write_failed"
            stats.left[code] += 1
    elif action == "unchanged_ok":
        stats.already_ok += 1
    else:
        code = code or "fetch_failed"
        stats.left[code] += 1
        if is_new:
            stats.new_failed += 1
    stats.entries.append(_entry(row, "new" if is_new else "broken", action, code, res.calls, res.tokens,
                                res.seconds, before, after))


def _account(stats: DescriptionStats, res) -> None:
    stats.ai_calls += int(getattr(res, "calls", 0) or 0)
    stats.ai_tokens += int(getattr(res, "tokens", 0) or 0)
    stats.ai_seconds += float(getattr(res, "seconds", 0.0) or 0.0)


def _write(client, cid, row, new_text: Optional[str], quality: str, reason: str) -> bool:
    run_id = f"scrape-{datetime.now(timezone.utc).strftime('%Y%m%d')}"
    try:
        return bool(write_with_backup(client, cid, old_text=row.get("description"), new_text=new_text,
                                      new_quality=quality, run_id=run_id, reason=reason))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_scrape: write for {cid} failed: {type(e).__name__}: {e}")
        return False


def _finish(client, cid, row, res, kind, cur_fp, stats, is_new, prev=_UNSET, forced=False) -> None:
    before = bool(row.get("description"))
    after = before
    code = res.code
    action = res.action
    if code == NOT_BUDGETED:
        # no AI was budgeted for this row but it needs one (an assess/process_row disagreement): queue it. Hard junk the
        # row carried is still blanked.
        if action == "blank" and _write(client, cid, row, None, "blanked", res.reason):
            after = False
            stats.blanked += 1
        stats.queued += 1
        mark_decided(client, cid, fingerprint=None, outcome=f"queued:{kind}")
        stats.entries.append(_entry(row, kind, "queued", code, res.calls, res.tokens, res.seconds, before, after))
        return
    if action == "rewritten" and res.new_text and _store_mod.same_text(row.get("description"), res.new_text):
        # the AI returned the text already stored: write_with_backup refuses old == new, so without this the row would be a
        # write_failed with nothing recorded and one AI call every night. Decided at the fingerprint: success.
        stats.already_ok += 1
        mark_decided(client, cid, fingerprint=cur_fp, outcome="unchanged_ok")
        stats.entries.append(_entry(row, "already_ok", "unchanged_ok", None, res.calls, res.tokens, res.seconds, before, after))
        return
    if action == "rewritten" and res.new_text:
        if _write(client, cid, row, res.new_text, "rewritten", res.reason):
            after = True
            if kind == "new":
                stats.new_written += 1
            elif kind == "changed":
                stats.changed_rewritten += 1
            else:
                stats.broken_rewritten += 1
        else:                                  # the row changed under us (or the backup failed): retry next run
            code, action = "write_failed", "left"
            stats.left[code] += 1
            if kind == "new":
                stats.new_failed += 1
            stats.entries.append(_entry(row, kind, action, code, res.calls, res.tokens, res.seconds, before, after))
            return
        mark_decided(client, cid, fingerprint=cur_fp, outcome="rewritten")
    elif action == "blank":
        if _write(client, cid, row, None, "blanked", res.reason):
            after = False
            stats.blanked += 1
            _mark_blank(client, cid, code, cur_fp, prev=prev, forced=forced)
        else:
            code, action = "write_failed", "left"
            stats.left[code] += 1
    elif action == "unchanged_ok":
        stats.already_ok += 1
        mark_decided(client, cid, fingerprint=cur_fp, outcome="unchanged_ok")
    else:                                      # 'left'
        code = code or "llm_error"
        stats.left[code] += 1
        if kind == "new":
            stats.new_failed += 1
        _fail(client, cid, cur_fp, code, prev, forced)
    stats.entries.append(_entry(row, kind if action != "unchanged_ok" else "already_ok", action, code,
                                res.calls, res.tokens, res.seconds, before, after))
