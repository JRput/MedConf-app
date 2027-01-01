"""Evidence finder for the data contract (Brief F3 "show the evidence").

A key fact (a ticket price, an abstract deadline, an early-bird / registration deadline, a venue, a
city, a CPD value) may be stored only when its exact text - the amount, the date or the place - is
on the event's own page (or a STRONG-identity sub-page, or the site's own structured data) NEXT TO
ITS LABEL. This module finds that text and returns a short snippet to store with the value.

Pure: standard library + `money` (the shared amount parser). No network, no database.

API (stable; data_contract.py and wave-2 callers use exactly this):

    EvidenceText(url, identity, kind="page", text="")
        One text of the evidence corpus. identity: 'own_page' | 'strong' (anything else is ignored);
        kind: 'page' (the event's own page) | 'subpage' (a STRONG registration / abstract / venue
        sub-page) | 'structured' (the site's API / feed / JSON-LD rendered as text). `text` is plain
        text with line breaks (use `text_from_html` for HTML).

    find(field, value, corpus, label_hint=None, **opts) -> Evidence | None
        field  'fee' / 'price' / 'price_gbp' (value: number, or a tier dict, or (amount, currency));
               'abstract_deadline' / 'early_bird_deadline' / 'registration_deadline' / 'start_date' /
               'end_date' (value: ISO 'YYYY-MM-DD' or a date);
               'venue_name' / 'city' (value: the place text);
               'cpd_points' (value: number).
        label_hint  the value's own label (a tier label, ...). None -> the field's default label words.
        opts   currency=ISO (money), identities=('own_page','strong'), event_dates=[date,...] (a place
               next to the event's own date counts as labelled: the "title / dates / venue" header
               block), near=[text,...] (extra label strings, e.g. the evidenced venue for a city).
        Returns the FIRST labelled occurrence (corpus order), or None. A NULL value never needs
        evidence: `find(..., None, ...)` returns None and callers must not ask.

    find_all(field, value, corpus, label_hint=None, **opts) -> [Evidence]   every labelled occurrence.

    Evidence(field, value, snippet, url, identity, kind, match, label, pos, source_text)
        snippet <= 200 chars of the page text around the match (whitespace collapsed).
        match: 'amount' | 'free' | 'date' | 'place' | 'number'.  label: the label text that was found.
        pos / source_text: where the match sits in the (cleaned) corpus text - for section checks, never stored.
        .as_field_evidence(method, at) -> the `conferences.field_evidence` entry
        {text, url, identity, method, at}.

    scan_dates(text) -> [(year|None, month, day, start, end)]   every date the text writes, in the
        formats real pages use: 12 January 2027 / 12 Jan 2027 / 12th January / 14 th December / January 12, 2027 /
        Jan. 12 2027 / 12/01/2027 (and 01/12/2027: both orders) / 12.01.27 / 2027-01-12 /
        12-Jan-2027 / ranges 12-13 January 2027, 3rd to 5th March 2027, 12 January - 14 February
        2027, February 28-March 3, 2027 (a range's missing year is taken from its other end).
    text_from_html(html) -> plain text with one line per block element (script/style dropped).
    fold(text) -> lower-case, accent-free, punctuation-as-space copy of the SAME length (spans map 1:1).

    EvidenceText.headings (fix wave 3, H1): the page's REAL headings (h1-h6 of its main content, nav / header / footer /
    aside stripped - `main_headings(html)`), when the corpus text was built from HTML. fee_rules.section_of then accepts
    only those lines as section headings; () = unknown (a heading-shaped line that is not part of a menu run counts).

Page identity of the own page (fix wave 3, C1; pure, shared by scraper.py and data_contract.py):
    body_text(html) -> the visible text of the page BODY (<head> / <title> dropped: a JS shell's <title> names the
        event while its body shows nothing).
    title_tokens(title) -> the distinctive words of an event title (>= 4 letters, or a 3+ capital acronym; event-kind
        words, months and years left out; all >= 4-letter words when nothing distinctive is left).
    identifies_event(text, title, ignore=()) -> True / False / None (None = the title has no usable word: cannot judge).
        True when at least half (min 1) of the title tokens are words of `text` (plural-insensitive) AND - when the title
        has a distinctive token (not a society token in `ignore`, not GENERIC_TITLE_WORDS) - one of those is (FW5, M-3).
    main_text(html) / content_chars(text, titles) / society_tokens(*names): FW5 helpers (see each).
    degraded_reason(text, title) -> None | 'challenge' | 'thin_page' | 'not_this_event'
        a bot-check / cookie-wall text that does not name the event, a text under MIN_PAGE_TEXT_CHARS, or a text that
        does not identify the event. None = a usable read of THIS event's page.

Page capture (fix wave 3, C2): every page an extractor fetches and parses values from enters the corpus.
    with capture_pages() as pages: ...      (llm_agent wraps one detail extraction)
    record_page(url, html=None, *, text=None, kind='page')   called by the shared fetchers (extractors/http_fetch.py
        fetch_html, browser.BrowserController.navigate) and by extractors that fetch with their own client; a no-op
        outside capture_pages(). pages: [CapturedPage(url, text, html, kind)], de-duplicated on (url, text).

"Next to its label" (Level 2 choices, recorded in the T2 report):
  * amounts: a label token (the label_hint's words, plural-insensitive) on the amount's own line
    before it, or on one of the 3 lines above; on a GRID ROW (a line with >= 2 amounts) a label
    token must be on the amount's own line (its row header) - this is what catches a price stored
    under the previous row's label.
  * a £0 / free amount (OR-FW5): a free word (free / no charge / complimentary ...) that is not "feel free to contact",
    "gluten-free", "free parking" ..., or a literal zero with its currency ("£0") / "0.00" - next to the label's words OTHER
    than its own "Free" (none left: a fee word); a bare "0" never counts.
  * dates: the field's label words within 200 characters before / 80 after the date.
  * places (FW5, H-1): judged on the text's MAIN content (EvidenceText.main) when known; lines naming a registered
    office / company or charity number / head office / copyright are blanked (and the address line under a label-only
    "Registered Office Address :"). A location word (venue, location, address, held at/in, takes place, where, ...) in
    the SAME sentence of the place's line, or a label-only line ("Venue", "Location of the event") right above it; OR
    one of the event's own dates on the place's line or the line above / below (header block); OR a `near` string (a
    city's evidenced venue) on the line or up to 3 lines above. A numeric-only first comma segment ("75, ...") never
    matches alone.
  * CPD: a CPD / credit / point / hour unit on the SAME line within 60 characters (structured texts too, FW5 M-2).
  * 'structured' texts carry their own keys: presence of the value is enough there (CPD: with its key on the line).
"""

from __future__ import annotations

import bisect as _bisect
import html as _html
import re
import unicodedata
import dataclasses
from dataclasses import dataclass
from functools import lru_cache
from datetime import date
from typing import Iterable, List, Optional, Sequence, Tuple

import money

__all__ = [
    "EvidenceText", "Evidence", "find", "find_all", "scan_dates", "label_tokens", "text_from_html", "fold", "IDENTITIES_OK",
    "MONEY_FIELDS", "DATE_FIELDS", "PLACE_FIELDS", "NUMBER_FIELDS", "SNIPPET_MAX",
    "main_headings", "norm_heading", "body_text", "title_tokens", "identifies_event", "degraded_reason",
    "MIN_PAGE_TEXT_CHARS", "CapturedPage", "capture_pages", "capturing", "record_page",
    "main_text", "content_chars", "society_tokens", "GENERIC_TITLE_WORDS", "MIN_CONTENT_CHARS", "MIN_MAIN_TEXT_CHARS",
    "venue_text", "venue_text_from_html",
]

IDENTITIES_OK = ("own_page", "strong")
KINDS = ("page", "subpage", "structured")
SNIPPET_MAX = 200

MONEY_FIELDS = frozenset({"fee", "price", "price_gbp", "tier"})
DATE_FIELDS = frozenset({"abstract_deadline", "early_bird_deadline", "registration_deadline", "start_date",
                         "end_date", "session_start", "session_end"})
PLACE_FIELDS = frozenset({"venue_name", "city", "venue_address"})   # VP2: venue_address judged like the venue
NUMBER_FIELDS = frozenset({"cpd_points"})


@dataclass(frozen=True)
class EvidenceText:
    url: str
    identity: str
    kind: str = "page"
    text: str = ""
    headings: Tuple[str, ...] = ()        # the page's real (main-content) headings; () = unknown
    main: Optional[str] = None            # FW5 (H-1): the page's MAIN content as text (main_text: nav / footer / aside /
                                          # site-chrome header removed); None = unknown (built from text only)
    column_headers: bool = False          # pricing fix (Dec 2026): a pricing-map page whose table rows are one line each
                                          # (cells tab-separated): a grid price may take its category from its column header


