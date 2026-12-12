"""Third-party listings: the ORGANISER'S OWN page wins on dates and place (RD5-c for ACPGBI 37, ticket OA2 for ACEP 59,
EANM 51, BTS 126, BSGE 61, ISUOG 56). Owner rule 2026-12-11 / 2026-12-12.

A society calendar lists events other bodies run; its entry can carry another edition or a placeholder (ACPGBI row 1969:
calendar 11 Dec 2026 Dubai, organiser 17-18 Jun 2027 Valencia). For such a row the organiser page is read and, ONLY when it is
a strong match for the event, its dates and place replace the calendar's. Everything fails closed - the calendar's values stay.

Guards (every caller gets all of them):
  - the organiser URL must be on ANOTHER host than the listing society (`own_hosts`);
  - `safe_fetch.check_url_safe(url)` before any fetch (http/https, public addresses only), then robots.txt (`robots_gate`);
  - the event's title (>= 12 letters/digits, punctuation-insensitive) must appear in the page's main text (nav / footer / head cut);
  - OA2: `strict` callers (every source but ACPGBI, whose behaviour is frozen) also need `discovery.page_identity` to say STRONG
    or the title to sit in a heading / <title>; a REJECTED verdict (another shell in a heading, a foreign-year heading, ...)
    always vetoes;
  - exactly ONE date range in the window after the title, dates next to deadline / registration / abstract words ignored;
  - OA2 edition guard: a year in the listing title must equal the organiser's start year; an organiser range that ended before
    today is another (past) edition and never wins; FX1 M2: with NO year in the title, the organiser's start must fall
    within WINDOW_MONTHS_BEFORE month before .. WINDOW_MONTHS_AFTER months after the calendar's stored / listed start;
  - place only from Location / Where / City / Venue labels and the gazetteer (`location.is_known_place`), never a whole
    "Venue: X, City" line as the city; a country only when it does not contradict the city;
  - the society's own events are never touched (no external organiser URL -> nothing happens).
"""
from __future__ import annotations

import html as html_lib
import re
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from logger import logger

from .tribe_events import html_to_lines

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

_MON = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
        r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_SEP = r"\s*(?:&|and|-|\u2013|\u2014|to)\s*"
_DATE_RX = re.compile(
    rf"(?i)\b(?:"
    rf"(?P<c1>\d{{1,2}})\s+(?P<cm1>{_MON})\.?,?\s+(?P<cy1>20\d\d){_SEP}(?P<c2>\d{{1,2}})\s+(?P<cm2>{_MON})\.?,?\s+(?P<cy2>20\d\d)"
    rf"|(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<dm1>{_MON})\.?{_SEP}(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<dm2>{_MON})\.?,?\s+(?P<dy>20\d\d)"
    rf"|(?P<a1>\d{{1,2}})(?:st|nd|rd|th)?{_SEP}(?P<a2>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<am>{_MON})\.?,?\s+(?P<ay>20\d\d)"
    rf"|(?P<bm>{_MON})\.?\s+(?P<b1>\d{{1,2}})(?:st|nd|rd|th)?{_SEP}(?P<b2>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<by>20\d\d)"
    rf"|(?P<s1>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<sm>{_MON})\.?,?\s+(?P<sy>20\d\d)"
    rf"|(?P<t_m>{_MON})\.?\s+(?P<t1>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<ty>20\d\d)"
    rf")\b")
# RD6 (N2): the label decides what a place line may set. Location(s) / Where / City -> city (and a venue before it, a country
# after it); a "Venue" line is never read as the city ("Venue: Palau de Congressos, Valencia" gave city "Palau de Congressos",
# country "Valencia") - it sets venue_name only when the rest of the line is a city the gazetteer knows, else no place at all.
_PLACE_LABEL_RE = re.compile(r"(?im)^[ \t]*(?:event\s+)?(?P<lab>locations?|venue|where|city)[ \t]*:?[ \t]*(?:\n[ \t]*(?:-->|:)?[ \t]*\n?)?[ \t]*(?P<val>[^\n]*)$")
_PLACE_INLINE_RE = re.compile(r"(?im)^[ \t]*(?:event\s+)?(?P<lab>locations?|venue|where|city)[ \t]*:[ \t]*(?P<val>[^\n]+)$")
# RD6 (N2): a date next to these words is a deadline / booking date, not the event's date (same line, clipped to +-80
# characters, or a short label line just above it)
_NOT_EVENT_DATE_RE = re.compile(r"(?i)\b(?:deadlines?|abstracts?|submissions?|submit\w*|early|registration|registrations|"
                                r"register|booking|bookings|book|closes?|closing|until)\b")
