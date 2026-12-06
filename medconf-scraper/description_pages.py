"""The event's OWN page text for the description rewrite (TICKET_DESCRIPTIONS Phase B1).

    get_event_page(row, source=..., browser=...) -> PageResult

reads an event's page the way the scraper does:

  1. the source's extractor hook (`BaseExtractor.description_page_text`) when the extractor has
     a per-event data path that the plain page does not carry (Advance HE's wp-json feed, SCCM's
     calendar card, EANM's REST record, AACR's listing card, ...);
  2. otherwise the row's stored URLs (source_url, booking_url, same-host organiser_url) through
     `http_fetch.fetch_html` (httpx; the scraper's own User-Agent), with ONE render in a real
     browser (waits for client-side content) when the plain HTML carries no prose.

Both paths use the same gates: robots.txt (`robots_gate`, with its crawl-delay pacing),
the extractor's FORBIDDEN_HOSTS / DISCOVERY_ENABLED, and discovery's page identity rules. Nothing
is followed beyond the row's stored URLs and the source's own event API. No custom User-Agent.

Outcomes
  ok              text = cleaned main prose of THIS event's page (<= MAX_TEXT chars)
  no_usable_text  the page was read and genuinely has no prose (title-only / error page); `detail` says which
  refused         robots, forbidden host / discovery off, or a page that is demonstrably NOT this event
  fetch_failed    transient (blocked / timeout / transport): the caller leaves the row alone

Identity (own copy of the rewrite's rule, with one fix): a page whose main <h1> IS the event
(equal to the title, or the title plus a section word) is read from that <h1> down to the first
sibling-event heading after it. A related-events box or sidebar listing other events no longer
makes the event's own page "name another shell" (ACEP, RCPSG, RCPath false positives, 2026-12-05).
A genuinely shared page (a calendar carrying many events, SCCM) stays refused here; its
per-event text comes from the extractor hook.

Never raises. Reads the database only to learn the source's other titles (read-only, cached).
"""
from __future__ import annotations

import html as _html
import logging
import os
import re
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urldefrag, urlparse

from description_quality import _subject_tokens, _stem

logger = logging.getLogger(__name__)

MAX_TEXT = 8000
MIN_TEXT_CHARS = 200          # generic page: enough text to write from
MIN_PROSE_CHARS = 100         # ... of which running prose (a one-paragraph event page is a page)
MIN_HOOK_CHARS = 80           # extractor-provided per-event text (a card summary can be two sentences)
OUTCOMES = ("ok", "no_usable_text", "refused", "fetch_failed")


@dataclass
class PageResult:
    outcome: str                      # 'ok' | 'no_usable_text' | 'refused' | 'fetch_failed'
    text: Optional[str]               # cleaned main prose of THIS event's page, <= MAX_TEXT chars
    url: Optional[str]                # the page actually used
    how: str                          # 'extractor:<Class>', 'httpx', 'browser', ...
    detail: Optional[str] = None      # refusal / failure / no-text reason


# ---------------------------------------------------------------- text cleaning

_STRIP_BLOCK_RE = re.compile(
    r"(?is)<(script|style|svg|noscript|nav|header|footer|aside|template|"
    r"iframe|button|select|textarea|option|figure)\b.*?</\1\s*>")
_STRIP_CLASS_RE = re.compile(
    r"""(?is)<(div|section|ul|ol|p|span)\b[^>]*(?:class|id)=["'][^"']*"""
    r"""(?:cookie|consent|gdpr|breadcrumb|menu|navbar|nav-|sidebar|banner|"""
    r"""skip-link|social|share|related|newsletter)[^"']*["'][^>]*>.*?</\1\s*>""")
_LINE_CHROME_RE = re.compile(
    r"cookies?\b|privacy policy|terms (?:and|&|of)|accept all|all rights reserved|skip to|"
    r"become a member|log ?in\b|sign ?in\b|sign ?up|my account|subscribe|newsletter|follow us|"
    r"back to top|read more|click here|javascript|share this|copyright|©", re.I)
_BLOCK_SPLIT_RE = re.compile(
    r"(?i)</?(?:p|div|li|ul|ol|tr|td|th|table|h[1-6]|br|section|article|dd|dt|blockquote)\b[^>]*>")
_PRICE_LINE_RX = re.compile(
    r"(?:[£$€]|\b(?:GBP|USD|EUR|CHF|HKD|SGD|BRL)\s?)\s?\d|\b\d[\d,]*(?:\.\d{1,2})?\s?(?:GBP|USD|EUR|pounds|euros|dollars)\b", re.I)
_FEE_LABEL_RX = re.compile(
    r"(?i)^\W*(?:(?:non[- ]?)?members?|fellows?|trainees?|students?|retired|concession(?:s|ary)?|early[- ]?bird|late|"
    r"standard|delegates?|consultants?|nurses?|doctors?|all grades|full rate|day rate|international|uk)\b")
_FEE_TABLE_RX = re.compile(r"(?is)<table\b.*?</table\s*>")


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