@dataclass(frozen=True)
class Evidence:
    field: str
    value: object
    snippet: str
    url: str
    identity: str
    kind: str
    match: str
    label: Optional[str] = None
    pos: int = -1                 # offset of the match in the (cleaned) corpus text it came from
    source_text: str = ""         # that text (kept for section checks; never stored)
    headings: Tuple[str, ...] = ()  # the real headings of that text (EvidenceText.headings)

    def __repr__(self) -> str:   # the source text is long: keep reprs readable in test output
        return (f"Evidence(field={self.field!r}, value={self.value!r}, match={self.match!r}, label={self.label!r}, "
                f"url={self.url!r}, identity={self.identity!r}, snippet={self.snippet!r})")

    def as_field_evidence(self, method: str, at: Optional[str] = None) -> dict:
        """The `conferences.field_evidence` entry (migration 20261208000000 COMMENT)."""
        out = {"text": self.snippet[:SNIPPET_MAX], "url": self.url, "identity": self.identity, "method": method}
        if at:
            out["at"] = at
        return out


# ---------------------------------------------------------------- text helpers

_SPACES = {" ": " ", " ": " ", " ": " ", " ": " ", " ": " ", " ": " ",
           "​": " ", "‘": "'", "’": "'", "“": '"', "”": '"'}
_SPACE_TR = str.maketrans(_SPACES)


def _clean(text: str) -> str:
    """Same-length cleanup: exotic spaces -> ' ', curly quotes -> straight."""
    return (text or "").translate(_SPACE_TR)


def fold(text: str) -> str:
    """Lower-case, accent-free copy of `text` in which every non-alphanumeric character is a space.
    Exactly the same length as the input, so a span found in the folded copy is the span in the input."""
    out = []
    for ch in text or "":
        if ch.isalnum():
            base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
            out.append((base[:1] or ch).lower())
        else:
            out.append(" ")
    return "".join(out)


def text_from_html(html: str) -> str:
    """Plain text, one line per block element (p, div, li, h1-h6, tr, td/th as tab), script/style dropped."""
    t = re.sub(r"(?is)<(script|style|noscript|template)\b.*?</\1\s*>", " ", html or "")
    t = re.sub(r"(?is)<!--.*?-->", " ", t)
    t = re.sub(r"(?i)</t[dh]\s*>", "\t", t)
    t = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|h[1-6]|tr|section|article|header|footer|dd|dt|table|ul|ol)\s*>", "\n", t)
    t = _html.unescape(re.sub(r"<[^>]+>", " ", t))
    lines = [re.sub(r" *\t[ \t]*", "\t", re.sub(r"[ \u00a0]+", " ", ln)).strip(" \t") for ln in t.split("\n")]
    return "\n".join(ln for ln in lines if ln.strip())


