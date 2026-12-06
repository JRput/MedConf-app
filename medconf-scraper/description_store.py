"""Stored main text of each event's page + its fingerprint (TICKET_DESCRIPTIONS owner update 2, round C).

The scraper already reads every event's page; description_pages.page_for_scrape() turns that HTML into the event's
own main text, and save_page() stores it here with a fingerprint. The description rewrite then works from the stored
text (no second fetch) and only when the fingerprint moved. Brief F reuses the same table.

Table: public.event_page_text (migration 20261206000000, service role only), one row per conference:
  conference_id PK -> conferences ON DELETE CASCADE, url, how, outcome (ok | no_usable_text | refused | fetch_failed),
  detail, main_text, fingerprint, fetched_at, text_changed_at, desc_fingerprint, desc_outcome, desc_decided_at,
  desc_attempts (migration 20261206000001: failed description attempts at the current page text),
  source_text, source_text_from, source_text_at (migration 20261206000002: the text an extractor / the community path /
  a tool found; INPUT to the description writer, never published as it is).

Retry rule for failed description attempts (owner 2026-12-06; ONE implementation shared by description_scrape,
description_batch and the remediator's nightly fill - see record_failure / retry_state / is_due):
  * a failed attempt (a FAILURE code, transient or not) is recorded as desc_outcome 'left:<code>' at the CURRENT page
    fingerprint with desc_attempts + 1 and desc_decided_at = now (record_failure);
  * a 'left:*' row is due again when the page fingerprint moved (attempts restart at 1 on that attempt) OR when it has
    fewer than MAX_ATTEMPTS (3) attempts and the last one is older than the cooldown (DESCRIPTION_RETRY_COOLDOWN_HOURS,
    default 20: 'next night'). After 3 tries it is remembered until the page changes (no AI);
  * a success (rewritten / unchanged_ok / a blank that carries no failure code) resets desc_attempts to 0;
  * 'queued:*' / ai_not_budgeted / budget carry-over are NOT attempts (nothing was tried);
  * FORCED attempts (FV-E2): a failed attempt that ran with force=True (page change, 'flagged:*', a new event, --ids) is
    recorded as 'left:<code>:forced' and retried with force=True - a stale text that passes the code check is not kept for
    good because the forced rewrite timed out. `was_forced(sp)` reads the suffix; record_failure keeps it sticky;
  * 'gave up' is not 'never again' (FV-E2, foreman decision): after MAX_ATTEMPTS tries at one page text the row is due again
    once its last attempt is older than DESCRIPTION_GAVE_UP_DAYS (default 14, the fact-check's re-flag interval) with its
    attempts reset (state DUE_REVIVED; the next failure counts as try 1). A page change makes it due at once, as before.

Source text (owner update 3, 2026-12-06): only the description writer publishes `conferences.description`. Whatever description
text an extractor, the remediator, the community path or a tool finds is stored here by save_source_text() as INPUT. The
writer reads the stored page main text first and falls back to the source text only when no main text is stored
(as_page_result, how 'stored:source_text'). Source text never changes the page fingerprint.

Rules
  * the fingerprint is a hash of the NORMALISED main text, which description_pages has already cleaned of menus,
    footers, cookie widgets, availability counters, call-to-action lines and session / date grids - so noise never
    moves it and a changed prose sentence always does;
  * a failed read (anything but outcome 'ok') updates outcome / detail / fetched_at ONLY: the last good main_text,
    fingerprint, url and how stay;
  * every database error is logged and swallowed (callers carry on): nothing here may fail a scrape.
"""
from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import unicodedata
from dataclasses import dataclass, fields, replace
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional

from description_pages import PageResult

logger = logging.getLogger(__name__)

TABLE = "event_page_text"
CHUNK = 200
MAX_ATTEMPTS = 3
DEFAULT_COOLDOWN_HOURS = 20.0
DEFAULT_GAVE_UP_DAYS = 14.0
MIN_COOLDOWN_HOURS = 1.0         # N7: an env value below this (0, negative) can never switch the retry memory off
MIN_GAVE_UP_DAYS = 1.0
SOURCE_TEXT_HOW = "source_text"   # PageResult.how (after 'stored:') of a page result built from the source text
SOURCE_TEXT_MAX = 8000            # = description_pages.MAX_TEXT
FORCED_SUFFIX = ":forced"
NOT_ATTEMPT_CODES = ("ai_not_budgeted",)      # asked for the AI the caller did not budget: queued, never an attempt
LEFT_PREFIX = "left:"
_UNSET = object()

