"""Description fixer — extract 30-50 word summary from source page.

Strategy:
  1. Strip site chrome (nav/header/footer/cookie/breadcrumb) from the HTML when
     available, then collect clean candidates: meta/og description first, then
     <main>/<article> paragraphs. Without HTML, fall back to line/sentence
     candidates from the flattened page text.
  2. LLM: summarise ONLY the cleaned candidate text.
  3. Validate every candidate (scraped or LLM) with _is_clean(); on rejection
     write nothing (None) — null is better than chrome (HQ LESSONS #4).
  4. Publish gate (TICKET_DESCRIPTIONS H2): the text that would be written must also pass the shared
     quality check (no broken reason) AND the owner's style (2-3 sentences, 40-80 words, no logistics),
     else nothing is written. A row deliberately blanked (description_quality + description_checked_at
     set) is never refilled here; only the flag-gated rewrite path below touches it.
"""

from __future__ import annotations
import html as _html
import logging
import re
from typing import Callable, List, Optional, Tuple

from description_boilerplate import is_boilerplate
import description_quality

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

_STRIP_BLOCK_RE = re.compile(
    r"(?is)<(script|style|svg|noscript|nav|header|footer|aside|form|template|"
    r"iframe|button|select)\b.*?</\1\s*>")
_STRIP_CLASS_RE = re.compile(
    r"""(?is)<(div|section|ul|ol|p|span)\b[^>]*(?:class|id)=["'][^"']*"""
    r"""(?:cookie|consent|gdpr|breadcrumb|menu|navbar|nav-|sidebar|banner|"""
    r"""skip-link|social|share)[^"']*["'][^>]*>.*?</\1\s*>""")

_OVERVIEW_MARKERS = (
    "overview", "about this", "about the", "summary", "event description",
    "event summary", "key information",
)


def _meta(html: str, name: str) -> Optional[str]:
    for rx in (rf"""<meta\b[^>]*(?:property|name)=["']{name}["'][^>]*content=["']([^"']*)""",
               rf"""<meta\b[^>]*content=["']([^"']*)["'][^>]*(?:property|name)=["']{name}["']"""):
        m = re.search(rx, html or "", re.I)
        if m:
            return _norm(_html.unescape(m.group(1))) or None
    return None


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


def _strip_tags(h: str) -> str:
    return _norm(_html.unescape(re.sub(r"<[^>]+>", " ", h)))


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


def _html_candidates(html: str) -> List[str]:
    """Meta description first, then paragraphs of <main>/<article> after chrome strip."""
    out: List[str] = []
    for name in ("description", "og:description"):
        m = _meta(html, name)
        if m:
            out.append(m)
    body = _STRIP_BLOCK_RE.sub(" ", html or "")
    body = _STRIP_CLASS_RE.sub(" ", body)
    for tag in ("main", "article"):
        m = re.search(rf"(?is)<{tag}\b[^>]*>(.*)</{tag}\s*>", body)
        if m:
            body = m.group(1)
            break
    for pm in re.finditer(r"(?is)<p\b[^>]*>(.*?)</p\s*>", body):
        t = _strip_tags(pm.group(1))
        if t:
            out.append(t)
    return out


def _text_candidates(text: str) -> List[str]:
    """Candidates from flattened page text: lines, else sentence groups."""
    lines = [_norm(l) for l in re.split(r"\n+", text or "") if _norm(l)]
    if len(lines) < 2:
        sents = re.split(r"(?<=[.!?])\s+", _norm(text))
        lines = [" ".join(sents[i:i + 2]) for i in range(0, len(sents), 2)]
    return lines


def _candidates(row: dict, page_text: str) -> List[str]:
    html = row.get("_page_html") or ""
    cands = _html_candidates(html) if html else []
    cands += _text_candidates(page_text)
    return [c for c in cands if _is_clean(c)]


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


