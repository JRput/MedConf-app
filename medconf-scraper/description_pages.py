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
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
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
# ---- main-content isolation: chrome (menus, headers, footers, cookie banners, related-events boxes, link lists,
# session / date grids) is removed by ELEMENT, not by line, so its words can never reach the writer or its check.

_COMMENT_RE = re.compile(r"(?s)<!--.*?-->")
_TAG_RE = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9]*)((?:[^<>\"']|\"[^\"]*\"|'[^']*')*)>")
_ATTR_RE = re.compile(r"""([A-Za-z_:][-\w:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""")
_CANDIDATE_TAGS = frozenset(("div", "section", "aside", "ul", "ol", "nav", "header", "footer", "form", "span",
                             "table", "dl"))
_MAIN_RX = re.compile(r"(?i)<(?:main|article)\b|\brole=[\"']main[\"']")
_H1_RX = re.compile(r"(?i)<h1\b")

_ROLE_CHROME = frozenset(("navigation", "banner", "contentinfo", "menu", "menubar", "search"))
# class / id TOKENS (whitespace-split, then split on - _ :). Whole-token or whole-part matches only, never substrings
# (except the distinctive consent-vendor words), so "section-header", "entry-content", "subheader" stay content.
_NEG_PARTS = frozenset(("has", "with", "no", "without", "is", "not", "open", "active", "layout"))   # layout modifiers
_HARD_SUBSTR = ("cookie", "consent", "gdpr", "onetrust", "cmplz", "cookiebot", "cookielaw")
_HARD_PARTS = frozenset(("nav", "navbar", "navigation", "menu", "menus", "megamenu", "breadcrumb", "breadcrumbs",
                         "offcanvas", "hamburger"))
_HARD_EXACT = frozenset(("off-canvas", "skip-link", "skip-links", "skiplink", "skip-to-content",
                         "mainnav", "topnav", "subnav", "sidenav", "footnav", "mobilenav", "globalnav", "primarynav",
                         "secondarynav"))
_SOFT_PARTS = frozenset(("footer", "sidebar", "related", "social", "share", "sharing", "newsletter", "banner",
                         "masthead", "topbar", "tweet", "tweets", "twitter", "modal", "popup"))
_SOFT_EXACT = frozenset(("site-header", "siteheader", "main-header", "global-header", "top-header", "header-main",
                         "header-top", "site-branding", "top-bar", "utility-bar", "utility-nav",
                         "widget-area", "widget_area"))
# FV-A L1 (2026-12-06): these tokens also name layout wrappers that hold real page prose (a hero "banner" with the
# programme text, a "modal-body", an accordion "dropdown"). An element whose ONLY chrome signal is one of them is
# stripped only when it is short or link-dense (see _is_chrome_block); prose-sized blocks are kept.
# R2: a bare "widget" / "widgets" class is a CMS content wrapper (SBNS wraps the whole event write-up in a
# `widget two-column-widget`): guarded, i.e. stripped only when short or link-dense, like a banner.
_GUARD_EXACT = frozenset(("dropdown", "widget", "widgets"))
_GUARD_PARTS = frozenset(("banner", "modal", "popup"))
GUARD_MIN_PROSE_WORDS = 25      # a guarded block with at least this many words of sentence prose is content
GUARD_MAX_LINK_SHARE = 0.60     # ... unless this share of its words is link text
_RELATED_TOKEN_RX = re.compile(
    r"(?:^|-)(?:upcoming|other|more|similar|recent|latest|featured)-(?:events?|courses?|posts?|news|articles?|"
    r"meetings?|conferences?|webinars?)(?:-|$)")
_TOPBAR_TOKEN_RX = re.compile(r"^(?:top-?bar|utility-bar|top-?header)(?:-|$)")
_SESSION_TOKEN_RX = re.compile(
    r"^(?:booking-?(?:options?|rows?|panel|widget|form)|sessions?-?(?:list|table|grid|picker|selector|panel)|"
    r"course-?(?:dates|sessions)|date-?(?:list|picker|panel)|availability|add-?to-?calendar|atcb-?\w*)$")


def _attr_dict(s: str) -> Dict[str, str]:
    return {m.group(1).lower(): _html.unescape(m.group(2) or m.group(3) or m.group(4) or "")
            for m in _ATTR_RE.finditer(s)}


def _token_kind(tok: str) -> Optional[str]:
    """'hard' (a menu / cookie / navigation element: stripped unless it wraps <main>/<article>), 'soft' (footer,
    sidebar, related box...: also kept when it wraps the page's <h1>), 'guarded' (banner / modal / popup / dropdown:
    soft, and kept as well when it is a prose-sized block), or None."""
    if tok in _HARD_EXACT:
        return "hard"
    if tok in _SOFT_EXACT:
        return "soft"
    if tok in _GUARD_EXACT:
        return "guarded"
    parts = [p for p in re.split(r"[-_:]+", tok) if p]
    if not parts or any(p in _NEG_PARTS for p in parts):
        return None
    if any(w in tok for w in _HARD_SUBSTR) or tok.startswith("cky-") or tok == "cky":
        return "hard"
    if any(p in _HARD_PARTS for p in parts):
        return "hard"
    joined = "-".join(parts)
    if (any(p in _SOFT_PARTS - _GUARD_PARTS for p in parts) or _RELATED_TOKEN_RX.search(joined)
            or _SESSION_TOKEN_RX.match(joined) or _TOPBAR_TOKEN_RX.match(joined)):
        return "soft"
    if any(p in _GUARD_PARTS for p in parts):
        return "guarded"
    return None


def _is_hidden_dialog(attrs: Dict[str, str]) -> bool:
    style = re.sub(r"\s+", "", (attrs.get("style") or "").lower())
    return ((attrs.get("aria-hidden") or "").strip().lower() == "true" or "hidden" in attrs
            or (attrs.get("role") or "").strip().lower() in ("dialog", "alertdialog", "modal")
            or "display:none" in style)


def _chrome_kind(attrs: Dict[str, str]) -> Optional[str]:
    if (attrs.get("role") or "").strip().lower() in _ROLE_CHROME:
        return "hard"
    label = (attrs.get("aria-label") or "").lower()
    if "menu" in label or "navigation" in label:
        return "hard"
    kind = None
    for key in ("class", "id"):
        for tok in (attrs.get(key) or "").lower().split():
            k = _token_kind(tok)
            if k == "hard":
                return "hard"
            if k == "soft" or (k and kind is None):
                kind = k
    if kind == "guarded" and _is_hidden_dialog(attrs):
        return "soft"                       # a hidden dialog / modal is never page content, however long its text
    return kind


_LI_RX = re.compile(r"(?is)<li\b[^>]*>(.*?)</li\s*>")
_A_RX = re.compile(r"(?is)<a\b[^>]*>(.*?)</a\s*>")


def _plain(fragment: str) -> str:
    return _norm(_html.unescape(re.sub(r"<[^>]+>", " ", fragment)))


def _is_link_list(region: str) -> bool:
    """A menu in disguise: >= 4 items, >= 80 % of them just a link of <= 6 words with no sentence punctuation."""
    items = _LI_RX.findall(region)
    if len(items) < 4:
        return False
    hits = 0
    for it in items:
        text = _plain(it)
        anchors = " ".join(_plain(a) for a in _A_RX.findall(it))
        if (text and anchors and len(text.split()) <= 6 and not re.search(r"[.!?]", text)
                and re.sub(r"\W+", "", text.lower()) == re.sub(r"\W+", "", anchors.lower())):
            hits += 1
    return hits >= 0.8 * len(items)


_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
          r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_WEEKDAY = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?"
_DATE_RX = re.compile(
    rf"(?i)\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}\b|\b{_MONTH}\.?\s+\d{{1,2}}\b|"
    rf"\b20\d\d-\d\d-\d\d\b|\b\d{{1,2}}[/.]\d{{1,2}}[/.](?:20)?\d\d\b")
_ROW_RX = re.compile(r"(?is)<tr\b.*?</tr\s*>")


def _is_date_table(region: str, name: str) -> bool:
    """A session / date grid: a <table> (or <dl>) where at least two rows, and at least half of all rows, carry a date."""
    rows = _ROW_RX.findall(region) if name == "table" else re.split(r"(?i)<dt\b", region)[1:]
    if len(rows) < 2:
        return False
    dated = sum(bool(_DATE_RX.search(_plain(r))) for r in rows)
    return dated >= 2 and dated * 2 >= len(rows)


def _is_chrome_block(region: str) -> bool:
    """True when an element is short or link-dense: < GUARD_MIN_PROSE_WORDS words of sentence prose (sentences of
    >= 6 words) or >= GUARD_MAX_LINK_SHARE of its words are link text. Prose-sized blocks are page content."""
    text = _plain(region)
    words = len(text.split())
    if not words:
        return True
    link_words = sum(len(_plain(a).split()) for a in _A_RX.findall(region))
    if link_words / words >= GUARD_MAX_LINK_SHARE:
        return True
    prose = sum(len(x.split()) for x in re.split(r"(?<=[.!?])\s+", text) if len(x.split()) >= 6)
    return prose < GUARD_MIN_PROSE_WORDS


def _find_close(toks: list, by_name: Dict[str, List[int]], pos: Dict[int, int], i: int) -> Optional[int]:
    """Token index of the closing tag that matches the opening tag toks[i] (same-name nesting counted)."""
    name = toks[i][3]
    seq = by_name[name]
    depth = 1
    for k in range(pos[i] + 1, len(seq)):
        j = seq[k]
        depth += -1 if toks[j][2] else 1
        if depth == 0:
            return j
    return None


def strip_chrome(html: str) -> Tuple[str, List[str]]:
    """(html without chrome elements, anchor texts of the removed menus / link lists). Elements are removed whole
    (balanced by tag name): by role / aria-label, by class / id token (see _token_kind), link lists and date grids.
    An element that wraps the page's <main> / <article> (a layout wrapper), or - for the soft kinds - its <h1>,
    is kept and only searched inside."""
    html = _COMMENT_RE.sub(" ", html or "")
    toks = [(m.start(), m.end(), bool(m.group(1)), m.group(2).lower(), m.group(3)) for m in _TAG_RE.finditer(html)]
    by_name: Dict[str, List[int]] = defaultdict(list)
    pos: Dict[int, int] = {}
    for i, t in enumerate(toks):
        if t[3] in _CANDIDATE_TAGS and (t[2] or not t[4].rstrip().endswith("/")):
            pos[i] = len(by_name[t[3]])
            by_name[t[3]].append(i)
    cuts: List[Tuple[int, int]] = []
    phrases: List[str] = []
    skip_until = -1
    for i, (start, _end, closing, name, attr) in enumerate(toks):
        if closing or i not in pos or start < skip_until:
            continue
        kind = _chrome_kind(_attr_dict(attr)) if name in _CANDIDATE_TAGS else None
        if not (kind or name in ("ul", "ol", "table", "dl")):
            continue
        j = _find_close(toks, by_name, pos, i)
        if j is None:
            continue
        region = html[start:toks[j][1]]
        strip = False
        if kind:
            strip = not (_MAIN_RX.search(region) or (kind in ("soft", "guarded") and _H1_RX.search(region)))
            if strip and kind == "guarded" and not _is_chrome_block(region):
                strip = False
        if not strip and name in ("ul", "ol"):
            strip = _is_link_list(region)
        if not strip and name in ("table", "dl"):
            strip = _is_date_table(region, name)
        if strip:
            cuts.append((start, toks[j][1]))
            skip_until = toks[j][1]
            for a in _A_RX.findall(region):
                t = _plain(a)
                if 0 < len(t.split()) <= 10:
                    phrases.append(t)
    if not cuts:
        return html, []
    out, last = [], 0
    for a, b in cuts:
        out.append(html[last:a])
        out.append(" ")
        last = b
    out.append(html[last:])
    return "".join(out), phrases


def _trim_menu_run(text: str, phrases: List[str]) -> str:
    """A meta description some SEO plugins build from the page text starts with the menu / anchor-list items
    ("Goals of the Symposium Target Audience Symposium Location ..."): drop that leading run when it is made of
    >= 2 items of a menu or link list removed from the page."""
    if not phrases:
        return text
    known = sorted({p.lower() for p in phrases}, key=len, reverse=True)
    rest, n = text, 0
    while True:
        low = rest.lower()
        hit = next((p for p in known if low.startswith(p) and (len(low) == len(p) or not low[len(p)].isalnum())), None)
        if hit is None:
            break
        rest = rest[len(hit):].lstrip(" \t|,;-")
        n += 1
    return rest if n >= 2 and rest else text


_COUNTER_RX = re.compile(
    r"(?i)\b(?:only\s+)?\d+\s+(?:places?|spaces?|spots?|seats?|tickets?|slots?)\s+(?:still\s+)?(?:left|remaining|available)\b|"
    r"\b(?:places?|spaces?|spots?|seats?|tickets?)\s+(?:left|remaining|available)\s*:?\s*\d+\b|"
    r"\b(?:last|few) (?:few )?(?:places|spaces|seats) (?:left|remaining)\b|\b(?:sold[- ]?out|fully[- ]?booked)\b")
_CTA_RX = re.compile(
    r"(?i)\b(?:waiting[- ]?list|book(?:ing)? now|register now|add to (?:my )?calendar|"
    r"add to (?:google|outlook|apple|ical)|booking (?:is |are )?(?:now )?closed)\b")
COUNTER_MAX_WORDS = 8          # an availability counter is a short phrase; a longer sentence is prose about capacity
CTA_MAX_WORDS = 10
# Distinctive consent-notice sentences: dropped at any length. Button / link labels ("Manage consent", "Accept all
# cookies", "View preferences") only count as widget text on a SHORT line (<= COOKIE_LABEL_MAX_WORDS words): a
# sentence such as "patients who decline consent for treatment" is prose (FV-A L1).
_COOKIE_NOTICE_RX = re.compile(
    r"(?i)\bread more about these purposes\b|\btechnical storage or access\b|\bconsenting to these technologies\b")
_COOKIE_LABEL_RX = re.compile(
    r"(?i)\b(?:view|save|manage|accept|deny|decline|reject)\s+(?:all\s+)?(?:preferences?|consent|options|services|vendors|"
    r"cookies?|settings)\b|\bwithdrawing consent\b|\bstoring preferences\b")
COOKIE_LABEL_MAX_WORDS = 8


def _cookie_widget_line(t: str) -> bool:
    return bool(_COOKIE_NOTICE_RX.search(t)) or (len(t.split()) <= COOKIE_LABEL_MAX_WORDS and bool(_COOKIE_LABEL_RX.search(t)))


_PLACEHOLDER_RX = re.compile(r"\{\{[^{}]*\}\}|\{[A-Za-z_][\w.-]*\}")
_BARE_COOKIE_RX = re.compile(r"(?i)^(?:accept|deny|decline|reject|allow)(?:\s+(?:all|cookies?))?$")
_DATE_WORDS = frozenset(("st", "nd", "rd", "th", "to", "and", "of", "the", "until", "from", "till", "through", "am", "pm"))


def _date_only(t: str) -> bool:
    """A line that is nothing but a date or a date range ("April 30 - May 3, 2027", "Tuesday 2nd March 2027")."""
    low = t.lower()
    words = re.findall(r"[a-z]+|\d+", low)
    if not words or len(words) > 14 or not (_DATE_RX.search(t) or re.search(_MONTH + r"\b", low)):
        return False
    return all(w.isdigit() or w in _DATE_WORDS or re.fullmatch(_MONTH, w) or re.fullmatch(_WEEKDAY, w) for w in words)


def _noise_sentence(sent: str) -> bool:
    n = len(sent.split())
    return (n <= COUNTER_MAX_WORDS and bool(_COUNTER_RX.search(sent))) or (n <= CTA_MAX_WORDS and bool(_CTA_RX.search(sent)))


def _denoise(t: str) -> str:
    """The line without availability counters / calls to action (short sentences only: prose that happens to
    mention a waiting list or a capacity stays inside long sentences), or '' when it is a cookie-widget line, a
    template placeholder line or a bare date."""
    if not t:
        return t
    if _PLACEHOLDER_RX.search(t) or _cookie_widget_line(t) or _BARE_COOKIE_RX.match(t) or _date_only(t):
        return ""
    if not (_COUNTER_RX.search(t) or _CTA_RX.search(t)):
        return t
    return " ".join(p for p in re.split(r"(?<=[.!?])\s+", t) if not _noise_sentence(p)).strip()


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


_TRUNCATED_TAIL_RX = re.compile(r"(?:^|\s)\S+(?:\s+\S+){0,2}\s*(?:\[\s*(?:…|\.{3}|&hellip;)\s*\]|…|\.{3})\s*$")


def drop_fee_sentences(t: str) -> str:
    """A line that carries prose AND a price ("The course runs on 23 April in London. Members GBP 55. Non-members GBP 105.
    This [...]") loses its fee sentences and a truncated tail, not the whole line: the event sentences are the page's
    description. A single-sentence line with a price stays as it is (is_fee_line then drops the whole line)."""
    if len(t) < 100 or not _PRICE_LINE_RX.search(t):
        return t
    parts = [p for p in re.split(r"(?<=[.!?])\s+", t) if p]
    if len(parts) < 2:
        return t
    kept = [p for p in parts if not _PRICE_LINE_RX.search(p)]
    while kept and len(kept[-1].split()) <= 4 and _TRUNCATED_TAIL_RX.search(kept[-1]):
        kept.pop()                                       # "This [...]": the site's own excerpt cut-off
    return " ".join(kept).strip()


def _keep_line(t: str, seen: set) -> bool:
    from description_boilerplate import is_boilerplate
    if not t or t.lower() in seen or _TICKET_RX.search(t):
        return False
    if _LINE_CHROME_RE.search(t) or is_boilerplate(t) or is_fee_line(t):
        return False
    if len(t.split()) < 4 and not t.endswith((".", ":")) and len(t) < 40 and not t.isupper():
        return False                       # short link-like fragments
    return True


def _drop_caps_runs(lines: List[str]) -> List[str]:
    """Three or more consecutive ALL-CAPS lines of <= 3 words ("TIMETABLE/ PROGRAMME", "REGISTRATION", "HOTELS") are a
    tab / menu strip built from text blocks, not prose."""
    def capsy(ln: str) -> bool:
        return ln.isupper() or (ln.rstrip("/").isupper() and len(ln.split()) <= 3)
    out: List[str] = []
    run: List[str] = []
    for ln in lines + [""]:
        if ln and len(ln.split()) <= 3 and capsy(ln):
            run.append(ln)
            continue
        if len(run) < 3:
            out.extend(run)
        run = []
        if ln:
            out.append(ln)
    return out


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
    body = _STRIP_BLOCK_RE.sub(" ", _COMMENT_RE.sub(" ", html or ""))
    # WebForms / Umbraco wrap the whole page in ONE <form>: it is never stripped as a block, only its controls
    body = re.sub(r"(?is)<(?:input|label)\b[^>]*?(?:/>|>)", " ", body)
    body, menu_phrases = strip_chrome(body)
    meta_lines = [_trim_menu_run(m, menu_phrases) for m in meta_lines]

    def lines_of(part: str) -> List[str]:
        lines: List[str] = []
        seen: set = set()

        def add(t: str):
            t = _denoise(drop_fee_sentences(scrub_sentences(_norm(_html.unescape(re.sub(r"<[^>]+>", " ", t))))))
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
    return _cap(_drop_caps_runs(lines), limit)


def clean_plain_text(text: str, limit: int = MAX_TEXT) -> str:
    """The same line filters for text that is not HTML (an extractor's card text, innerText)."""
    lines: List[str] = []
    seen: set = set()
    for raw in re.split(r"[\r\n]+", text or ""):
        t = _denoise(drop_fee_sentences(scrub_sentences(_norm(_html.unescape(raw)))))
        if _keep_line(t, seen):
            seen.add(t.lower())
            lines.append(t)
    return _cap(lines, limit)


_FUNCTION_WORDS = frozenset((
    "the a an of and or to in on for with by at from as is are was were be been will would can could has have had this that "
    "these those it its their our we you your who which when where what into about over under between through during "
    "than then also not no more most such each all any other").split())
FUNCTION_WORD_SHARE = 0.2      # a Title-Case sentence ("is pleased to present this webinar focused on <Title Case Title>.")
                               # is prose when it ends like a sentence and these words make up this share of its words


def prose_chars(text: str) -> int:
    """Characters in running-prose lines (>= 10 words, and either mostly lower-case words or a sentence: it ends in
    . ! ? and at least a fifth of its words are function words - a sentence that quotes a Title Case event title is
    still a sentence, a bare title is not). A page that only carries the title, a date line and an address has
    nothing to describe the event from."""
    n = 0
    for line in (text or "").split("\n"):
        words = re.findall(r"[A-Za-z][A-Za-z'’-]*", line)
        if len(words) < 10:
            continue
        if sum(w[0].islower() for w in words) / len(words) >= 0.5:
            n += len(line)
        elif (line.rstrip().endswith((".", "!", "?")) and
              sum(w.lower() in _FUNCTION_WORDS for w in words) / len(words) >= FUNCTION_WORD_SHARE):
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


_WEEKDAY_BEFORE_RX = re.compile(r"(?i)\b(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\.?,?\s+(?:the\s+)?$")
_DAY_RANGE_AFTER_RX = re.compile(
    r"(?i)^\s*(?:to|until|till|through|and|&|[-\u2013\u2014])\s*(?:(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\.?,?\s+)?"
    r"\d{1,2}(?:st|nd|rd|th)?\s*(?:of\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)")


def ordinal_editions(text: str) -> set:
    """Ordinals that number an edition ('18th', '39th'); day-of-month ordinals ('5th March', 'March 5th',
    'Wednesday 3rd to Friday 5th March', 'Wed 3rd' ) excluded."""
    out = set()
    for m in _ORD_RX.finditer(text or ""):
        if _MONTH_BEFORE_RX.search((text or "")[max(0, m.start() - 12):m.start()]):
            continue
        if _WEEKDAY_BEFORE_RX.search((text or "")[max(0, m.start() - 14):m.start()]):
            continue                           # "Wednesday 3rd": a day of the month
        if _DAY_RANGE_AFTER_RX.match((text or "")[m.end():m.end() + 40]):
            continue                           # "3rd to 5th March": the first end of a day range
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


YEAR_MAJORITY_MIN = 4          # a page about another edition names that edition's year at least this often ...
YEAR_MAJORITY_RATIO = 2        # ... and at least this many times as often as the row's own year(s)


def year_majority_conflict(row: dict, text: str) -> Optional[str]:
    """The year of ANOTHER edition when the page is mostly about it: a home page that still reports the last meeting
    ("Kidney Week 2026 ... Thank you to all participants ... claim credit by December 2026") with one save-the-date line for
    the row's year. A year the row itself carries (start / end) is never foreign; a prior year mentioned a time or two
    in a page about this edition is fine (the ratio and the minimum count)."""
    from extractors import discovery as D
    own = D.row_years(row)
    if not own or not text:
        return None
    counts = Counter(re.findall(r"(?<!\d)(20[2-3]\d)(?!\d)", text))
    own_n = sum(counts.get(y, 0) for y in own)
    for y, n in counts.most_common():
        if y not in own and n >= YEAR_MAJORITY_MIN and n >= YEAR_MAJORITY_RATIO * max(own_n, 1):
            return y
    return None


def edition_issues(text: str, row: dict, page_text: Optional[str] = None) -> List[str]:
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
    p_ord = ordinal_editions(page_text) if (page_text and not t_ord) else set()
    for n in sorted(ordinal_editions(text)):
        if n not in t_ord and n not in p_ord:          # an untitled edition number the event's own page states is fine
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
    from extractors.base import HUMAN_CHECK_HOSTS
    forbidden = (*(h.lower() for h in (getattr(ext, "FORBIDDEN_HOSTS", ()) or ())), *HUMAN_CHECK_HOSTS)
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
                 ok: bool = True, read_counts: Optional[Counter] = None):
        self.ok = ok                    # False: the catalogue could not be read (identity must fail closed)
        self.titles = titles or {}
        self.url_counts = url_counts if url_counts is not None else Counter()
        # live rows per URL counting only the URLs the scraper READS for a row (source_url, booking_url); None =
        # not known (tests, older callers): is_shared_read falls back to is_shared
        self.read_counts = read_counts

    def shell_titles(self, row: dict) -> List[str]:
        own = row.get("conference_name") or ""
        return [t for t in self.titles.get(row.get("source_id"), []) if t and t != own]

    def is_shared(self, url: str) -> bool:
        return self.url_counts.get(urldefrag(url or "")[0].rstrip("/"), 0) > 1

    def is_shared_read(self, url: str) -> bool:
        """Another live row's own page (source_url / booking_url) is this URL. A row that merely cites the page as
        its organiser_url (an aggregator listing a society's congress) does not make it shared."""
        if self.read_counts is None:
            return self.is_shared(url)
        return self.read_counts.get(urldefrag(url or "")[0].rstrip("/"), 0) > 1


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
        reads: Counter = Counter()
        o = 0
        while True:
            b = (client.table("conferences").select("id,source_id,conference_name,source_url,booking_url,organiser_url")
                 .eq("archived", False).order("id").range(o, o + 999).execute().data)
            for r in b:
                titles[r.get("source_id")].append(r.get("conference_name") or "")
                for u in {urldefrag(x)[0].rstrip("/") for x in
                          (r.get("source_url"), r.get("booking_url"), r.get("organiser_url")) if x}:
                    counts[u] += 1
                for u in {urldefrag(x)[0].rstrip("/") for x in (r.get("source_url"), r.get("booking_url")) if x}:
                    reads[u] += 1
            if len(b) < 1000:
                break
            o += 1000
        w = World(dict(titles), counts, read_counts=reads)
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


def _anchored_window(row: dict, html: str, others: List[str], any_heading: bool = False) -> Optional[str]:
    """When the page's main heading (its <h1>, else its <title> minus the site suffix) IS this event (equal
    to the title, the title + a section word, or the title contained in / containing it, without naming
    another shell), the HTML from the heading that carries it (else from <main>) down to the first
    sibling-event occurrence after it; else None. `any_heading` (the event's own stored URL): any h1-h4 may
    carry the event, not only the main heading (a portal page whose <h1> is a section such as "Speakers" and
    whose event title is an <h3>)."""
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
    if not any_heading and (not mains or not any(anchors(h) for h in mains)):
        return None
    start = None
    for m in re.finditer(r"<h[1-4]\b[^>]*>(.*?)</h[1-4]\s*>", D._blank_scripts(html), re.I | re.S):
        if anchors(D._strip_tags(m.group(1))):
            start = m.start()
            break
    if start is None:
        if any_heading:
            return None
        mm = re.search(r"<main\b", html, re.I)
        start = mm.start() if mm else 0
    cut = D._first_sibling_offset(html, title_n, others, after=start)
    if cut is None:
        cut = min(len(html), start + D.SIBLING_SCAN_CHARS)
    win = html[start:cut]
    if D._names_other_shell(title_n, D._norm(D._to_text(win, limit=None)), others):
        return None
    return win


def _segments(url: str) -> List[str]:
    return [x for x in (urlparse(url or "").path or "").lower().split("/") if x]


def is_own_url(row: dict, url: str) -> bool:
    """`url` is the page the scraper stored for this event (source_url / booking_url; same host ignoring www,
    same path ignoring query, fragment and a trailing slash), or where the browser landed after a redirect that
    appended a slug to that stored record path (/event/<id> -> /event/<id>/<slug>; at least two stored segments,
    so a one-level listing path never claims the page below it)."""
    if not url:
        return False
    hu, su = _host(url), _segments(url)
    for stored in (row.get("source_url"), row.get("booking_url")):
        if not stored or _host(stored) != hu:
            continue
        ss = _segments(stored)
        if ss == su or (len(ss) >= 2 and su[:len(ss)] == ss):
            return True
    return False


_IDENTITY_STRIP_RE = re.compile(r"(?is)<(script|style|svg|noscript|template|iframe|nav|footer|aside)\b.*?</\1\s*>")


def content_html(html: str) -> str:
    """The page's content for identity checks: navigation, footer and aside elements and the chrome blocks
    strip_chrome knows (menus, sidebars, related-event boxes, link lists) removed. A sibling event named in a
    mega-menu or a prev / next event link is not this page being about that event."""
    return strip_chrome(_IDENTITY_STRIP_RE.sub(" ", _COMMENT_RE.sub(" ", html or "")))[0]


_DATE_STRIP_RX = re.compile(
    r"(?i)^\W*(?:\d{1,2}(?:\s*(?:st|nd|rd|th))?(?:\s*[-\u2013\u2014]\s*\d{1,2}(?:\s*(?:st|nd|rd|th))?)?\s+(?:of\s+)?"
    + _MONTH + r"\b|" + _MONTH + r"\.?\s+\d{1,2}\b)")


def demote_date_strip_headings(html: str) -> str:
    """An <h1> that is only a date line + place ("29-31 May 2027 Copenhagen, Denmark") names no event: it becomes a <div>,
    so the page's own heading is read from the next <h1> or the <title>. (A year plus a place name made discovery's
    heading rule read it as another event's name and refuse the event's own page: ESAIC.) Every other check stays."""
    def fix(m):
        inner = re.sub(r"<[^>]+>", " ", m.group(2))
        return f"<div data-was-h1{m.group(1)}>{m.group(2)}</div>" if _DATE_STRIP_RX.match(_norm(_html.unescape(inner))) else m.group(0)
    return re.sub(r"(?is)<h1\b([^>]*)>(.*?)</h1\s*>", fix, html or "")


def check_identity(row: dict, url: str, html: str, *, shell_titles: Iterable[str] = (),
                   shared: bool = False, info: Optional[dict] = None,
                   own_url: bool = False) -> Tuple[Optional[str], Optional[str]]:
    """(scoped_html, refusal_reason). `info` (optional dict) receives {"strong": bool}: identity verdict STRONG.
    `own_url`: `html` is the page the scraper stored for this event (see is_own_url) and is not shared with another
    row, already reduced to content_html. The scraper reached this page for this event, so (1) the event's title may
    sit in any h1-h4, and the page is read from that heading down to the first sibling event, instead of being
    refused for a sibling named elsewhere, and (2) a main heading that does not repeat the title (a homepage
    "Europe's premier endoscopy meeting") is not a refusal while the page still mentions the event. Foreign-year,
    archive, other-edition, shared-page and related-events protections are unchanged."""
    from extractors import discovery as D
    html = demote_date_strip_headings(html)
    if D.url_edition_reason(row, url):
        return None, f"edition:{D.url_edition_reason(row, url)}"
    if urlparse(url).path.lower().endswith((".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx")):
        return None, "document_url"
    others = D._norm_shell_titles(row, shell_titles)
    own = [p for p in (D._own_path(url),) if p]

    own_url = own_url and not shared
    win = _anchored_window(row, html, others, any_heading=own_url) if others else None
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
        if why == "acronym_row" and not (own_url and mentions_subject(o_text[:20000], row.get("conference_name") or "")):
            return None, f"weak:{why}"
        if shared:
            return None, "weak:shared_page"
        if not mentions_subject(o_text[:20000], row.get("conference_name") or ""):
            return None, "weak:subject_absent"
    return scoped, None


# ---------------------------------------------------------------- render wait

CONTENT_WAIT_MAX_MS = 8000       # never wait longer than this for one page
CONTENT_WAIT_STEP_MS = 400
CONTENT_ENOUGH_CHARS = 800       # a page with this much visible text that stopped growing is rendered
CONTENT_SETTLE_MS = 800          # ... after the text has been unchanged this long
CONTENT_THIN_SETTLE_MS = 2400    # a thin page must stay unchanged this long before it is called finished


def wait_for_content(page, max_ms: int = CONTENT_WAIT_MAX_MS) -> Tuple[int, int]:
    """Wait until the page's visible text (document.body.innerText: it pierces shadow DOM, unlike content()) has
    stopped growing: unchanged for CONTENT_SETTLE_MS once it holds CONTENT_ENOUGH_CHARS, or for
    CONTENT_THIN_SETTLE_MS while it is thin (a client-side page that has not drawn yet looks thin and unchanged
    for a moment; the longer settle covers that). Bounded by `max_ms`. Returns (ms waited, final text length;
    -1 when the length could not be read). Never raises."""
    waited, last, stable, last_step = 0, -2, 0, 0
    try:
        while True:
            try:
                n = page.evaluate("() => (document.body && document.body.innerText || '').length")
                n = int(n)
            except Exception:  # noqa: BLE001 - no usable page object / evaluate failed: nothing to wait for
                return waited, -1
            stable = stable + last_step if n == last else 0
            last = n
            if stable >= (CONTENT_SETTLE_MS if n >= CONTENT_ENOUGH_CHARS else CONTENT_THIN_SETTLE_MS) or waited >= max_ms:
                return waited, n
            step = min(CONTENT_WAIT_STEP_MS, max_ms - waited)
            page.wait_for_timeout(step)
            waited += step
            last_step = step
    except Exception:  # noqa: BLE001
        return waited, -1


# ---------------------------------------------------------------- browser (one thread; Playwright is thread-bound)

RENDER_TIMEOUT_S = 45            # one description render (launch, navigate, wait, scroll) is abandoned after this long (FV-H)
NAV_TIMEOUT_MS = 20000           # ONE goto, wait_until='domcontentloaded' (the scraper's own navigate does load + domcontentloaded at 30 s each)
CHALLENGE_WAIT_S = 4.0           # a challenge page that clears on its own does so in a few seconds; no alternate-profile hop here
RENDER_MARGIN_S = 3.0            # the work stops waiting this long before the render timeout so it can hand its HTML back


class _Slot:
    """One worker thread and the controller (browser) it owns. A render that times out ABANDONS its slot: the next render gets a
    fresh thread and a fresh browser, so it never queues behind the stuck one. An abandoned slot closes its own browser from its
    own thread (Playwright objects are thread-bound) as soon as the stuck call comes back."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="desc-pages-browser")
        self.ctl = None
        self.abandoned = False


def _close_ctl(ctl) -> None:
    try:
        ctl.browser.close()
        ctl.playwright.stop()
    except Exception:  # noqa: BLE001
        pass


class PageBrowser:
    """One headless browser, launched on first use. Playwright's sync API is bound to the thread that started it, so every
    call runs on ONE dedicated worker thread (callers from any pool are serialised through it). Same BrowserController as the
    scraper (default profile), but a description read navigates ONCE with a short timeout (`nav_timeout_ms`, domcontentloaded)
    and a whole render is bounded by `render_timeout_s`; a render that exceeds it returns None and the stuck thread / browser
    is abandoned for a fresh one (FV-H). Use one PageBrowser per thread of readers: a PageBrowser serves one render at a time."""

    def __init__(self, render_timeout_s: float = RENDER_TIMEOUT_S, nav_timeout_ms: int = NAV_TIMEOUT_MS):
        self.render_timeout_s = render_timeout_s
        self.nav_timeout_ms = nav_timeout_ms
        self._lock = threading.Lock()
        self._slot = _Slot()
        self.abandoned = 0                                     # how many stuck renders were given up on (diagnostics)

    def _navigate(self, ctl, url: str) -> None:
        """Description-only navigation: one goto (domcontentloaded), a short challenge wait, no alternate-profile hop."""
        try:
            ctl.page.goto(url, wait_until="domcontentloaded", timeout=self.nav_timeout_ms)
        except Exception as e:  # noqa: BLE001 - the page may still hold usable content
            logger.warning(f"description_pages: navigation to {url} did not finish ({type(e).__name__}); reading what is there")
        if ctl._is_challenged():
            ctl._wait_out_challenge(CHALLENGE_WAIT_S)

    def _work(self, slot: _Slot, url: str, wait_ms: int, scrolls: int, stop_at: float) -> Optional[str]:
        try:
            if slot.ctl is None:
                from browser import BrowserController
                ctl = BrowserController()
                ctl.launch()
                ctl.page.set_default_timeout(self.nav_timeout_ms)
                slot.ctl = ctl
            ctl = slot.ctl
            self._navigate(ctl, url)

            def left_ms() -> int:
                return max(0, int((stop_at - time.time()) * 1000))
            wait_for_content(ctl.page, min(wait_ms, left_ms()))
            for _ in range(scrolls):
                if left_ms() < 4000:
                    break
                ctl.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                ctl.page.wait_for_timeout(1200)
                wait_for_content(ctl.page, min(2000, left_ms()))          # lazy sections drawn by the scroll
            from browser import looks_like_challenge
            html = ctl.page.content()
            return None if looks_like_challenge(html) else html
        except Exception as e:  # noqa: BLE001
            logger.warning(f"description_pages: browser render of {url} failed: {type(e).__name__}: {e}")
            return None
        finally:
            if slot.abandoned and slot.ctl is not None:        # the render was given up on: this thread closes its own browser
                _close_ctl(slot.ctl)
                slot.ctl = None

    def _abandon(self, slot: _Slot) -> None:
        with self._lock:
            slot.abandoned = True
            self.abandoned += 1
            if self._slot is slot:
                self._slot = _Slot()
        slot.pool.shutdown(wait=False)

    def render(self, url: str, wait_ms: int = CONTENT_WAIT_MAX_MS, scrolls: int = 1) -> Optional[str]:
        """Rendered HTML of `url` after waiting for client-side content (None on failure / challenge / after render_timeout_s)."""
        with self._lock:
            slot = self._slot
        stop_at = time.time() + self.render_timeout_s - RENDER_MARGIN_S
        try:
            fut = slot.pool.submit(self._work, slot, url, wait_ms, scrolls, stop_at)
        except Exception as e:  # noqa: BLE001 - the slot's pool was shut down by a concurrent abandon: take the fresh one
            logger.warning(f"description_pages: browser render of {url} could not start: {e}")
            return None
        try:
            return fut.result(timeout=self.render_timeout_s)
        except FutureTimeout:
            fut.cancel()
            self._abandon(slot)
            logger.warning(f"description_pages: browser render of {url} gave up after {self.render_timeout_s:.0f} s; "
                           f"that browser is abandoned and the next page gets a fresh one")
            return None
        except Exception as e:  # noqa: BLE001
            logger.warning(f"description_pages: browser render of {url} failed: {e}")
            return None

    fetch = render

    def close(self) -> None:
        with self._lock:
            slot = self._slot
        try:
            if slot.ctl is not None:
                slot.pool.submit(_close_ctl, slot.ctl).result(timeout=30)
        except Exception:  # noqa: BLE001
            pass
        slot.pool.shutdown(wait=False)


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

    def judge_page(self, row: dict, url: str, html: Optional[str]) -> Tuple[Optional[str], str]:
        """(reason, text) for ONE page a hook fetched: the rules the generic path applies to a stored URL (blocked / error
        page, page identity against the source's other titles, the other-events cut, main-content cleaning, edition
        conflict, hub page, no prose). reason None = usable (`text` is the event's own prose); else 'fetch_failed' |
        'no_usable_text' | a refusal code. A hook reading an organiser's page uses this instead of the whole page's text,
        so a related-events strip naming other years does not refuse the event's own page."""
        w = get_world()
        if not w.ok:
            return "world_unavailable", ""
        return _judge_html(row, url, html, w.shell_titles(row), w.is_shared(url), read_shared=w.is_shared_read(url))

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
    r"(?i)>\s*(?:other|related|more|upcoming|similar|further)\s+(?:events?|courses?|meetings?|congresses|conferences|products)"
    r"(?:\s+(?:you|that|which)\b[^<]{0,40})?\s*<|>\s*you (?:may|might) (?:also )?(?:like|be interested in)\s*<|"
    r">\s*(?:also|see also)\b[^<]{0,30}<")


# Words that make a heading a SECTION of this event's page ("Course description", "Aim of the course", "Key dates for this
# course are", "Course led by", "In-person meeting", "Post meeting resources"), not the name of another event. A heading
# counts as another event only when it also carries a word outside this set and outside the row's own title.
_SECTION_WORDS = frozenset((
    "a an the of for to in on by and or at with from this that these our your are is be will who what why how when where "
    "about aim aims objective objectives outcome outcomes description overview details detail summary introduction "
    "background content contents programme program agenda schedule timetable structure format faculty tutors tutor "
    "led lead leaders chairs chair speakers speaker organisers organisers organizer organisers committee "
    "include includes included including attend attendees audience target who should key dates date times time deadlines "
    "important information info practical practicalities venue location travel accommodation hotel hotels registration "
    "register fees fee price prices tickets ticket booking book cost costs cpd accreditation certificate certification "
    "learning hours expected delegate delegates participants participant person online live virtual face meet directors director behind "
    "post pre resources resource materials presentations recordings access demand next previous past upcoming "
    "event events edition editions day days week weeks session sessions workshop workshops masterclass course courses "
    "webinar webinars symposium congress conference meeting meetings summit forum lecture series seminar seminars "
    "new now open closed free more less all any each other "
    "monday tuesday wednesday thursday friday saturday sunday january february march april may june july august "
    "september october november december jan feb mar apr jun jul aug sep sept oct nov dec").split())


def _shares_title_word(row_title_words: set, heading_words: List[str]) -> bool:
    own = [t for t in row_title_words if len(t) >= 4 and t not in _SECTION_WORDS and not t.isdigit()]
    return any(len(w) >= 4 and (w == t or w in t or t in w) for w in heading_words for t in own)


def _names_other_event(row_title_words: set, heading_words: List[str]) -> bool:
    """A heading of >= 2 words with an event-type word the title lacks AND a distinctive word (not a section word, not a
    number, not in the row's own title): the name of another event, not a section of this page."""
    from extractors import discovery as D
    if len(heading_words) < 2 or not any(w in D.EVENT_TYPE_WORDS and w not in row_title_words for w in heading_words):
        return False
    if not any(len(w) > 2 and not w.isdigit() and w not in _SECTION_WORDS and w not in row_title_words
               for w in heading_words):
        return False
    # a heading that repeats a distinctive word of the row's own title ("... behind EuroPCR" on the EuroPCR page) is a
    # section of this event's page, unless it carries several more distinctive words of its own ("EORTC Leukemia Autumn
    # Group Meeting 2026" on an EORTC page is another event of the same organisation)
    shares = _shares_title_word(row_title_words, heading_words)
    own = [t for t in row_title_words if len(t) >= 4 and t not in _SECTION_WORDS and not t.isdigit()]
    if not shares:
        return True
    extra = [w for w in heading_words if len(w) > 2 and not w.isdigit() and w not in _SECTION_WORDS
             and w not in row_title_words and not any(len(w) >= 4 and (w in t or t in w) for t in own)]
    return len(extra) >= 3


def _section_has_prose(html: str, heading_start: int) -> bool:
    """The block under the heading that starts at `heading_start` (up to the next heading) carries sentence prose."""
    m = re.compile(r"(?is)<h[1-6]\b[^>]*>.*?</h[1-6]\s*>").match(html, heading_start)
    body_start = m.end() if m else heading_start
    nxt = re.compile(r"(?i)<h[1-6]\b").search(html, body_start)
    return prose_chars(clean_page_text(html[body_start:nxt.start() if nxt else len(html)])) >= 40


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
        if _names_other_event(title_words, words):
            hits.append((start + hm.start(), words))
    # a heading with neither readable page text before it nor a block of prose under it (before the next heading) is a
    # banner / hero of the page itself ("Campus Workshop", a congress microsite's "The 13th Congress of ..."), not another
    # event: another event's heading has its own prose, or follows the page's own text. Such banners never start the cut.
    kept = []
    for x, words in hits:
        if _has_text(clean_page_text(base[:x]), MIN_TEXT_CHARS, MIN_PROSE_CHARS):
            kept.append(x)                       # it follows the page's own text: another event
        elif _section_has_prose(base, x) and not _shares_title_word(title_words, words):
            kept.append(x)                       # it opens a block of prose of its own and is not named like this event
    hits = kept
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
    r"\bnow available\b|study guide|downloadable|join (?:our|the) (?:network|community)")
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
                   fetch: Optional[Callable[[str], Optional[str]]] = None,
                   http_first: bool = True) -> PageResult:
    """The event's own page text. Never raises.

    `browser`: a PageBrowser, a callable url -> html, or None (the shared PageBrowser is started on demand).
    `world`, `robots_ok`, `fetch`: injection points for tests / callers that already hold the catalogue.
    `http_first=False` (FV-H, the batch's browser retry of a row whose plain read already failed): the stored URL is read with the
    browser ONLY, the httpx fetch is not repeated; one render per row (the other candidates were already tried by httpx)."""
    try:
        return _get_event_page(row, source, browser, world, robots_ok, fetch, http_first)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_pages: row {row.get('id')} crashed: {type(e).__name__}: {e}")
        return PageResult("fetch_failed", None, None, "error", f"crash: {type(e).__name__}: {e}")