_QUOTES = {ord(c): "'" for c in "‘’‚‛′´`"}
_QUOTES.update({ord(c): '"' for c in "“”„‟″"})
_DASHES = {ord(c): "-" for c in "‐‑‒–—―−"}


def normalise(text: str) -> str:
    """Lower-case, NFKC, typographic quotes / dashes unified, zero-width characters dropped, whitespace collapsed."""
    t = unicodedata.normalize("NFKC", text or "")
    t = re.sub("[​‌‍⁠﻿]", "", t)
    t = t.translate(_QUOTES).translate(_DASHES).lower()
    return re.sub(r"\s+", " ", t).strip()


def fingerprint(main_text: Optional[str]) -> Optional[str]:
    """sha256 hex of the normalised text; None for empty text."""
    n = normalise(main_text or "")
    return hashlib.sha256(n.encode("utf-8")).hexdigest() if n else None


@dataclass
class StoredPage:
    conference_id: int
    url: Optional[str] = None
    how: Optional[str] = None
    outcome: str = "fetch_failed"
    detail: Optional[str] = None
    main_text: Optional[str] = None
    fingerprint: Optional[str] = None
    fetched_at: Optional[str] = None
    text_changed_at: Optional[str] = None
    desc_fingerprint: Optional[str] = None
    desc_outcome: Optional[str] = None
    desc_decided_at: Optional[str] = None
    desc_attempts: Optional[int] = 0
    source_text: Optional[str] = None
    source_text_from: Optional[str] = None
    source_text_at: Optional[str] = None


@dataclass
class SaveResult:
    stored: StoredPage
    changed: bool        # a previous fingerprint existed and the new one differs
    first: bool          # there was no previous fingerprint (first good read of this event)


_FIELDS = tuple(f.name for f in fields(StoredPage))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _from_row(r: dict) -> StoredPage:
    sp = StoredPage(**{k: r.get(k) for k in _FIELDS})
    sp.desc_attempts = int(sp.desc_attempts or 0)        # a row from before the migration / a fake: 0
    return sp


def _select(client, ids: List[int]) -> Dict[int, StoredPage]:
    """Stored rows for `ids` (chunks of 200). Raises on a database error."""
    out: Dict[int, StoredPage] = {}
    ids = [int(i) for i in ids]
    for i in range(0, len(ids), CHUNK):
        chunk = ids[i:i + CHUNK]
        rows = client.table(TABLE).select("*").in_("conference_id", chunk).execute().data or []
        for r in rows:
            sp = _from_row(r)
            out[sp.conference_id] = sp
    return out


def load(client, ids: Iterable[int]) -> Dict[int, StoredPage]:
    """{conference_id: StoredPage} for the ids that have a stored row. A database error is logged: {} (or the
    chunks read so far)."""
    ids = list(dict.fromkeys(int(i) for i in ids))
    out: Dict[int, StoredPage] = {}
    for i in range(0, len(ids), CHUNK):
        try:
            out.update(_select(client, ids[i:i + CHUNK]))
        except Exception as e:  # noqa: BLE001
            logger.warning("description_store.load failed for %d ids: %s", len(ids[i:i + CHUNK]), e)
    return out


def load_strict(client, ids: Iterable[int]) -> Dict[int, StoredPage]:
    """Like load(), but a database error RAISES (a caller that must tell 'no row' from 'could not read' uses this)."""
    ids = list(dict.fromkeys(int(i) for i in ids))
    out: Dict[int, StoredPage] = {}
    for i in range(0, len(ids), CHUNK):
        out.update(_select(client, ids[i:i + CHUNK]))
    return out


def same_text(a: Optional[str], b: Optional[str]) -> bool:
    """Both texts present and equal after collapsing whitespace (case and wording differences are real changes)."""
    na, nb = " ".join((a or "").split()), " ".join((b or "").split())
    return bool(na) and na == nb


def as_page_result(sp: Optional[StoredPage]) -> Optional[PageResult]:
    """The stored text as a PageResult for the rewrite (no fetch), or None when no usable text is stored. The page's main
    text comes first; when there is none, the source text (what an extractor / the community path found) is the text to write
    from, marked by how = 'stored:source_text' so reports can tell - unless the stored read was a refusal (is_refusal): a
    refused page stays refused."""
    if sp is None:
        return None
    if sp.main_text:
        return PageResult("ok", sp.main_text, sp.url, f"stored:{sp.how}")
    if (sp.source_text or "").strip() and not is_refusal(sp):
        return PageResult("ok", sp.source_text, sp.url, f"stored:{SOURCE_TEXT_HOW}")
    return None