def _meta(html: str, name: str) -> Optional[str]:
    for rx in (rf"""<meta\b[^>]*(?:property|name)=["']{name}["'][^>]*content=["']([^"']*)""",
               rf"""<meta\b[^>]*content=["']([^"']*)["'][^>]*(?:property|name)=["']{name}["']"""):
        m = re.search(rx, html or "", re.I)
        if m:
            return _norm(_html.unescape(m.group(1))) or None
    return None


def is_fee_line(line: str) -> bool:
    """A fee-table line: carries a currency amount, or is a short price-category label with no sentence
    in it. Such lines say who pays what, not what the event is."""
    if _PRICE_LINE_RX.search(line):
        return True
    words = line.split()
    return (len(words) <= 12 and not re.search(r"[.!?]\s*$", line) and bool(_FEE_LABEL_RX.match(line))
            and bool(re.search(r"(?i)\b(?:member|student|retired|concession|early|grades?|trainee|rate)", line)))


_PII_RX = re.compile(
    r"[\w.+-]+@[\w-]+\.[\w.-]+|https?://\S+|\bwww\.\S+|(?<!\d)(?:\+\d[\d ()-]{8,}|0\d{2,4}[ -]?\d{3,4}[ -]?\d{3,4})(?!\d)")
_TICKET_RX = re.compile(r"(?i)\b(?:non[- ]?member|member|standard|early[- ]?bird|delegate)s?\s+tickets?\b")


def scrub_sentences(t: str) -> str:
    """Drop the sentences that carry an e-mail address, a link or a phone number (contact details of
    individuals and registration links are not event content and must not reach the writer)."""
    if not _PII_RX.search(t):
        return t
    parts = re.split(r"(?<=[.!?])\s+", t)
    return " ".join(p for p in parts if not _PII_RX.search(p)).strip()


def _keep_line(t: str, seen: set) -> bool:
    from description_boilerplate import is_boilerplate
    if not t or t.lower() in seen or _TICKET_RX.search(t):
        return False
    if _LINE_CHROME_RE.search(t) or is_boilerplate(t) or is_fee_line(t):
        return False
    if len(t.split()) < 4 and not t.endswith((".", ":")) and len(t) < 40 and not t.isupper():
        return False                       # short link-like fragments
    return True


def _cap(lines: List[str], limit: int) -> str:
    out, n = [], 0
    for ln in lines:
        if n + len(ln) + 1 > limit:
            break
        out.append(ln)
        n += len(ln) + 1
    return "\n".join(out)


def clean_page_text(html: str, limit: int = MAX_TEXT) -> str:
    """Main text of a page: meta description, then the headings / paragraphs / list items of <main> or
    <article> with chrome removed. Plain lines, deduplicated, capped. When <main> / <article> is only a
    widget (a search box) and carries no prose, the whole chrome-stripped body is read instead."""
    meta_lines = [m for m in (_meta(html, n) for n in ("description", "og:description")) if m]
    body = _STRIP_BLOCK_RE.sub(" ", html or "")
    # WebForms / Umbraco wrap the whole page in ONE <form>: it is never stripped as a block, only its controls
    body = re.sub(r"(?is)<(?:input|label)\b[^>]*?(?:/>|>)", " ", body)
    body = _STRIP_CLASS_RE.sub(" ", body)

    def lines_of(part: str) -> List[str]:
        lines: List[str] = []
        seen: set = set()

        def add(t: str):
            t = scrub_sentences(_norm(_html.unescape(re.sub(r"<[^>]+>", " ", t))))
            if _keep_line(t, seen):
                seen.add(t.lower())
                lines.append(t)

        for m in meta_lines:
            add(m)
        part = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1\s*>", " ", part)
        # a table that carries a price is a fee table: its labels are ticket categories, not event content
        part = _FEE_TABLE_RX.sub(
            lambda m: " " if _PRICE_LINE_RX.search(re.sub(r"<[^>]+>", " ", m.group(0))) else m.group(0), part)
        for chunk in _BLOCK_SPLIT_RE.split(part):
            add(chunk)
        return lines

    scoped = body
    for tag in ("main", "article"):
        m = re.search(rf"(?is)<{tag}\b[^>]*>(.*)</{tag}\s*>", body)
        if m:
            scoped = m.group(1)
            break
    lines = lines_of(scoped)
    if scoped is not body and prose_chars("\n".join(lines)) < MIN_PROSE_CHARS:
        whole = lines_of(body)
        if prose_chars("\n".join(whole)) > prose_chars("\n".join(lines)):
            lines = whole
    return _cap(lines, limit)


def clean_plain_text(text: str, limit: int = MAX_TEXT) -> str:
    """The same line filters for text that is not HTML (an extractor's card text, innerText)."""
    lines: List[str] = []
    seen: set = set()
    for raw in re.split(r"[\r\n]+", text or ""):
        t = scrub_sentences(_norm(_html.unescape(raw)))
        if _keep_line(t, seen):
            seen.add(t.lower())
            lines.append(t)
    return _cap(lines, limit)


