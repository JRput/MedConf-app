"""Venue / city fixer.

Strategy:
  1. Heuristic: look for "Venue:" / "Location:" / "Address:" / "held at"
     prefixes, postcode patterns, known UK city names
  2. LLM: ask for the venue text with strict "return null if not visible"
  3. Validate: not a nav phrase, length 5-200, must contain a letter
"""

from __future__ import annotations
import re
from typing import Callable, Optional, Tuple

from location import is_notice_value, is_online_location

_NAV_PHRASES = {
    "register", "login", "log in", "sign up", "menu", "search", "cookies",
    "privacy", "terms", "contact", "back to", "skip to", "newsletter",
    "members", "membership", "exams", "training",
}

_UK_POSTCODE_RE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2})\b", re.I)

_UK_CITIES = {
    "London", "Manchester", "Liverpool", "Leeds", "Sheffield", "Newcastle",
    "Birmingham", "Bristol", "Exeter", "Plymouth", "Southampton", "Brighton",
    "Oxford", "Cambridge", "Cardiff", "Edinburgh", "Glasgow", "Belfast",
    "Hull", "Bradford", "Lancashire", "York", "Norwich", "Portsmouth",
    "Sutton Coldfield", "Pembury", "Tunbridge Wells", "Maidstone",
    "Chorley", "Reading", "Kettering", "Thame", "Pune",
}

_VENUE_PREFIXES = (
    r"venue\s*[:\|]",
    r"location\s*[:\|]",
    r"address\s*[:\|]",
    r"held\s+at\b",
    r"taking\s+place\s+at\b",
    r"hosted\s+at\b",
)


def _looks_like_venue(s: str) -> bool:
    s_low = s.lower().strip()
    if not s or len(s) < 5 or len(s) > 200:
        return False
    if not any(c.isalpha() for c in s):
        return False
    if any(p in s_low for p in _NAV_PHRASES):
        return False
    return True


def _heuristic_venue(page_text: str) -> Optional[str]:
    """Find a venue chunk via the standard "Venue | X" / "Location: X" patterns."""
    for pat in _VENUE_PREFIXES:
        m = re.search(pat + r"\s*([^\n\r]{5,200})", page_text, re.I)
        if m:
            candidate = m.group(1).strip(" .,;")
            if _looks_like_venue(candidate):
                return candidate
    return None


def _html_place(row: dict) -> Optional[dict]:
    """Venue / city evidence in the row's already-fetched page HTML (JSON-LD,
    Google-Maps embed, address block...). No network; site chrome excluded."""
    html = row.get("_page_html")
    if not html:
        return None
    try:
        from ..explorer import extract_place_from_html
        return extract_place_from_html(html, row.get("source_url") or "")
    except Exception:  # noqa: BLE001 - a parser bug must not sink the fixer
        return None


def fix_venue(
    row: dict,
    page_text: str,
    llm_call: Callable[[str], Optional[str]],
) -> Tuple[Optional[str], Optional[str]]:
    if not page_text:
        return None, None
    if location_says_online(page_text):
        return None, None                      # EV-L3: "Location: Online" - the event has no venue

    # Heuristic first
    h = _heuristic_venue(page_text)
    if h and is_online_location(h):
        h = None                               # "Location: Online" is no venue (RCPCH #2997 venue "Online")
    if h:
        from extractors.tribe_events import sane_venue
        h = sane_venue(h)                 # never a footer / address blob (CROI, Euroanaesthesia 2026-10-14)
        if h:
            return h, "heuristic_prefix"

    place = _html_place(row)
    if place and place.get("venue_name"):
        return place["venue_name"], f"html_{place['method']}"

    # LLM with strict prompt. Brief F wave-1 fix 6: like the city step it sees ONLY the event's main content (menu /
    # breadcrumb / footer lines removed), never the page head with its navigation.
    main = main_content(page_text)
    if len(main) < 40:
        return None, None
    title = row.get("conference_name") or ""
    prompt = f"""You are reading a medical event detail page. What is the VENUE?

EVENT TITLE: {title}

PAGE TEXT (excerpt):
{main[:3000]}

Respond with ONLY the venue text (e.g. "Royal College of Physicians, London"
or "Pembury Hospital Education Centre"). If the venue is NOT explicitly stated
on the page, respond with the single word: null

Do not invent. Do not return navigation menu items. If unsure, return null."""

    raw = llm_call(prompt)
    if not raw or raw.strip().lower() in ("null", "none", "n/a", "unknown"):
        return None, None
    candidate = raw.strip().strip("`\"'").strip()
    if not _looks_like_venue(candidate):
        return None, None
    return candidate, "llm_strict"