_REFUSAL_DETAIL_RX = re.compile(r"(?i)page_refused|rejected:|other[_ -]?year|other[_ -]?edition")


def is_refusal(sp: Optional[StoredPage]) -> bool:
    """The stored page read was REFUSED (outcome 'refused' / any 'rejected:*', other-year, other-edition detail): the page is not
    this event's, so no text may stand in for it - the source text is not offered as an ok page then (FV-G)."""
    if sp is None:
        return False
    return sp.outcome == "refused" or bool(_REFUSAL_DETAIL_RX.search(sp.detail or ""))


def save_page(client, conference_id: int, page: PageResult, *,
              previous: Optional[StoredPage] = None) -> Optional[SaveResult]:
    """Store a page read.

    outcome 'ok': upsert url / how / outcome / detail / main_text / fingerprint / fetched_at; text_changed_at is set to now
    when the fingerprint differs from the previous one or this is the first good read, else left alone.
    `changed` = a previous fingerprint existed and differs; `first` = there was none.
    Any other outcome: outcome / detail / fetched_at only (a row with NULL text is inserted when there is none); the last
    good text, fingerprint, url and how are never touched, and changed / first are both False (they describe the text).
    `previous` None -> the stored row is read first. A database error: warning + None.
    """
    try:
        cid = int(conference_id)
        if previous is None:
            previous = _select(client, [cid]).get(cid)
        now = _now()
        if page.outcome != "ok" or not (page.text or "").strip():
            outcome = page.outcome if page.outcome in ("no_usable_text", "refused", "fetch_failed") else "fetch_failed"
            patch = {"outcome": outcome, "detail": page.detail, "fetched_at": now}
            if previous is None:
                row = {"conference_id": cid, "url": page.url, "how": page.how, **patch}
                client.table(TABLE).insert(row).execute()
                return SaveResult(_from_row(row), changed=False, first=False)
            client.table(TABLE).update(patch).eq("conference_id", cid).execute()
            return SaveResult(replace(previous, **patch), changed=False, first=False)
        fp = fingerprint(page.text)
        old_fp = previous.fingerprint if previous else None
        first = old_fp is None
        changed = (not first) and fp != old_fp
        row = {"conference_id": cid, "url": page.url, "how": page.how, "outcome": "ok", "detail": page.detail,
               "main_text": page.text, "fingerprint": fp, "fetched_at": now}
        if first or changed:
            row["text_changed_at"] = now
        client.table(TABLE).upsert(row, on_conflict="conference_id").execute()
        base = previous if previous is not None else StoredPage(conference_id=cid)
        return SaveResult(replace(base, **{k: v for k, v in row.items() if k != "conference_id"}), changed, first)
    except Exception as e:  # noqa: BLE001
        logger.warning("description_store.save_page failed for %s: %s", conference_id, e)
        return None


def _write_marker(client, conference_id: int, patch: dict) -> bool:
    """Set `patch` on the conference's stored row; when there is none (the page was never stored) insert one with
    outcome 'not_read' and no text, so the marker exists. True only when a row was written."""
    cid = int(conference_id)
    got = client.table(TABLE).update(patch).eq("conference_id", cid).execute().data
    if got:
        return True
    try:
        client.table(TABLE).insert({"conference_id": cid, "outcome": "not_read", **patch}).execute()
        return True
    except Exception as e:  # noqa: BLE001 - maybe a concurrent writer created the row between the two calls
        logger.info("description_store marker insert for %s failed (%s); retrying as an update", cid, type(e).__name__)
    return bool(client.table(TABLE).update(patch).eq("conference_id", cid).execute().data)


def save_source_text(client, conference_id: int, text: Optional[str], origin: str) -> bool:
    """Store `text` (what an extractor / the community path / a tool found as the event's description) as SOURCE TEXT: input to
    the description writer, never published as it is. Whitespace is normalised; empty text writes nothing. An existing row gets
    source_text / source_text_from / source_text_at only (its outcome, main_text and decision are never touched); a conference
    with no stored row gets one with outcome 'not_read' (as the decision markers do). The same text again writes nothing.
    True when the source text is stored after the call (written or already there); never raises (a database error, or the
    migration not applied yet, is logged: False)."""
    try:
        clean = " ".join(str(text or "").split())[:SOURCE_TEXT_MAX]
        if not clean:
            return False
        cid = int(conference_id)
        rows = client.table(TABLE).select("conference_id,source_text").eq("conference_id", cid).execute().data or []
        if rows and rows[0].get("source_text") == clean:
            return True
        return _write_marker(client, cid, {"source_text": clean, "source_text_from": str(origin or "")[:40] or None,
                                           "source_text_at": _now()})
    except Exception as e:  # noqa: BLE001
        logger.warning("description_store.save_source_text failed for %s: %s", conference_id, e)
        return False


