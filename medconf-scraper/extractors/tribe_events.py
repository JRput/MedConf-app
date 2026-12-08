"""Shared family helper for WordPress "The Events Calendar" (Tribe Events) sites.

A site that exposes `/wp-json/tribe/events/v1/events` can be onboarded with a
~20-line subclass of `TribeEventsExtractor`:

    class FooExtractor(TribeEventsExtractor):
        API_URL = "https://www.foo.org/wp-json/tribe/events/v1/events"
        SOCIETY = "FOO"
        DEFAULT_SPECIALTY = "Cardiology"      # used when the title classifier misses
        DEFAULT_CURRENCY = "GBP"              # for symbol-less fee lines
        # optional per-site hooks:
        #   skip_event(self, e)               -> True to drop an API record
        #   location_from_text(self, text, shell) -> (venue, city, country) | None
        #   classify_event_type(self, title, cats) -> 'conference'|'course'|'workshop'

Listing (Phase A): paginated API walk (`per_page=50&start_date=today`),
deduped by URL and by (title, start date), upcoming-only, cancelled dropped.
Every request goes through `http_fetch.fetch_html` (httpx first, Playwright
fallback when a runner IP is challenged) with a 3-try retry.

Detail (Phase B): everything comes from the API record carried in the shell,
so `extract_detail` makes no network call. Fees are parsed from the
description text (fee heading followed by `label ... amount` lines), falling
back to Tribe's structured `cost_details`. Description = first real
paragraph; specialty = title classifier, then the subclass default.
"""

import html as _html
import json
import re
import time
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple

from playwright.sync_api import Page

from .base import BaseExtractor
from .description_text import cut_at_sentence, is_admin_or_nav, strip_json_ld_and_urls
from .http_fetch import fetch_html
from .specialty_classifier import classify_specialty
import money
from logger import logger

_FEE_HEADING_RE = re.compile(r"\b(registration fees?|course fees?|fees?|pricing|prices?|ticket prices?|cost)\b", re.I)
_FEE_STOP_RE = re.compile(r"deadline|payments? (?:are|is|can)|register now|book (?:here|now)|terms (?:&|and)", re.I)
_BOILERPLATE_RE = re.compile(
    r"cannot assume any liability|external event|information provided is preliminary|"
    r"subject to change|cookie|privacy policy|all rights reserved|click here|more information is available|"
    r"register now|book here|add to calendar",
    re.I,
)
_COUNTRY_FROM_US_STATE = {"CA", "NY", "TX", "FL", "IL", "MA", "PA", "OH", "GA", "WA", "DC", "NC", "AZ", "CO", "MN", "MO", "TN", "MD", "OR", "NV"}
_USER_AGENT_HEADERS = {"Accept": "application/json, text/html;q=0.8"}


# ── text helpers ────────────────────────────────────────────────────────────