def _snippet(text: str, start: int, end: int, limit: int = SNIPPET_MAX) -> str:
    """<= `limit` characters around [start, end), whitespace collapsed, the match kept whole."""
    span = end - start
    room = max(0, limit - span)
    a = max(0, start - room * 2 // 3)
    b = min(len(text), end + room - (start - a))
    s = re.sub(r"\s+", " ", text[a:b]).strip()
    if len(s) > limit:
        s = s[:limit].rstrip()
    return s


def _line_bounds(text: str, pos: int) -> Tuple[int, int]:
    a = text.rfind("\n", 0, pos) + 1
    b = text.find("\n", pos)
    return a, (len(text) if b < 0 else b)


def _prev_lines(text: str, line_start: int, n: int) -> List[Tuple[int, int]]:
    out = []
    end = line_start - 1
    while n > 0 and end > 0:
        a = text.rfind("\n", 0, end) + 1
        out.append((a, end))
        end = a - 1
        n -= 1
    return out


def _usable(corpus: Iterable[EvidenceText], identities: Sequence[str]) -> List[EvidenceText]:
    out = []
    for e in corpus or ():
        if isinstance(e, dict):
            e = EvidenceText(e.get("url") or "", e.get("identity") or "", e.get("kind") or "page", e.get("text") or "",
                             tuple(e.get("headings") or ()), e.get("main"))
        if e.identity in identities and e.text:
            out.append(e)
    return out


# ---------------------------------------------------------------- labels

_STOP = {"the", "and", "of", "for", "to", "a", "an", "in", "on", "at", "with", "per", "or", "by", "from", "all", "only"}
# Words that every fee label shares; they cannot tell one table row from another.
GENERIC_LABEL_WORDS = frozenset({
    "registration", "fee", "fees", "rate", "rates", "price", "prices", "early", "late", "full", "standard", "regular",
    "bird", "earlybird", "onsite", "site", "advance", "ticket", "tickets", "cost", "costs", "until", "from", "before",
    "after", "deadline", "incl", "excl", "vat", "eur", "gbp", "usd", "chf", "day", "days",
})


def _stem(w: str) -> str:
    w = w.lower()
    for suf in ("ies", "es", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def label_tokens(label: str) -> Tuple[List[str], List[str]]:
    """(distinctive tokens, generic tokens) of a label, stemmed, >= 3 letters, no stop words / years."""
    toks = [t for t in re.findall(r"[a-z][a-z'-]{2,}", fold(label or "")) if t not in _STOP]
    dist = [_stem(t) for t in toks if t not in GENERIC_LABEL_WORDS]
    gen = [_stem(t) for t in toks if t in GENERIC_LABEL_WORDS]
    return list(dict.fromkeys(dist)), list(dict.fromkeys(gen))


def _tokens_in(segment: str, toks: Sequence[str]) -> Optional[str]:
    if not toks:
        return None
    have = {_stem(w) for w in re.findall(r"[a-z][a-z'-]{2,}", fold(segment))}
    for t in toks:
        if t in have:
            return t
    return None


_DEFAULT_LABEL_RX = {
    "abstract_deadline": r"\babstracts?\b|\bsubmissions?\b|\bsubmit\b|\bcall for\b|\bposters?\b|\bpapers\b|\blate[- ]breaking\b",
    "early_bird_deadline": r"\bearly\b|\bbird\b|\badvance\b|\bregistration\b|\bbook(?:ing)?\b|\breduced\b|\bdiscount\w*\b|\bdeadline\b|\brates?\b|\bfees?\b",
    "registration_deadline": r"\bregistration\b|\bregister\b|\bbook(?:ing)?\b|\bdeadline\b|\bcloses?\b|\badvance\b",
    "start_date": r".",
    "end_date": r".",
    "session_start": r".",
    "session_end": r".",
}
_PLACE_LABEL_RX = re.compile(
    r"\b(?:venues?|location|locations|address|held\s+(?:[\w-]+\s+){0,4}?(?:at|in)|tak(?:es|ing)\s+place|will\s+take\s+place|where|"
    r"in[- ]person\s+at|hosted\s+(?:at|in)|join\s+us\s+(?:at|in)|located|venue\s+details|conference\s+centre)\b", re.I)
_CPD_UNIT_RX = re.compile(r"\b(?:cpd|cme|credits?|points?|hours?|hrs|ects|ebac|ecmec\w*|ama\s+pra|category\s+1|ceus?|ce\s+credits?)\b", re.I)
_FEE_DEFAULT_RX = re.compile(r"\b(?:fees?|rates?|prices?|registration|costs?|tickets?|delegates?|members?|students?|trainees?|"
                             r"charged|payable|to\s+attend)\b", re.I)


# ---------------------------------------------------------------- dates

_MON_NAMES = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10,
              "nov": 11, "dec": 12}
_MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_WD = r"(?:(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\.?,?\s+)"
# OR-FW5: the ordinal may stand apart from its day ("14 th December" - SBNS #3291 renders "14<sup>th</sup>" with a space)
_DAY = r"\d{1,2}(?!\d)(?:\s?(?:st|nd|rd|th)\b|(?:st|nd|rd|th))?"
_DSEP = r"\s*(?:-|–|—|to|and|&|,|until|through|thru)\s*"
_DAYLIST = _DAY + r"(?:" + _DSEP + _WD + r"?" + _DAY + r")*"
_DAY_FIRST = re.compile(r"(?<![\d/.:-])(" + _DAYLIST + r")\s*(?:of\s+)?" + _MON + r"\b\.?(?:,?\s*(\d{4})(?!\d))?", re.I)
_MON_FIRST = re.compile(r"\b" + _MON + r"\b\.?\s+(" + _DAYLIST + r")(?:\s*,?\s*(\d{4})(?!\d))?", re.I)
_NUMERIC = re.compile(r"(?<![\d/.:-])(\d{1,2})([/.\-])(\d{1,2})\2(\d{4}|\d{2})(?![\d/.]|-\d)")
_ISO = re.compile(r"(?<![\d/.-])(\d{4})([-/.])(\d{1,2})\2(\d{1,2})(?![\d/.-])")
_DMY_ABBR = re.compile(r"(?<![\d/.-])(\d{1,2})-" + _MON + r"-(\d{2,4})(?!\d)", re.I)


def _mon(name: str) -> Optional[int]:
    return _MON_NAMES.get((name or "").lower()[:3])


def _valid(y: Optional[int], m: int, d: int) -> bool:
    try:
        date(y or 2000, m, d)
        return True
    except (ValueError, TypeError):
        return False


def _year(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    y = int(raw)
    return y + 2000 if y < 100 else y


def scan_dates(text: str) -> List[Tuple[Optional[int], int, int, int, int]]:
    """Every date written in `text`: (year or None, month, day, start, end) - see module docstring."""
    t = _clean(text or "")
    hits: List[Tuple[Optional[int], int, int, int, int]] = []
    named: List[Tuple[int, int, Optional[int], List[Tuple[int, int]]]] = []   # (start, end, year, [(m, d)])
    for rx, day_first in ((_DAY_FIRST, True), (_MON_FIRST, False)):
        for m in rx.finditer(t):
            days_raw = m.group(1) if day_first else m.group(2)
            mon = _mon(m.group(2) if day_first else m.group(1))
            if mon is None:
                continue
            y = _year(m.group(3))
            days = [int(x) for x in re.findall(r"\d{1,2}", re.sub(r"(?i)st|nd|rd|th", " ", days_raw))]
            named.append((m.start(), m.end(), y, [(mon, d) for d in days if 1 <= d <= 31]))
    named.sort()
    # a yearless part of a range takes the year of the part that follows it ("12 January - 14 February 2027",
    # "February 28-March 3, 2027"), or of the part before it ("3 March 2027 to 5 March")
    for i, (s, e, y, md) in enumerate(named):
        if y is None:
            for j in (i + 1, i - 1):
                if 0 <= j < len(named) and named[j][2] is not None:
                    a, b = (e, named[j][0]) if j > i else (named[j][1], s)
                    if 0 <= b - a <= 8 and re.fullmatch(r"\s*(?:-|–|—|to|until|through|and|&)?\s*", t[a:b] if a <= b else ""):
                        y = named[j][2]
                        break
        for mon, d in md:
            if _valid(y, mon, d):
                hits.append((y, mon, d, s, e))
    for m in _NUMERIC.finditer(t):
        a, b, y = int(m.group(1)), int(m.group(3)), _year(m.group(4))
        for mon, d in ((b, a), (a, b)):
            if 1 <= mon <= 12 and _valid(y, mon, d):
                hits.append((y, mon, d, m.start(), m.end()))
    for m in _ISO.finditer(t):
        y, mon, d = int(m.group(1)), int(m.group(3)), int(m.group(4))
        if 1900 < y < 2100 and _valid(y, mon, d):
            hits.append((y, mon, d, m.start(), m.end()))
    for m in _DMY_ABBR.finditer(t):
        mon = _mon(m.group(2))
        if mon and _valid(_year(m.group(3)), mon, int(m.group(1))):
            hits.append((_year(m.group(3)), mon, int(m.group(1)), m.start(), m.end()))
    return sorted(set(hits), key=lambda h: (h[3], h[4]))


def _as_date(value) -> Optional[date]:
    if isinstance(value, date):
        return value
    m = re.match(r"^\s*(\d{4})-(\d{2})-(\d{2})", str(value or ""))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


@lru_cache(maxsize=256)
def _scan_cached(text: str) -> Tuple[Tuple[Optional[int], int, int, int, int], ...]:
    return tuple(scan_dates(text))


def _date_hits(text: str, d: date) -> List[Tuple[int, int]]:
    return [(s, e) for (y, mo, dd, s, e) in _scan_cached(text) if mo == d.month and dd == d.day and (y is None or y == d.year)]


# ---------------------------------------------------------------- finders

def _amount_of(value, currency):
    if isinstance(value, dict):
        return value.get("price_gbp"), money.normalize_currency(value.get("currency")) or currency, value.get("tier_label")
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return value[0], money.normalize_currency(value[1]) or currency, None
    return value, currency, None


_FREE_RX = re.compile(r"\bfree(?:\s+of\s+charge)?\b|\bno\s+charge\b|\bcomplimentary\b|\bno\s+fee\b|\bfoc\b|"
                      r"\bno\s+(?:registration|attendance|delegate|conference|course)\s+fees?\b", re.I)   # OR-FW7: + "no registration fee"
# OR-FW5 (BTS #3598 'Registration · Free' on a sold-out "COURSE FEE: £399" page): a free word that says nothing about the
# ticket ("feel free to contact us", "free to download", "gluten-free", "free parking") is no evidence of a £0 price
_FREE_NOT_PRICE_RX = re.compile(
    r"\bfeel\s+free\b|\bfree\s+to\s+(?:contact|get|ask|email|e-mail|call|reach|share|join|download|use|browse|sign)\b|"
    r"(?<=[A-Za-z])[-\u2010\u2011]free\b|\bfree[-\u2010\u2011](?=[A-Za-z])|\bduty\s+free\b|"
    r"\bfree\s+(?:wi-?fi|parking|shuttle|transfers?|gifts?|resources?|downloads?|trials?|guides?|e-?books?|newsletters?)\b", re.I)


def _column_header_hit(text: str, ls: int, le: int, start: int, label: str, dist: Sequence[str],
                       gen: Sequence[str]) -> Optional[str]:
    """Pricing fix (Dec 2026), map pages only: a grid whose categories are its COLUMNS (ESMO Summit Africa: rows
    'Early registration', columns 'ESMO Members' / 'Non-ESMO Members'). The amount's own column header (walking up
    through the table's price rows to the first line with the same number of tab cells and no priced cell; a line with
    another cell count ends the table) must carry a distinctive word of the label, every
    distinctive word must sit in that header or the row's own first cell, and the row's first cell must carry a word of
    the label, and every word of the header must be in the label. Never a word from anywhere else on the page."""
    cells = text[ls:le].split("\t")
    if len(cells) < 3:
        return None
    idx = text[ls:start].count("\t")
    if idx < 1 or idx >= len(cells):
        return None
    for a, b in _prev_lines(text, ls, 12):
        row = text[a:b].split("\t")
        if len(row) != len(cells):
            return None                      # left the table before its header row
        if any(m.currency for c in row[1:] for m in money.find_amounts(c, context=c)):
            continue                         # another price row of the same table
        head, own = row[idx], cells[0]
        if not any(_tokens_in(head, [t]) for t in dist):
            return None
        label_words = {_stem(w) for w in re.findall(r"[a-z]{3,}", fold(label))}
        if not all(_stem(w) in label_words for w in re.findall(r"[a-z]{3,}", fold(head))):
            return None                      # 'Non-ESMO Members' is not the column of an 'ESMO Members' price
        if not all(_tokens_in(head, [t]) or _tokens_in(own, [t]) for t in dist):
            return None
        return _tokens_in(own, list(dist) + list(gen)) and _tokens_in(head, dist)
    return None


def _money_label(text: str, start: int, end: int, label: Optional[str], grid_row: bool,
                 structured: bool, column_headers: bool = False) -> Tuple[bool, Optional[str]]:
    if structured:
        return True, label
    ls, le = _line_bounds(text, start)
    own_before = text[ls:start]
    own_line = text[ls:le]
    if label:
        dist, gen = label_tokens(label)
        if grid_row:
            hit = _tokens_in(own_line, dist) if dist else _tokens_in(own_line, gen)
            if hit is None and column_headers and dist:
                hit = _column_header_hit(text, ls, le, start, label, dist, gen)
            return (hit is not None), hit
        segments = [own_before] + [text[a:b] for a, b in _prev_lines(text, ls, 3)] + [text[end:le]]
        toks = dist or gen                 # a distinctive word must match when the label has one
        for seg in segments:
            hit = _tokens_in(seg, toks)
            if hit:
                return True, hit
        if not dist:                       # "Standard" / "Registration fee": a generic label is "the price"
            for seg in segments[:-1]:
                m = _FEE_DEFAULT_RX.search(seg)
                if m:
                    return True, m.group(0)
        return False, None
    segs = [own_line] + [text[a:b] for a, b in _prev_lines(text, ls, 3)]
    for seg in segs:
        m = _FEE_DEFAULT_RX.search(seg)
        if m:
            return True, m.group(0)
    return False, None


_ZERO_CONTEXT_RX = re.compile(r"\b(?:registration|register|fees?|costs?|charges?|prices?|admission|attend\w*|entry)\b", re.I)
_EVENT_NOUNS = (r"(?:event|course|meeting|conference|congress|webinar|workshop|symposium|session|seminar|masterclass|lecture|"
                r"programme|program|study\s+day|training|summit)")
# OR-FW7 (H1): a direct statement that THIS event / its registration costs nothing ("This event is free of charge",
# "the course is completely free"); L1: "This webinar is free to join" / "Registration is free to join" - the only
# "free to join" that is a price ("members are free to join the society" stays a permission, _FREE_NOT_PRICE_RX)
_ZERO_EVENT_FREE_RX = re.compile(r"\bthis\s+" + _EVENT_NOUNS + r"\s+(?:is|will\s+be)\s+(?:completely\s+|entirely\s+|totally\s+|"
                                 r"absolutely\s+)?free\b", re.I)
# OR-FW8 (N1, Level 2): a statement about a PART of the event is no statement about the event - "The pre-congress workshop
# is free.", "The opening lecture is free and open to the public.", "The Sunday welcome session is free.", "Day 3 training
# session will be free." evidenced a generic 'Registration · Free' beside €450 / €650 rows. The statement must name THIS
# event / course / ... directly ("this" before the noun - the row's own type is not known here) and the line must carry no
# sub-event modifier: pre-/post-congress, satellite, welcome, opening, closing, evening, social, "day N", a weekday.
_ZERO_SUB_EVENT_RX = re.compile(
    r"\b(?:pre|post)[- ]?(?:congress|conference|meeting|course|event)|\bsatellite\b|\bwelcome\b|\bopening\b|\bclosing\b|"
    r"\bevenings?\b|\bsocial\b|\bday\s*\d+\b|\b(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)day\b", re.I)
# OR-FW7 (H1, Level 2): "free for <someone>" restricts the free price to a group ("free of charge for NHS staff"), unless
# the group is everyone ("free for all delegates") or the phrase names the event ("no registration fee for this meeting")
_ZERO_FOR_SOMEONE_RX = re.compile(r"\W*(?:to\s+(?:attend|join)\s+)?for\s+(?!all\b|everyone\b|everybody\b|anyone\b|any\b|"
                                  r"(?:this|the)\s+" + _EVENT_NOUNS + r"\b)", re.I)
_NO_REG_FEE_RX = re.compile(r"no\s+(?:registration|attendance|delegate|conference|course)\s+fees?", re.I)
_FREE_TO_JOIN_RX = re.compile(r"\b(?:registration|attendance|admission|entry|" + _EVENT_NOUNS[3:-1] + r")\s+(?:is|are|will\s+be)\s+"
                              r"(?:completely\s+|entirely\s+|totally\s+|absolutely\s+)?(free)\s+to\s+(?:join|attend)\b", re.I)
# OR-FW7 (H1, Level 2): a line that names a category other than "registration in general" - press, children, accompanying
# persons, exhibition visitors, catering, parking, a ticket category (members, students ...), virtual / recorded access - is
# no evidence that a GENERIC £0 tier ('Registration · Free', 'Free') is the event's price: "Press Representatives | Free of
# charge" beside €450 / €650 rows made 109 events show "Free" on 2026-10-27. The whole line is tested (stricter than the
# text before the free word: "Registration is free for members" is a member rate, not a free event).
_ZERO_OTHER_CATEGORY_RX = re.compile(
    r"\b(?:press|media|journalists?|child(?:ren)?|kids?|infants?|babies|under[- ]?\d+s?|accompanying|accompanied|partners?|"
    r"spouses?|guests?|exhibition|exhibitors?|exhibits?|visitors?|lunch(?:es)?|refreshments?|coffee|tea|catering|"
    r"breakfasts?|dinners?|receptions?|drinks|parking|car\s+park|posters?|printing|wi-?fi|cloakroom|cr[e\u00e8]che|childcare|"
    r"shuttles?|transfers?|transport|accommodation|hotels?|sponsors?|industry|members?|membership|non-?members?|students?|"
    r"trainees?|nurses?|residents?|juniors?|seniors?|retired|emerit\w*|speakers?|faculty|chairs?|moderators?|presenters?|"
    r"invited|volunteers?|honorary|patients?|carers?|live-?stream\w*|on[- ]demand|recordings?|"
    r"(?:virtual|online|remote)\s+(?:attendance|access|participation|delegates?|tickets?|registration|option))\b", re.I)


def is_generic_free_label(label: Optional[str]) -> bool:
    """OR-FW8 (N1): a zero tier's label names no category of its own once its free word is removed - 'Registration · Free',
    'Free', 'Free of charge', 'Standard · £0' - so it claims the EVENT is free (the strict generic rule of _zero_label).
    'Members · Free', 'Trainees · Free', 'Student · £0' carry a distinctive word and are judged by it."""
    rest = " ".join(_FREE_RX.sub(" ", str(label or "")).split()).strip(" \u00b7|:,-")
    if not re.search(r"[A-Za-z]{3}", rest):
        return True
    dist, _gen = label_tokens(rest)
    return not dist


def _zero_label(text: str, start: int, end: int, toks: Optional[List[str]],
                generic: Optional[List[str]] = None) -> Tuple[bool, Optional[str]]:
    """OR-FW5: the label test of a £0 / free amount (see _iter_money). A label with a DISTINCTIVE word (its "Free" removed;
    'Trainees · Free'): one of the label's words on the amount's line or the 3 lines above (`toks`). OR-FW7 (H1): a label
    with only GENERIC words left ('Registration · Free', 'Free', 'Free of charge'; `toks` None, `generic` = its generic
    words) claims the EVENT is free: the free word / £0 must sit on a line that names no other category
    (_ZERO_OTHER_CATEGORY_RX) and, on that SAME line, a registration / fee / attend word or one of the label's generic
    words, or a direct statement about the event (_ZERO_EVENT_FREE_RX); "free for <a group>" never counts unless the
    group is everyone (_ZERO_FOR_SOMEONE_RX). A heading above never counts."""
    ls, le = _line_bounds(text, start)
    if toks:
        segments = [text[ls:start], text[end:le]] + [text[a:b] for a, b in _prev_lines(text, ls, 3)]
        for seg in segments:
            hit = _tokens_in(seg, toks)
            if hit:
                return True, hit
        return False, None
    line = text[ls:le]
    if _ZERO_OTHER_CATEGORY_RX.search(line) or _ZERO_FOR_SOMEONE_RX.match(text[end:le]):
        return False, None
    for seg in (text[ls:start], text[end:le]):
        m = _ZERO_CONTEXT_RX.search(seg)
        hit = m.group(0) if m else _tokens_in(seg, generic or ())
        if hit:
            return True, hit
    if _NO_REG_FEE_RX.fullmatch(text[start:end]):          # "There is no registration fee" names it itself
        return True, text[start:end]
    m = _ZERO_EVENT_FREE_RX.search(line)
    if m and not _ZERO_SUB_EVENT_RX.search(line):
        return True, m.group(0)
    return False, None


def _ev(field, value, text, s, en, e: EvidenceText, match: str, label) -> Evidence:
    return Evidence(field, value, _snippet(text, s, en), e.url, e.identity, e.kind, match, label, s, text,
                    tuple(getattr(e, "headings", ()) or ()))


@lru_cache(maxsize=64)
def _line_amounts(text: str, structured: bool) -> Tuple[Tuple[int, str, tuple], ...]:
    """(line start, line, amounts) for every line of a cleaned corpus text - parsed once per text, since
    check_tiers asks for every tier of an event against the same pages."""
    head = text[:4000]
    out = []
    pos = 0
    for line in text.split("\n"):
        lstart = pos
        pos += len(line) + 1
        try:
            found = money.find_amounts(line, context=head) if re.search(r"\d", line) else []
        except Exception:  # noqa: BLE001
            found = []
        if not found and structured and re.search(r"\d", line):
            found = money.find_amounts(line, context=head, require_currency=False)
        out.append((lstart, line, tuple(found)))
    return tuple(out)


def _iter_money(field, value, corpus, label_hint, currency):
    amount, cur, own_label = _amount_of(value, currency)
    label = label_hint if label_hint is not None else own_label
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return
    zero_toks: Optional[List[str]] = None
    zero_gen: List[str] = []
    if amount == 0:
        # OR-FW5: a free tier's own "Free" never evidences itself - the free word must sit next to the label's OTHER words,
        # generic ones included ('Registration · Free' needs "registration" near it: "Few tickets left / Free" in another
        # event's card does not do); a label with no other word needs a registration / fee / attend word near it
        if label:
            label = " ".join(_FREE_RX.sub(" ", label).split()).strip(" \u00b7|:,-")
            label = label if re.search(r"[A-Za-z]{3}", label) else None
        dist, gen = label_tokens(label or "")
        zero_toks = (dist + gen) if dist else None      # OR-FW7: no distinctive word left -> the strict generic rule
        zero_gen = gen
    for e in corpus:
        text = _clean(e.text)
        head = text[:4000]
        structured = e.kind == "structured"
        for lstart, line, found in _line_amounts(text, structured):
            if amount == 0:
                not_price = [x.span() for x in _FREE_NOT_PRICE_RX.finditer(line)]
                join_ok = {x.start(1) for x in _FREE_TO_JOIN_RX.finditer(line)}      # OR-FW7 L1
                for m in _FREE_RX.finditer(line):
                    if m.start() not in join_ok and any(a <= m.start() < b or m.start() <= a < m.end() for a, b in not_price):
                        continue
                    s, en = lstart + m.start(), lstart + m.end()
                    ok, hit = (_money_label(text, s, en, label, False, structured) if structured
                               else _zero_label(text, s, en, zero_toks, zero_gen))
                    if ok:
                        yield _ev(field, value, text, s, en, e, "free", hit)
                # fix wave 3: a literal zero amount ("$0", "£0.00") next to its label is evidence too (AACR Patient
                # Advocate Member rows); fall through to the amount match below
            if not any(abs(m.amount - amount) <= 0.005 for m in found):
                continue
            grid_row = len([f for f in found if f.currency]) >= 2
            for mny in found:
                if abs(mny.amount - amount) > 0.005 or mny.high is not None:
                    continue
                if amount == 0 and not mny.currency and not re.fullmatch(r"0[.,]00", line[mny.span[0]:mny.span[1]].strip()):
                    continue                     # OR-FW5: a bare "0" (a structured text's counter / flag) is no £0 price
                mcur = mny.currency or (money.detect_currency(line + " " + head) if structured else None)
                if cur and mcur != cur:
                    continue
                s, en = lstart + mny.span[0], lstart + mny.span[1]
                if amount == 0 and not structured and not grid_row:
                    ok, hit = _zero_label(text, s, en, zero_toks, zero_gen)
                else:
                    ok, hit = _money_label(text, s, en, label, grid_row, structured, e.column_headers)
                if ok:
                    yield _ev(field, value, text, s, en, e, "amount", hit)


def _iter_date(field, value, corpus, label_hint):
    d = _as_date(value)
    if d is None:
        return
    toks: List[str] = []
    rx = None
    if label_hint:
        dist, gen = label_tokens(label_hint)
        toks = dist or gen
    else:
        rx = re.compile(_DEFAULT_LABEL_RX.get(field, r"."), re.I)
    for e in corpus:
        text = _clean(e.text)
        for s, en in _date_hits(text, d):
            if e.kind == "structured":
                yield _ev(field, d.isoformat(), text, s, en, e, "date", None)
                continue
            win = text[max(0, s - 200): min(len(text), en + 80)]
            if toks:
                hit = _tokens_in(win, toks)
            else:
                m = rx.search(win)
                hit = m.group(0) if m else None
            if hit:
                yield _ev(field, d.isoformat(), text, s, en, e, "date", hit)


# FW5 (H-1, Level 2): a place is evidenced only by the event's MAIN content, never by a company footer. Lines naming a
# registered office / company or charity number / head office / copyright are blanked before matching (and the line after a
# label-only "Registered Office Address :" line, which holds the address itself).
_EXCLUDED_PLACE_LINE_RX = re.compile(
    r"\bregistered\s+(?:office|address|in\s+(?:england|scotland|wales|ireland)|charity|company|no\b|number)|"
    r"\bcompany\s+(?:no\b|number|registration|reg\b|name)|\bregistration\s+(?:no\b|number)|\bcountry\s+of\s+registration\b|"
    r"\bcharity\s+(?:no\b|number|reg)|\bhead\s+office\b|\bheadquarters\b|\u00a9|\bcopyright\b|"
    r"\ball\s+rights\s+reserved\b|\bvat\s+(?:no\b|number|reg)", re.I)
# a line that only names a place label ("Venue", "Location:", "Primary venue", "Address") labels the line under it
_PLACE_LABEL_LINE_RX = re.compile(
    r"^\W*(?:(?:primary|event|course|conference|meeting|congress)\s+)?(?:venues?|location|address|where|venue\s+details|"
    r"venue\s+(?:and|&)\s+travel|held\s+at|(?:venue|location)\s+(?:of|for)\s+the\s+(?:event|course|conference|meeting|"
    r"congress|day))\W*$", re.I)
_SENTENCE_END_RX = re.compile(r"[.!?](?=\s+[A-Z0-9])")


# VP2 (Level 2): an explicitly labelled venue line ("Venue: European Society of Pathology Headquarters, Brussels", ESP #2172)
# is the event's venue even when it names a headquarters / head office; only a registered-office / company / charity / VAT /
# copyright line is blanked then.
_VENUE_LABEL_START_RX = re.compile(
    r"^\W*(?:(?:event|course|conference|meeting|congress|primary|main|workshop)\s+)?(?:venue|location|where)\s*[:–—\t-]",
    re.I)
_HQ_ONLY_RX = re.compile(r"\bhead\s+office\b|\bheadquarters\b", re.I)


def _excluded_place_line(ln: str) -> bool:
    if not _EXCLUDED_PLACE_LINE_RX.search(ln):
        return False
    if _VENUE_LABEL_START_RX.match(ln) and not _EXCLUDED_PLACE_LINE_RX.search(_HQ_ONLY_RX.sub(" ", ln)):
        return False
    return True


def _place_text(e: "EvidenceText") -> str:
    """The text a place is judged on (H-1): the main content when known, every excluded line blanked (same length)."""
    text = _clean(e.main if e.main is not None else e.text)
    lines = text.split("\n")
    out, blank_next = [], False
    for ln in lines:
        if blank_next or _excluded_place_line(ln):
            label_only = bool(_EXCLUDED_PLACE_LINE_RX.search(ln)) and (
                ln.rstrip().endswith(":") or len(re.findall(r"[A-Za-z0-9]+", _EXCLUDED_PLACE_LINE_RX.sub(" ", ln))) <= 2)
            blank_next = label_only and not blank_next
            out.append(" " * len(ln))
            continue
        out.append(ln)
    return "\n".join(out)


def venue_text(e: "EvidenceText") -> str:
    """VP2: the text the event's venue context is read from (location.venue_values) - the place text of an own / STRONG page
    (main content when known; registered-office / company / footer lines blanked; an explicitly labelled venue line kept)."""
    return _place_text(e)


def venue_text_from_html(html: str) -> str:
    """VP2: venue_text of a page given as HTML (the main content, chrome removed)."""
    try:
        main = main_text(html)
    except Exception:  # noqa: BLE001
        main = None
    return _place_text(EvidenceText("", "own_page", "page", text_from_html(html or ""), (), main))


def _place_patterns(place: str) -> List["re.Pattern[str]"]:
    """The full place, plus its first comma segment when that segment has letters (H-1: never a numeric-only first segment -
    "75, Bournemouth Road" must not match on "75"; then the first two segments are the short form)."""
    out = []
    segs = [x.strip() for x in place.split(",") if x.strip()]
    cands = [place]
    if len(segs) > 1:
        if len(re.findall(r"[A-Za-z]", segs[0])) >= 3:
            cands.append(segs[0])
        elif len(segs) > 2 and len(re.findall(r"[A-Za-z]", segs[1])) >= 3:
            cands.append(segs[0] + " " + segs[1])
    for cand in cands:
        toks = fold(cand).split()
        if not toks or not re.search(r"[a-z]{2}", " ".join(toks)):
            continue
        out.append(re.compile(r"(?<![a-z0-9])" + r"\s+".join(re.escape(t) for t in toks) + r"(?![a-z0-9])"))
    return out


def _sentence_ends(text: str, ls: int, le: int) -> List[Tuple[int, int]]:
    """The sentence ends of the line [ls, le) as (start, end) spans: a '.', '!' or '?' followed by a space and a capital /
    digit, not closing a short abbreviation (St. / Dr. / Rd. / No.)."""
    out = []
    for m in _SENTENCE_END_RX.finditer(text, ls, le):
        if re.search(r"(?:^|\s)[A-Z][a-z]{0,2}$", text[max(ls, m.start() - 4):m.start()]):
            continue
        out.append((m.start(), m.end()))
    return out


def _sentence_bounds(text: str, ls: int, le: int, s: int, en: int, ends: Optional[List[Tuple[int, int]]] = None
                     ) -> Tuple[int, int]:
    """The sentence of [s, en) inside its line [ls, le): a '.', '!' or '?' followed by a space and a capital / digit ends a
    sentence, unless it closes a short abbreviation (St. / Dr. / Rd. / No.). FW6 (LOW 2): `ends` = _sentence_ends of the line
    (computed once per line by the caller); the sentence is found by bisection, not by rescanning the line per match."""
    if ends is None:
        ends = _sentence_ends(text, ls, le)
    a, b = ls, le
    k = _bisect.bisect_right(ends, (s, -1)) - 1      # last end starting before s
    while k >= 0 and ends[k][1] > s:
        k -= 1
    if k >= 0:
        a = ends[k][1]
    j = _bisect.bisect_left(ends, (en, -1))          # first end starting at / after en
    if j < len(ends):
        b = ends[j][0]
    return a, b


def _place_label(text: str, ftext: str, s: int, en: int, dates, near_pats, cache: Optional[dict] = None) -> Optional[str]:
    """FW5 (H-1, Level 2): a location word in the SAME sentence of the same line, or a label-only line right above; one of
    the event's own dates on the same line or the line above / below (the title / dates / venue header block); or the
    evidenced venue (a city's `near`) on the same line or up to 3 lines above (an address block).
    FW6 (LOW 2): `cache` (one dict per text, made by _iter_place) memoises every per-line computation, so many matches on one
    long line cost one scan of that line, not one per match."""
    if cache is None:
        cache = {}
    lb = cache.get("line")
    if lb is not None and lb[0] <= s < lb[1]:
        ls, le = lb
    else:
        ls, le = _line_bounds(text, s)
        cache["line"] = (ls, le)
    key = ("ends", ls)
    ends = cache.get(key)
    if ends is None:
        ends = cache[key] = _sentence_ends(text, ls, le)
    sa, sb = _sentence_bounds(text, ls, le, s, en, ends)
    key = ("lab", sa, sb)
    if key not in cache:
        lab = _PLACE_LABEL_RX.search(text[sa:sb])
        cache[key] = lab.group(0) if lab else None
    if cache[key]:
        return cache[key]
    key = ("prev", ls)
    prev = cache.get(key)
    if prev is None:
        prev = cache[key] = _prev_lines(text, ls, 3)
    if prev:
        pa, pb = prev[0]
        if _PLACE_LABEL_LINE_RX.match(text[pa:pb].strip() or "-"):
            return text[pa:pb].strip()
    nb = text.find("\n", le + 1) if le < len(text) else -1
    block = [(ls, le)] + prev[:1] + ([(le + 1, len(text) if nb < 0 else nb)] if le < len(text) else [])
    for d in dates:
        for a, b in block:
            key = ("date", a, b, d)
            if key not in cache:
                cache[key] = bool(_date_hits(text[a:b], d))
            if cache[key]:
                return d.isoformat()
    na = prev[-1][0] if prev else ls
    for i, np in enumerate(near_pats):
        key = ("near", i, na, le)
        spans = cache.get(key)
        if spans is None:
            spans = cache[key] = [(nm.start(), nm.end(), nm.group(0)) for nm in np.finditer(ftext, na, le)]
        for a, b, g in spans:
            if not (a <= s < b) and not (s <= a < en):
                return g
    return None


def _iter_place(field, value, corpus, event_dates, near):
    place = re.sub(r"\s+", " ", str(value or "")).strip()
    if not place:
        return
    pats = _place_patterns(place)
    if field == "city":                     # the town is stored by its English name, the page prints its own ("Lisboa", "Cd. de Panam\u00e1")
        from location import names_on_a_page
        pats += [p for n in names_on_a_page(place) for p in _place_patterns(n)[:1]]
    near_pats = [p for n in (near or ()) if n for p in _place_patterns(str(n))[:1]]
    dates = [d for d in (_as_date(x) for x in (event_dates or ())) if d]
    for e in corpus:
        text = _clean(e.text) if e.kind == "structured" else _place_text(e)
        ftext = fold(text)
        cache: dict = {}
        for rx in pats:
            for m in rx.finditer(ftext):
                s, en = m.start(), m.end()
                if e.kind == "structured":
                    yield _ev(field, place, text, s, en, e, "place", None)
                    continue
                lab = _place_label(text, ftext, s, en, dates, near_pats, cache)
                if lab:
                    yield _ev(field, place, text, s, en, e, "place", lab)


_NUM_RX = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{1,2})?)(?![\d])")