_TITLE_WINDOW = 1500


def _month_no(name: str) -> int:
    return _MONTHS[name.lower()[:3]]


def _iso(y: str, m: str, d: str) -> Optional[str]:
    try:
        return date(int(y), _month_no(m), int(d)).isoformat()
    except (ValueError, KeyError):
        return None


def _date_ranges(text: str) -> List[Tuple[str, str]]:
    """Every (start, end) ISO date range / single date in `text`, in order (non-overlapping, ranges before single dates)."""
    return [(a, b) for a, b, _m in _date_matches(text)]


def _date_context(text: str, m: "re.Match[str]") -> str:
    """RD6 (N2): the words around a date: its own line clipped to 80 characters each side, plus the line just above it when
    that line is a short label with no date of its own ("Abstract deadline" over "15 March 2027")."""
    ls = text.rfind("\n", 0, m.start()) + 1
    le = text.find("\n", m.end())
    le = len(text) if le < 0 else le
    ctx = text[max(ls, m.start() - 80):min(le, m.end() + 80)]
    if ls > 0:
        pls = text.rfind("\n", 0, ls - 1) + 1
        prev = text[pls:ls - 1].strip()
        if prev and len(prev) <= 40 and not _DATE_RX.search(prev):    # a label line, not a line with its own date
            ctx = prev + "\n" + ctx
    return ctx


def _event_date_ranges(text: str) -> List[Tuple[str, str]]:
    """RD6 (N2): the date ranges of `text` that are not deadline / booking / registration dates."""
    return [(a, b) for a, b, m in _date_matches(text) if not _NOT_EVENT_DATE_RE.search(_date_context(text, m))]


def _date_matches(text: str) -> List[Tuple[str, str, "re.Match[str]"]]:
    out: List[Tuple[str, str, "re.Match[str]"]] = []
    for m in _DATE_RX.finditer(text or ""):
        g = m.groupdict()
        if g["c1"]:
            a, b = _iso(g["cy1"], g["cm1"], g["c1"]), _iso(g["cy2"], g["cm2"], g["c2"])
        elif g["d1"]:
            a, b = _iso(g["dy"], g["dm1"], g["d1"]), _iso(g["dy"], g["dm2"], g["d2"])
        elif g["a1"]:
            a, b = _iso(g["ay"], g["am"], g["a1"]), _iso(g["ay"], g["am"], g["a2"])
        elif g["bm"]:
            a, b = _iso(g["by"], g["bm"], g["b1"]), _iso(g["by"], g["bm"], g["b2"])
        elif g["s1"]:
            a = b = _iso(g["sy"], g["sm"], g["s1"])
        else:
            a = b = _iso(g["ty"], g["t_m"], g["t1"])
        if a and b and b >= a:
            out.append((a, b, m))
    return out


def _title_rx(title: str) -> Optional["re.Pattern[str]"]:
    squashed = re.sub(r"[\W_]+", "", html_lib.unescape(title or "")).lower()
    if len(squashed) < 12:
        return None                            # too short to identify one event
    return re.compile(r"[\W_]*".join(re.escape(ch) for ch in squashed), re.I)


