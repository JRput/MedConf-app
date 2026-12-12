"""
ACEP (American College of Emergency Physicians) — Event Calendar extractor.

Wave 2b source 59. https://www.acep.org/master-calendar is an AngularJS SPA,
but the list it renders comes from one unauthenticated JSON endpoint:

    GET https://www.acep.org/api/events/currentevents

It returns EVERY event on the calendar in a single array (≈54 rows on
2026-10-03, no pagination, no params). Each row has MeetingName, Sponsor,
EventTypeText (Conference | Webinar), Country/State/City/Address,
EventStartDate / EventEndDate, CMEHours, Website (external organiser link,
sometimes a bare domain, an internal /link/<guid>.aspx redirect, or even free
text such as "OHIO CHAPTER ACEP") and PageUrl (the ACEP detail page).

The calendar is a mix of ACEP's own meetings (Scientific Assembly, Accelerate,
Leadership & Advocacy) and third-party courses/webinars ACEP lists for
chapters and partners. Listing = API (`list_shells_override`). Detail pages
(`/master-calendar/<slug>`) are server-rendered with stable classes:
mcEvent-host, mcEvent-date, mcEvent-time, mcEvent-location, mcEvent-cme-hours,
mcEvent-web, mcEvent-description. Fees are NOT on the master-calendar pages
themselves. Third-party events (chapters, ESEM...) publish them on the
organiser's own site (left to the nightly explorer's two-hop follow). For
ACEP-run events the API `Website` is an internal /link/<guid>.aspx redirect to
a microsite (acep.org/sa, /accelerate, /lac, .../Immersive-Learning/<x>); we
resolve it, follow the "Register Today" link to booking_url, and parse fees
from the microsite: "Cost: $240" lines and the div-based `crTable`/`crRow`
pricing pages (ACEP26 /sa/registration/conference-pricing, ACEP Accelerate
/accelerate/pricing/*-pricing). Only used when the page is demonstrably for
the same edition (ACEPnn token / start year), so ACEP27 never inherits the
ACEP26 price list.

Quirks:
- EventEndDate carries a bogus "Z" suffix; only the date part is used.
- Start times in the API are unreliable placeholders (12:00-05:00, 00:00);
  start_time is read only from the detail page's mcEvent-time element.
- Location is thin: often just a US state (the venue is not published).
  Never invented — city stays None, region = state / country.
- Everything is typed "Conference" by ACEP; event_type is derived from the
  title (course / workshop / webinar → course|workshop, else conference).
- Horizon: events starting more than ~24 months out (ACEP29-32 placeholders)
  are skipped; they have no dates worth listing yet.
"""

from __future__ import annotations

import html as html_lib
import json
import re
import time
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

from playwright.sync_api import Page

from .base import BaseExtractor
from .http_fetch import fetch_html
from .specialty_classifier import classify_specialty
from .description_text import cut_at_sentence
from .organiser import clean_organiser_name
from . import organiser_page as _op
from logger import logger

SITE = "https://www.acep.org"
API_URL = f"{SITE}/api/events/currentevents"
HORIZON_DAYS = 730

_VENUE_WORDS = re.compile(
    r"(?i)\b(resort|hotel|center|centre|convention|inn|suites|marriott|hilton|hyatt|"
    r"hall|university|hospital|campus|lodge|casino)\b"
)
_US = {"united states", "usa", "us", "united states of america"}


def _flatten(fragment: str) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", fragment)
    text = re.sub(r"(?i)<br\s*/?>|</p>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def _iso(value: Optional[str]) -> Optional[str]:
    m = re.match(r"(\d{4}-\d{2}-\d{2})", value or "")
    return m.group(1) if m else None


def _classify_event_type(title: str, type_text: str) -> str:
    t = (title or "").lower()
    if "webinar" in t or (type_text or "").lower() == "webinar":
        return "workshop"
    if any(k in t for k in ("workshop", "master class", "masterclass", "symposium workshop")):
        return "workshop"
    if any(k in t for k in ("course", "training", "academy", "boot camp", "lab", "review")):
        return "course"
    return "conference"


def _parse_time(text: str) -> Optional[str]:
    m = re.search(r"(\d{1,2}):(\d{2})\s*([AP]M)", text or "", re.I)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), m.group(2), m.group(3).upper()
    if ap == "PM" and h != 12:
        h += 12
    if ap == "AM" and h == 12:
        h = 0
    return f"{h:02d}:{mi}"


def _organiser_url(website: Optional[str]) -> Optional[str]:
    w = (website or "").strip()
    if not w:
        return None
    if w.startswith("/"):
        return SITE + w
    if re.match(r"(?i)^https?://", w):
        # a real http(s) URL: a dotted host, no whitespace ("http://OHIO CHAPTER ACEP" is free text, not a link)
        if re.fullmatch(r"(?i)https?://(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#]\S*)?", w):
            return w
        return None
    if re.match(r"(?i)^(www\.)?[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?$", w):
        return "https://" + w
    return None  # free text such as "OHIO CHAPTER ACEP"


def organiser_name_from_sponsor(sponsor: Optional[str]) -> Optional[str]:
    """The API `Sponsor` field is the organising body ("Hospital Procedures Consultants", "OHIO CHAPTER ACEP", "GCEP").
    Used only when it names a body (organiser.clean_organiser_name: not a person, not a placeholder). The bare "ACEP" is
    spelled out. Level 2: a chapter keeps the name it gave itself."""
    name = clean_organiser_name(sponsor)
    if name and name.upper() == "ACEP":
        return "American College of Emergency Physicians"
    return name