_CELL_SPLIT_RX = re.compile(r"\t|\s\|\s")
_CAND_COL_RX = re.compile(r"\b(?:candidates?|delegates?|participants?|attendees?|trainees?|learners?|students?|per\s+person)\b", re.I)
_LEAD_NUM_RX = re.compile(r"^\s*(\d{1,3}(?:[.,]\d{1,2})?)(?![\d])")
_TABLE_HEADER_LOOKBACK = 8


def _cells(line: str) -> List[str]:
    return [c.strip() for c in _CELL_SPLIT_RX.split(line) if c.strip()]


def _row_label_variants(label: str) -> List[str]:
    """Folded variants of a row header: parentheticals dropped, split on '/' ("NLS / OH-NLS / NLS recertification")."""
    out = []
    for v in re.sub(r"\([^)]*\)", " ", label or "").split("/"):
        f = " ".join(fold(v).split())
        toks = f.split()
        if len(f) >= 3 and any(_stem(t) not in GENERIC_TITLE_WORDS and t not in _STOP for t in toks):
            out.append(f)
    return out


def _table_blocks(lines: List[str]):
    """(first line index, [cells per line]) for every run of consecutive lines with >= 2 cells (a flattened table:
    <td>/<th> become tabs in text_from_html; text tables use ' | ')."""
    i, n = 0, len(lines)
    while i < n:
        c = _cells(lines[i])
        if len(c) < 2:
            i += 1
            continue
        j, rows = i, []
        while j < n:
            c = _cells(lines[j])
            if len(c) < 2:
                break
            rows.append(c)
            j += 1
        yield i, rows
        i = j