def _organiser_facts(html: str, title: str) -> Optional[Dict[str, Any]]:
    """Dates / place the organiser's page states for THIS event (its own title must appear on the page; exactly one date range
    and at most one place within the window after it), plus the page text as evidence. None when it cannot be judged."""
    rx = _title_rx(title)
    if not rx or not html:
        return None
    head_free = re.sub(r"(?is)<head\b.*?</head\s*>", " ", html)
    text = "\n".join(html_to_lines(re.sub(r"(?is)<(?:nav|footer)\b.*?</(?:nav|footer)\s*>", " ", head_free)))
    m = rx.search(text)
    if not m:
        return None
    window = text[m.end():m.end() + _TITLE_WINDOW]
    facts: Dict[str, Any] = {"text": text}
    ranges = sorted(set(_event_date_ranges(window)))
    if len(ranges) == 1:
        facts["start_date"], facts["end_date"] = ranges[0]
    places = set()
    for rx_p in (_PLACE_INLINE_RE, _PLACE_LABEL_RE):
        for pm in rx_p.finditer(window):
            val = re.sub(r"\s+", " ", pm.group("val")).strip(" -:>")
            if val and len(val) <= 60 and not re.search(r"\d{3,}|[<>@]", val):
                got = _place_from_label(pm.group("lab"), val)
                if got:
                    places.add(got)
    cities = {p[1] for p in places}
    if len(cities) == 1:
        venues = {p[0] for p in places if p[0]}
        countries = {p[2] for p in places if p[2]}
        facts["city"] = cities.pop()
        if len(venues) == 1:
            facts["venue_name"] = venues.pop()
        if len(countries) == 1:
            facts["country"] = countries.pop()
    if "start_date" not in facts and "city" not in facts:
        return None
    return facts


def _country_name(text: str) -> Optional[str]:
    """RD6 (N2): the canonical country `text` names (location.py gazetteer), else None."""
    try:
        import location
        d = location._get()
        return d.country_idx.get(location._key(text))
    except Exception:  # noqa: BLE001
        return None


def _known_city(text: str) -> bool:
    try:
        import location
        return location.is_known_place(text)
    except Exception:  # noqa: BLE001
        return False


def _place_from_label(label: str, val: str) -> Optional[Tuple[Optional[str], str, Optional[str]]]:
    """RD6 (N2): (venue_name, city, country) from one labelled place line, or None (fail closed). The city must be a place the
    gazetteer knows; a country only when the last part is a real country name that does not contradict the city."""
    if re.search(r"(?i)\b(?:tbc|tba|online|virtual|to be)\b", val):
        return None
    parts = [p.strip() for p in val.split(",") if p.strip()]
    if not parts:
        return None
    country = _country_name(parts[-1]) if len(parts) >= 2 else None
    if country:
        parts = parts[:-1]
    venue = city = None
    if label.lower() == "venue":
        # "Venue: <venue>, <known city>" only; a venue line is never the city itself
        if len(parts) == 2 and _known_city(parts[1]) and not _known_city(parts[0]):
            venue, city = parts[0], parts[1]
    elif len(parts) == 1 and _known_city(parts[0]):
        city = parts[0]
    elif len(parts) == 2:
        if _known_city(parts[1]):
            venue, city = parts[0], parts[1]
        elif _known_city(parts[0]) and not _country_name(parts[1]):
            city = parts[0]                    # "Boston, Massachusetts": the state is not stored
    if not city:
        return None
    if country:
        try:
            import location
            if location.country_contradicts_city(city, country):
                return None                    # "London, Belgium": the line contradicts itself - no place
        except Exception:  # noqa: BLE001
            return None
    return venue, city, country


def host_of(url: Optional[str]) -> str:
    return (urlparse(url or "").netloc or "").lower().split(":")[0].removeprefix("www.")