_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; MedConf/1.0)"}
_ACEP_HOST = re.compile(r"(?i)^https?://(www\.)?acep\.org(/|$)")


def _txt(frag: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", frag or ""))).strip()


_CACHE: Dict[str, Any] = {}
_MAX_BODY = 2_000_000           # bytes read per page; the rest is dropped
_REFUSED: List[str] = []         # URLs robots.txt refused this process (skipped, counted)


def refused_count() -> int:
    return len(_REFUSED)


def _get(url: str, timeout: float = 25.0):
    """(final_url, html) following redirects; (url, '') on failure or when robots.txt refuses it.
    Cached per process. EVERY fetch of this extractor (organiser root, travel pages, registration hop) goes
    through robots_gate; a refused URL is skipped and counted, never fetched. Every page handed back (cached or not) is
    recorded for the data-contract evidence corpus (fix wave 3, C2; a no-op outside a contract detail extraction)."""
    out = _get_cached(url, timeout)
    if out[1]:
        try:
            import evidence
            evidence.record_page(out[0], out[1])
        except Exception:  # noqa: BLE001
            pass
    return out


def _mark_fee_walk_incomplete(result: Dict[str, Any]) -> None:
    """FW7 (NEW-H1): an ACEP microsite / pricing page holding the fees was not read tonight (fetch failed, robots refused,
    empty body - incl. the per-process cached "" of a microsite that failed earlier in the run): `_walk_incomplete` tells
    scraper.py to run only the static purge on the stored tiers. Set only inside a data-contract detail extraction
    (evidence.capturing()), so a contract-OFF source is byte-identical."""
    try:
        import evidence
        if evidence.capturing():
            result["_walk_incomplete"] = True
    except Exception:  # noqa: BLE001
        pass


def _get_cached(url: str, timeout: float = 25.0):
    if url in _CACHE:
        return _CACHE[url]
    import robots_gate
    if not robots_gate.allowed(url):
        _REFUSED.append(url)
        logger.info(f"ACEP: robots.txt refuses {url}; skipped")
        out = (url, "")
    else:
        robots_gate.pace(url)
        out = _get_uncached(url, timeout)
        if out[1] and out[0] != url and not robots_gate.allowed(out[0]):
            _REFUSED.append(out[0])           # a redirect landed on a disallowed path
            out = (url, "")
    _CACHE[url] = out
    return out


def _get_uncached(url: str, timeout: float = 25.0):
    try:
        import httpx
        with httpx.Client(timeout=timeout, follow_redirects=True, headers=_HEADERS) as c:
            with c.stream("GET", url) as r:
                if r.status_code < 400:
                    buf = bytearray()
                    for chunk in r.iter_bytes():
                        buf += chunk
                        if len(buf) >= _MAX_BODY:
                            break
                    return str(r.url), bytes(buf[:_MAX_BODY]).decode(r.encoding or "utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"ACEP fetch failed {url}: {e}")
    return url, ""


def _price(cell: str) -> Optional[float]:
    m = re.search(r"\$\s*([\d,]+(?:\.\d+)?)", cell or "")
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return None


def _parse_cr_tables(html: str, event_label: str = "") -> List[Dict[str, Any]]:
    """ACEP microsite pricing: <section id="crTable"> with div.crRow/crCol cells.
    Label = [Event ·] [Section ·] Category; USD."""
    tiers: List[Dict[str, Any]] = []
    for sec in re.finditer(r'(?is)<section id="crTable"[^>]*>(.*?)</section>', html):
        heads = [h for h in (_txt(x) for x in re.findall(
            r"(?is)<h[1-4][^>]*>(.*?)</h[1-4]>", html[:sec.start()])) if h]
        heads = [h for h in heads if not re.search(r"(?i)dates for this event|policy|policies|^pricing$", h)]
        section = heads[-1] if heads else ""
        if re.search(r"(?i)pricing$", section):
            section = re.sub(r"(?i)\s*pricing$", "", section).strip()
        parts = re.split(r'(?is)<div class="crRow">', sec.group(1))[1:]
        for row in parts:
            cells = re.findall(r'(?is)<div class="crCol col\d">(.*?)</div>\s*(?=<div class="crCol|\s*$|\s*</div>)', row)
            cells = [_txt(c) for c in cells] or [_txt(c) for c in re.findall(r'(?is)<div class="crCol col\d">(.*?)</div>', row)]
            if len(cells) < 2:
                continue
            label, price = cells[0], None
            for c in reversed(cells[1:]):
                price = _price(c)
                if price is not None:
                    break
            if not label or not price or re.search(r"(?i)per hour", " ".join(cells)):
                continue
            kind = "Add-on" if re.match(r"(?i)(guest badge|skills labs?|escaped)", label) else section
            if kind == "Conference":
                kind = "Full Conference"
            label = re.sub(r"\s*\(Only available.*?\)", "", label).rstrip("*").strip()
            names = [x for x in (event_label, kind, label) if x]
            names = [x for i, x in enumerate(names) if i == 0 or x != names[i - 1]]
            lbl = " · ".join(names)[:120]
            tiers.append({"tier_label": lbl, "price_gbp": price, "currency": "USD",
                          "is_early_bird": bool(re.search(r"(?i)early", label)),
                          "early_bird_deadline": None})
    seen, out = set(), []
    for t in tiers:
        k = (t["tier_label"], t["price_gbp"])
        if k not in seen:
            seen.add(k)
            out.append(t)
    return out


# FW8: words every ACEP pricing link / event title shares - they cannot tell one Accelerate programme from another
_PRICING_STOP = {"pricing", "price", "prices", "acep", "conference", "conferences", "course", "courses", "assembly", "the",
                 "and", "for", "with", "emergency", "medicine", "accelerate", "program", "programme", "event", "events"}


def _pricing_tokens(text: str) -> set:
    return {w for w in re.findall(r"[a-z]{3,}", html_lib.unescape(text or "").lower()) if w not in _PRICING_STOP}


def pricing_links_for(title: str, links: List[tuple]) -> Tuple[List[tuple], bool]:
    """FW8: the pricing pages of a multi-programme microsite (ACEP Accelerate: ED Directors Academy, Pediatric EM Assembly,
    Reimbursement & Coding, Observation Medicine, Teaching Fellowship, EM Biz) that belong to THIS event: the links whose
    name shares a distinctive word with the event title ("Observation Medicine Pricing" for "Observation Medicine Science
    and Solutions 2027"). None matches (the umbrella event "ACEP Accelerate", a one-programme site) -> every link, as
    before. Returns (links, matched): matched True when the links were chosen by name. Pure."""
    tt = _pricing_tokens(title)
    hit = [lk for lk in links if tt & _pricing_tokens(lk[1])]
    return (hit, True) if hit else (list(links), False)


def _programme_page_evidence(result: Dict[str, Any], url: str, page: str, start: Optional[str]) -> None:
    """FW8: a programme pricing page chosen BY NAME for this event ("Observation Medicine Pricing" for "Observation Medicine
    Science and Solutions 2027") that also prints the event's own start date ("Dates: January 23-24, 2027") is this
    event's fee page: it enters the data-contract corpus as a STRONG sub-page. discovery.page_identity alone rates it WEAK
    (its heading is the programme name + "Pricing", the event title is longer) and the declared microsite root
    (/accelerate/observation-medicine) does not contain /accelerate/pricing/. No date match -> nothing added (fail
    closed: the tiers then need another STRONG page). Contract detail extractions only."""
    try:
        import evidence
        if not (evidence.capturing() and page and start):
            return
        text = evidence.text_from_html(page)
        y, m, d = (int(x) for x in start[:10].split("-"))
        if not any((yy in (y, None)) and mm == m and dd == d for yy, mm, dd, _s, _e in evidence.scan_dates(text)):
            return
        result.setdefault("_evidence_texts", []).append({"url": url, "identity": "strong", "kind": "subpage",
                                                         "text": text})
    except Exception:  # noqa: BLE001
        pass


def _declare_page(tiers: List[Dict[str, Any]], url: str) -> List[Dict[str, Any]]:
    """FW8 (V5 HIGH-1): inside a data-contract detail extraction each tier carries the page it was read on (the pricing
    page's final URL), so check_tiers searches that page first and the stored tier names it. Contract OFF: unchanged."""
    try:
        import evidence
        if url and evidence.capturing():
            for t in tiers:
                t.setdefault("evidence_url", url)
    except Exception:  # noqa: BLE001
        pass
    return tiers


def _register_link(html: str, base: str) -> Optional[str]:
    from urllib.parse import urljoin
    m = re.search(r'(?is)<a[^>]+id="microsite-reg-link"[^>]+href="([^"]+)"', html)
    if not m:
        for a in re.finditer(r'(?is)<a[^>]+href="([^"]+)"[^>]*>(.{0,120}?)</a>', html):
            if re.search(r"(?i)^\s*(register( now| today| here)?|buy tickets?|get tickets?)\b", _txt(a.group(2))):
                m = a
                break
    if not m:
        return None
    href = html_lib.unescape(m.group(1)).strip()
    if href.startswith(("#", "javascript", "mailto")):
        return None
    return urljoin(base, href)



_STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}
_ABBR_TO_STATE = {v: k.title() for k, v in _STATES.items()}
_VENUE_KW = (r"Resort(?: (?:&|and) Spa)?|Hotel|Inn|Suites|Convention Center|Conference Center|Centre|Center|"
             r"Place|Marquis|Lodge|Hall|Campus|University|Hospital|Marriott|Hilton|Hyatt|Westin|Sheraton|Omni")
_CITY_PREFIX = {"san", "las", "new", "los", "st.", "saint", "fort", "salt", "kansas", "santa", "el",
                "palm", "mount", "lake", "north", "south", "west", "east", "grand", "baton", "oklahoma"}


def _state_forms(region: Optional[str]) -> Optional[List[str]]:
    """Name + abbreviation forms of a US state region, else None."""
    r = (region or "").strip()
    if not r:
        return None
    if r.upper() in _ABBR_TO_STATE:
        return [_ABBR_TO_STATE[r.upper()], r.upper()]
    if r.lower() in _STATES:
        return [r.title() if r.lower() != "district of columbia" else "District of Columbia", _STATES[r.lower()]]
    return None


_ROAD_END_RX = re.compile(
    r"(?i)\b(?:drive|dr|street|st|road|rd|avenue|ave|boulevard|blvd|way|lane|ln|parkway|pkwy|highway|hwy|court|ct|circle|"
    r"trail)\.?$")


def _bad_venue(venue: Optional[str], city: Optional[str] = None) -> bool:
    """True when a 'venue' is not a venue: a street ("West Buena Vista Drive", "1970 West Broad St."), a US state
    ("Maryland", "OH"), a "City, State" string ("Irving, Texas") or just the city again (Brief F item 1)."""
    v = re.sub(r"\s+", " ", (venue or "")).strip(" ,.")
    if not v:
        return False
    low = v.lower()
    if re.match(r"\d", v) or _ROAD_END_RX.search(v):
        return True
    if low in _STATES or v.upper() in _ABBR_TO_STATE or low in ("united states", "usa", "us"):
        return True
    m = re.fullmatch(r"[^,]+,\s*([A-Za-z .]+)", v)
    if m:
        tail = m.group(1).strip(" .")
        if tail.lower() in _STATES or tail.upper() in _ABBR_TO_STATE or tail.lower() in ("united states", "usa"):
            return True
    return bool(city and low == city.strip().lower())


_MULTIWORD_CITIES = ("lake buena vista", "salt lake city", "kansas city", "oklahoma city", "palm springs",
                     "baton rouge", "grand rapids", "new orleans", "san antonio", "san diego",
                     "san francisco", "las vegas", "los angeles", "fort worth", "st. louis",
                     "new york", "santa fe", "myrtle beach", "virginia beach", "atlantic city")
_LEAD_NOISE = re.compile(r"^(?:Meeting Details|Location|Venue|Where|Held at|Join us at|Hotel)\s+")


def _split_venue_city(chunk: str) -> tuple:
    chunk = _LEAD_NOISE.sub("", chunk.strip())
    low = chunk.lower()
    for c in _MULTIWORD_CITIES:
        if low.endswith(c):
            head = chunk[: len(chunk) - len(c)].strip()
            return (head or None), chunk[len(chunk) - len(c):]
    return _split_venue_city_core(chunk)


def _split_venue_city_core(chunk: str) -> tuple:
    """Capitalised tokens preceding ", <State>" -> (venue|None, city|None).
    A city is only returned with the venue keyword split or a 1-2 word tail."""
    toks = chunk.split()
    if not toks:
        return None, None
    # "Marriott Marquis Chicago Chicago" -> repeated city word
    if len(toks) >= 2 and toks[-1] == toks[-2]:
        return (" ".join(toks[:-1]) or None), toks[-1]
    kw = [i for i, t in enumerate(toks) if re.fullmatch(_VENUE_KW.replace("(?: (?:&|and) Spa)?", ""), t)]
    if kw:
        k = kw[-1]
        rest = toks[k + 1:]
        if rest and len(rest) <= 3:
            return " ".join(toks[: k + 1]), " ".join(rest)
        if not rest:
            return None, None
    n = 2 if len(toks) >= 2 and toks[-2].lower() in _CITY_PREFIX else 1
    return None, " ".join(toks[-n:])


def _find_location(text: str, region: Optional[str]) -> Dict[str, Optional[str]]:
    """Venue/city from free text. The city must sit directly before the event's
    own state (name or abbreviation), so nothing is guessed from the state alone."""
    forms = _state_forms(region)
    if not forms or not text:
        return {}
    t = re.sub(r"\s+", " ", text)
    st = "|".join(re.escape(f) for f in forms)
    # Street address with zip: "<Venue> 1970 West Broad St. Columbus, OH 43223"
    m = re.search(rf"((?:[A-Z][\w'’&.\-]*\s){{1,5}}(?:{_VENUE_KW}))\s+\d+ [^,]{{3,40}}?,?\s+"
                  rf"([A-Z][a-z]+(?: [A-Z][a-z]+)?),\s*(?:{st})\s+\d{{5}}", t)
    if m and not _bad_venue(m.group(1), m.group(2)):
        return {"venue_name": m.group(1).strip(), "city": m.group(2).strip()}
    tok = r"[A-Z][A-Za-z.'’&\-]*"
    for m in re.finditer(rf"((?:{tok} ){{0,7}}{tok}),\s*(?:{st})\b", t):
        chunk = m.group(1)
        venue, city = _split_venue_city(chunk)
        if venue and _bad_venue(venue, city):
            venue = None                       # a street / state / "City, State" is not a venue
        if city and re.fullmatch(rf"{tok}(?: {tok}){{0,2}}", city) and \
                city.lower() not in ("the", "in", "at", "join", "hotel", "event", "location"):
            return {"venue_name": venue, "city": city}
    return {}


_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
           "october", "november", "december"]