def _iter_table_number(field, value, corpus, title, n: float):
    """OR-TB: a CPD value in a TABLE ROW. The row must name THIS event (its first cell - split on '/', parentheticals
    dropped - is a whole-word run of the event title; the LONGEST such label wins, so 'e-ALS' beats 'ALS' and a row of
    another course never counts), the table must be a CPD table (a CPD / credit / point / hour unit in its header row or
    on one of the 8 lines above it), and the value is the leading number of the row's CANDIDATE column (the column whose
    header says candidate / delegate / participant ...; else the column headed by the CPD unit; else the first value
    column) - a faculty / instructor column or a "(max 10 in any one year)" remark is no evidence."""
    for e in corpus:
        ttl = title or (e.headings[0] if getattr(e, "headings", None) else None)
        if not ttl:
            continue
        ftitle = " " + " ".join(fold(str(ttl)).split()) + " "
        text = _clean(e.text)
        lines = text.split("\n")
        starts, pos = [], 0
        for ln in lines:
            starts.append(pos)
            pos += len(ln) + 1
        for first, rows in _table_blocks(lines):
            ncol = max(len(r) for r in rows)
            # header names: a header row inside the block (no digit-led cell) or the single-cell lines right above it
            names: List[str] = []
            data_rows = []
            for r in rows:
                if not names and not any(_LEAD_NUM_RX.match(c) for c in r[1:]) and len(r) == ncol and not data_rows:
                    names = r
                else:
                    data_rows.append(r)
            above = [lines[k] for k in range(max(0, first - _TABLE_HEADER_LOOKBACK), first)]
            if not names:
                singles = [a.strip() for a in above if len(_cells(a)) < 2 and a.strip() and len(a) < 60]
                names = singles[-ncol:] if len(singles) >= ncol else []
            if not (any(_CPD_UNIT_RX.search(a) for a in above) or any(_CPD_UNIT_RX.search(c) for c in names)):
                continue
            col = None
            if len(names) == ncol:
                col = next((i for i, c in enumerate(names) if i and _CAND_COL_RX.search(c)), None)
                if col is None:
                    col = next((i for i, c in enumerate(names) if i and _CPD_UNIT_RX.search(c)), None)
            if col is None:
                col = 1
            best, best_len = [], 0
            for off, r in enumerate(rows):
                if r is names or len(r) <= col:
                    continue
                for v in _row_label_variants(r[0]):
                    if (" " + v + " ") in ftitle:
                        if len(v) > best_len:
                            best, best_len = [off], len(v)
                        elif len(v) == best_len and off not in best:
                            best.append(off)
            for off in best:
                r = rows[off]
                m = _LEAD_NUM_RX.match(r[col])
                if not m:
                    continue
                try:
                    x = float(m.group(1).replace(",", "."))
                except ValueError:
                    continue
                if abs(x - n) > 0.001 and not (n.is_integer() and not x.is_integer() and int(x + 0.5) == int(n)):
                    continue
                ls = starts[first + off]
                le = ls + len(lines[first + off])
                s = ls + lines[first + off].find(r[col])
                ev = _ev(field, value, text, s, s + len(m.group(1)), e, "number", names[col] if len(names) == ncol else "CPD table")
                # the snippet is the matched ROW (whitespace collapsed), not the 200 characters around a flattened table
                yield dataclasses.replace(ev, snippet=re.sub(r"\s+", " ", text[ls:le]).strip()[:SNIPPET_MAX])