def _judge_html(row: dict, url: str, html: Optional[str], shell_titles: Iterable[str],
                shared: bool, own_url: Optional[bool] = None,
                read_shared: Optional[bool] = None) -> Tuple[Optional[str], str]:
    """(reason, text) for ONE fetched page. reason None = a usable page (`text` is its main prose); else
    'fetch_failed' | 'no_usable_text' | a refusal reason. No fetching, no browser."""
    if not html or looks_blocked(html) or error_text(clean_page_text(html)[:800]):
        return "fetch_failed", ""
    info: dict = {}
    own = (is_own_url(row, url) if own_url is None else own_url) and not (shared if read_shared is None else read_shared)
    if own:
        html = content_html(html)
        shared = False             # nobody else reads this page as their own: organiser_url citations do not count
    scoped, refusal = check_identity(row, url, html, shell_titles=shell_titles, shared=shared, info=info, own_url=own)
    if scoped is None:
        return refusal or "refused", ""
    scoped = cut_other_events(row, scoped)
    text = clean_page_text(scoped)
    reason = None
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
            # an event's OWN page (the URL the scraper stored for it, read by no other row) whose main heading carries the
            # event's title is as good as strong: the sibling-heading refusal above, the related-products / events cut and
            # the edition check still apply (R2: WooCommerce product pages whose h1 prefixes the date)
            if (info.get("strong") or (own and own_heading_has_title(row, html))) and not edition_conflict(row, whole):
                text = whole
            else:
                reason = "scope_too_narrow"
        else:
            reason = "no_usable_text"
    if reason is None:
        yr = year_majority_conflict(row, text)
        if yr:
            reason = f"other_edition:year_majority:{yr}"
    if reason is None and hub_page(text):
        reason = "hub_page"
    return reason, text