def _find_dated_location(text: str, start_iso: Optional[str], region: Optional[str]) -> Dict[str, Optional[str]]:
    """City from an organiser's dated course list: "March 13-14, 2027 Phoenix, AZ".

    Fail-closed on two keys: the line must open with THIS event's own start date (month, day,
    year) and the "City, ST" that follows must be the event's own state. A bare city list
    ("We have visited Phoenix, AZ ...") never matches because it carries no date.
    """
    forms = _state_forms(region)
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})$", start_iso or "")
    if not forms or not m or not text:
        return {}
    year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
    name = _MONTHS[month - 1]
    mon = rf"(?i:{name}|{name[:3]}\.?)"
    st = "|".join(re.escape(f) for f in forms)
    tok = r"[A-Z][A-Za-z.'\u2019&\-]*"
    rx = re.compile(
        rf"\b{mon}\s+{day}(?:\s*[-\u2013\u2014]\s*(?:{mon}\s+)?\d{{1,2}})?,?\s+{year}\s+"
        rf"({tok}(?: {tok}){{0,2}}),\s*(?:{st})\b")
    hits = {mm.group(1).strip() for mm in rx.finditer(re.sub(r"\s+", " ", text))}
    if len(hits) == 1:  # two different cities for one date = ambiguous, say nothing
        return {"city": hits.pop()}
    return {}