# ----------------------------------------------------------------------------- main content (F4)
# Navigation, breadcrumb and footer lines of a rendered page ("Useful Information ASM Liverpool 2026",
# "Home Events <title>", "(c) 2026 ... ALL RIGHTS RESERVED") are not statements about the event.
_FOOTER_LINE_RE = re.compile(r"(?i)^(?:\u00a9|\(c\)|copyright\b|back to\b|all rights reserved|designed\b|"
                             r"privacy|terms\b|cookies?\b|follow us|visit\b)")
_LOCATION_LABEL_RE = re.compile(r"(?i)\b(?:venue|location|address|held at|taking place|takes place|hosted at|where)\b")
_BREADCRUMB_RE = re.compile(r"(?i)^home\b.*\b(?:events?|courses?|conferences?)\b")
MIN_PROSE_WORDS = 7


def main_content(page_text: str) -> str:
    """The event's own prose: lines of >= MIN_PROSE_WORDS words (sentences) and lines that carry a location
    label (Venue / Location / Address / taking place ...), minus footer / breadcrumb lines. Short menu items
    never qualify, so a menu entry naming another meeting's city cannot reach the LLM."""
    out = []
    for raw in (page_text or "").splitlines():
        line = raw.strip()
        if not line or _FOOTER_LINE_RE.match(line) or _BREADCRUMB_RE.match(line):
            continue
        if _FOOTER_SIGNATURE_RE.search(line):
            # EV-L3: site chrome / the organiser's office ("Registered office: 5-11 Theobalds Road London WC1X 8SH",
            # "Incorporated by Royal Charter ...") is never a statement about the event's place
            continue
        words = len(line.split())
        if words >= MIN_PROSE_WORDS or _LOCATION_LABEL_RE.search(line):
            out.append(line)
    return "\n".join(out)


_CITY_CUE_RE = re.compile(r"(?i)\b(?:in|at|near|venue|location|address|held|hosted|takes?\s+place|taking\s+place|"
                          r"located|based|to)\b[\s:,|\-\u2013]*(?:the\s+)?(?:[\w.'\u2019-]+\s+){0,4}$")
_POSTCODE_TAIL_RE = re.compile(r"^\s+[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b")
_COMMA_TAIL_RE = re.compile(r"^\s*,\s*[A-Z][\w .'-]{2,40}")


def city_in_location_context(city: str, text: str) -> bool:
    """True when `city` occurs in `text` (a) shortly after a location cue on the same line ("in Leipzig",
    "Venue: Bristol", "taking place in") or (b) directly before a UK postcode, or before a ", Country" tail
    on a line that carries a location label."""
    if not city or not text:
        return False
    rx = re.compile(r"(?<![\w-])" + re.escape(city) + r"(?![\w-])", re.I)
    for line in text.splitlines():
        if _FOOTER_SIGNATURE_RE.search(line):
            continue                           # EV-L3: an organiser / registered-office address is not the event's place
        for m in rx.finditer(line):
            before = line[:m.start()]
            if _CITY_CUE_RE.search(before[-80:]):
                return True
            tail = line[m.end():]
            if _POSTCODE_TAIL_RE.match(tail) or (_COMMA_TAIL_RE.match(tail) and _LOCATION_LABEL_RE.search(line)):
                return True
    return False


_PREFIX_RE = re.compile("|".join(_VENUE_PREFIXES), re.I)
_PREFIX_WINDOW = 160
_POSTCODE_AREA_CITY = {
    "SE": "London", "SW": "London", "NW": "London", "N": "London",
    "E": "London", "W": "London", "WC": "London", "EC": "London",
    "B": "Birmingham", "M": "Manchester", "L": "Liverpool",
    "LS": "Leeds", "BS": "Bristol", "SO": "Southampton",
    # "S" deliberately absent: it also covers Barnsley, Rotherham, Doncaster.
}


# A city name must stand alone: "-" is not a boundary ("Newcastle-under-Lyme"),
# and only the canonical spelling or its ALL-CAPS form counts ("reading" does not).
_CITY_FORMS = {}
for _c in _UK_CITIES:
    _CITY_FORMS[_c] = _c
    _CITY_FORMS[_c.upper()] = _c