# OA dry run 2026-12-12 (BSGE #2689): a ticketing / registration / meeting platform is where a society SELLS its own
# event, not another organiser's page - BSGE's Eventbrite page ("Keele University") would have replaced the society's fuller
# "Keele Anatomy & Surgical Training Centre". Such hosts never count as an organiser page.
TICKETING_HOSTS = ("eventbrite.co.uk", "eventbrite.com", "eventbrite.ie", "eventbrite.com.au", "eventbrite.ca", "eventbrite.de",
                   "eventbrite.fr", "eventbrite.es", "eventbrite.it", "eventbrite.nl", "cvent.com", "cvent.me", "ticketsource.co.uk",
                   "ticketsource.com", "ti.to", "tito.io", "zoom.us", "zoom.com", "eventsforce.net", "eventbrite.sg",
                   "ticketmaster.co.uk", "ticketmaster.com", "billetto.co.uk", "billetto.com", "eventzilla.net", "ticket-tailor.com",
                   "tickettailor.com", "universe.com", "hopin.com", "airmeet.com", "onlinesurveys.ac.uk", "jotform.com",
                   "forms.office.com", "docs.google.com", "forms.gle", "microsoft.com", "teams.microsoft.com", "eventscase.com",
                   "eventsair.com", "regonline.com", "regfox.com", "eventleaf.com", "bizzabo.com", "swapcard.com", "whova.com",
                   "humanitix.com", "trybooking.com", "ticketspice.com", "zeffy.com", "eventbrite.co.nz", "eventbrite.com.br")


def is_ticketing_host(url: Optional[str]) -> bool:
    h = host_of(url) if url else ""
    return bool(h) and any(h == t or h.endswith("." + t) for t in TICKETING_HOSTS)


def is_external(url: Optional[str], own_hosts: Tuple[str, ...]) -> bool:
    """True for an http(s) URL whose host is not (a subdomain of) one of `own_hosts` and is not a ticketing / registration
    platform (TICKETING_HOSTS: a society's own event sold on Eventbrite is not a third-party organiser's page)."""
    if not url or urlparse(url).scheme not in ("http", "https"):
        return False
    h = host_of(url)
    return (bool(h) and not any(h == o or h.endswith("." + o) for o in own_hosts)
            and not is_ticketing_host(url))


_HEADING_RE = re.compile(r"(?is)<(?:h[1-3]|title)\b[^>]*>(.*?)</(?:h[1-3]|title)\s*>")


def _title_in_heading(html: str, title: str) -> bool:
    rx = _title_rx(title)
    if not rx:
        return False
    for m in _HEADING_RE.finditer(html or ""):
        if rx.search(re.sub(r"<[^>]+>", " ", html_lib.unescape(m.group(1)))):
            return True
    return False


def identity_of(html: str, url: str, title: str, start_date: Optional[str]) -> Tuple[str, str]:
    """(verdict, reason) of the organiser page for this event: 'strong' | 'weak' | 'rejected'. Uses discovery.page_identity
    (read-only); a title that sits in a heading / <title> is strong even when page_identity only says WEAK."""
    verdict, reason = "weak", "no_strong_identity"
    try:
        from . import discovery
        v, reason = discovery.page_identity({"conference_name": title, "start_date": start_date}, url, html, "", own=())
        verdict = str(v).lower()
    except Exception as e:  # noqa: BLE001
        reason = f"identity_error:{type(e).__name__}"
    if verdict == "rejected":
        return "rejected", reason
    if verdict == "strong":
        return "strong", reason
    if _title_in_heading(html, title):
        return "strong", "title_in_heading"
    return "weak", reason


# FX1 M2 (Level 2 window): a title with no year gives no edition check, so the organiser's start must sit near the calendar's
# own start - from 1 month before to 18 months after it (ACPGBI #1969: calendar 11 Dec 2026, organiser 17 Jun 2027 = +6).
WINDOW_MONTHS_BEFORE = 1
WINDOW_MONTHS_AFTER = 18


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    return date(y, m, 28)


def _iso_date(v: Optional[str]) -> Optional[date]:
    try:
        return date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