def mark_decided(client, conference_id: int, *, fingerprint: Optional[str], outcome: str,
                 attempts: Optional[int] = None) -> bool:
    """Record that the description was decided at this text fingerprint (desc_fingerprint / desc_outcome /
    desc_decided_at / desc_attempts). `attempts` None: a success outcome (anything but 'left:*' / 'queued:*' / 'flagged:*')
    resets desc_attempts to 0, those three prefixes leave it alone; an int sets it (record_failure does). A conference with
    no stored row gets one (outcome 'not_read'). True only when a row was written; logs and returns False on a database
    error."""
    try:
        patch = {"desc_fingerprint": fingerprint, "desc_outcome": outcome, "desc_decided_at": _now()}
        if attempts is not None:
            patch["desc_attempts"] = int(attempts)
        elif not outcome.startswith((LEFT_PREFIX, "queued:", "flagged:")):
            patch["desc_attempts"] = 0
        return _write_marker(client, conference_id, patch)
    except Exception as e:  # noqa: BLE001
        logger.warning("description_store.mark_decided failed for %s: %s", conference_id, e)
        return False


# ---------------------------------------------------------------- the retry rule (one implementation, three paths)

def cooldown_hours() -> float:
    """Hours between two attempts at the same page text (DESCRIPTION_RETRY_COOLDOWN_HOURS, default 20 = next night)."""
    try:
        v = float(os.environ.get("DESCRIPTION_RETRY_COOLDOWN_HOURS", DEFAULT_COOLDOWN_HOURS))
    except ValueError:
        return DEFAULT_COOLDOWN_HOURS
    return max(MIN_COOLDOWN_HOURS, v) if math.isfinite(v) else DEFAULT_COOLDOWN_HOURS


def gave_up_days() -> float:
    """Days after which a row that gave up (MAX_ATTEMPTS tries at one page text) is due again (DESCRIPTION_GAVE_UP_DAYS, default 14)."""
    try:
        v = float(os.environ.get("DESCRIPTION_GAVE_UP_DAYS", DEFAULT_GAVE_UP_DAYS))
    except ValueError:
        return DEFAULT_GAVE_UP_DAYS
    return max(MIN_GAVE_UP_DAYS, v) if math.isfinite(v) else DEFAULT_GAVE_UP_DAYS


def is_attempt_code(code: Optional[str]) -> bool:
    """A failure code that counts as a tried (and failed) attempt. 'ai_not_budgeted' does not: the row was never tried."""
    return code not in NOT_ATTEMPT_CODES


def _parse_ts(v) -> Optional[datetime]:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def failed(sp: Optional[StoredPage]) -> bool:
    """The stored decision is a failed attempt ('left:<code>')."""
    return bool(sp is not None and (sp.desc_outcome or "").startswith(LEFT_PREFIX))


# retry_state values
NOT_FAILED = "not_failed"       # the stored decision is not a failed attempt: this policy has nothing to say
DUE_CHANGED = "due_changed"     # the page fingerprint moved since the failed attempt
DUE_LEGACY = "due_legacy"       # failed attempt stored without a fingerprint (legacy / unreadable page) and the page is readable now
DUE_COOLDOWN = "due_cooldown"   # same page, fewer than MAX_ATTEMPTS tries, the cooldown has passed
WAITING = "waiting"             # same page, fewer than MAX_ATTEMPTS tries, still inside the cooldown
GAVE_UP = "gave_up"             # MAX_ATTEMPTS tries at this page text: no more until the page changes or gave_up_days pass
DUE_REVIVED = "due_revived"     # gave up more than gave_up_days ago: tried again, with its attempts reset
_DUE = (NOT_FAILED, DUE_CHANGED, DUE_LEGACY, DUE_COOLDOWN, DUE_REVIVED)


def was_forced(sp: Optional[StoredPage]) -> bool:
    """The stored failed attempt ran with force=True ('left:<code>:forced'): its retry is forced too."""
    return bool(failed(sp) and (sp.desc_outcome or "").endswith(FORCED_SUFFIX))