def prose_chars(text: str) -> int:
    """Characters in running-prose lines (>= 10 words, mostly lower-case words). A page that only carries the
    title, a date line and an address has nothing to describe the event from."""
    n = 0
    for line in (text or "").split("\n"):
        words = re.findall(r"[A-Za-z][A-Za-z'’-]*", line)
        if len(words) >= 10 and sum(w[0].islower() for w in words) / len(words) >= 0.5:
            n += len(line)
    return n


def _significant_title_words(title: str) -> List[str]:
    return [w for w in _subject_tokens(title) if not w.isdigit()]


def _acronyms(title: str) -> List[str]:
    return [a for a in re.findall(r"\b[A-Z][A-Za-z]*[A-Z0-9][A-Za-z0-9]*\b", title or "") if len(a) >= 3]


def mentions_subject(text: str, title: str) -> bool:
    """True when the text carries >= 1 significant title word (stem match) or an acronym from the title.
    A title with no significant word at all cannot be checked: accepted."""
    t = _norm(text).lower()
    words = _significant_title_words(title)
    acr = _acronyms(title)
    if not words and not acr:
        return True
    tw = {_stem(w) for w in re.findall(r"[a-z][a-z'’]+", t)}
    if any(_stem(w) in tw for w in words):
        return True
    return any(a.lower() in t for a in acr)


# ---------------------------------------------------------------- edition tokens (H1)

_ACR_NUM_RX = re.compile(r"\b([A-Z]{2,}[a-z]?)(?:[\s'\u2019-]?(20\d\d)|(\d{2}))(?!\d)")
_MONTH_AFTER = r"(?!\s+(?:of\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b)"
_ORD_RX = re.compile(r"\b(\d{1,3})(?:st|nd|rd|th)\b" + _MONTH_AFTER, re.I)
_MONTH_BEFORE_RX = re.compile(r"(?i)\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*$")


def acr_editions(text: str) -> set:
    """{(ACRONYM, year)} for `EMUC26`, `ESMO2027`, `ESMO 2027` style tokens."""
    out = set()
    for m in _ACR_NUM_RX.finditer(text or ""):
        y = int(m.group(2)) if m.group(2) else 2000 + int(m.group(3))
        if 2000 <= y <= 2099:
            out.add((m.group(1).upper(), y))
    return out


def ordinal_editions(text: str) -> set:
    """Ordinals that number an edition ('18th', '39th'); day-of-month ordinals ('5th March', 'March 5th') excluded."""
    out = set()
    for m in _ORD_RX.finditer(text or ""):
        if _MONTH_BEFORE_RX.search((text or "")[max(0, m.start() - 12):m.start()]):
            continue
        out.add(int(m.group(1)))
    return out


def _row_edition_years(row: dict) -> set:
    from extractors import discovery as D
    ys = {int(y) for y in D.row_years(row)}
    ys |= {y for _a, y in acr_editions(row.get("conference_name") or "")}
    return ys


def _title_acronyms(title: str) -> set:
    return {a.upper() for a in re.findall(r"\b[A-Z]{3,}\b", re.sub(r"\b[A-Z]{2,}\d{2,4}\b", lambda m: re.match(r"[A-Z]+", m.group(0)).group(0), title or ""))}


def edition_conflict(row: dict, page_text: str, head_chars: int = 2500) -> Optional[str]:
    """A reason when the page is about ANOTHER edition of the event than the row. Only the page HEAD (the
    event window: first `head_chars` of the chrome-stripped text) is read, so a nav / footer link to the
    society's other congress never refuses the event's own page. A foreign acronym+year token of an acronym
    in the TITLE conflicts only when the row's own token is absent from the head (and, for a title with no
    edition token of its own, the row's own year is absent from the head too). An edition ordinal in the head
    that differs from the title's also conflicts."""
    title = row.get("conference_name") or ""
    head = (page_text or "")[:head_chars]
    own_years = _row_edition_years(row)
    acrs = _title_acronyms(title) | {a for a, _y in acr_editions(title)}
    if own_years and acrs:
        page_ed = {(a, y) for a, y in acr_editions(head) if a in acrs}
        if page_ed and not any(y in own_years for _a, y in page_ed):
            title_token = bool(acr_editions(title))
            year_in_head = any(re.search(rf"(?<!\d){y}(?!\d)", head) for y in own_years)
            if title_token or not year_in_head:
                a, y = sorted(page_ed)[0]
                return f"{a}{str(y)[2:]}"
    t_ord = ordinal_editions(title)
    if t_ord:
        p_ord = ordinal_editions(head)
        if p_ord and not (t_ord & p_ord):
            return f"ordinal:{sorted(p_ord)[0]}th!={sorted(t_ord)[0]}th"
    return None


def edition_issues(text: str, row: dict) -> List[str]:
    """Validation issues: the OUTPUT names a different edition than the row's. Only acronym+number tokens whose
    acronym is in the TITLE count (CD19, TP53, ICD10, COVID19 are not editions)."""
    out: List[str] = []
    title = row.get("conference_name") or ""
    acrs = _title_acronyms(title) | {a for a, _y in acr_editions(title)}
    own = _row_edition_years(row)
    for a, y in sorted(acr_editions(text)):
        if a not in acrs:
            continue
        if own and y not in own:
            out.append(f"names another edition ({a}{str(y)[2:]})")
        elif not own:
            out.append(f"names an edition token ({a}{str(y)[2:]}) the row cannot confirm")
    t_ord = ordinal_editions(title)
    for n in sorted(ordinal_editions(text)):
        if n not in t_ord:
            out.append(f"names an edition number ({n}th) that is not in the title")
    return out