def edition_ok(facts: Dict[str, Any], title: str, today: Optional[date] = None,
               listed_start: Optional[str] = None) -> Tuple[bool, str]:
    """OA2 edition guard. A year named in the listing title must be the organiser's start year; a range that ended before
    today is a past edition. FX1 M2: no year in the title -> the organiser's start must be within WINDOW_MONTHS_BEFORE ..
    WINDOW_MONTHS_AFTER of `listed_start` (the calendar's stored / listed start; unknown -> no window)."""
    start, end = facts.get("start_date"), facts.get("end_date")
    if not start:
        return True, ""
    years = set(re.findall(r"\b(20\d\d)\b", title or ""))
    if years and start[:4] not in years and not (end and end[:4] in years):
        return False, f"title year {sorted(years)} != organiser {start[:4]}"
    if (end or start) < (today or date.today()).isoformat():
        return False, "organiser dates are in the past (previous edition)"
    ls, os_ = _iso_date(listed_start), _iso_date(start)
    if not years and ls and os_:
        lo, hi = _add_months(ls, -WINDOW_MONTHS_BEFORE), _add_months(ls, WINDOW_MONTHS_AFTER)
        if not (lo <= os_ <= hi):
            return False, (f"organiser start {start} outside {lo.isoformat()}..{hi.isoformat()} (calendar start "
                           f"{ls.isoformat()} -{WINDOW_MONTHS_BEFORE}/+{WINDOW_MONTHS_AFTER} months; no year in the title)")
    return True, ""


def fetch_organiser_html(org_url: str, fetch: Callable[[str], Optional[str]], label: str) -> Optional[str]:
    """SSRF / robots gate, then `fetch(url)`. None when the URL is unsafe, robots refuse, or the fetch fails."""
    import robots_gate
    import safe_fetch
    ok, why = safe_fetch.check_url_safe(org_url)
    if not ok:
        logger.info(f"{label}: organiser URL not fetched ({why}), calendar values kept")
        return None
    if not robots_gate.allowed(org_url):
        logger.info(f"{label}: organiser page refused by robots.txt, calendar values kept ({host_of(org_url)})")
        return None
    robots_gate.pace(org_url)
    return fetch(org_url) or None


def safe_get(headers: Optional[Dict[str, str]] = None) -> Callable[[str], Optional[str]]:
    """OA security fix (2026-12-12, automated review MEDIUM SSRF): the organiser hop never follows a redirect unchecked.
    Fetches hop by hop through safe_fetch.fetch_validated (every hop address-checked, IP pinned, body capped) with a
    NON-redirecting client carrying the caller's usual request headers - the same identity the extractor's static fetch
    already sends (http_fetch.DEFAULT_HEADERS unless the caller passes its own), so nothing about how the scraper identifies
    itself changes. The page lands in the evidence capture under the URL the chain ended on. A challenge page, a non-2xx
    answer or any refused hop -> None (calendar values kept)."""
    def _get(url: str) -> Optional[str]:
        import httpx
        import safe_fetch
        from extractors import http_fetch
        hdrs = dict(headers or http_fetch.DEFAULT_HEADERS)
        try:
            with httpx.Client(follow_redirects=False, headers=hdrs,
                              timeout=httpx.Timeout(connect=10, read=15, write=10, pool=10)) as client:
                verdict, final, body, enc, _status = safe_fetch.fetch_validated(url, client=client)
        except Exception as exc:  # noqa: BLE001
            logger.info(f"organiser page: {url} not fetched ({type(exc).__name__})")
            return None
        if verdict != "ok" or not body:
            logger.info(f"organiser page: {url} not fetched ({verdict})")
            return None
        html = body.decode(enc or "utf-8", errors="replace")
        try:
            from browser import looks_like_challenge
            if looks_like_challenge(html):
                return None
        except Exception:  # noqa: BLE001
            pass
        return http_fetch._capture(final or url, html)
    return _get


def judge(html: str, org_url: str, title: str, start_date: Optional[str] = None, *, strict: bool = True,
          today: Optional[date] = None, listed_start: Optional[str] = None) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """(facts | None, info). `info` always carries identity / reason for the dry-run report."""
    info: Dict[str, Any] = {"url": org_url}
    facts = _organiser_facts(html or "", title)
    if not facts:
        info["reason"] = "title not on the organiser page / no single date range or place"
        return None, info
    verdict, why = identity_of(html, org_url, title, start_date)
    info["identity"], info["identity_reason"] = verdict, why
    if verdict == "rejected" or (strict and verdict != "strong"):
        info["reason"] = f"identity {verdict} ({why})"
        return None, info
    ok, why2 = edition_ok(facts, title, today, listed_start=listed_start or start_date)
    if not ok:
        info["reason"] = why2
        return None, info
    info["reason"] = "applied"
    info["facts"] = {k: v for k, v in facts.items() if k != "text"}
    return facts, info