def _iter_number(field, value, corpus, title=None):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return
    corpus = list(corpus)
    yield from _iter_line_number(field, value, corpus, n)
    yield from _iter_table_number(field, value, corpus, title, n)


def _iter_line_number(field, value, corpus, n):
    for e in corpus:
        text = _clean(e.text)
        pos = 0
        for line in text.split("\n"):
            lstart = pos
            pos += len(line) + 1
            for m in _NUM_RX.finditer(line):
                try:
                    x = float(m.group(1).replace(",", "."))
                    # FW5 (M-2): conferences.cpd_points is INTEGER - the validator stores 23.25 CME hours as 23 (half up);
                    # the page's / API's decimal is the evidence of that stored integer
                    if abs(x - n) > 0.001 and not (n.is_integer() and not x.is_integer() and int(x + 0.5) == int(n)):
                        continue
                except ValueError:
                    continue
                s = lstart + m.start()
                # FW5 (M-2): a structured text needs its CPD key on the line too ("CME hours: 23"); a bare number there
                # (the day of an ISO date "2027-01-23") is no CPD evidence
                u = _CPD_UNIT_RX.search(line[max(0, m.start() - 60): m.end() + 60])
                if u:
                    yield _ev(field, value, text, s, s + len(m.group(1)), e, "number", u.group(0))


def find_all(field: str, value, corpus: Iterable[EvidenceText], label_hint: Optional[str] = None, **opts) -> List[Evidence]:
    """Every labelled occurrence (corpus order). Same arguments as `find`."""
    if value is None or value == "":
        return []
    usable = _usable(corpus, tuple(opts.get("identities") or IDENTITIES_OK))
    if not usable:
        return []
    if field in MONEY_FIELDS:
        it = _iter_money(field, value, usable, label_hint, money.normalize_currency(opts.get("currency")))
    elif field in DATE_FIELDS:
        it = _iter_date(field, value, usable, label_hint)
    elif field in PLACE_FIELDS:
        it = _iter_place(field, value, usable, opts.get("event_dates"), opts.get("near"))
    elif field in NUMBER_FIELDS:
        it = _iter_number(field, value, usable, opts.get("title"))
    else:
        return []
    return list(it)


def find(field: str, value, corpus: Iterable[EvidenceText], label_hint: Optional[str] = None, **opts) -> Optional[Evidence]:
    """See the module docstring. None when the value is NULL, the field is unknown, or no labelled
    occurrence exists in an own_page / strong text of `corpus`."""
    if value is None or value == "":
        return None
    usable = _usable(corpus, tuple(opts.get("identities") or IDENTITIES_OK))
    if not usable:
        return None
    if field in MONEY_FIELDS:
        it = _iter_money(field, value, usable, label_hint, money.normalize_currency(opts.get("currency")))
    elif field in DATE_FIELDS:
        it = _iter_date(field, value, usable, label_hint)
    elif field in PLACE_FIELDS:
        it = _iter_place(field, value, usable, opts.get("event_dates"), opts.get("near"))
    elif field in NUMBER_FIELDS:
        it = _iter_number(field, value, usable, opts.get("title"))
    else:
        return None
    return next(iter(it), None)