# ---------------------------------------------------------------- candidate URLs

def _host(u: str) -> str:
    h = (urlparse(u).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def extractor_class(source_id) -> Optional[type]:
    """The registered extractor CLASS of a source (class attributes only; None when unknown)."""
    try:
        from extractors import EXTRACTOR_REGISTRY
        return EXTRACTOR_REGISTRY.get(source_id)
    except Exception:  # noqa: BLE001
        return None


def is_forbidden_host(url: str, ext: Optional[type]) -> bool:
    forbidden = tuple(h.lower() for h in (getattr(ext, "FORBIDDEN_HOSTS", ()) or ()))
    h = (urlparse(url or "").hostname or "").lower()
    return bool(forbidden) and any(h == f or h.endswith("." + f) for f in forbidden)


def candidate_urls(row: dict, ext: Optional[type] = None) -> Tuple[List[Tuple[str, str]], List[str]]:
    """([(which, url)], [skip reasons]). Order: source_url, booking_url, organiser_url. The organiser URL
    counts only on the same host as the source or booking URL; a FORBIDDEN_HOSTS host is never fetched
    whatever field it sits in; with discovery off only the row's own source page is read."""
    def ok(u):
        u = (u or "").strip()
        return u.split("#")[0] if u.lower().startswith(("http://", "https://")) else None
    src, bk, org = ok(row.get("source_url")), ok(row.get("booking_url")), ok(row.get("organiser_url"))
    discovery_off = ext is not None and getattr(ext, "DISCOVERY_ENABLED", True) is False
    out: List[Tuple[str, str]] = []
    skipped: List[str] = []
    seen = set()
    for which, u in (("source_url", src), ("booking_url", bk), ("organiser_url", org)):
        if not u or u.rstrip("/") in seen:
            continue
        if is_forbidden_host(u, ext):
            skipped.append("forbidden_host")
            continue
        if discovery_off and which != "source_url":
            skipped.append("discovery_off")
            continue
        if which == "organiser_url" and _host(u) not in {_host(x) for x in (src, bk) if x}:
            continue
        seen.add(u.rstrip("/"))
        out.append((which, u))
    return out, skipped


# ---------------------------------------------------------------- the source's other titles (read-only)

class World:
    """What identity needs to know about the rest of the catalogue: per source the titles of its live
    rows, and how many live rows point at each page (a page shared by several rows)."""

    def __init__(self, titles: Optional[Dict[Any, List[str]]] = None, url_counts: Optional[Counter] = None,
                 ok: bool = True):
        self.ok = ok                    # False: the catalogue could not be read (identity must fail closed)
        self.titles = titles or {}
        self.url_counts = url_counts if url_counts is not None else Counter()

    def shell_titles(self, row: dict) -> List[str]:
        own = row.get("conference_name") or ""
        return [t for t in self.titles.get(row.get("source_id"), []) if t and t != own]

    def is_shared(self, url: str) -> bool:
        return self.url_counts.get(urldefrag(url or "")[0].rstrip("/"), 0) > 1


_world: Optional[World] = None
_world_lock = threading.Lock()


def set_world(w: Optional[World]) -> None:
    global _world
    _world = w


def load_world() -> World:
    """Read-only: one paged select of the live rows' ids, source, title and URLs."""
    w = World(ok=False)
    try:
        from dotenv import load_dotenv
        from pathlib import Path
        from supabase import create_client
        load_dotenv(Path(__file__).resolve().parent / ".env")
        client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
        titles: Dict[Any, List[str]] = defaultdict(list)
        counts: Counter = Counter()
        o = 0
        while True:
            b = (client.table("conferences").select("id,source_id,conference_name,source_url,booking_url,organiser_url")
                 .eq("archived", False).order("id").range(o, o + 999).execute().data)
            for r in b:
                titles[r.get("source_id")].append(r.get("conference_name") or "")
                for u in {urldefrag(x)[0].rstrip("/") for x in
                          (r.get("source_url"), r.get("booking_url"), r.get("organiser_url")) if x}:
                    counts[u] += 1
            if len(b) < 1000:
                break
            o += 1000
        w = World(dict(titles), counts)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_pages: could not load the catalogue ({type(e).__name__}); "
                       f"identity runs without sibling titles")
    return w


def get_world() -> World:
    global _world
    with _world_lock:
        if _world is None or not _world.ok:
            w = load_world()
            if not w.ok:
                return w                # not cached: the next row retries
            _world = w
        return _world


# ---------------------------------------------------------------- identity

_H1_RE = re.compile(r"<h1\b[^>]*>(.*?)</h1\s*>", re.I | re.S)