_CITY_RE = re.compile(
    r"(?<![\w-])(?:"
    + "|".join(re.escape(f) for f in sorted(_CITY_FORMS, key=len, reverse=True))
    + r")(?![\w-])"
)
_UK_POSTCODE_UPPER_RE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2})\b")
_FOOTER_SIGNATURE_RE = re.compile(
    r"(?i)(registered (charity|office|company|address)|company (no|number)|all rights reserved|\u00a9|"
    r"incorporated by royal charter|registered (?:as a charity )?in england|charity (?:no|number|reg)|"
    r"vat (?:no|number|reg))"
)
_EMAIL_BEFORE_RE = re.compile(r"(?i)e-?mail\s*$")
_SENTENCE_END_RE = re.compile(r"([A-Za-z0-9]+)\. (?=[A-Z])")
_ABBREVIATIONS = {"st", "dr", "mr", "mrs", "ms", "prof", "rd", "no", "ave", "bldg", "mt"}
# A city name followed by one of these is a road/room/building name, not a city.
_STREET_WORD_RE = re.compile(
    r"\s+(?:Road|Rd|Street|St|Lane|Avenue|Ave|Way|Court|Place|Room|Suite|Hall|House|Building)\b",
    re.I,
)


def _sentence_cut(w: str) -> str:
    """Cut at the first real sentence end; abbreviations (St., Dr., Rd. ...) and
    tokens of two letters or fewer do not end a sentence."""
    for m in _SENTENCE_END_RE.finditer(w):
        tok = m.group(1).lower()
        # a token with a digit ("Level 2.", "Room 12.") is a real sentence end
        if not any(ch.isdigit() for ch in tok) and (tok in _ABBREVIATIONS or len(tok) <= 2):
            continue
        return w[:m.end(1) + 1]
    return w


def _city_matches(text: str) -> list:
    """(start, end, canonical_city) for every standalone city mention."""
    return [(m.start(), m.end(), _CITY_FORMS[m.group(0)]) for m in _CITY_RE.finditer(text)
            if not _STREET_WORD_RE.match(text, m.end())]


def _city_in(text: str) -> Optional[str]:
    """Rule 1 (stored venue name): longest city name wins; on equal length the
    LAST occurrence (the city usually trails the venue)."""
    best = None  # (len, start, city)
    for start, _end, city in _city_matches(text):
        key = (len(city), start, city)
        if best is None or key > best:
            best = key
    return best[2] if best else None


def _address_token_end(window: str, end: int) -> bool:
    """True when the city ending at `end` is delimited like an address token."""
    rest = window[end:]
    if not rest.strip():
        return True
    if rest[0] in ",.;)]}\n":
        return True
    if rest[0].isspace():
        nxt = rest.lstrip()
        # "London - Docklands", "Manchester | Central": a dash or pipe after the
        # city is an address separator too (foreman tune after FV1, 2026-10-30)
        return bool(nxt[:1].isdigit() or nxt[:1] in "-\u2013|" or _UK_POSTCODE_UPPER_RE.match(nxt))
    return False


def _city_in_window(window: str) -> Optional[str]:
    """Rule 2: earliest address-token city in the window; longest name wins a tie."""
    best = None  # (start, -len, city)
    for start, end, city in _city_matches(window):
        if not _address_token_end(window, end):
            continue
        key = (start, -len(city), city)
        if best is None or key < best:
            best = key
    return best[2] if best else None


def _prefix_windows(page_text: str) -> list:
    """The text following each Venue:/Location:/Address:/held at match, up to 160
    characters and cut at the first newline or ". " + capital (sentence end).

    Skipped: prefixes inside a word/hyphenated word or right after "email";
    windows starting in the footer zone (last 15 % when len > 2000); windows
    carrying a footer signature (registered charity, (c), all rights reserved...).
    """
    footer_start = len(page_text) * 0.85 if len(page_text) > 2000 else None
    out = []
    for m in _PREFIX_RE.finditer(page_text):
        if m.start() > 0 and (page_text[m.start() - 1].isalpha() or page_text[m.start() - 1] == "-"):
            continue
        if _EMAIL_BEFORE_RE.search(page_text[max(0, m.start() - 8):m.start()]):
            continue
        if footer_start is not None and m.start() >= footer_start:
            continue
        w = page_text[m.end():m.end() + _PREFIX_WINDOW]
        if _FOOTER_SIGNATURE_RE.search(w):     # checked on the full window, before the cut
            continue
        nl = w.find("\n")
        if nl >= 0:
            w = w[:nl]
        w = _sentence_cut(w)
        out.append(w)
    return out