_MC_NAME = re.compile(
    r"(?:at|in) (?:the )?((?:[A-Z][\w'’&.\-]*\s){1,5}(?:" + _VENUE_KW + r"))(?=[ ,.]|$)")


def _microsite_venue(text: str) -> Optional[str]:
    """'Join us for ACEP26 at the McCormick Place Convention Center'."""
    m = re.search(r"(?:Join us|held|taking place|located)[^.]{0,40}? at (?:the )?((?:[A-Z][\w'’&.\-]*\s){1,5}"
                  rf"(?:{_VENUE_KW}))(?=[ ,.]|$)", re.sub(r"\s+", " ", text))
    return m.group(1).strip() if m else None


def api_evidence_text(shell: Dict[str, Any]) -> str:
    """FW5 (M-2): the values this event's shell took from the calendar API (api/events/currentevents), one keyed line each.
    Only what the API itself states: start / end date, CME hours, city (or the venue the API put in its City field),
    state / country region, format. The API's street Address is NOT included (a street is never a venue: investigations
    item 1), so a stored street-as-venue can never be evidenced by it."""
    lines = [f"ACEP calendar listing ({API_URL})"]
    if shell.get("start_date"):
        lines.append(f"Start date: {shell['start_date']}")
    if shell.get("end_date"):
        lines.append(f"End date: {shell['end_date']}")
    if shell.get("cpd_points") is not None:
        hrs = shell["cpd_points"]
        lines.append(f"CME hours: {int(hrs) if float(hrs).is_integer() else hrs}")
    if shell.get("venue_name") and not _bad_venue(shell["venue_name"], shell.get("city")):
        lines.append(f"Venue: {shell['venue_name']}")
    if shell.get("city"):
        lines.append(f"City: {shell['city']}")
    if shell.get("region"):
        lines.append(f"Region: {shell['region']}")
    if shell.get("event_format"):
        lines.append(f"Format: {shell['event_format']}")
    return "\n".join(lines) if len(lines) > 1 else ""