def _gave_up_expired(sp: StoredPage, now: Optional[datetime] = None) -> bool:
    """A row with MAX_ATTEMPTS tries whose last attempt is older than gave_up_days (needs a timestamp)."""
    if int(sp.desc_attempts or 0) < MAX_ATTEMPTS:
        return False
    at = _parse_ts(sp.desc_decided_at)
    if at is None:
        return False
    return (now or datetime.now(timezone.utc)) - at >= timedelta(days=gave_up_days())


def retry_state(sp: Optional[StoredPage], cur_fp: Optional[str], now: Optional[datetime] = None) -> str:
    """Where a failed description attempt stands (see the module docstring). `cur_fp` is the page fingerprint now (None when
    the page cannot be read). Pure: no database, no AI."""
    if not failed(sp):
        return NOT_FAILED
    old_fp = sp.desc_fingerprint
    if old_fp and cur_fp and old_fp != cur_fp:
        return DUE_CHANGED
    if not old_fp and cur_fp:
        return DUE_LEGACY
    now = now or datetime.now(timezone.utc)
    if int(sp.desc_attempts or 0) >= MAX_ATTEMPTS:
        return DUE_REVIVED if _gave_up_expired(sp, now) else GAVE_UP
    at = _parse_ts(sp.desc_decided_at)
    if at is None:
        return DUE_COOLDOWN
    return DUE_COOLDOWN if now - at >= timedelta(hours=cooldown_hours()) else WAITING


def is_due(sp: Optional[StoredPage], cur_fp: Optional[str], now: Optional[datetime] = None) -> bool:
    """False only for a failed attempt that is waiting for its cooldown or gave up (and gave_up_days have not passed)."""
    return retry_state(sp, cur_fp, now) in _DUE


def failure_attempts(sp: Optional[StoredPage], fingerprint: Optional[str]) -> int:
    """desc_attempts after one more failed attempt at `fingerprint`: restarts at 1 when the page moved since the stored
    decision (both fingerprints known and different) or when the row had given up gave_up_days ago, else the stored count + 1."""
    if sp is None:
        return 1
    old_fp = sp.desc_fingerprint
    if old_fp and fingerprint and old_fp != fingerprint:
        return 1
    if _gave_up_expired(sp):
        return 1
    return int(sp.desc_attempts or 0) + 1


def record_failure(client, conference_id: int, *, fingerprint: Optional[str], code: Optional[str],
                   previous=_UNSET, store=None, forced: bool = False) -> bool:
    """Record one failed attempt: desc_outcome 'left:<code>', desc_fingerprint = the current page fingerprint (the stored
    one when the page could not be read now), desc_attempts + 1 (restarting at 1 when the page changed), desc_decided_at =
    now. `forced` = the attempt ran with force=True: the outcome gets the ':forced' suffix (sticky: a previous forced failure
    keeps it) and the retry is forced too. `previous` = the StoredPage read before this attempt (None = no row; omitted = read it here). `store` = the module
    (or test double) whose mark_decided does the write. A code that is not an attempt ('ai_not_budgeted') writes nothing and
    returns False. Logs and returns False on a database error."""
    if not is_attempt_code(code):
        return False
    store = store if store is not None else _self()
    try:
        if previous is _UNSET:
            previous = _select(client, [int(conference_id)]).get(int(conference_id))
        fp = fingerprint if fingerprint is not None else (previous.desc_fingerprint if previous is not None else None)
        suffix = FORCED_SUFFIX if (forced or was_forced(previous)) else ""
        return bool(store.mark_decided(client, conference_id, fingerprint=fp, outcome=f"{LEFT_PREFIX}{code or 'left'}{suffix}",
                                       attempts=failure_attempts(previous, fingerprint)))
    except Exception as e:  # noqa: BLE001
        logger.warning("description_store.record_failure failed for %s: %s", conference_id, e)
        return False


def _self():
    import sys
    return sys.modules[__name__]


def flag_for_rewrite(client, conference_id: int, reason: str) -> bool:
    """Make the event due for a rewrite regardless of its fingerprint: desc_fingerprint NULL, desc_outcome
    'flagged:<reason>', desc_attempts 0 (a new request starts with fresh tries). A conference with no stored row gets one
    (outcome 'not_read'). True only when a row was written; logs and returns False on a database error."""
    try:
        return _write_marker(client, conference_id, {"desc_fingerprint": None, "desc_outcome": f"flagged:{reason}",
                                                     "desc_attempts": 0})
    except Exception as e:  # noqa: BLE001
        logger.warning("description_store.flag_for_rewrite failed for %s: %s", conference_id, e)
        return False