def _fold(x: Optional[str]) -> str:
    import unicodedata
    return re.sub(r"[^a-z]+", "", unicodedata.normalize("NFKD", x or "").encode("ascii", "ignore").decode().lower())


def apply_facts(result: Dict[str, Any], facts: Dict[str, Any], org_url: str, label: str,
                infer_region: Optional[Callable[[str], Optional[str]]] = None,
                after: Optional[Callable[[Dict[str, Any], Dict[str, Any]], None]] = None,
                shell: Optional[Dict[str, Any]] = None) -> List[str]:
    """Write the organiser's dates / place into `result` (the extractor's detail dict) with their evidence; returns the fields."""
    evidence: List[str] = []
    if facts.get("start_date"):
        result["start_date"], result["end_date"] = facts["start_date"], facts["end_date"]
        result["start_time"] = None
        if shell is not None:
            # llm_agent._merge_shell_and_detail takes `shell["start_date"]` BEFORE `detail["start_date"]`: a date the detail
            # step found would be dropped there. The shell is the extractor's own working copy of the listing card, so the
            # organiser's range is written onto it as well (found by OA2: ACPGBI #1969 kept 11 Dec 2026 for this reason).
            shell["start_date"], shell["end_date"] = facts["start_date"], facts["end_date"]
            shell["start_time"] = None
        evidence += ["start_date", "end_date"]
    if facts.get("city"):
        same_city = _fold(result.get("city")) == _fold(facts["city"])
        result["city"] = facts["city"]
        # the calendar's venue belongs to another edition: only the organiser's own labelled venue (if any) replaces it.
        # OA2: when the organiser names the SAME city as the calendar, the calendar's venue is still the right one - kept.
        if facts.get("venue_name") or not (same_city and result.get("venue_name")):
            result["venue_name"] = facts.get("venue_name")
        if infer_region:
            result["region"] = infer_region(facts["city"])
        result["event_format"] = "in_person"
        if facts.get("country"):
            result["country"] = facts["country"]
        result["_location_authoritative"] = True
        if after:
            after(result, facts)                  # the source's own region convention (a stale region must not outlive the city)
        evidence += ["city"] + (["venue_name"] if facts.get("venue_name") else [])
    result["_evidence"] = sorted(set(result.get("_evidence") or []) | set(evidence))
    result.setdefault("_evidence_texts", []).append({"url": org_url, "identity": "strong", "kind": "subpage", "text": facts["text"]})
    logger.info(f"{label}: third-party event, organiser page used for {', '.join(evidence)} ({host_of(org_url)})")
    return evidence


def apply_organiser_page(result: Dict[str, Any], org_url: Optional[str], title: str, *, own_hosts: Tuple[str, ...],
                         fetch: Callable[[str], Optional[str]], label: str, start_date: Optional[str] = None,
                         strict: bool = True, infer_region: Optional[Callable[[str], Optional[str]]] = None,
                         after: Optional[Callable[[Dict[str, Any], Dict[str, Any]], None]] = None,
                         shell: Optional[Dict[str, Any]] = None, html: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The one entry point. `html` given = the organiser page was already fetched by the caller's own gated path (BTS).
    Returns the judge info (None when nothing was applied)."""
    if not org_url or not is_external(org_url, own_hosts):
        return None
    try:
        page = html if html is not None else fetch_organiser_html(org_url, fetch, label)
        if not page:
            return None
        # FX1 M2: the calendar's start for the edition window - the caller's start_date, else the listing card / detail
        # (ACPGBI passes no start_date: its shell carries the calendar date; page_identity is still called as before)
        listed = start_date or (shell or {}).get("start_date") or result.get("start_date")
        facts, info = judge(page, org_url, title, start_date, strict=strict, listed_start=listed)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"{label}: organiser page not read ({type(e).__name__}); calendar values kept")
        return None
    if not facts:
        logger.info(f"{label}: organiser page not used ({info.get('reason')})")
        return None
    apply_facts(result, facts, org_url, label, infer_region, after, shell)
    return info