def html_to_lines(fragment: str) -> List[str]:
    """HTML → list of non-empty text lines (block tags become line breaks)."""
    if not fragment:
        return []
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", fragment)
    t = re.sub(r"(?i)<br\s*/?>|</(p|li|tr|div|h[1-6]|td|th|ul|ol|table)>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = _html.unescape(t).replace("\xa0", " ")
    lines = [re.sub(r"[ \t\r]+", " ", ln).strip() for ln in t.split("\n")]
    return [ln for ln in lines if ln]


def html_to_text(fragment: str) -> str:
    return re.sub(r"\s+", " ", " ".join(html_to_lines(fragment))).strip()


def _first_sentences(text: str, limit: int = 600) -> str:
    return cut_at_sentence(text, limit) or ""


def pick_description(lines: List[str], title: str) -> Optional[str]:
    """First real paragraph: long enough, has sentence punctuation, is not the
    title/date header block, nav strip or a legal disclaimer."""
    title_l = (title or "").lower()
    good: List[str] = []
    for ln in lines:
        ln = strip_json_ld_and_urls(ln)                 # JSON-LD / URLs picked up from the page body
        if len(ln) < 60 or ln.startswith("*") or not re.search(r"[.!?](\s|$)", ln) or is_admin_or_nav(ln):
            continue
        if _BOILERPLATE_RE.search(ln):
            continue
        if title_l and ln.lower().startswith(title_l) and not re.search(r"(?:pleased|welcome|join|is a|offers|will)\b", ln, re.I):
            continue
        # "Course Overview Registration Fees Faculty ..." nav strips have no verbs/sentences
        if re.match(r"(?i)^(course overview|overview)\b.*\bfaculty\b", ln):
            continue
        good.append(ln)
        if sum(len(g) for g in good) >= 250:
            break
    if not good:
        return None
    desc = " ".join(good)
    desc = _first_sentences(desc.strip(), 600)
    return desc if len(desc) >= 50 else None


# ── venue cleaning ─────────────────────────────────────────────────────────

_VENUE_STOP_RE = re.compile(
    r"\s*(?:Sessions?:|Address:|Accommodation:|Registration\b|More information|Information regarding|"
    r"This is an external event|\(?\d{3}\)?[ -]\d{3}[ -]\d{4})", re.I)


def clip_venue(venue: Optional[str], limit: int = 80) -> Optional[str]:
    """Cut an over-long venue at a word boundary (never mid-word)."""
    if venue and len(venue) > limit:
        cut = venue[:limit]
        idx = max(cut.rfind(","), cut.rfind(" "))
        venue = (cut[:idx] if idx >= 30 else cut).rstrip(" ,;-")
    return venue or None


_OFFICE_RE = re.compile(r"(?i)\boffice\b\s*:|\b(?:tel|phone|fax)\b|\+?\d[\d\s().-]{8,}\d|\b(?:facebook|twitter|linkedin|instagram|x\b)|material available|all rights reserved|\bsuite\s+\d+")
_STREET_RE = re.compile(r"^\d{1,5}\s+[A-Z][\w.'-]*\s+(?:street|st\.?|avenue|ave\.?|road|rd\.?|boulevard|blvd\.?|drive|dr\.?|lane|way|place)\b", re.I)


_VENUE_WORD_RE = re.compile(r"(?i)\b(?:cent(?:re|er)|hall|hotel|convention|congress|arena|auditorium|university|college|campus|palais|messe|resort|theatre|theater|institute|academy|stadium|pavilion|expo|exhibition)\b")


def sane_venue(venue: Optional[str]) -> Optional[str]:
    """Keep a venue NAME, never a footer: cut at ' | ', drop office/phone/social
    text and bare street addresses without a venue word, then clip. CROI 2027
    (2026-10-14) stored IAS-USA's office footer as the venue."""
    if not venue:
        return None
    v = re.split(r"\s*\|\s*", venue.strip())[0]
    v = re.split(r"(?i)\s+(?:official website|website)\s*:", v)[0].strip(" ,;-")
    if not v or _OFFICE_RE.search(v):
        return None
    if _STREET_RE.match(v) and not _VENUE_WORD_RE.search(v):
        return None
    return clip_venue(v)



def clean_prose_venue(raw: Optional[str]) -> Optional[str]:
    """Reduce a prose-derived venue string to just the venue name: cut at the
    next label ("Sessions:", "Address:", "Accommodation:"...), drop literal escapes, then clip. Returns None when nothing sensible is left."""
    if not raw:
        return None
    v = raw.replace("\\u00a0", " ").replace("\u00a0", " ")
    m = _VENUE_STOP_RE.search(v)
    if m:
        v = v[:m.start()]
    v = re.sub(r"\s+", " ", v).strip(" ,;:-.")
    if len(v) < 4 or not re.search(r"[A-Za-z]", v):
        return None
    return clip_venue(v)


# ── location-from-text helper (shared by sites whose API venue is empty) ────

_TWO_WORD_COUNTRIES = {
    "South Korea", "North Korea", "United Kingdom", "United States", "Czech Republic", "North Macedonia",
    "Saudi Arabia", "New Zealand", "South Africa", "Hong Kong", "Costa Rica", "Sri Lanka", "United Arab",
    "Puerto Rico", "San Marino", "Bosnia and",
}
_US_STATE_NAMES = set(
    "Alabama Alaska Arizona Arkansas California Colorado Connecticut Delaware Florida Georgia Hawaii Idaho Illinois Indiana "
    "Iowa Kansas Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota Mississippi Missouri Montana Nebraska "
    "Nevada Ohio Oklahoma Oregon Pennsylvania Tennessee Texas Utah Vermont Virginia Washington Wisconsin Wyoming".split()
) | {"New York", "New Jersey", "New Mexico", "New Hampshire", "North Carolina", "South Carolina", "North Dakota",
     "South Dakota", "Rhode Island", "West Virginia"}
_US_STATE_CODES = {"AL", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "IL", "IN", "IA", "KS", "KY", "LA", "MA", "MD", "MI",
                   "MN", "MO", "NC", "NJ", "NV", "NY", "OH", "OK", "OR", "PA", "SC", "TN", "TX", "UT", "VA", "WA", "WI", "DC"}


def city_country_after_year(text: str) -> Optional[Tuple[str, str]]:
    """Header lines read "<dates> <year> <City>, <Country|State>". Returns
    (city, country) with US states/codes mapped to "United States"."""
    m = re.search(
        r"(?:19|20)\d\d\s+([A-Z][\w .'’-]{2,30}?),\s+([A-Z]{2}\b|[A-Z][a-z]+)(?:\s+([A-Z][a-z]+))?",
        text[:250],
    )
    if not m:
        return None
    city, a, b = m.group(1).strip(), m.group(2), m.group(3)
    tail = f"{a} {b}" if b and (f"{a} {b}" in _TWO_WORD_COUNTRIES or f"{a} {b}" in _US_STATE_NAMES) else a
    if tail in _US_STATE_CODES or tail in _US_STATE_NAMES:
        tail = "United States"
    return city, tail


# ── fees ────────────────────────────────────────────────────────────────────

def _amount_in(line: str, default_currency: str) -> Optional[Tuple[float, str, int]]:
    """(amount, currency, start index of the amount) for the first priced token in the line.
    Parsed by money.py: "£1,250.00", "1.500,00 €", "S$465", "A$250", "350 PLN". `default_currency`
    is only context for ambiguous symbols ("kr" under SEK, "$" under AUD) - an amount whose
    currency the text does not settle is skipped, never defaulted."""
    found = money.find_amounts(line, context=default_currency)
    if not found:
        return None
    m = found[0]
    if m.currency is None:
        return None
    return m.amount, m.currency, m.span[0]


def _clean_label(label: str) -> str:
    label = re.sub(r"[\*†‡]+", "", label)
    label = re.sub(r"^[\s:;\-–—•·]+|[\s:;\-–—•·]+$", "", label)
    label = re.sub(r"\s+", " ", label)
    return label[:90]


def parse_fee_lines(
    lines: List[str],
    *,
    default_currency: str = "GBP",
    max_tiers: int = 30,
) -> List[Dict[str, Any]]:
    """Find a fee heading, then read `label ... amount` rows beneath it.

    Handles both "BAETS members: £225*" (label and amount on one line) and
    "ESP Members (course programme only)" / "EUR 380" (amount on its own line,
    label on the previous one). Footnote lines (start with `*`) are ignored.
    """
    for h_idx, heading in enumerate(lines):
        if len(heading) > 40 or not _FEE_HEADING_RE.search(heading):
            continue
        section = _clean_label(heading).title()
        tiers: List[Dict[str, Any]] = []
        prev_label: Optional[str] = None
        for ln in lines[h_idx + 1: h_idx + 41]:
            if tiers and (len(ln) > 160 or _FEE_STOP_RE.search(ln)):
                break
            if _FEE_STOP_RE.search(ln) and len(ln) < 60:
                break
            if ln.startswith("*"):
                continue
            hit = _amount_in(ln, default_currency)
            if hit:
                amt, cur, pos = hit
                label = _clean_label(ln[:pos]) or (prev_label or "")
                if not label:
                    prev_label = None
                    continue
                tiers.append({
                    "tier_label": f"{section} · {label}",
                    "price_gbp": amt,
                    "currency": cur,
                    "is_early_bird": bool(re.search(r"early[\s-]?bird", label, re.I)),
                    "early_bird_deadline": None,
                })
                prev_label = None
                if len(tiers) >= max_tiers:
                    break
            elif len(ln) <= 110:
                prev_label = ln
            else:
                prev_label = None
        if tiers:
            return tiers
    return []


def tiers_from_cost_details(e: Dict[str, Any], default_currency: str) -> List[Dict[str, Any]]:
    """Tribe's structured cost (usually empty). `cost_details.values` = ['25', '50']."""
    cd = e.get("cost_details") or {}
    vals = cd.get("values") or []
    cur = (money.normalize_currency(cd.get("currency_code")) or money.normalize_currency(cd.get("currency_symbol"))
           or money.normalize_currency(default_currency))
    if not cur:
        logger.warning(f"tribe: cost_details {cd!r} carries no currency and the extractor sets none - tiers skipped")
        return []
    tiers: List[Dict[str, Any]] = []
    for v in vals:
        amt = money.parse_number(str(v), cur)
        if amt is None:
            continue
        tiers.append({"tier_label": "Free" if amt == 0 else "Standard", "price_gbp": amt, "currency": cur,
                      "is_early_bird": False, "early_bird_deadline": None})
    if not tiers and re.search(r"\bfree\b", str(e.get("cost") or ""), re.I):
        tiers.append({"tier_label": "Free", "price_gbp": 0.0, "currency": cur, "is_early_bird": False,
                      "early_bird_deadline": None})
    return tiers


# ── the family base class ───────────────────────────────────────────────────

_FALLBACK_ONLINE_RE = re.compile(
    r"\b(?:webinar|webcast|zoom|microsoft teams|livestream|live[- ]stream|online|virtual)\b", re.I)
_FALLBACK_INPERSON_RE = re.compile(
    r"\b(?:in[- ]person|face[- ]to[- ]face|hands[- ]on|cadaver(?:ic)?|delegates?\s+(?:will\s+)?attend\w*|"
    r"places (?:are )?limited|royal college of|college of (?:surgeons|physicians)|hospital|university|"
    r"hotel|conference cent(?:re|er)|venue|residential)\b", re.I)


def infer_format_from_text(text: str) -> Optional[str]:
    """Last-resort event_format from body text when the Tribe venue record and
    virtual flag are both empty. Online wording wins only when no in-person cue
    is present; both present -> hybrid; neither -> None (leave unset)."""
    online = bool(_FALLBACK_ONLINE_RE.search(text or ""))
    inperson = bool(_FALLBACK_INPERSON_RE.search(text or ""))
    if online and inperson:
        return "hybrid" if re.search(r"\bhybrid\b", text, re.I) else "online"
    if online:
        return "online"
    if inperson:
        return "in_person"
    return None


class TribeEventsExtractor(BaseExtractor):
    SOURCE_TYPE = "api_feed"

    API_URL: str = ""                # full URL of /wp-json/tribe/events/v1/events
    SOCIETY: str = ""
    DEFAULT_SPECIALTY: Optional[str] = None
    DEFAULT_CURRENCY: str = "GBP"
    PREFER_DEFAULT_SPECIALTY: bool = False   # single-specialty societies: ignore title rules
    PER_PAGE: int = 50
    MAX_PAGES: int = 10
    REQUEST_GAP_S: float = 1.0

    # ---- hooks -------------------------------------------------------------
    def skip_event(self, e: Dict[str, Any]) -> bool:
        return False

    def location_from_text(self, text: str, shell: Dict[str, Any]) -> Optional[Tuple[Optional[str], Optional[str], Optional[str]]]:
        return None

    def classify_event_type(self, title: str, cats: List[str]) -> str:
        t = (title or "").lower()
        c = " ".join(cats).lower()
        if re.search(r"\b(course|masterclass|master class|training|cadaver|bootcamp|boot camp)\b", t):
            return "course"
        if re.search(r"\b(workshop|webinar|study day|symposium day)\b", t) or "webinar" in c or "workshop" in c:
            return "workshop"
        return "conference"

    # ---- fetching ----------------------------------------------------------
    @staticmethod
    def _parse_json_body(body: str) -> Optional[dict]:
        if not body:
            return None
        try:
            return json.loads(body)
        except ValueError:
            pass
        # Browser fallback wraps JSON in <pre>…</pre> / <html><body>…
        m = re.search(r"(\{.*\})", _html.unescape(re.sub(r"<[^>]+>", "", body)), re.S)
        if m:
            try:
                return json.loads(m.group(1))
            except ValueError:
                return None
        return None

    def _fetch_api_via_cleared_browser(self, url: str) -> Optional[str]:
        """Runner IPs get a 'Human Verification' challenge on some Tribe sites
        (AAGL, 2026-10-06 cloud run). The challenge is cleared by a real
        browser navigation to the site, but the JSON endpoint fetched through
        httpx (or a bare browser goto) never carries the clearance cookie.
        So: navigate the browser to the site root to clear it, then request
        the API URL through the page's request context (shares cookies)."""
        browser = getattr(self, "browser", None)
        if browser is None or not getattr(browser, "page", None):
            return None
        try:
            root = re.match(r"https?://[^/]+", url).group(0)
            browser.navigate(root + "/")
            # In-page fetch: carries the challenge token (aws-waf-token /
            # cf_clearance) exactly as the site's own JS would.
            result = browser.page.evaluate(
                "u => fetch(u, {credentials: 'include'}).then(r => r.text().then(t => [r.status, t]))", url
            )
            status, text = result[0], result[1]
            if 200 <= int(status) < 300:
                return text
            logger.warning(f"{self.SOCIETY} Tribe API via cleared browser: HTTP {status}")
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"{self.SOCIETY} Tribe API via cleared browser failed: {exc}")
        return None

    def _fetch_api_page(self, url: str) -> Optional[dict]:
        for attempt in range(3):
            if attempt == 0:
                body = fetch_html(url, browser=getattr(self, "browser", None), headers=_USER_AGENT_HEADERS)
            else:
                body = self._fetch_api_via_cleared_browser(url) or fetch_html(
                    url, browser=getattr(self, "browser", None), headers=_USER_AGENT_HEADERS
                )
            data = self._parse_json_body(body) if body else None
            if isinstance(data, dict) and "events" in data:
                return data
            snippet = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body or ""))[:160]
            logger.warning(
                f"{self.SOCIETY} Tribe API attempt {attempt + 1}/3 failed for {url} "
                f"(body {len(body or '')} chars: {snippet!r})"
            )
            time.sleep(2 * (attempt + 1))
        return None

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        today = date.today().isoformat()
        base = f"{self.API_URL}?per_page={self.PER_PAGE}&start_date={today}"
        shells: List[Dict[str, Any]] = []
        seen_urls, seen_keys = set(), set()
        total_pages = 1
        page_no = 1
        while page_no <= min(total_pages, self.MAX_PAGES):
            data = self._fetch_api_page(f"{base}&page={page_no}")
            if data is None:
                if page_no == 1:
                    return None
                break
            total_pages = int(data.get("total_pages") or 1)
            for e in data.get("events") or []:
                shell = self._to_shell(e, today)
                if not shell:
                    continue
                key = (re.sub(r"\W+", "", shell["title"].lower()), shell["start_date"])
                if shell["booking_url"] in seen_urls or key in seen_keys:
                    continue
                seen_urls.add(shell["booking_url"])
                seen_keys.add(key)
                shells.append(shell)
            page_no += 1
            if page_no <= min(total_pages, self.MAX_PAGES):
                time.sleep(self.REQUEST_GAP_S)
        logger.info(f"{self.SOCIETY} Tribe API returned {len(shells)} shells")
        return shells or None

    def _to_shell(self, e: Dict[str, Any], today: str) -> Optional[Dict[str, Any]]:
        title = _html.unescape(re.sub(r"<[^>]+>", "", e.get("title") or "")).strip()
        url = (e.get("url") or "").strip()
        if not title or not url:
            return None
        if re.search(r"\b(cancell?ed|postponed)\b", title, re.I) or self.skip_event(e):
            return None
        start = (e.get("start_date") or "")[:10] or None
        end = (e.get("end_date") or "")[:10] or start
        if not start or (end or start) < today:
            return None
        cats = [c.get("name") for c in (e.get("categories") or []) if c.get("name")]
        venue = e.get("venue") if isinstance(e.get("venue"), dict) else {}
        organizer = e.get("organizer") if isinstance(e.get("organizer"), list) and e.get("organizer") else []
        start_time = None
        if not e.get("all_day"):
            m = re.search(r"\b(\d{2}:\d{2}):\d{2}$", e.get("start_date") or "")
            start_time = m.group(1) if m else None
        return {
            "title": title,
            "booking_url": url,
            "source_url": url,
            "start_date": start,
            "end_date": end,
            "start_time": start_time,
            "venue_name": (venue.get("venue") or "").strip() or None,
            "city": (venue.get("city") or "").strip() or None,
            "country": (venue.get("country") or "").strip() or None,
            "province": (venue.get("province") or venue.get("stateprovince") or "").strip() or None,
            "address": (venue.get("address") or "").strip() or None,
            "is_virtual": e.get("is_virtual"),
            "virtual_url": (e.get("virtual_url") or "").strip() or None,
            "organizer": (organizer[0].get("organizer") if organizer and isinstance(organizer[0], dict) else None),
            "website": (e.get("website") or "").strip() or None,
            "categories": cats,
            "category": cats[0] if cats else None,
            "description_html": e.get("description") or "",
            "cost_raw": e.get("cost") or "",
            "cost_details": e.get("cost_details") or {},
            "image_url": (e.get("image") or {}).get("url") if isinstance(e.get("image"), dict) else None,
        }

    # ---- detail ------------------------------------------------------------
    def extract_detail(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        title = shell.get("title") or ""
        cats = shell.get("categories") or []
        lines = html_to_lines(shell.get("description_html") or "")
        text = re.sub(r"\s+", " ", " ".join(lines))

        out["event_type"] = self.classify_event_type(title, cats)
        out["society"] = self.SOCIETY
        # Organiser: the Tribe API's own `organizer` of this event (a body, not a person). The listing society is never
        # substituted: an event whose organizer is blank keeps organiser_name unset (Brief F item 5).
        from .organiser import clean_organiser_name
        org = clean_organiser_name(shell.get("organizer"), self.SOCIETY)
        if org:
            out["organiser_name"] = org

        # Location. venue_name comes ONLY from the API venue record (never prose);
        # city falls back to the address line, then to the per-site text hook.
        venue = (shell.get("venue_name") or "").strip() or None
        city, country = shell.get("city"), shell.get("country")
        if not city and shell.get("address"):
            parts = [p.strip() for p in shell["address"].split(",") if p.strip()]
            if len(parts) >= 2:
                city = re.sub(r"^\d[\d\- ]*\s*", "", parts[-2] if len(parts) > 2 else parts[-1]) or None
        if not (venue and city):
            hit = self.location_from_text(text, shell)
            if hit:
                prose_venue, hit_city, hit_country = hit
                # A prose venue is accepted only when the site hook found an
                # explicit "Venue:" label, and only after boundary-trimming.
                venue = venue or clean_prose_venue(prose_venue)
                if not city:
                    city, country = hit_city, hit_country
        if city and "," in city:
            city = city.split(",")[0].strip()
        if venue and venue.lower() in ("online", "virtual", "webinar"):
            venue = None
        venue = clip_venue(venue)
        probe = f"{title} {' '.join(cats)} {text[:300]}".lower()
        is_online_word = bool(re.search(
            r"\b(webinar|webcast|zoom|livestream|live[- ]stream|"
            r"virtual (?:event|meeting|conference|congress|course|workshop|session)s?|"
            r"online (?:event|meeting|conference|congress|course|workshop|session|only|webinar)s?)\b", probe))
        virtual_flag = bool(shell.get("is_virtual")) or bool(shell.get("virtual_url"))
        physical = bool(venue or city)
        if physical:
            out["event_format"] = "hybrid" if (virtual_flag or re.search(r"\bhybrid\b", probe)) else "in_person"
            if venue:
                out["venue_name"] = venue
            if city:
                out["city"] = city
            region = country or shell.get("province")
            if region:
                out["region"] = region
        elif virtual_flag or is_online_word:
            out["event_format"] = "online"
        elif shell.get("is_virtual") is False:
            # Tribe's own flag says "not virtual" and there are no online cues
            out["event_format"] = "in_person"
        else:
            # No venue record, no virtual flag, no explicit online cue. Fall
            # back to the page text: a named institution / "in person" /
            # hands-on wording means in person (e.g. BAETS masterclasses whose
            # Tribe venue is blank but whose body names the host college).
            fmt = infer_format_from_text(f"{title} {' '.join(cats)} {' '.join(lines)}")
            if fmt:
                out["event_format"] = fmt

        # Fees: text first (richer), then Tribe's structured cost
        tiers = parse_fee_lines(lines, default_currency=self.DEFAULT_CURRENCY)
        if not tiers:
            tiers = tiers_from_cost_details({"cost": shell.get("cost_raw"), "cost_details": shell.get("cost_details")},
                                            self.DEFAULT_CURRENCY)
        if tiers:
            out["pricing_tiers"] = tiers

        # Description (deterministic) + specialty (title rule → society default)
        desc = pick_description(lines, title)
        if desc:
            out["description"] = desc
        if self.PREFER_DEFAULT_SPECIALTY and self.DEFAULT_SPECIALTY:
            out["specialty"] = self.DEFAULT_SPECIALTY
        else:
            out["specialty"] = classify_specialty(title) or self.DEFAULT_SPECIALTY
        return out