# ---------------------------------------------------------------- real headings (fix wave 3, H1)

_CHROME_RX = re.compile(r"(?is)<(nav|header|footer|aside)\b.*?</\1\s*>")
_HEADING_RX = re.compile(r"(?is)<h([1-6])\b[^>]*>(.*?)</h\1\s*>")


def norm_heading(text: str) -> str:
    """The comparison key of a heading line: folded, single-spaced."""
    return " ".join(fold(text or "").split())


def main_headings(html: str) -> Tuple[str, ...]:
    """The h1-h6 texts of the page's main content (script / style and nav / header / footer / aside blocks removed),
    as `norm_heading` keys. () when the page has none."""
    if not html:
        return ()
    h = strip_raw_blocks(html, ("script", "style", "noscript", "template"))
    h = strip_chrome(h, everywhere=True)            # FW6 (LOW 2): linear; same blocks as _CHROME_RX
    out = []
    for _lvl, inner in _HEADING_RX.findall(h):
        t = norm_heading(_html.unescape(re.sub(r"<[^>]+>", " ", inner)))
        if t and t not in out:
            out.append(t)
    return tuple(out)


# ---------------------------------------------------------------- page identity of the own page (fix wave 3, C1)

MIN_PAGE_TEXT_CHARS = 300      # Level 2: a real event page's visible text is never this short; a challenge page is
_CHALLENGE_TEXT_RX = re.compile(
    r"\bjust a moment\b|\bchecking (?:if the site connection is secure|your browser)|\bverify(?:ing)? (?:that )?you are "
    r"(?:a )?human\b|\benable javascript and cookies to continue\b|\battention required\b|\baccess denied\b|"
    r"\bddos protection by\b|\bplease wait while we (?:verify|check)\b|\bsecurity check to access\b|"
    r"\byou have been blocked\b|\brequest unsuccessful\b", re.I)
_EVENT_WORDS = frozenset("""
annual conference conferences congress congresses meeting meetings course courses workshop workshops symposium symposia
webinar webinars seminar seminars summit forum forums study days event events update updates programme program series
international national european world global virtual online live session sessions masterclass masterclasses training
part edition hybrid scientific clinical medical medicine society college royal day
""".split())
_MONTH_WORDS = frozenset("""january february march april may june july august september october november december
jan feb mar apr jun jul aug sep sept oct nov dec""".split())


def body_text(html: str) -> str:
    """Visible text of the page body (see the module docstring)."""
    if not html:
        return ""
    h = re.sub(r"(?is)<head\b.*?</head\s*>", " ", html)
    h = re.sub(r"(?is)<title\b.*?</title\s*>", " ", h)
    return text_from_html(h)


def title_tokens(title) -> List[str]:
    """See the module docstring."""
    t = str(title or "")
    acr = [a.lower() for a in re.findall(r"\b[A-Z][A-Z0-9]{2,}\b", t) if not a.isdigit()]
    words = [w for w in re.findall(r"[a-z][a-z'-]{3,}", fold(t))]
    dist = [_stem(w) for w in words if w not in _EVENT_WORDS and w not in _MONTH_WORDS and w not in _STOP]
    toks = list(dict.fromkeys([_stem(a) for a in acr] + dist))
    if not toks:
        toks = list(dict.fromkeys(_stem(w) for w in words if w not in _MONTH_WORDS))
    return toks


# FW5 (M-3, Level 2): words that every page of an oncology / society site carries - they never tell one event from another
GENERIC_TITLE_WORDS = frozenset(_stem(w) for w in """
cancer cancers oncology tumour tumours tumor tumors congress congresses annual conference meeting summit symposium
international european world global national society college association academy federation institute research update
clinical medical medicine health healthcare science sciences scientific education educational professional professionals
physician physicians doctors network course courses event events programme program
""".split())


def society_tokens(*names) -> frozenset:
    """FW5 (M-3): the identity tokens of a source's society code / name / listing name (scraper_sources.society, .name ...):
    a title word that is one of these names the society, not the event."""
    out = set()
    for n in names:
        if not n:
            continue
        out.update(_stem(a.lower()) for a in re.findall(r"\b[A-Z][A-Z0-9]{2,}\b", str(n)) if not a.isdigit())
        out.update(_stem(w) for w in re.findall(r"[a-z][a-z'-]{2,}", fold(str(n))) if w not in _STOP)
    return frozenset(out)