def _anchored_window(row: dict, html: str, others: List[str]) -> Optional[str]:
    """When the page's main heading (its <h1>, else its <title> minus the site suffix) IS this event (equal
    to the title, the title + a section word, or the title contained in / containing it, without naming
    another shell), the HTML from the heading that carries it (else from <main>) down to the first
    sibling-event occurrence after it; else None."""
    from extractors import discovery as D
    title_n = D._norm(row.get("conference_name"))
    if not title_n:
        return None
    year = str(row.get("start_date") or "")[:4]
    year = year if year.isdigit() else ""

    def anchors(h: str) -> bool:
        hn = D._norm(h)
        if not hn or D._names_other_shell(title_n, hn, others):
            return False
        if D._heading_relation(title_n, hn, year) in ("equal", "section"):
            return True
        if min(len(hn), len(title_n)) < 8:
            return False
        if D._has(hn, title_n):
            return True
        # the heading is only PART of the title ("Medicine Update" for "Acute Medicine Update 2027"):
        # it must carry >= 60 % of the title's words
        return D._has(title_n, hn) and len(hn.split()) >= 0.6 * len(title_n.split())

    mains = D._main_headings(html)
    if not mains or not any(anchors(h) for h in mains):
        return None
    start = None
    for m in re.finditer(r"<h[1-4]\b[^>]*>(.*?)</h[1-4]\s*>", D._blank_scripts(html), re.I | re.S):
        if anchors(D._strip_tags(m.group(1))):
            start = m.start()
            break
    if start is None:
        mm = re.search(r"<main\b", html, re.I)
        start = mm.start() if mm else 0
    cut = D._first_sibling_offset(html, title_n, others, after=start)
    if cut is None:
        cut = min(len(html), start + D.SIBLING_SCAN_CHARS)
    win = html[start:cut]
    if D._names_other_shell(title_n, D._norm(D._to_text(win, limit=None)), others):
        return None
    return win


def check_identity(row: dict, url: str, html: str, *, shell_titles: Iterable[str] = (),
                   shared: bool = False, info: Optional[dict] = None) -> Tuple[Optional[str], Optional[str]]:
    """(scoped_html, refusal_reason). `info` (optional dict) receives {"strong": bool}: identity verdict STRONG."""
    from extractors import discovery as D
    if D.url_edition_reason(row, url):
        return None, f"edition:{D.url_edition_reason(row, url)}"
    if urlparse(url).path.lower().endswith((".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx")):
        return None, "document_url"
    others = D._norm_shell_titles(row, shell_titles)
    own = [p for p in (D._own_path(url),) if p]

    win = _anchored_window(row, html, others) if others else None
    if win is not None:
        text = D._to_text(win)
        verdict, why = D.page_identity(row, url, win, text, own=own, shell_titles=shell_titles)
        scoped, o_text = win, text
    else:
        text = D._to_text(html)
        o_html, o_text, _lines, o_reason = D.own_page_scope(row, html, text, shell_titles)
        if not o_html:
            return None, o_reason or "empty_scope"
        verdict, why = D.page_identity(row, url, html, text, own=own, shell_titles=shell_titles)
        scoped = o_html
    if verdict == D.REJECTED:
        return None, f"rejected:{why}"
    ec = edition_conflict(row, clean_page_text(scoped))
    if ec:
        return None, f"other_edition:{ec}"
    if info is not None:
        info["strong"] = verdict == D.STRONG
    if verdict == D.WEAK:
        if why == "acronym_row":
            return None, f"weak:{why}"
        if shared:
            return None, "weak:shared_page"
        if not mentions_subject(o_text[:20000], row.get("conference_name") or ""):
            return None, "weak:subject_absent"
    return scoped, None


# ---------------------------------------------------------------- browser (one thread; Playwright is thread-bound)

class PageBrowser:
    """One shared headless browser, launched on first use. Playwright's sync API is bound to the thread
    that started it, so every call runs on ONE dedicated worker thread (callers from any pool are
    serialised through it). Same BrowserController as the scraper (default profile, challenge handling)."""

    def __init__(self):
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="desc-pages-browser")
        self._ctl = None

    def _work(self, url: str, wait_ms: int, scrolls: int) -> Optional[str]:
        try:
            if self._ctl is None:
                from browser import BrowserController
                ctl = BrowserController()
                ctl.launch()
                self._ctl = ctl
            ctl = self._ctl
            ctl.navigate(url)
            ctl.page.wait_for_timeout(wait_ms)
            for _ in range(scrolls):
                ctl.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                ctl.page.wait_for_timeout(1200)
            from browser import looks_like_challenge
            html = ctl.page.content()
            return None if looks_like_challenge(html) else html
        except Exception as e:  # noqa: BLE001
            logger.warning(f"description_pages: browser render of {url} failed: {type(e).__name__}: {e}")
            return None

    def render(self, url: str, wait_ms: int = 6000, scrolls: int = 1) -> Optional[str]:
        """Rendered HTML of `url` after waiting for client-side content (None on failure / challenge)."""
        try:
            return self._pool.submit(self._work, url, wait_ms, scrolls).result(timeout=150)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"description_pages: browser render of {url} timed out / failed: {e}")
            return None

    fetch = render

    def close(self) -> None:
        try:
            if self._ctl is not None:
                self._pool.submit(lambda: (self._ctl.browser.close(), self._ctl.playwright.stop())).result(timeout=30)
        except Exception:  # noqa: BLE001
            pass
        self._pool.shutdown(wait=False)