def own_heading_has_title(row: dict, html: str) -> bool:
    """A main heading (h1, else the page title) of `html` contains the row's own title (dates and a section word around it
    allowed) without naming another event of the source."""
    from extractors import discovery as D
    title_n = D._norm(row.get("conference_name"))
    if not title_n:
        return False
    return any(D._has(D._norm(h), title_n) for h in D._main_headings(html))


def _page_result(reason: Optional[str], text: str, url: str, how: str) -> PageResult:
    if reason is None:
        return PageResult("ok", text, url, how, None)
    if reason == "fetch_failed":
        return PageResult("fetch_failed", None, url, how, "page could not be fetched")
    if reason == "no_usable_text":
        thin = " - the event page publishes no event text (title / dates / venue strip only)" if len(text) < 400 else ""
        return PageResult("no_usable_text", None, url, how,
                          f"page text has no prose ({len(text)} chars, {prose_chars(text)} prose){thin}")
    return PageResult("refused", None, url, how, reason)


def page_from_html(row: dict, url: str, html: Optional[str], *, how: str = "scrape",
                   world: Optional[World] = None) -> PageResult:
    """The event's own page text from HTML the caller has ALREADY fetched (the scraper's detail read): the same
    per-URL rules `get_event_page` applies to one fetched page (blocked / error page -> fetch_failed, identity with
    the catalogue's sibling titles and the shared-page flag, other-events cut, main-content cleaning, the STRONG-only
    whole-page fallback, edition conflict, hub page, no prose), with no fetching and no browser retry. Never raises."""
    try:
        w = world or get_world()
        if not w.ok:
            return PageResult("refused", None, None, how, "world_unavailable")
        reason, text = _judge_html(row, url, html, w.shell_titles(row), w.is_shared(url), read_shared=w.is_shared_read(url))
        return _page_result(reason, text, url, how)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_pages: page_from_html row {row.get('id')} crashed: {type(e).__name__}: {e}")
        return PageResult("fetch_failed", None, url, how, f"crash: {type(e).__name__}: {e}")