_LABEL_ONLY_RE = re.compile(r"(?i)^\s*(?:venue|location|where|address|format|delivery)\s*[:|\-\u2013]?\s*$")


def location_says_online(page_text: str) -> bool:
    """EV-L3 (owner 2026-12-14): the event's OWN location field states it is online - a labelled value
    ("Location: Online", "Venue | Zoom", a label line "Location" followed by the line "Online") that is only an online
    marker (location.is_online_location, the shared vocabulary). Page prose ("an online resource") never counts, and
    windows in the footer zone are skipped like every other prefix window.
    EV-FX1 LOW-D: online-ONLY - when another labelled location / venue value on the page names something real
    ("Location: Online" + "Venue: RCP London" = hybrid or unknown), this is False and the venue may be read."""
    if not page_text:
        return False
    values = [w.strip(" .,;:|-\u2013") for w in _prefix_windows(page_text)]
    lines = [ln.strip() for ln in page_text.splitlines()]
    cut = len(lines) * 0.85 if len(page_text) > 2000 else None
    for i, ln in enumerate(lines):
        if cut is not None and i >= cut:
            break
        if not _LABEL_ONLY_RE.match(ln):
            continue
        nxt = next((x for x in lines[i + 1:i + 4] if x), "")
        if nxt:
            values.append(nxt.strip(" .,;:|-\u2013"))
    if not any(is_online_location(v) for v in values):
        return False
    return not any(v and re.search(r"[A-Za-z]{3}", v) and not is_online_location(v) and not is_notice_value(v)
                   for v in values)


def fix_city(
    row: dict,
    page_text: str,
    llm_call: Callable[[str], Optional[str]],
) -> Tuple[Optional[str], Optional[str]]:
    if row.get("event_format") == "online":
        return None, None                      # a webinar has no city

    # 1. Known city inside the stored venue name (needs no page text)
    c = _city_in(row.get("venue_name") or "")
    if c:
        return c, "heuristic_city_in_venue"

    if not page_text:
        return None, None
    # EV-L3 (2026-12-14): the event's own location field says it is online ("Location\nOnline", "Venue: Zoom") - no city,
    # whatever the rest of the page (footer "Registered office: 5-11 Theobalds Road London", organiser address) names.
    if location_says_online(page_text):
        return None, None

    # 2. Known city right after a location prefix (never a bare word match:
    #    EANM "Reading Mask" widget, college footer addresses - 2026-10-30)
    windows = _prefix_windows(page_text)
    for w in windows:
        c = _city_in_window(w)
        if c:
            return c, "heuristic_city_after_prefix"

    # 3. Postcode prefix, only for an upper-case postcode inside one of those windows
    for w in windows:
        m = _UK_POSTCODE_UPPER_RE.search(w)
        if m:
            area = re.match(r"^([A-Z]{1,2})", m.group(1))
            city = _POSTCODE_AREA_CITY.get(area.group(1)) if area else None
            if city:
                return city, "heuristic_postcode_prefix"

    place = _html_place(row)
    if place and place.get("city"):
        return place["city"], f"html_{place['method']}"

    # LLM. Brief F4 (LINC 3319, 2026-12-08): the model used to read the page head, menu included, and took
    # "Liverpool" from the nav item "Useful Information ASM Liverpool 2026". It now sees ONLY the event's
    # main content (menu / breadcrumb / footer lines removed) and its answer must sit in a location context
    # there ("taking place ... in Leipzig", "Venue: ...", a postcode / country follows).
    main = main_content(page_text)
    if len(main) < 40:
        return None, None
    prompt = f"""From this event page, extract the CITY only (no street address).

PAGE TEXT (excerpt):
{main[:2500]}

Respond with ONLY the city name (e.g. "London", "Cambridge"). If not stated, respond: null"""
    raw = llm_call(prompt)
    if not raw or raw.strip().lower() in ("null", "none", "n/a", "unknown"):
        return None, None
    candidate = raw.strip().strip("`\"'").strip()
    if len(candidate) < 2 or len(candidate) > 60 or not candidate[0].isalpha():
        return None, None
    if not city_in_location_context(candidate, main):
        return None, None
    return candidate, "llm_strict"