_default_browser: Optional[PageBrowser] = None
_default_lock = threading.Lock()


def default_browser() -> PageBrowser:
    global _default_browser
    with _default_lock:
        if _default_browser is None:
            _default_browser = PageBrowser()
        return _default_browser


def _as_renderer(browser) -> Optional[Callable[[str], Optional[str]]]:
    """`browser` may be a PageBrowser, a plain callable url -> html (the rewrite's old browser fetch), or None
    (then the module's shared PageBrowser is used on demand)."""
    if browser is None:
        return lambda u: default_browser().render(u)
    if hasattr(browser, "render"):
        return browser.render
    if callable(browser):
        return browser
    return None


# ---------------------------------------------------------------- tools handed to extractor hooks

_PAGE_CACHE: Dict[str, str] = {}


class PageTools:
    """What an extractor's `description_page_text` hook may use. Every fetch is robots-gated and paced;
    nothing here sets a User-Agent (http_fetch's own). A hook sets `.url` (the page it read), `.reason` (why
    the page has no text, when it returns "") and optionally `.how`."""

    def __init__(self, ext: Optional[type], render: Optional[Callable[[str], Optional[str]]] = None,
                 robots_ok: Optional[Callable[[str], bool]] = None,
                 fetch: Optional[Callable[[str], Optional[str]]] = None):
        self.ext = ext
        self._render = render
        self._robots_ok = robots_ok
        self._fetch = fetch
        self.url: Optional[str] = None
        self.reason: Optional[str] = None
        self.how: Optional[str] = None
        self.failed = False            # a transient fetch failure happened (-> fetch_failed, not no text)
        self.refused: Optional[str] = None

    def allowed(self, url: str) -> bool:
        if is_forbidden_host(url, self.ext):
            self.refused = "forbidden_host"
            return False
        ok = self._robots_ok
        if ok is None:
            import robots_gate
            ok = robots_gate.allowed
        if not ok(url):
            self.refused = "robots_disallow"
            return False
        return True

    def get(self, url: str, cache: bool = False) -> Optional[str]:
        """HTML of `url` by plain HTTP (None when disallowed / failed). `cache=True`: one fetch per process
        (a listing / calendar page that every row of the source reads)."""
        if cache and url in _PAGE_CACHE:
            return _PAGE_CACHE[url]
        if not self.allowed(url):
            return None
        fetch = self._fetch
        if fetch is None:
            def fetch(u):                                           # noqa: E306
                from extractors.http_fetch import fetch_html
                try:
                    import robots_gate
                    robots_gate.pace(u)
                except Exception:  # noqa: BLE001
                    pass
                return fetch_html(u, browser=None)
        html = fetch(url)
        if not html:
            self.failed = True
        elif cache:
            _PAGE_CACHE[url] = html
        return html or None

    def get_json(self, url: str) -> Any:
        import json
        body = self.get(url)
        if not body:
            return None
        try:
            return json.loads(body)
        except Exception:  # noqa: BLE001
            return None

    def render(self, url: str) -> Optional[str]:
        """Rendered HTML (browser, waits for client-side content); None without a browser / on failure."""
        if self._render is None or not self.allowed(url):
            return None
        return self._render(url)

    @staticmethod
    def text_of_html(html: str) -> str:
        return clean_page_text(html)

    @staticmethod
    def text_of_plain(text: str) -> str:
        return clean_plain_text(text)


# ---------------------------------------------------------------- get_event_page

_RANK = {"fetch_failed": 3, "no_usable_text": 2, "refused": 1}


_BLOCKED_RX = re.compile(r"(?i)request could not be satisfied|access denied|\b403 error\b|403 forbidden|"
                         r"request blocked|you have been blocked|attention required|just a moment")


# Server-side error / session text that came back as a page (YourMembership "problem loading this area", sign-out
# timer): the page failed, it is not a page without prose.
_ERROR_TEXT_RX = re.compile(
    r"(?i)there was a problem loading this area|\bincident id\b|##LOC\[|"
    r"something went wrong|an unexpected error (?:has )?occurred|service (?:is )?temporarily unavailable")


def error_text(text: str) -> bool:
    return bool(_ERROR_TEXT_RX.search(text or ""))


def looks_blocked(html: str) -> bool:
    """A CDN / WAF error page (CloudFront 403 etc.): short, and says so. Never a page "without prose"."""
    if not html or len(html) > 20000:
        return False
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html)
    t = _norm(re.sub(r"<[^>]+>", " ", t))
    return len(t) < 1500 and bool(_BLOCKED_RX.search(t))


_RELATED_CUT_RX = re.compile(
    r"(?i)>\s*(?:other|related|more|upcoming|similar|further)\s+(?:events?|courses?|meetings?|congresses|conferences)"
    r"(?:\s+(?:you|that|which)\b[^<]{0,40})?\s*<|>\s*you (?:may|might) (?:also )?like\s*<|>\s*(?:also|see also)\b[^<]{0,30}<")