class AcepExtractor(BaseExtractor):
    """ACEP master calendar — JSON API listing + server-rendered detail pages."""

    SOURCE_TYPE = "api_feed"
    SPECIALTY_V2 = True

    # ------------------------------------------------------------------ #
    # Phase A — one API call, 3-try retry.
    # ------------------------------------------------------------------ #
    @staticmethod
    def _parse_api(body: str) -> Optional[List[Dict[str, Any]]]:
        """JSON when `Accept: application/json` is honoured; the endpoint
        otherwise answers XML (what a browser fallback sees), so parse both."""
        body = body.strip()
        i, j = body.find("["), body.rfind("]")
        if body.startswith("[") or (body.startswith("<") and "<pre" in body[:400] and i != -1):
            try:
                raw = body[i:j + 1]
                if body.startswith("<"):
                    raw = html_lib.unescape(re.sub(r"<[^>]+>", "", raw))
                data = json.loads(raw)
                return data if isinstance(data, list) else None
            except Exception:
                return None
        if body.startswith("<ArrayOfEventSearchResult"):
            import xml.etree.ElementTree as ET
            try:
                root = ET.fromstring(body)
            except ET.ParseError:
                return None
            rows = []
            for el in root:
                rows.append({c.tag.split("}")[-1]: (c.text or "") for c in el})
            for r in rows:
                r["CMECreditAvailable"] = str(r.get("CMECreditAvailable", "")).lower() == "true"
            return rows
        return None

    def _fetch_via_browser_request(self) -> Optional[List[Dict[str, Any]]]:
        b = getattr(self, "browser", None)
        page = getattr(b, "page", b)
        try:
            resp = page.context.request.get(API_URL, headers={"Accept": "application/json"}, timeout=30000)
            if resp.ok:
                return self._parse_api(resp.text())
        except Exception as e:
            logger.warning(f"ACEP browser-request fetch failed: {e}")
        return None

    def _fetch_api(self) -> Optional[List[Dict[str, Any]]]:
        for attempt in range(3):
            body = fetch_html(API_URL, browser=getattr(self, "browser", None),
                              headers={"Accept": "application/json"})
            if body:
                rows = self._parse_api(body)
                if rows:
                    return rows
                logger.warning(f"ACEP API unparseable (try {attempt + 1}); trying browser request API")
            # Chromium renders the XML/JSON as a viewer page, so ask for the raw
            # body through the browser context's request API instead.
            rows = self._fetch_via_browser_request()
            if rows:
                return rows
            time.sleep(2 * (attempt + 1))
        return None

    @staticmethod
    def _location(row: Dict[str, Any]) -> Dict[str, Any]:
        country = (row.get("Country") or "").strip()
        state = (row.get("State") or "").strip()
        city = (row.get("City") or "").strip()
        address = (row.get("Address") or "").strip()
        etype = (row.get("EventTypeText") or "").lower()

        out: Dict[str, Any] = {"venue_name": None, "city": None, "region": None,
                               "event_format": "in_person"}
        if etype == "webinar" or re.search(r"(?i)live\s*stream|virtual|online|webinar", address):
            out["event_format"] = "online"
            return out

        if not city and address and address not in (state, country):
            # e.g. "La Paz, BCS, Mexico" — first part city, last part country.
            parts = [p.strip() for p in address.split(",") if p.strip()]
            if len(parts) >= 2:
                city = parts[0]
                if not country:
                    country = parts[-1]
        if city and _VENUE_WORDS.search(city):
            out["venue_name"], city = city, ""
        out["city"] = city or None
        if country and country.lower() not in _US:
            out["region"] = country
        else:
            out["region"] = state or None
        return out

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        rows = self._fetch_api()
        if rows is None:
            logger.error("ACEP: calendar API unreachable after 3 tries")
            return []
        today = date.today()
        horizon = today + timedelta(days=HORIZON_DAYS)
        shells: List[Dict[str, Any]] = []
        seen: set = set()
        for row in rows:
            title = re.sub(r"\s+", " ", (row.get("MeetingName") or "")).strip()
            path = (row.get("PageUrl") or "").strip()
            start, end = _iso(row.get("EventStartDate")), _iso(row.get("EventEndDate"))
            if not title or not path or not start:
                continue
            end = end if end and end >= start else start
            if date.fromisoformat(end) < today or date.fromisoformat(start) > horizon:
                continue
            url = SITE + path if path.startswith("/") else path
            if url in seen:
                continue
            seen.add(url)
            hours = None
            try:
                hours = float(row["CMEHours"]) if row.get("CMEHours") else None
            except (TypeError, ValueError):
                pass
            desc = _flatten(row.get("Description") or "")
            shell = {
                "title": title,
                "booking_url": url,
                "source_url": url,
                "start_date": start,
                "end_date": end,
                "event_type": _classify_event_type(title, row.get("EventTypeText") or ""),
                "cpd_points": hours,
                "cpd_accredited": bool(row.get("CMECreditAvailable")) or None,
                "organiser_url": _organiser_url(row.get("Website")),
                "description_hint": cut_at_sentence(desc, 600) or None,
                "sponsor": (row.get("Sponsor") or "").strip() or None,
            }
            shell.update(self._location(row))
            shells.append(shell)
        shells.sort(key=lambda s: (s["start_date"], s["title"]))
        logger.info(f"ACEP: {len(shells)} upcoming events (API rows: {len(rows)})")
        return shells

    # ------------------------------------------------------------------ #
    # Phase B — detail page (already loaded in `page`).
    # ------------------------------------------------------------------ #
    @staticmethod
    def _grab(html: str, cls: str) -> Optional[str]:
        m = re.search(rf'(?is)<(p|h3|span|div)[^>]*class="[^"]*{cls}[^"]*"[^>]*>(.*?)</\1>', html)
        return _flatten(m.group(2)) if m else None

    def extract_detail(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        url = shell.get("booking_url")
        html = fetch_html(url, browser=getattr(self, "browser", None), loaded_page=page) or ""
        title = shell.get("title")

        result: Dict[str, Any] = {
            "event_type": shell.get("event_type") or "conference",
            "pricing_tiers": [],  # filled by _follow_registration for ACEP-run events
            "is_sold_out": False,
        }
        for k in ("start_date", "end_date", "venue_name", "city", "region", "event_format",
                  "cpd_points", "cpd_accredited", "organiser_url"):
            if shell.get(k) is not None:
                result[k] = shell[k]
        if result.get("venue_name") and _bad_venue(result["venue_name"], result.get("city")):
            result.pop("venue_name")          # a street / state / "City, State" from the API is not a venue
        name = organiser_name_from_sponsor(shell.get("sponsor"))
        if name:
            result["organiser_name"] = name

        mch = self._grab(html, "mcEvent-title") or None
        if mch and not title:
            result["title"] = mch

        t = self._grab(html, "mcEvent-time")
        if t:
            st = _parse_time(t)
            if st:
                result["start_time"] = st

        web = re.search(r'(?is)class="[^"]*mcEvent-web[^"]*".*?<a[^>]+href="([^"]+)"', html)
        if web:
            ou = _organiser_url(html_lib.unescape(web.group(1)))
            if ou:
                result["organiser_url"] = ou
        result["booking_url"] = result.get("organiser_url") or url
        self._follow_registration(result, shell)
        self._fill_location(result, shell, html)
        result.pop("_same_edition", None)
        # Evidence (Brief F item 1): venue/city kept in `result` were read from the API or a page this run. Declaring them
        # makes scraper.py re-detail non-destructive (`_evidence_aware`): an organiser page that answers 403 for one night
        # can no longer null a stored venue, while a value found now still replaces a wrong stored one.
        result["_evidence"] = [k for k in ("venue_name", "city") if result.get(k)] + ["event_format", "event_type"]
        self._organiser_wins(result, shell)

        if "cpd_points" not in result:
            m = re.search(r"(?is)mcEvent-cme-hours[^>]*>\s*([\d.]+)", html)
            if m:
                result["cpd_points"] = float(m.group(1))
                result["cpd_accredited"] = True

        dm = re.search(r'(?is)<div[^>]*class="[^"]*mcEvent-description[^"]*"[^>]*>(.*?)</div>', html)
        body = _flatten(dm.group(1)) if dm else (shell.get("description_hint") or "")
        result.update(self._soft_fields(title, body, shell, llm_call))
        api = api_evidence_text(shell)
        if api:
            # FW5 (M-2): the calendar API is ACEP's own structured record of this event: its CME hours, city and dates enter
            # the data-contract corpus (own_page, structured) under the event's own page URL. Forwarded only for
            # data-contract sources (llm_agent._CONTRACT_DETAIL_KEYS); never stored.
            result.setdefault("_evidence_texts", []).append(
                {"url": url, "identity": "own_page", "kind": "structured", "text": api})
        return result

    # ------------------------------------------------------------------ #
    # Registration / fees (ACEP microsites + external organiser homes).
    # ------------------------------------------------------------------ #
    def _follow_registration(self, result: Dict[str, Any], shell: Dict[str, Any]) -> None:
        from urllib.parse import urlparse
        ou = result.get("organiser_url")
        if not ou:
            return
        title = shell.get("title") or ""
        year = (shell.get("start_date") or "")[:4]
        tok = re.search(r"(?i)\bACEP\s?(\d{2})\b", title)

        if _ACEP_HOST.match(ou) and "/master-calendar" not in ou:
            final, page = _get(ou)
            if not page:
                _mark_fee_walk_incomplete(result)
                return
            if "/learn.acep" in final or "learn.acep.org" in final:
                return
            result["organiser_url"] = final
            low = page.lower()
            reg = _register_link(page, final)
            years = set(re.findall(r"\b(20\d\d)\b", low))
            if tok:
                # edition of the microsite = digits of the registration mcode (ACEP-26)
                mc = re.search(r"(?i)mcode=[a-z]+-?(\d{2,3})\b", reg or "")
                same_edition = bool(mc and mc.group(1).endswith(tok.group(1)))
            else:
                same_edition = not years or year in years
            result["_same_edition"] = same_edition
            if reg and same_edition:
                result["booking_url"] = reg
            else:
                result["booking_url"] = final
            if not same_edition:
                return
            tiers: List[Dict[str, Any]] = []
            m = re.search(r"(?i)\bCost:\s*(\$\s*[\d,]+(?:\.\d+)?)", _txt(page))
            if m:
                tiers.append({"tier_label": "Registration", "price_gbp": _price(m.group(1)),
                              "currency": "USD", "is_early_bird": False,
                              "early_bird_deadline": None})
            tiers += _parse_cr_tables(page)
            _declare_page(tiers, final)
            if not tiers:
                links = []
                for h in re.findall(r'(?is)<a[^>]+href="([^"]*pricing[^"]*)"[^>]*>(.*?)</a>', page):
                    href = html_lib.unescape(h[0])
                    if "policies" in href or "mailto" in href:
                        continue
                    if href.startswith("/"):
                        href = f"{SITE}{href}"
                    if href not in [x[0] for x in links] and _ACEP_HOST.match(href):
                        links.append((href, _txt(h[1])))
                # FW8: only this event's own programme pricing page(s) on a multi-programme microsite
                chosen, by_name = pricing_links_for(title, links[:8])
                for href, name in chosen:
                    pf, ph = _get(href)
                    if not ph:
                        _mark_fee_walk_incomplete(result)
                        continue
                    if year and year not in ph and not tok:
                        continue
                    one = _parse_cr_tables(ph, "" if len(links) == 1 else name)
                    if one and by_name and len(links) > 1:
                        _programme_page_evidence(result, pf, ph, shell.get("start_date"))
                    tiers += _declare_page(one, pf)
            if tiers:
                result["pricing_tiers"] = tiers[:120]
            return

        # External organiser: if we only have a home / shallow page, look for a
        # registration link so the explorer's second hop lands on the fees.
        if not _ACEP_HOST.match(ou) and len(urlparse(ou).path.strip("/").split("/")) <= 1:
            final, page = _get(ou)
            reg = _register_link(page, final) if page else None
            if reg and reg.rstrip("/") != ou.rstrip("/"):
                result["booking_url"] = reg

    # ------------------------------------------------------------------ #
    # Location fallback chain: API -> ACEP event page -> ACEP microsite
    # (+ its travel page) -> third-party organiser page. Never guesses a
    # city from a state alone.
    # ------------------------------------------------------------------ #
    def _fill_location(self, result: Dict[str, Any], shell: Dict[str, Any], html: str) -> None:
        if result.get("event_format") == "online":
            return
        if result.get("city") and result.get("venue_name"):
            return
        region = result.get("region")
        if _state_forms(region) is None:
            return  # country-level or empty region: only the API/page can say more
        # (2) ACEP event page: location block / address lines in the description.
        texts: List[tuple] = []
        loc = self._grab(html, "mcEvent-location") or ""
        dm = re.search(r'(?is)<div[^>]*class="[^"]*mcEvent-description[^"]*"[^>]*>(.*?)</div>', html)
        texts.append(("page", f"{loc} {_flatten(dm.group(1)) if dm else shell.get('description_hint') or ''}"))
        ou = result.get("organiser_url")
        ohtml = ""
        if ou:
            _, ohtml = _get(ou)
            if ohtml:
                otext = _flatten(re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", ohtml))
                texts.append(("microsite" if _ACEP_HOST.match(ou) else "organiser", otext))
                if _ACEP_HOST.match(ou):
                    # (3) the microsite's travel page names the venue
                    for href in re.findall(r'(?is)href="(/[^"#?]*(?:travel|venue|hotel)[^"#?]*)"', ohtml)[:3]:
                        _, th = _get(SITE + href)
                        if th:
                            texts.append(("travel", _flatten(re.sub(
                                r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", th))))
        for kind, text in texts:
            found = _find_location(text, region)
            if kind in ("microsite", "travel") and result.get("_same_edition") is False:
                found.pop("venue_name", None)   # microsite names another edition's venue
            elif kind in ("microsite", "travel") and not result.get("venue_name"):
                # the microsite's own "Join us at <Venue>" sentence wins over a venue guessed from the address block
                v = _microsite_venue(text)
                if v and not _bad_venue(v, found.get("city") or result.get("city")):
                    found["venue_name"] = v
            if found.get("city") and not result.get("city"):
                result["city"] = found["city"]
            if found.get("venue_name") and not result.get("venue_name"):
                result["venue_name"] = found["venue_name"]
            if result.get("city") and result.get("venue_name"):
                break
        if not result.get("city") and ou and not _ACEP_HOST.match(ou):
            self._dated_city_from_organiser(result, ou, ohtml, region)

    def _organiser_wins(self, result: Dict[str, Any], shell: Dict[str, Any]) -> None:
        """OA2 (owner 2026-12-12): a calendar entry whose API `Website` is an organiser's own site (not acep.org) is a
        third-party listing; when that site's page is a strong match for the event (extractors/organiser_page.py) its dates
        and place replace the calendar's. ACEP-run events (acep.org / learn.acep.org / events.acep.org) are never touched."""
        ou = result.get("organiser_url") or shell.get("organiser_url")
        if not ou or result.get("event_format") == "online":
            return

        def _region(res: Dict[str, Any], facts: Dict[str, Any]) -> None:
            # ACEP's region = US state or non-US country: the old one belonged to the calendar's place
            res["region"] = facts.get("country") if facts.get("country") and facts["country"].lower() not in _US else None

        _op.apply_organiser_page(
            result, ou, shell.get("title") or "", own_hosts=("acep.org",), fetch=lambda u: _organiser_fetch(u), label="ACEP",
            start_date=shell.get("start_date"), strict=True, after=_region, shell=shell)

    def _dated_city_from_organiser(self, result: Dict[str, Any], ou: str, ohtml: str,
                                   region: Optional[str]) -> None:
        """The organiser's registration/schedule page lists each date with its city."""
        import time
        from urllib.parse import urljoin, urlparse
        import robots_gate
        pages = [ohtml or ""]
        host = urlparse(ou).netloc.lower()
        links = []
        for href in re.findall(r'(?is)href="([^"#]+)"', ohtml or ""):
            u = urljoin(ou, html_lib.unescape(href))
            pu = urlparse(u)
            if pu.netloc.lower() == host and re.search(r"(?i)/[^/]*(regist|schedule|dates|calendar|upcoming)", pu.path) \
                    and u not in links and u.rstrip("/") != ou.rstrip("/"):
                links.append(u)
        for u in links[:2]:
            if not robots_gate.allowed(u):
                continue
            _, h = _get(u)
            time.sleep(1)
            if h:
                pages.append(h)
        for h in pages:
            text = _flatten(re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", h))
            found = _find_dated_location(text, result.get("start_date"), region)
            if found.get("city"):
                result["city"] = found["city"]
                return

    def _soft_fields(self, title: Optional[str], body: str, shell: Dict[str, Any],
                     llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        text = (body or "")[:3000]
        if len(text) >= 80:
            prompt = f"""You are summarising one medical education event. Extract ONLY two fields.

EVENT TITLE: {title}

EVENT TEXT:
{text}

Respond with valid JSON only, no markdown:
{{
  "description": "concise 30-50 word summary built only from the text" or null,
  "specialty": "primary clinical area (e.g. Emergency Medicine, Ultrasound, Paediatrics)" or null
}}"""
            raw = llm_call(prompt)
            if raw:
                m = re.search(r"\{.*\}", raw.replace("```json", "").replace("```", ""), re.DOTALL)
                if m:
                    try:
                        parsed = json.loads(m.group(0))
                        out["description"] = parsed.get("description") or None
                        out["specialty"] = parsed.get("specialty") or None
                    except Exception as e:
                        logger.warning(f"ACEP soft-fields JSON parse failed: {e}")
        if not out.get("specialty"):
            out["specialty"] = self.classify_specialty_for_source(title, text) or "Emergency Medicine"
        if not out.get("description"):
            for line in re.split(r"\n+", body or ""):
                line = line.strip()
                if len(line) >= 60 and not line.startswith("http"):
                    out["description"] = cut_at_sentence(line, 500)
                    break
            else:
                out["description"] = shell.get("description_hint")
        return out

# OA security fix 2026-12-12: the organiser hop checks every redirect hop (organiser_page.safe_get); same headers as
# this extractor's static fetch. Module level so tests can replace it.
def _organiser_fetch(url):
    from . import organiser_page as _opg
    return _opg.safe_get(_HEADERS)(url)