def page_for_scrape(row: dict, url: str, html: Optional[str], *, source: Optional[dict] = None,
                    world: Optional[World] = None) -> PageResult:
    """`page_from_html` for the scraper, plus the per-source data path: when the row's extractor overrides
    `description_page_text` (Advance HE's wp-json record, SCCM's calendar card, ...) that hook supplies the text, used
    exactly as `get_event_page` uses it (robots-gated PageTools, no browser). Otherwise the page the scraper
    already read. Never raises."""
    try:
        sid = row.get("source_id") if row.get("source_id") is not None else (source or {}).get("id")
        ext = extractor_class(sid)
        if url and is_forbidden_host(url, ext):
            return PageResult("refused", None, url, "scrape", "forbidden_host")
        hooked = _try_hook(row, ext, PageTools(ext))
        if hooked is not None:
            return hooked
        return page_from_html(row, url, html, how="scrape", world=world)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_pages: page_for_scrape row {row.get('id')} crashed: {type(e).__name__}: {e}")
        return PageResult("fetch_failed", None, url, "scrape", f"crash: {type(e).__name__}: {e}")


def _get_event_page(row, source, browser, world, robots_ok, fetch, http_first: bool = True) -> PageResult:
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
        if not http_first and render is not None:
            if browser_used:
                break                                     # the one render of this retry is spent; the other URLs were read by httpx
            browser_used = True
            html, how = render(url), "browser"
        else:
            html, how = fetch(url), "httpx"
        for rnd in range(2):
            reason, text = _judge_html(row, url, html, shell_titles, shared, read_shared=w.is_shared_read(url))
            if reason is None:
                return _page_result(None, text, url, how)
            retry = reason in ("fetch_failed", "no_usable_text") or reason.startswith("weak:subject_absent")
            if rnd == 0 and retry and render is not None and not browser_used:
                browser_used = True                       # ONE browser render per row
                html, how = render(url), "browser"
                continue
            note(_page_result(reason, text, url, how))
            break
    return best or PageResult("refused", None, None, "none", "no_url")