def cut_other_events(row: dict, html: str) -> str:
    """The html up to where another event begins: the first "other / related events" heading after the main <h1>, or
    the first h2-h4 heading of 2+ words that carries an event-type word (masterclass, study day, course, symposium, ...)
    the row's own title does not have. Applied to every path, so sibling prose under its own heading never reaches
    the writer even when the sibling is unknown to the catalogue."""
    from extractors import discovery as D
    h1 = re.search(r"<h1\b", html or "", re.I)
    start = h1.end() if h1 else 0
    m = _RELATED_CUT_RX.search(html or "", start)
    base = html[:m.start()] if m else html           # the explicit related-events cut is unconditional
    title_words = set(D._norm(row.get("conference_name")).split())
    hits = []
    for hm in re.finditer(r"<h[2-4]\b[^>]*>(.*?)</h[2-4]\s*>", base[start:], re.I | re.S):
        words = D._norm(D._strip_tags(hm.group(1))).split()
        if len(words) >= 2 and any(w in D.EVENT_TYPE_WORDS and w not in title_words for w in words):
            hits.append(start + hm.start())
    if hits:
        part = base[:hits[0]]
        # one such heading may be the page's OWN section ("Course overview"): the cut applies only when what is left
        # before it is still a readable page. Two or more are a list of OTHER events: always cut.
        if len(hits) >= 2 or _has_text(clean_page_text(part), MIN_TEXT_CHARS, MIN_PROSE_CHARS):
            return part
    return base


def whole_event_html(row: dict, html: str, shell_titles: Iterable[str]) -> Tuple[str, Optional[str]]:
    """(html to read, refusal). The whole-page fallback must never read another event's prose: the page is cut at
    the first "other / related events" heading after the main <h1>, and the chrome-stripped text from the <h1> to
    that cut must not name a sibling event (menus and sidebars are chrome and do not count); else the page is
    refused ('whole_page_names_other_event')."""
    from extractors import discovery as D
    title_n = D._norm(row.get("conference_name"))
    others = D._norm_shell_titles(row, shell_titles)
    h1 = re.search(r"<h1\b", html or "", re.I)
    start = h1.start() if h1 else 0
    part = cut_other_events(row, html)
    cut = len(part)
    if others:
        # a sibling event named in a HEADING of the region (its own block of prose follows) refuses the page; a
        # passing mention in running text ("after the Basic Surgical Skills Course") does not
        for hm in re.finditer(r"<h[2-6]\b[^>]*>(.*?)</h[2-6]\s*>", html[start:cut], re.I | re.S):
            if D._names_other_shell(title_n, D._norm(D._strip_tags(hm.group(1))), others):
                return "", "whole_page_names_other_event"
    return part, None


_HUB_CUE_RX = re.compile(
    r"(?i)save \d+%|with code\b|\benduring\b|on[- ]demand|apply today|scholarship|exhibit(?:ion)? space|become (?:a )?member|"
    r"\bnow available\b|study guide|downloadable|webinar series|join (?:our|the) (?:network|community)")
HUB_CUE_LINES = 5


def hub_page(text: str) -> bool:
    """A conference hub / marketing page: many promo, scholarship, product and membership lines (an enduring
    on-demand product, scholarships, exhibitor sales) around little event description. Never a source for the
    description of one event."""
    return sum(bool(_HUB_CUE_RX.search(ln)) for ln in (text or "").split("\n")) >= HUB_CUE_LINES


def _has_text(text: str, min_chars: int, min_prose: int) -> bool:
    return len(text) >= min_chars and prose_chars(text) >= min_prose


def _try_hook(row: dict, ext: Optional[type], tools: PageTools) -> Optional[PageResult]:
    hook = getattr(ext, "description_page_text", None) if ext is not None else None
    if hook is None:
        return None
    from extractors.base import BaseExtractor
    if getattr(hook, "__func__", None) is getattr(BaseExtractor.description_page_text, "__func__", object()):
        return None                                    # not overridden: nothing source-specific to do
    name = getattr(ext, "__name__", "extractor")
    try:
        raw = hook(row, tools)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_pages: {name}.description_page_text crashed for row {row.get('id')}: {e}")
        return None
    how = tools.how or f"extractor:{name}"
    if raw is None:
        if tools.refused:
            return PageResult("refused", None, tools.url, how, tools.refused)
        if tools.failed:                                # a lookup miss / failed fetch is NOT "no text"
            return PageResult("fetch_failed", None, tools.url, how, tools.reason or "hook lookup failed")
        return None
    text = clean_plain_text(raw)
    if text:
        from extractors import discovery as D
        years = D.row_years(row)
        head = " ".join(ln for ln in text.split("\n")[:6]
                        if len(ln) <= 100 and not re.search(r"\d{4}-\d{2}-\d{2}", ln))   # title / date-line area only
        fy = D._foreign_year(head, years, row.get("start_date")) if years else None
        if fy:
            return PageResult("refused", None, tools.url, how, f"page_other_year:{fy}")
        ec = edition_conflict(row, text)
        if ec:
            return PageResult("refused", None, tools.url, how, f"other_edition:{ec}")
    if text and (len(text) >= MIN_HOOK_CHARS and prose_chars(text) >= 40):
        return PageResult("ok", text[:MAX_TEXT], tools.url, how, None)
    if tools.failed and not text:
        return PageResult("fetch_failed", None, tools.url, how, tools.reason or "hook fetch failed")
    why = tools.reason or f"extractor data carries no prose ({len(text)} chars: {text[:70]!r})"
    return PageResult("no_usable_text", None, tools.url, how, why)