def _publishable(text: Optional[str], row: dict) -> bool:
    """check_description has no BROKEN reason AND the text passes the owner's style."""
    if not text:
        return False
    soc = _own_society(row)
    try:
        res = description_quality.check_description(
            text, title=str(row.get("conference_name") or ""), start_date=row.get("start_date"),
            end_date=row.get("end_date"), city=row.get("city"), venue_name=row.get("venue_name"),
            strict_style=True, organiser=[soc] if soc else ())
    except Exception:  # noqa: BLE001 - an unreadable check means: write nothing
        return False
    if res.reason in description_quality.BROKEN_REASONS:
        return False
    return description_quality.passes_style(text, city=row.get("city"), venue_name=row.get("venue_name"),
                                            title=str(row.get("conference_name") or ""))


def fix_description(
    row: dict,
    page_text: str,
    llm_call: Callable[[str], Optional[str]],
) -> Tuple[Optional[str], Optional[str]]:
    rid = row.get("id")
    if is_deliberately_blank(row):
        logger.info(f"description: {rid} deliberately blanked, not refilled")
        return None, None
    clean = _candidates(row, page_text)
    if not clean:
        logger.info(f"description: no clean candidate for {rid}")
        return None, None

    # Meta/first clean paragraph is the heuristic answer; the LLM only sees
    # cleaned body text and its output is re-validated.
    chunk = " ".join(clean[:6])[:2500]
    title = row.get("conference_name") or ""
    prompt = f"""Summarise this medical event in 40-70 words (2-3 sentences), using ONLY the supplied text.
Plain prose, no markdown, no headings. Do not mention dates, fees, venue or registration.

EVENT TITLE: {title}

PAGE TEXT:
{chunk}

Respond with ONLY the summary, nothing else."""

    raw = llm_call(prompt)
    if raw:
        candidate = _norm(raw.strip().strip("`"))
        if _is_clean(candidate) and _publishable(candidate, row):
            return candidate, "llm_overview"
    # Heuristic: whole sentences from the leading clean paragraphs (never a character slice).
    from extractors.description_text import cut_at_sentence
    fallback = cut_at_sentence(" ".join(clean[:3]), 480)
    if fallback and _is_clean(fallback) and _publishable(fallback, row):
        return fallback, "heuristic_overview"
    logger.info(f"description: no publishable candidate for {rid}")
    return None, None


# ── Capped nightly rewrite (TICKET_DESCRIPTIONS Fix 5) ───────────────────────────
# Behind DESCRIPTION_REWRITE=1 (default OFF until the owner approves the sample). Runs the SAME
# function as tools/rewrite_descriptions.py (description_rewrite.process_row) on a capped batch of
# the source's rows that fail the shared quality check, new / changed rows first.
import os
import time
from datetime import datetime

REWRITE_CAP_DEFAULT = 5          # rows per source per night (Level 2 decision, 2026-12-05)


def rewrite_enabled() -> bool:
    return os.environ.get("DESCRIPTION_REWRITE", "").strip() == "1"


def rewrite_cap() -> int:
    try:
        return max(0, int(os.environ.get("DESCRIPTION_REWRITE_CAP", REWRITE_CAP_DEFAULT)))
    except ValueError:
        return REWRITE_CAP_DEFAULT


def _freshness(row: dict) -> str:
    return str(row.get("updated_at") or row.get("last_seen_at") or row.get("created_at") or "")


def select_rewrite_rows(conferences: List[dict], prices_by_conf: dict, cap: int) -> List[dict]:
    """Rows failing the check, most recently created/changed first, at most `cap`."""
    from description_rewrite import row_fails_check
    failing = [r for r in conferences
               if not is_deliberately_blank(r)
               and row_fails_check(r, [t.get("price_gbp") for t in prices_by_conf.get(r["id"], [])
                                      if t.get("price_gbp") is not None])]
    failing.sort(key=_freshness, reverse=True)
    return failing[:cap]