def identifies_event(text: str, title, ignore=()) -> Optional[bool]:
    """See the module docstring. FW5 (M-3): when the title has a DISTINCTIVE token (not a society token from `ignore`, not a
    GENERIC_TITLE_WORDS word), at least one of those must be a word of `text` too ("ESMO Breast Cancer Annual Congress 2027"
    is not identified by an ESMO gynaecological cancers page that shares only "ESMO" and "cancer")."""
    toks = title_tokens(title)
    if not toks:
        return None
    have = {_stem(w) for w in re.findall(r"[a-z0-9][a-z0-9'-]{2,}", fold(text or ""))}
    need = max(1, -(-len(toks) // 2))
    if sum(1 for t in toks if t in have) < need:
        return False
    skip = set(ignore or ()) | GENERIC_TITLE_WORDS
    distinct = [t for t in toks if t not in skip]
    return (not distinct) or any(t in have for t in distinct)


MIN_MAIN_TEXT_CHARS = 150      # FW5 (M-1, Level 2): the main content (chrome removed) of a real page; SAM's sparsest real
                               # pages have ~300, a "title + Loading..." render ~40
MIN_CONTENT_CHARS = 20         # FW5 (M-1, Level 2): "no content beyond the title + nav" - a real but sparse page (SAM's
                               # "12 December 2026 / Venue: Naas Hospital, Ireland" strip) keeps far more than this
# a cookie / consent / "enable JavaScript" / newsletter banner line is page chrome, not event content
_BANNER_LINE_RX = re.compile(r"\b(?:cookies?|consent|javascript|your\s+browser|privacy\s+(?:policy|settings)|accept\s+all|"
                             r"newsletter|subscribe|sign\s+in|log\s*in|loading)\b", re.I)


def _menu_line(ln: str) -> bool:
    """A short navigation-shaped line. A line with a digit, a 'Label:' colon or a currency sign is data ("12 December 2026",
    "Venue: Naas Hospital", "Cost £250"), never a menu item."""
    s = ln.strip()
    return (bool(s) and len(s.split()) <= 4 and len(s) <= 40 and not s.endswith((".", "?", "!"))
            and not re.search(r"\d|:|[£$€¥]", s))


def content_chars(text: str, titles=()) -> int:
    """FW5 (M-1): characters of `text` that are real content - not a menu run (>= 3 consecutive short lines), not a line of
    one or two words ("Loading...", "Register", "Share"), not a cookie / consent / JavaScript / newsletter banner line, not a
    line that only repeats the event title."""
    lines = [ln.strip() for ln in (text or "").split("\n")]
    tset = [set(fold(str(t)).split()) for t in titles if t]
    n, i = 0, 0
    while i < len(lines):
        j = i
        while j < len(lines) and _menu_line(lines[j]):
            j += 1
        if j - i >= 3:
            i = j
            continue
        ln = lines[i]
        i += 1
        words = fold(ln).split()
        if len(words) <= 2 or _BANNER_LINE_RX.search(ln):
            continue
        if any(ws and set(words) <= ws | {w for w in words if w.isdigit()} for ws in tset):
            continue
        n += len(ln)
    return n


def degraded_reason(text: str, title, *, main_text: Optional[str] = None, ignore=()) -> Optional[str]:
    """See the module docstring. FW5 (M-1): `main_text` (main_text(html), nav / footer / site header removed) under
    MIN_MAIN_TEXT_CHARS, or a page with fewer than MIN_CONTENT_CHARS of content beyond the title / menus / one-word lines,
    is 'thin_page' even when it names the event (a "Loading..." shell with its menu). `ignore`: society tokens (M-3)."""
    t = (text or "").strip()
    ident = identifies_event(t, title, ignore)
    if _CHALLENGE_TEXT_RX.search(t[:5000]) and ident is not True:
        return "challenge"
    if len(t) < MIN_PAGE_TEXT_CHARS:
        return "thin_page"
    if main_text is not None and len(main_text.strip()) < MIN_MAIN_TEXT_CHARS:
        return "thin_page"
    if content_chars(main_text if main_text is not None else t, [title]) < MIN_CONTENT_CHARS:
        return "thin_page"
    if ident is False:
        return "not_this_event"
    return None


_SITE_CHROME_LINKS = 6     # FW5 (H-1, Level 2): a site header outside the content with this many links is the site's chrome
_SITE_MENU_LINKS = 3       # FW6 (M-1, Level 2): ... or a link list (<ul> / <ol> / <menu>) holding this many links

_RAW_OPEN_RX = re.compile(r"<(head|title|script|style|noscript|template)\b", re.I)
_STRUCT_TAG_RX = re.compile(r"<(/?)(main|article|header|footer|aside|nav)\b[^>]*>", re.I)
_A_OPEN_RX = re.compile(r"<a\b", re.I)
_LIST_OPEN_RX = re.compile(r"<(?:ul|ol|menu)\b", re.I)
_NAV_OPEN_RX = re.compile(r"<nav\b|\brole\s*=\s*[\"']?navigation\b", re.I)
_H1_TAG_RX = re.compile(r"<(/?)h1\b[^>]*>", re.I)
_ALT_RX = re.compile(r"""\b(?:alt|title|aria-label)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.I)


def strip_raw_blocks(html: str, names: Sequence[str]) -> str:
    """`html` with every <name ...> ... </name> block (raw-text / non-nesting elements: head, title, script, style, ...) replaced
    by a space - the same blocks as re.sub(r"(?is)<(names)\b.*?</\1\s*>", " ", html) gives, in one linear pass (FW6 LOW 2: an
    unclosed tag repeated over a megabyte made the regex quadratic). An open tag with no close after it stays as text."""
    if not html:
        return ""
    wanted = {n.lower() for n in names}
    out, pos, at = [], 0, 0
    no_close = set()
    closers = {}
    while True:
        m = _RAW_OPEN_RX.search(html, at)
        if m is None:
            break
        name = m.group(1).lower()
        if name not in wanted or name in no_close:
            at = m.end()
            continue
        rx = closers.setdefault(name, re.compile(r"</" + name + r"\s*>", re.I))
        c = rx.search(html, m.end())
        if c is None:
            no_close.add(name)
            at = m.end()
            continue
        out.append(html[pos:m.start()])
        out.append(" ")
        pos = at = c.end()
    out.append(html[pos:])
    return "".join(out)


def _count_in(positions: List[int], a: int, b: int) -> int:
    return _bisect.bisect_left(positions, b) - _bisect.bisect_left(positions, a)


def _h1_spans(h: str) -> List[Tuple[int, int, int, int]]:
    """(open start, open end, close start, close end) of every closed <h1>, in one pass."""
    out, pending = [], None
    for m in _H1_TAG_RX.finditer(h):
        if m.group(1):
            if pending is not None:
                out.append((pending.start(), pending.end(), m.start(), m.end()))
                pending = None
        elif pending is None:
            pending = m
    return out


def strip_chrome(h: str, everywhere: bool = False) -> str:
    """`h` (script / style already removed) with the site chrome removed, in one linear pass over its structural tags.
    everywhere=True: every <nav>, <header>, <footer>, <aside> block (main_headings' rule, unchanged).
    Default - FW6 (M-1, Level 2) - the main-content rule:
      * <nav> (and any block with role="navigation") is always chrome;
      * <footer> / <aside> are chrome only OUTSIDE <main> / <article> (an article footer, an "Event details" sidebar
        inside the content stay: they hold the event's own venue and dates);
      * a <header> is chrome when it holds a <nav> / role="navigation", or when it sits OUTSIDE <main> / <article>, holds
        no <h1> with text (an event's own header carries the event title) and holds a nav-like link list
        (>= _SITE_MENU_LINKS links with a <ul> / <ol> / <menu>, or >= _SITE_CHROME_LINKS links). A link-rich event header
        inside the content, or one carrying its own <h1>, is kept.
    An element whose close tag never comes is left in place (as the regexes did)."""
    if not h:
        return ""
    a_pos = [m.start() for m in _A_OPEN_RX.finditer(h)]
    nav_pos = [m.start() for m in _NAV_OPEN_RX.finditer(h)]
    list_pos = [m.start() for m in _LIST_OPEN_RX.finditer(h)]
    h1s = None
    h1_starts: List[int] = []
    stack: List[Tuple[str, int, int]] = []
    counts = {"main": 0, "article": 0, "header": 0, "footer": 0, "aside": 0, "nav": 0}
    spans: List[Tuple[int, int]] = []
    for m in _STRUCT_TAG_RX.finditer(h):
        name = m.group(2).lower()
        if not m.group(1):
            stack.append((name, m.start(), m.end()))
            counts[name] += 1
            continue
        if not counts[name]:
            continue
        while True:                                   # unclosed elements above the match are dropped (never removed)
            e = stack.pop()
            counts[e[0]] -= 1
            if e[0] == name:
                break
        start, inner_a, inner_b, end = e[1], e[2], m.start(), m.end()
        if everywhere:
            if name != "main" and name != "article":
                spans.append((start, end))
            continue
        inside = counts["main"] + counts["article"] > 0
        if name == "nav":
            spans.append((start, end))
        elif name in ("footer", "aside"):
            if not inside:
                spans.append((start, end))
        elif name == "header":
            if _count_in(nav_pos, start, inner_b):    # a <nav> inside, or role="navigation" on / inside the header
                spans.append((start, end))
                continue
            if inside:
                continue
            links = _count_in(a_pos, inner_a, inner_b)
            menu = links >= _SITE_CHROME_LINKS or (links >= _SITE_MENU_LINKS and _count_in(list_pos, inner_a, inner_b) > 0)
            if not menu:
                continue
            if h1s is None:
                h1s = _h1_spans(h)
                h1_starts = [x[0] for x in h1s]
            k = _bisect.bisect_left(h1_starts, inner_a)
            own_title = False
            while k < len(h1s) and h1s[k][0] < inner_b:
                a1, b1, c1, d1 = h1s[k]
                if d1 <= inner_b and text_from_html(h[b1:c1]).strip():
                    own_title = True
                    break
                k += 1
            if own_title:
                continue                              # the event's own header (its title is here)
            spans.append((start, end))
    if not spans:
        return h
    spans.sort()
    out, pos = [], 0
    for a, b in spans:
        if b <= pos:
            continue                                  # nested in a block already removed
        a = max(a, pos)
        out.append(h[pos:a])
        out.append(" ")
        pos = b
    out.append(h[pos:])
    return "".join(out)


def main_html(html: str) -> str:
    """The page's main-content HTML: <head>, <title>, script / style and the site chrome (strip_chrome) removed."""
    if not html:
        return ""
    h = strip_raw_blocks(html, ("head",))
    h = strip_raw_blocks(h, ("script", "style", "noscript", "template", "title"))
    return strip_chrome(h)


def main_text(html: str) -> str:
    """FW5 (H-1 / M-1): the visible text of the page's MAIN content: <head>, script / style and the site chrome removed.
    FW6 (M-1): see strip_chrome - <nav> always; <footer> / <aside> only outside <main> / <article>; a <header> only when it
    holds a <nav>, or is a site header (outside the content, no <h1> with text, a nav-like link list). Linear in the page
    size (LOW 2)."""
    if not html:
        return ""
    return text_from_html(main_html(html))


def h1_texts(html: str, main: bool = True) -> List[str]:
    """The texts of the page's <h1> elements in order (of the main content when `main`). FW6 (LOW 1): an <h1> without text
    (a logo image) gives its image's alt / title / aria-label (or its own title / aria-label)."""
    h = main_html(html) if main else (html or "")
    out = []
    for a, b, c, _d in _h1_spans(h):
        t = " ".join(text_from_html(h[b:c]).split())
        if not t:
            alts = []
            for m in _ALT_RX.finditer(h[a:c]):
                v = next((g for g in m.groups() if g), "")
                v = " ".join(_html.unescape(v).split())
                if v and v not in alts:
                    alts.append(v)
            t = " ".join(alts)
        if t:
            out.append(t)
    return out


# ---------------------------------------------------------------- page capture (fix wave 3, C2)
import contextvars as _contextvars
from contextlib import contextmanager as _contextmanager

CAPTURE_MAX_TEXT = 400_000
CAPTURE_MAX_HTML = 2_000_000


@dataclass(frozen=True)
class CapturedPage:
    url: str
    text: str
    html: str = ""
    kind: str = "page"            # 'page' (an HTML page) | 'structured' (an API payload / table rendered as text)
    map_page: bool = False        # read by the pricing step at the place the source's reviewed pricing map names


_CAPTURE: "_contextvars.ContextVar[Optional[list]]" = _contextvars.ContextVar("evidence_capture", default=None)


@_contextmanager
def capture_pages():
    """Collect every page recorded by `record_page` inside this block (one detail extraction). Yields the list."""
    pages: List[CapturedPage] = []
    token = _CAPTURE.set(pages)
    try:
        yield pages
    finally:
        _CAPTURE.reset(token)


def capturing() -> bool:
    return _CAPTURE.get() is not None


def record_page(url, html=None, *, text=None, kind: str = "page") -> None:
    """Record one fetched page (see the module docstring). Never raises; a no-op when nothing is capturing."""
    pages = _CAPTURE.get()
    if pages is None or not url:
        return
    try:
        h = html if isinstance(html, str) else ""
        t = text if isinstance(text, str) else (text_from_html(h) if h else "")
        t = t[:CAPTURE_MAX_TEXT]
        if not t.strip():
            return
        u = str(url)
        if any(p.url == u and p.text == t for p in pages):
            return
        pages.append(CapturedPage(u, t, h[:CAPTURE_MAX_HTML], kind if kind in ("page", "structured") else "page"))
    except Exception:  # noqa: BLE001 - capture is evidence bookkeeping; it must never break a scrape
        return