def get_event_page(row: dict, *, source: Optional[dict] = None, browser=None,
                   world: Optional[World] = None,
                   robots_ok: Optional[Callable[[str], bool]] = None,
                   fetch: Optional[Callable[[str], Optional[str]]] = None) -> PageResult:
    """The event's own page text. Never raises.

    `browser`: a PageBrowser, a callable url -> html, or None (the shared PageBrowser is started on demand).
    `world`, `robots_ok`, `fetch`: injection points for tests / callers that already hold the catalogue."""
    try:
        return _get_event_page(row, source, browser, world, robots_ok, fetch)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_pages: row {row.get('id')} crashed: {type(e).__name__}: {e}")
        return PageResult("fetch_failed", None, None, "error", f"crash: {type(e).__name__}: {e}")


def _get_event_page(row, source, browser, world, robots_ok, fetch) -> PageResult:
    sid = row.get("source_id") if row.get("source_id") is not None else (source or {}).get("id")
    ext = extractor_class(sid)
    render = _as_renderer(browser)
    cands, skipped = candidate_urls(row, ext)
    if not cands and not (ext is not None and getattr(ext, "description_page_text", None)):
        return PageResult("refused", None, None, "none", skipped[0] if skipped else "no_url")

    # 1. the source's own per-event data path
    tools = PageTools(ext, render=render, robots_ok=robots_ok, fetch=fetch)
    hooked = _try_hook(row, ext, tools)
    if hooked is not None:
        return hooked

    # 2. the stored URLs, as the scraper fetches them
    if not cands:
        return PageResult("refused", None, None, "none", skipped[0] if skipped else "no_url")
    w = world or get_world()
    if not w.ok:
        return PageResult("refused", None, None, "none", "world_unavailable")
    shell_titles = w.shell_titles(row)
    if robots_ok is None:
        import robots_gate
        robots_ok = robots_gate.allowed
    if fetch is None:
        def fetch(u):                                              # noqa: E306
            from extractors.http_fetch import fetch_html
            try:
                import robots_gate
                robots_gate.pace(u)
            except Exception:  # noqa: BLE001
                pass
            return fetch_html(u, browser=None)

    best: Optional[PageResult] = None

    def note(res: PageResult):
        nonlocal best
        if best is None or _RANK.get(res.outcome, 0) > _RANK.get(best.outcome, 0):
            best = res

    browser_used = False
    for which, url in cands:
        if not robots_ok(url):
            note(PageResult("refused", None, url, "none", "robots_disallow"))
            continue
        shared = w.is_shared(url)
        html, how = fetch(url), "httpx"
        for rnd in range(2):
            reason, text = None, ""
            if not html or looks_blocked(html) or error_text(clean_page_text(html)[:800]):
                reason = "fetch_failed"
            else:
                info: dict = {}
                scoped, refusal = check_identity(row, url, html, shell_titles=shell_titles, shared=shared, info=info)
                if scoped is None:
                    reason = refusal or "refused"
                else:
                    scoped = cut_other_events(row, scoped)
                    text = clean_page_text(scoped)
                    if not _has_text(text, MIN_TEXT_CHARS, MIN_PROSE_CHARS):
                        # the identity window can cut a page with real prose down to its title / date strip:
                        # re-read the whole chrome-stripped page
                        whole_html, w_ref = whole_event_html(row, html, shell_titles)
                        whole = clean_page_text(whole_html) if not w_ref else ""
                        if w_ref:
                            reason = w_ref
                        elif _has_text(whole, MIN_TEXT_CHARS, MIN_PROSE_CHARS):
                            # only a STRONG identity may read past the window, and only up to the first
                            # sibling / "other events" block; an edition conflict refuses
                            if info.get("strong") and not edition_conflict(row, whole):
                                text = whole
                            else:
                                reason = "scope_too_narrow"
                        else:
                            reason = "no_usable_text"
            if reason is None and hub_page(text):
                reason = "hub_page"
            if reason is None:
                return PageResult("ok", text, url, how, None)
            retry = reason in ("fetch_failed", "no_usable_text") or reason.startswith("weak:subject_absent")
            if rnd == 0 and retry and render is not None and not browser_used:
                browser_used = True                       # ONE browser render per row
                html, how = render(url), "browser"
                continue
            if reason == "fetch_failed":
                note(PageResult("fetch_failed", None, url, how, "page could not be fetched"))
            elif reason == "no_usable_text":
                note(PageResult("no_usable_text", None, url, how,
                                f"page text has no prose ({len(text)} chars, {prose_chars(text)} prose)"))
            else:
                note(PageResult("refused", None, url, how, reason))
            break
    return best or PageResult("refused", None, None, "none", "no_url")