MIN_ROW_BUDGET_S = 60.0     # a row needs a fetch + up to two LLM calls: do not start one with less left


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
                  client=None, writer=None, run_id: Optional[str] = None) -> List[dict]:
    """Rewrite up to `cap` failing rows with description_rewrite.process_row (the same function as
    tools/rewrite_descriptions.py). `patch(conference_id, "description", value, expected=old)` is the runner's
    compare-and-swap write. Returns one log dict per row handled. Never raises.
    action 'rewritten' -> the checked text is written (code 'ok'); 'blank' -> NULL (code 'blanked': the page has
    no usable text, or a junk text could not be fixed); 'left' -> untouched (a kept non-junk text is coded with
    its reason); 'unchanged_ok' -> coded 'ok'. Rows already deliberately blanked are never selected. Skips a row
    when fewer than MIN_ROW_BUDGET_S remain in the source budget."""
    from description_rewrite import process_row, row_fails_check, make_llm
    cap = rewrite_cap() if cap is None else cap
    if cap <= 0:
        return []
    batch = select_rewrite_rows(conferences, prices_by_conf, cap)
    if not batch:
        return []
    # Every write goes through description_backup.write_with_backup (30-day backup + CAS); without a client
    # (or an injected writer) nothing is written.
    if writer is None:
        from description_backup import write_with_backup as writer
        if client is None:
            try:
                from supabase import create_client
                client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
            except Exception as e:  # noqa: BLE001
                logger.warning(f"description rewrite: no database client for backups ({type(e).__name__}); batch skipped")
                return []
    run_id = run_id or f"nightly-{datetime.utcnow().date().isoformat()}"
    llm = llm or make_llm()
    if time_left is None:
        try:
            from remediator.explorer import get_source_deadline
            time_left = lambda: (None if get_source_deadline() is None else get_source_deadline() - time.time())  # noqa: E731
        except Exception:  # noqa: BLE001
            time_left = lambda: None  # noqa: E731
    if pace is None:
        def pace(url):
            try:
                import robots_gate
                robots_gate.pace(url)
            except Exception:  # noqa: BLE001
                pass
    if page_getter is None and (fetch is not None or robots_ok is not None):
        def page_getter(row, *, source=None, browser=None):  # noqa: E306
            from description_pages import get_event_page
            return get_event_page(row, source=source, browser=browser, robots_ok=robots_ok, fetch=fetch)
    log: List[dict] = []
    for r in batch:
        if stop():
            break
        left = time_left()
        if left is not None and left < MIN_ROW_BUDGET_S:
            logger.info(f"description rewrite: {left:.0f}s of source budget left, stopping the batch")
            break
        url = r.get("source_url") or ""
        prices = [t.get("price_gbp") for t in prices_by_conf.get(r["id"], []) if t.get("price_gbp") is not None]
        reason = row_fails_check(r, prices)
        if url:
            pace(url)
        soc = _own_society(r)
        res = process_row({**r, "_society": soc} if soc else r, source={"id": r.get("source_id")}, llm=llm,
                          prices=prices, page_getter=page_getter)
        entry = {**res.log_fields(r["id"]), "check": reason, "applied": "left"}
        if res.action == "rewritten":
            ok = writer(client, r["id"], old_text=r.get("description"), new_text=res.new_text,
                        new_quality="rewritten", run_id=run_id, reason=res.reason or "rewritten")
            entry["applied"] = "written" if ok else "skipped_changed"
        elif res.action == "blank":
            ok = writer(client, r["id"], old_text=r.get("description"), new_text=None,
                        new_quality="blanked", run_id=run_id, reason=res.reason or "blank")
            entry["applied"] = "nulled" if ok else "skipped_changed"
        elif res.action == "unchanged_ok":
            entry["applied"] = "kept"
            _write_code(patch, r, "ok")
        elif res.reason.startswith("kept"):
            entry["applied"] = "kept"
            if reason:
                _write_code(patch, r, reason)
        logger.info(f"description rewrite {entry}")
        log.append(entry)
    return log
