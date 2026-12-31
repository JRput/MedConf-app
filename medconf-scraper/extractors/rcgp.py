# extractors/rcgp.py
"""
Royal College of General Practitioners — detail-page extractor.

RCGP listing cards link to TWO different detail-page domains:

  1. engage.rcgp.org.uk/event/<id>  (most events)
       - Salesforce-rendered booking widget
       - Body is THIN (~3-7K chars) — title + sessions + speakers + 2 prices
       - Pricing as inline <p><span>Member rate: £99</span></p>
       - No CPD info on detail page
       - No description, no venue/format info — these come from the listing

  2. www.rcgpac.org.uk  (Annual Conference flagship — once a year)
       - Standalone marketing site, completely different markup
       - <strong>Location</strong><p>SEC Glasgow</p> pattern
       - <strong>Conference and Exhibition dates</strong><p>29-30 October 2026</p>
       - Pricing hidden behind a "Ticket options" button (skipped — would need click-flow)

Because RCGP detail pages are thin, the listing card's `description_hint` and
`location_hint` are MORE valuable than the detail page for descriptive fields.
The detail page primarily contributes pricing.
"""

import json
import re
from typing import Dict, Any, Optional, Callable, List
from playwright.sync_api import Page

from .base import BaseExtractor
from .specialty_classifier import classify_specialty
from .abstract_classifier import extract_abstract_info
from logger import logger


# Heuristic keyword sets
ONLINE_TITLE_KEYS = ("online", "webinar", "virtual", "remote")
IN_PERSON_TITLE_KEYS = ()  # rare to see explicit; default by venue presence


# --------------------------------------------------------------------------- #
# Free-text fee lines (engage events whose fees sit in the organiser's own
# description, e.g. "£495 - Members / £595 - Non-members").
#
# There is no structured price field behind the Salesforce booking app: the
# ui-api Event__c record carries only the same rich-text Detail__c that the
# rendered page shows, so we parse the rendered text the extractor already has.
# --------------------------------------------------------------------------- #
_FEE_TOKEN_RE = re.compile(
    r"(?P<amt>£\s*(?P<num>\d[\d,]*(?:\.\d{1,2})?)|\bFREE\b(?:\s+of\s+charge)?)"
    r"|(?P<lab>\bNon[- ]?(?:RCGP\s+)?members?(?:\s*(?:/|,|&|and)\s*guests?)?\b"
    r"|\b(?:RCGP\s+)?members?\b|\btrainees?\b|\bstudents?\b|\bguests?\b"
    r"|\ball\s+tickets\b|\bstandard\b)",
    re.I,
)
# Text allowed between a price and its label (either order). Anything else
# between them means the two are not a pair ("members ODE REWIND: free").
_FEE_GAP_RE = re.compile(
    r"^[\s:\-–—/|,.()*]*(?:(?:for|per|rate|price|ticket|tickets|fee|only|is|to)[\s:\-–—/|,.()*]*)?$",
    re.I,
)
_FEE_SKIP_RE = re.compile(r"deposit|refund", re.I)
# "Early bird trainee one-day ticket: £159" (one ticket per line)
_TICKET_LINE_RE = re.compile(
    r"^\W*(?P<eb>early[- ]bird\s+)?(?P<cat>trainee\s+|student\s+)?"
    r"(?P<days>one|two|three|1|2|3)[- ]day\s+ticket\s*:?\s*£\s*(?P<num>\d[\d,]*(?:\.\d{1,2})?)",
    re.I,
)
# "Non-members will be charged £24", "delegates will be charged £175 to attend"
_CHARGED_RE = re.compile(
    r"\b(?P<lab>non[- ]members?|members?|delegates?|attendees?)\s+(?:will\s+be|are|is)\s+charged\s+"
    r"£\s*(?P<num>\d[\d,]*(?:\.\d{1,2})?)",
    re.I,
)
_EB_UNTIL_RE = re.compile(
    r"early[- ]bird[^\n]{0,60}?\buntil\s+(?:\w+day\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)(?:\s+(\d{4}))?",
    re.I,
)
_DAYWORD = {"one": "One", "1": "One", "two": "Two", "2": "Two", "three": "Three", "3": "Three"}


def _early_bird_deadline(text: str, start_iso: Optional[str]) -> Optional[str]:
    """ISO date from 'Early bird discount until Thursday 3 December' (year inferred
    from the event start: the latest such date not after the start)."""
    m = _EB_UNTIL_RE.search(text or "")
    if not m:
        return None
    mon = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,"jul":7,"aug":8,
           "sep":9,"oct":10,"nov":11,"dec":12}.get(m.group(2).lower()[:3])
    if not mon:
        return None
    from datetime import date
    try:
        if m.group(3):
            return date(int(m.group(3)), mon, int(m.group(1))).isoformat()
        if not start_iso:
            return None
        sy = int(start_iso[:4])
        d = date(sy, mon, int(m.group(1)))
        if d.isoformat() > start_iso:
            d = date(sy - 1, mon, int(m.group(1)))
        return d.isoformat()
    except ValueError:
        return None


def _canon_fee_label(raw: str) -> str:
    r = re.sub(r"[^a-z]", "", raw.lower())
    if r.startswith("nonmember") or r.startswith("nonrcgpmember"):
        return "Non-Member"
    if "member" in r:
        return "Member"
    if r.startswith("trainee"):
        return "Trainee"
    if r.startswith("student"):
        return "Student"
    if r.startswith("guest"):
        return "Guest"
    if r in ("standard", "alltickets"):
        return "Standard"
    return raw.strip().title()


def parse_rcgp_fee_text(text: str, start_iso: Optional[str] = None) -> List[Dict[str, Any]]:
    """Parse fee lines from rendered engage page text. Returns GBP tiers.

    Handles price-first ("£495 - Members / £595 - Non-members",
    "FREE - Member / £18 Non-member", "£40.00 - All tickets") and
    label-first ("Non RCGP Members and Guests £25.00", "RCGP Members: FREE")
    lines. Orientation is decided per line by its first token. Lines that
    mention a deposit/refund are skipped (a refundable deposit is not a fee).
    A FREE tier is kept only when the event also has a priced tier, so wholly
    free events are left to the free-event handling elsewhere.
    """
    tiers: List[Dict[str, Any]] = []
    seen = set()
    eb_deadline = _early_bird_deadline(text, start_iso)

    def add(label: str, price: float, early: bool = False) -> None:
        if (label, price) in seen:
            return
        seen.add((label, price))
        tiers.append({
            "tier_label": label,
            "price_gbp": price,
            "currency": "GBP",
            "is_early_bird": early,
            "early_bird_deadline": eb_deadline if early else None,
        })

    for line in (text or "").splitlines():
        if len(line) > 400 or _FEE_SKIP_RE.search(line):
            continue
        tm = _TICKET_LINE_RE.match(line)
        if tm:
            cat = "Trainee" if tm.group("cat") else "Standard"
            early = bool(tm.group("eb"))
            label = f"{_DAYWORD[tm.group('days').lower()]}-day ticket · {cat}"
            if early:
                label += " · Early Bird"
            add(label, float(tm.group("num").replace(",", "")), early)
            continue
        cm = _CHARGED_RE.search(line)
        if cm:
            add(_canon_fee_label(cm.group("lab")) if "member" in cm.group("lab").lower() else "Standard",
                float(cm.group("num").replace(",", "")))
            continue
        toks = [(m, "amt" if m.group("amt") else "lab") for m in _FEE_TOKEN_RE.finditer(line)]
        if len(toks) < 2:
            continue
        price_first = toks[0][1] == "amt"
        for (a, ka), (b, kb) in zip(toks, toks[1:]):
            if (ka, kb) != (("amt", "lab") if price_first else ("lab", "amt")):
                continue
            if not _FEE_GAP_RE.match(line[a.end():b.start()]):
                continue
            amt_m, lab_m = (a, b) if price_first else (b, a)
            price = float(amt_m.group("num").replace(",", "")) if amt_m.group("num") else 0.0
            label = _canon_fee_label(lab_m.group("lab"))
            add(label, price)
    if not any(t["price_gbp"] > 0 for t in tiers):
        return []
    return tiers


class RCGPExtractor(BaseExtractor):

    SOURCE_TYPE = "listing"
    SPECIALTY_V2 = True

    # Owner decision 2026-12-31: invitation-only courses (closed to the public) are not listed. The south-west AKT
    # SPEX course (conference 4300) says "Attendance is by invitation only" on its page; its card title is matched
    # too because the card itself may not carry that sentence.
    _INVITE_ONLY_RE = re.compile(r"\b(?:attendance|places?|registration)\s+(?:is|are)\s+by\s+invitation\s+only\b", re.I)
    # "... test event" is RCGP trying out its booking system (3076 "Genetic Haemochromatosis test event", page empty).
    _OWNER_HIDDEN_TITLES = re.compile(r"\bsouth[- ]west\b.*\bAKT\s+SPEX\b|\btest\s+event\s*$", re.I)

    def keep_shell(self, shell: Dict[str, Any]) -> bool:
        title = str(shell.get("title") or "")
        hint = str(shell.get("description_hint") or "")
        return not (self._OWNER_HIDDEN_TITLES.search(title) or self._INVITE_ONLY_RE.search(f"{title} {hint}"))

    def extract_detail(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        url = page.url
        if "rcgpac.org.uk" in url:
            return self._extract_rcgpac(page, shell, llm_call)
        return self._extract_engage(page, shell, llm_call)

    # ================================================================== #
    # Path A — engage.rcgp.org.uk (most RCGP events)
    # ================================================================== #
    def _extract_engage(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        result: Dict[str, Any] = {}

        # 1. Pricing — inline <span>Member rate: £99</span> patterns
        result["pricing_tiers"] = self._extract_engage_pricing(page, shell.get("start_date"))

        # 2. Format & venue inferred from title + listing hints
        result.update(self._infer_format_from_listing(shell))

        # 2b. RCGP's engage portal now exposes a "Primary venue" label on the
        # detail page (e.g. "Ardoe House Hotel, Aberdeen" or "Portishead Marina,
        # Portishead, Bristol, GB"). When that's present and the listing hint
        # didn't already say "online", prefer the detail-page venue — it's more
        # specific (gives us venue_name as well as city/region).
        detail_venue = self._extract_primary_venue(page)
        if detail_venue and result.get("event_format") != "online":
            # Only overwrite fields the detail page actually populated
            for k, v in detail_venue.items():
                if v is not None:
                    result[k] = v

        # 2c. Nothing above says where it runs: a stand-alone delivery line in the event overview ("Online via
        # Zoom", flag 2026-12-18 event 4241: empty Primary venue, format stored NULL)
        if not result.get("event_format") and self._overview_says_online(page):
            result.update({"event_format": "online", "venue_name": None, "city": None, "region": None})

        # 3. CPD: detail page rarely has it — listing card text might mention "CPD"
        result["cpd_accredited"] = self._infer_cpd_from_shell(shell)
        result["cpd_points"] = None  # Detail page doesn't carry numeric CPD

        # 4. End date for multi-day events: try regex on title or shell description
        end_date = self._extract_end_date_from_shell_or_page(shell, page)
        if end_date:
            result["end_date"] = end_date

        # 5. Abstract / poster submission info (deterministic — no LLM)
        # For RCGP engage pages the detail body is thin, so we ALSO scan the
        # listing-card description_hint where calls for abstracts sometimes appear.
        combined_text = ((shell.get("description_hint") or "") + " " +
                          page.evaluate("() => document.body.textContent || ''"))
        is_open, deadline = extract_abstract_info(combined_text)
        result["abstract_open"] = is_open
        result["abstract_deadline"] = deadline.isoformat() if deadline else None

        # 6. Description: prefer listing description_hint (much richer than thin
        # engage detail page), fall back to LLM
        soft = self._extract_soft_fields_engage(page, shell, llm_call)
        result.update(soft)

        return result

    def _extract_engage_pricing(self, page: Page, start_iso: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Pricing on engage pages is rendered as <p><span>Member rate: £99</span></p>
        across two patterns:
          "Members - £525" / "Non-member - £625"
          "Member rate: £99" / "Non member rate: £149"
        Sometimes more tiers (Trainee, Group) appear too.
        """
        try:
            # innerText keeps each <p> on its own line. On textContent the lines fuse, and a label at the END of
            # one line paired with the price at the START of the next: "Free* to RCGP members" + "£20 to
            # Non-members" became "members£20" = 'Member £20' (flag 2026-12-18, event 4241: members are free,
            # £20 is the non-member price). Each line is matched on its own.
            text = page.evaluate("() => document.body.innerText || document.body.textContent || ''")
        except Exception as e:
            logger.warning(f"RCGP engage pricing extraction failed: {e}")
            return []

        # Capture all "<label> [-:] £<amount>" pairs.
        # Engage page DOM concatenates adjacent <p> textContent without whitespace
        # ("Members - £525Non-member - £625"), so we cannot rely on a leading \b.
        # The alternation order (Non-member tried after Members?) means we must
        # also use a leading lookbehind that allows digits/letters/start-of-string
        # but PREFERS the longer "Non-member" alternative when present.
        # The trailing \b plus the ":/-/£" suffix is enough to avoid false positives.
        pattern = re.compile(
            r"(Non[- ]?members?|Members?|Trainees?|Students?|Group|Standard)\b"
            r"(?:\s+rate)?\s*[-:]?\s*£\s*([0-9]+(?:\.[0-9]+)?)",
            re.I,
        )

        seen = set()
        tiers: List[Dict[str, Any]] = []
        for m in (m for line in text.splitlines() for m in pattern.finditer(line)):
            raw_label = m.group(1).strip()
            price = float(m.group(2))
            # Normalise label
            label = self._normalise_tier_label(raw_label)
            key = (label, price)
            if key in seen:
                continue
            seen.add(key)
            tiers.append({
                "tier_label": label,
                "price_gbp": price, "currency": "GBP",
                "is_early_bird": False,
                "early_bird_deadline": None,
            })
        if tiers:
            return tiers

        # Nothing in the "Member rate: £99" form: the organiser may have typed
        # the fees as free text in the description ("£495 - Members / £595 -
        # Non-members"). Parse the rendered, line-structured text instead.
        return parse_rcgp_fee_text(text, start_iso)

    _ONLINE_LINE_RE = re.compile(
        r"^\s*(?:(?:online|virtual(?:ly)?|live)\s+)?(?:via|on|using|over)\s+(?:zoom|(?:microsoft\s+|ms\s+)?teams)\s*\.?\s*$"
        r"|^\s*(?:online|virtual)\s+(?:event|session|webinar|meeting)?\s*(?:via|on)?\s*(?:zoom|(?:microsoft\s+|ms\s+)?teams)?\s*\.?\s*$",
        re.I)

    def _overview_says_online(self, page: Page) -> bool:
        """A whole line of the page that only says how it is delivered online ("Online via Zoom", "Via Teams",
        "Online event"). A sentence that merely mentions Zoom does not count."""
        try:
            text = page.evaluate("() => document.body.innerText || ''") or ""
        except Exception:
            return False
        return any(self._ONLINE_LINE_RE.match(line) for line in text.splitlines() if line.strip())

    @staticmethod
    def _normalise_tier_label(raw: str) -> str:
        """Map varied source labels to a small canonical set."""
        r = raw.lower().replace(" ", "").replace("-", "")
        if r.startswith("nonmember"):
            return "Non-Member"
        if r.startswith("member"):
            return "Member"
        if r.startswith("trainee"):
            return "Trainee"
        if r.startswith("student"):
            return "Student"
        if r == "group":
            return "Group"
        if r == "standard":
            return "Standard"
        return raw.title()

    def _infer_format_from_listing(self, shell: Dict[str, Any]) -> Dict[str, Any]:
        """
        RCGP listings expose location hints — "Online" for webinars, a city
        name (Middlesbrough / Manchester / etc.) for in-person events.

        Where the listing card doesn't make format explicit (many RCGP webinars
        don't), fall through to keyword inference on title + description_hint.
        """
        hint = (shell.get("location_hint") or "").strip()
        title_lower = (shell.get("title") or "").lower()
        desc_lower = (shell.get("description_hint") or "").lower()

        # Strong online signals
        if hint.lower() == "online" or any(k in title_lower for k in ONLINE_TITLE_KEYS):
            return {"event_format": "online", "venue_name": None, "city": None, "region": None}
        # Inference from listing description
        for kw in ("online webinar", "live webinar", "online event", "online course",
                  "via zoom", "via teams", "virtual event"):
            if kw in desc_lower:
                return {"event_format": "online", "venue_name": None, "city": None, "region": None}
        # Standalone "webinar" / "online" in description (less strong but usable)
        if "webinar" in desc_lower or " online " in f" {desc_lower} ":
            return {"event_format": "online", "venue_name": None, "city": None, "region": None}

        # In-person hints
        if hint:
            return {
                "event_format": "in_person",
                "venue_name": None,         # detail page doesn't reliably state venue
                "city": hint,
                "region": self._infer_uk_region(hint),
            }
        return {"event_format": None}

    @staticmethod
    def _infer_uk_region(city: str) -> Optional[str]:
        c = (city or "").lower()
        regions = RCGPExtractor._UK_REGIONS
        for key, val in regions.items():
            if key in c:
                return val
        return None

    _UK_REGIONS: Dict[str, str] = {
        "london": "London",
        "manchester": "North West England", "liverpool": "North West England",
        "warrington": "North West England", "preston": "North West England",
        "leeds": "Yorkshire and the Humber", "sheffield": "Yorkshire and the Humber",
        "york": "Yorkshire and the Humber", "doncaster": "Yorkshire and the Humber",
        "hull": "Yorkshire and the Humber",
        "newcastle": "North East England", "middlesbrough": "North East England",
        "sunderland": "North East England", "durham": "North East England",
        "birmingham": "West Midlands", "coventry": "West Midlands",
        "wolverhampton": "West Midlands", "stoke": "West Midlands",
        "bristol": "South West England", "exeter": "South West England",
        "plymouth": "South West England", "bath": "South West England",
        "portishead": "South West England",
        "cardiff": "Wales", "swansea": "Wales", "newport": "Wales",
        "edinburgh": "Scotland", "glasgow": "Scotland", "aberdeen": "Scotland",
        "dundee": "Scotland", "inverness": "Scotland", "stirling": "Scotland",
        "belfast": "Northern Ireland",
        "cambridge": "East of England", "norwich": "East of England",
        "ipswich": "East of England", "luton": "East of England",
        "oxford": "South East England", "brighton": "South East England",
        "reading": "South East England", "southampton": "South East England",
        "portsmouth": "South East England", "reigate": "South East England",
        "leicester": "East Midlands", "nottingham": "East Midlands",
        "derby": "East Midlands", "northampton": "East Midlands",
    }

    # ------------------------------------------------------------------ #
    # Primary venue extraction — engage.rcgp.org.uk detail pages
    # ------------------------------------------------------------------ #
    UK_POSTCODE_RE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$", re.I)
    _POSTCODE_ANY_RE = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b", re.I)
    _COUNTRY_TOKENS = {"gb", "uk", "united kingdom", "england", "scotland", "wales", "northern ireland"}

    def _extract_primary_venue(self, page: Page) -> Optional[Dict[str, Any]]:
        """
        Find the "Primary venue" label on engage.rcgp.org.uk and read its
        value. The value is the next sibling element's text. Examples:
          "Ardoe House Hotel, Aberdeen"
          "Portishead Marina, Portishead, Bristol, GB"
          "Online"  (some webinar pages — handle just in case)
        Returns {event_format, venue_name, city, region} or None when no
        Primary venue is present.
        """
        try:
            value = page.evaluate(r"""() => {
                // RCGP engage's Lightning portal renders the venue block as
                // "Primary venue" / <venue name> / <address line> in separate
                // elements. textContent glues them together ("ZoomZoom",
                // "...VenueNew Road"), so read innerText, which keeps the line
                // breaks. Smallest element whose text starts with the label.
                let best = null;
                for (const el of document.querySelectorAll('*')) {
                    const t = (el.textContent || '').trim();
                    if (!/^primary\s*venue/i.test(t)) continue;
                    if (t.length < 15 || t.length > 250) continue;
                    if (!best || t.length < best.t.length) best = {t, el};
                }
                if (!best) return null;
                return best.el.innerText || best.t;
            }""")
        except Exception as e:
            logger.warning(f"RCGP primary-venue probe failed: {e}")
            return None

        return self._parse_primary_venue(value)

    _STREET_WORD_RE = re.compile(
        r"\b(?:road|rd|street|st|lane|ln|avenue|ave|way|close|drive|place|square|court|gardens|"
        r"crescent|terrace|row|hill|park|walk|grove)\b", re.I)
    _STREET_RE = re.compile(
        r"^(?:.*?\b(?i:road|rd|street|st|lane|ln|avenue|ave|way|close|drive|place|square|court|"
        r"gardens|crescent|terrace|row|hill|park|walk|grove)\b\.?)\s+(?P<town>[A-Z][A-Za-z'\u2019.-]+(?:\s+[A-Z][A-Za-z'\u2019.-]+){0,2})$"
    )

    _DELIVERY_LINE_RE = re.compile(
        r"^(?:(?:online|virtual|zoom|webinar|livestream|live stream|microsoft teams|ms teams|teams|"
        r"online event|virtual event|online webinar|online course|online session|zoom meeting|teams meeting)[\s.!]*"
        r"|(?:online|delivered online|virtual)\s*:.*|delivered online\b.*)$", re.I)
    _HYBRID_LINE_RE = re.compile(r"\b(?:also|and)\s+(?:streamed|live[- ]?streamed|broadcast|available|offered)\s+(?:live\s+)?online\b|\bhybrid\b", re.I)

    def _parse_primary_venue(self, value: Optional[str]) -> Optional[Dict[str, Any]]:
        """Turn the innerText of the Primary-venue block into venue/city.

        Block shape: "Primary venue", then the venue name, then an address
        line (the name again for online rooms, "New Road East Malling, GB" for
        a real hall). A city is only taken from the address line, never from
        other page text (LESSON #93).
        """
        if not value:
            return None
        lines = [ln.strip() for ln in re.split(r"[\r\n]+", value) if ln.strip()]
        if lines and re.match(r"^primary\s*venue\s*:?$", lines[0], re.I):
            lines = lines[1:]
        elif lines:
            lines[0] = re.sub(r"^primary\s*venue\s*:?\s*", "", lines[0], flags=re.I).strip()
            lines = [ln for ln in lines if ln]
        # drop repeated lines ("Zoom" / "Zoom")
        seen, uniq = set(), []
        for ln in lines:
            if ln.lower() not in seen:
                seen.add(ln.lower())
                uniq.append(ln)
        lines = uniq
        if not lines:
            return None

        # Delivery markers: a line that IS "Online" / "Zoom" / "Microsoft Teams" / "Virtual" / "Online event" or
        # starts "Online:" / "Delivered online". A venue-shaped line that merely contains the word ("Teams Valley
        # Conference Centre", "Virtual Reality Suite, Bristol") is a venue. "Also streamed online" marks a hybrid.
        if any(self._DELIVERY_LINE_RE.match(ln) for ln in lines):
            return {"event_format": "online", "venue_name": None, "city": None, "region": None}
        hybrid = any(self._HYBRID_LINE_RE.search(ln) for ln in lines)
        if hybrid:
            lines = [ln for ln in lines if not self._HYBRID_LINE_RE.search(ln)]
            if not lines:
                return None

        def _clean_parts(text: str):
            return [
                p.strip() for p in text.split(",")
                if p.strip() and p.strip().lower() not in self._COUNTRY_TOKENS
                and not self.UK_POSTCODE_RE.match(p.strip())
            ]

        # The college's own name with no address at all is what RCGP's portal prints when a course has no other venue:
        # it is the organiser, not a place (south-west AKT course 4300, 2026-12-31). With its postcode (NW1 2FB, the
        # Euston Square building) it is a venue; the town is not printed, so no city is stored.
        first = _clean_parts(lines[0])
        if (first and len(_clean_parts(", ".join(lines))) == 1 and not re.search(self._POSTCODE_ANY_RE, " ".join(lines))
                and re.fullmatch(r"(?:the\s+)?royal college of general practitioners(?:\s*\(rcgp\))?", first[0], re.I)):
            return {"event_format": "hybrid" if hybrid else "in_person",
                    "venue_name": None, "city": None, "region": None}

        if len(lines) == 1:
            cleaned = _clean_parts(lines[0])
            if not cleaned:
                return None
            venue_name = cleaned[0][:200]
            # Heuristic: first part = venue; last part = city (postal town).
            city = cleaned[-1][:80] if len(cleaned) >= 2 else None
        else:
            venue_name = lines[0][:200]
            addr = _clean_parts(", ".join(lines[1:]))
            city = None
            if addr:
                if len(addr) >= 2:
                    city = addr[-1][:80]
                else:
                    m = self._STREET_RE.match(addr[0])
                    # "Park Lane" is a street, not "Lane" in "Park"; a town never holds a street word
                    if m and not re.search(self._STREET_WORD_RE, m.group("town")):
                        city = m.group("town")[:80]
        region = self._infer_uk_region(city) if city else None
        return {
            "event_format": "hybrid" if hybrid else "in_person",
            "venue_name": venue_name,
            "city": city,
            "region": region,
        }

    @staticmethod
    def _infer_cpd_from_shell(shell: Dict[str, Any]) -> bool:
        """RCGP detail pages don't show CPD — check listing description for it."""
        for src in (shell.get("description_hint"), shell.get("title")):
            if not src:
                continue
            if re.search(r"\bCPD[- ]accredited|CPD[- ]approved|\d+\s*CPD\s*point", src, re.I):
                return True
        # Best signal: course types (Minor Surgery / Diabetes / etc.) ARE CPD-eligible.
        # We default false to be honest — the dashboard can show "CPD: unspecified" rather than fabricate.
        return False

    _EVENT_END_RE = re.compile(
        r"Event\s+end\s*:\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", re.I,
    )
    _MONTHS = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,
               "jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12}

    @classmethod
    def _parse_event_end(cls, text: str) -> Optional[str]:
        """Parse the engage page's 'Event end: 30 October 2026, 17:30 (GMT)' field."""
        m = cls._EVENT_END_RE.search(text or "")
        if not m:
            return None
        mon = cls._MONTHS.get(m.group(2).lower()[:3])
        if not mon:
            return None
        try:
            from datetime import date
            return date(int(m.group(3)), mon, int(m.group(1))).isoformat()
        except ValueError:
            return None

    def _extract_end_date_from_shell_or_page(
        self, shell: Dict[str, Any], page: Page,
    ) -> Optional[str]:
        """
        Engage detail pages carry an explicit 'Event end:' field — prefer it.
        Fall back to the "N-day" title heuristic only when the field is absent.
        """
        start_iso = shell.get("start_date")
        try:
            text = page.evaluate("() => document.body.innerText || document.body.textContent || ''")
        except Exception:
            text = ""
        explicit = self._parse_event_end(text)
        if explicit and (not start_iso or explicit >= start_iso):
            return explicit

        title = shell.get("title") or ""
        # "3-day", "Two-day" hints
        m = re.search(r"\b(\d+)[- ]day\b", title, re.I)
        if m and start_iso:
            n_days = int(m.group(1))
            if 2 <= n_days <= 14:
                from datetime import datetime, timedelta
                try:
                    start = datetime.strptime(start_iso, "%Y-%m-%d")
                    return (start + timedelta(days=n_days - 1)).strftime("%Y-%m-%d")
                except ValueError:
                    return None
        return None

    def _extract_soft_fields_engage(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        """
        For engage pages, prefer the listing description_hint (richer than the
        thin detail page). Use LLM only to compress it and to classify specialty.
        """
        # Prefer listing description; fall back to detail page text
        text_for_llm = (shell.get("description_hint") or "").strip()
        if not text_for_llm:
            text_for_llm = page.evaluate("""() => {
                const main = document.querySelector('main, article, [role="main"]') || document.body;
                const clone = main.cloneNode(true);
                clone.querySelectorAll('nav, footer, script, style, noscript, header').forEach(n => n.remove());
                return clone.textContent.replace(/\\s+/g, ' ').trim();
            }""")[:3000]

        prompt = f"""You are summarising an RCGP medical event from its listing description.

EVENT TITLE: {shell.get('title')}

LISTING DESCRIPTION:
{text_for_llm}

Respond with valid JSON only, no markdown, no extra text:
{{
  "description": "concise 30-50 word summary built only from the description above" or null,
  "specialty": "clinical/topic area (e.g. General Practice, Minor Surgery, Exam Preparation, Dermatology)" or null
}}"""
        raw = llm_call(prompt)
        parsed = self._parse_soft_json(raw) if raw else {}

        # Heuristic fallback for specialty — runs even when the LLM call fails
        # (common when cloud workers hit NVIDIA rate limits). Title + listing
        # description usually contain enough signal to classify deterministically.
        if not parsed.get("specialty"):
            heuristic = self.classify_specialty_for_source(shell.get("title"), text_for_llm)
            if heuristic:
                parsed["specialty"] = heuristic

        return parsed

    # ================================================================== #
    # Path B — rcgpac.org.uk (Annual Conference)
    #
    # This is a small standalone website rather than a single page. Info is
    # split across /tickets, /programme, /programme/poster-abstract-submissions,
    # /overview/why-attend, etc. We use browser.fetch_multi_page_text() to walk
    # the relevant sub-pages and concatenate them, then apply our classifiers
    # to the combined text.
    # ================================================================== #
    def _extract_rcgpac(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        result: Dict[str, Any] = {}

        # 1. Multi-page crawl — walk the rcgpac.org.uk subsite
        # We use page.url here so logging / debug paths can see which start URL
        # triggered the crawl.
        from browser import BrowserController  # local import to avoid circular
        # The Page object's parent browser controller does the crawling. We
        # access it via a small trick — the AgentLoop owns the BrowserController
        # but the extractor only gets the Page. We grab the BrowserController
        # via a passthrough on the page's context. Simpler: just re-import and
        # use the page directly with our own multi-page logic.
        # In practice, the agent passes us page; we need to call
        # fetch_multi_page_text. Easiest is to construct a thin wrapper around
        # the same page. But since the agent's browser owns the page and we
        # already have it, let's just inline the walk here.
        all_text = self._collect_rcgpac_text(page, max_pages=8)
        text = "\n\n".join(all_text.values())

        # 2. Sidebar metadata still works on the homepage (the <strong>Location</strong>
        # pattern). We try the homepage first; if it lacks data, we'll have a
        # broader fallback via the combined text.
        meta = self._extract_rcgpac_metadata(page)
        result.update(meta)

        # 3. If metadata didn't catch a date range, try a regex on combined text
        if not result.get("start_date") or not result.get("end_date"):
            date_range = self._parse_date_range_from_text(text)
            if date_range:
                start_iso, end_iso = date_range
                # Don't overwrite an existing start_date with weaker data
                if start_iso and not result.get("start_date"):
                    result["start_date"] = start_iso
                if end_iso and not result.get("end_date"):
                    result["end_date"] = end_iso

        # 4. Pricing — parse from the combined text (/tickets sub-page typically
        # has Members/Non-members lines in £-amount format)
        result["pricing_tiers"] = self._parse_rcgpac_pricing(text)

        # 5. CPD — combined text has more chance of mentioning CPD credits
        if re.search(r"\b(\d+)\s*CPD\s*(?:point|credit)s?\b", text, re.I) \
                or re.search(r"\bCPD\s+(?:credit|accredit|approved)", text, re.I):
            result["cpd_accredited"] = True
            cpd_match = re.search(r"\b(\d+)\s*CPD\s*(?:point|credit)s?\b", text, re.I)
            if cpd_match:
                result["cpd_points"] = int(cpd_match.group(1))
        else:
            result["cpd_accredited"] = False
            result["cpd_points"] = None

        # 6. Abstract / poster submission info from combined text — much more
        # likely to find the deadline on /programme/poster-abstract-submissions
        is_open, deadline = extract_abstract_info(text)
        result["abstract_open"] = is_open
        result["abstract_deadline"] = deadline.isoformat() if deadline else None

        # 7. Description + specialty — LLM gets richer context now
        soft = self._extract_soft_fields_rcgpac_multi(text, shell, llm_call)
        result.update(soft)

        return result

    def _collect_rcgpac_text(self, page: Page, max_pages: int = 8) -> Dict[str, str]:
        """Walk same-domain sub-pages of the current rcgpac.org.uk page."""
        # The BrowserController owns navigation; reach it via the page's owning
        # browser if available — but the AgentLoop wires us with the page, not
        # the controller. Simpler approach: drive navigation directly on the page.
        try:
            start_url = page.url
            pages: Dict[str, str] = {}
            pages[start_url] = page.evaluate("() => document.body.textContent || ''") or ""

            # Discover candidate sub-pages on the homepage
            candidates = page.evaluate(
                """({allowlist, blocklist}) => {
                    const out = [];
                    const seen = new Set();
                    const start = new URL(document.location.href);
                    const startPath = start.origin + start.pathname;
                    document.querySelectorAll('a[href]').forEach(a => {
                        try {
                            const u = new URL(a.href);
                            if (u.hostname !== start.hostname) return;
                            const clean = u.origin + u.pathname;
                            if (clean === startPath) return;
                            if (seen.has(clean)) return;
                            const path = u.pathname.toLowerCase();
                            if (blocklist.some(kw => path.includes(kw))) return;
                            if (allowlist.some(kw => path.includes(kw))) {
                                seen.add(clean);
                                out.push(clean);
                            }
                        } catch (e) {}
                    });
                    return out;
                }""",
                {
                    "allowlist": ["programme", "ticket", "venue", "location", "abstract",
                                  "poster", "overview", "speakers", "registration",
                                  "register", "whats-on", "faqs", "agenda", "schedule",
                                  "about", "info", "highlights"],
                    "blocklist": ["cookie", "privacy", "terms", "accessibility",
                                  "sustainability", "sponsor", "exhibit", "phishing",
                                  "contact", "press", "media", "policy", "covid",
                                  "social-and-networking"],
                },
            ) or []

            budget = max_pages - 1
            for url in candidates[:budget]:
                try:
                    page.goto(url, wait_until="load", timeout=15000)
                    page.wait_for_timeout(1500)
                    txt = page.evaluate("() => document.body.textContent || ''") or ""
                    if txt.strip():
                        pages[url] = txt
                except Exception as e:
                    logger.warning(f"  rcgpac sub-page nav failed for {url}: {e}")
                    continue

            # Return to start URL
            try:
                page.goto(start_url, wait_until="load", timeout=15000)
                page.wait_for_timeout(1000)
            except Exception:
                pass

            return pages
        except Exception as e:
            logger.warning(f"  _collect_rcgpac_text failed: {e}")
            try:
                return {page.url: page.evaluate("() => document.body.textContent || ''") or ""}
            except Exception:
                return {}

    @staticmethod
    def _parse_rcgpac_pricing(text: str) -> List[Dict[str, Any]]:
        """
        Parse ticket-style pricing lines from rcgpac.org.uk's tickets page.
        Common patterns:
          'Member £495'
          'Member rate: £495'
          'Members - £525'
          'Non-member £575'
          'Early bird £395'
          'Trainee £200'
        """
        if not text:
            return []
        # Reuse the engage-style regex but slightly more permissive (some sites use 'Early bird')
        pattern = re.compile(
            r"(Non[- ]?members?|Members?|Early\s+bird|Standard|Trainees?|Students?|Group)\b"
            r"(?:\s+rate)?\s*[-:]?\s*£\s*([0-9]+(?:\.[0-9]+)?)",
            re.I,
        )
        seen = set()
        tiers: List[Dict[str, Any]] = []
        for m in (m for line in text.splitlines() for m in pattern.finditer(line)):
            raw_label = m.group(1).strip()
            price = float(m.group(2))
            label = RCGPExtractor._normalise_tier_label(raw_label)
            key = (label, price)
            if key in seen:
                continue
            seen.add(key)
            tiers.append({
                "tier_label": label,
                "price_gbp": price, "currency": "GBP",
                "is_early_bird": "early" in raw_label.lower(),
                "early_bird_deadline": None,
            })
        return tiers

    @staticmethod
    def _parse_date_range_from_text(text: str) -> Optional[tuple[Optional[str], Optional[str]]]:
        """Find '29-30 October 2026' or '5-6 March 2026' style date ranges."""
        if not text:
            return None
        # "DD-DD Month YYYY" or "DD – DD Month YYYY"
        # Note: no leading \b — textContent can concatenate adjacent elements with
        # no whitespace ("dates29-30 October 2026"), and \b between letter↔digit
        # word chars would never match in that case.
        m = re.search(
            r"(\d{1,2})\s*[-–]\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})",
            text,
        )
        if not m:
            return None
        months = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,
                  "jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12}
        mon = months.get(m.group(3).lower()[:3])
        if not mon:
            return None
        d1, d2, year = int(m.group(1)), int(m.group(2)), int(m.group(4))
        try:
            return (f"{year:04d}-{mon:02d}-{d1:02d}",
                    f"{year:04d}-{mon:02d}-{d2:02d}")
        except ValueError:
            return None

    def _extract_soft_fields_rcgpac_multi(
        self,
        combined_text: str,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        """LLM call for description + specialty using the combined multi-page text."""
        # Truncate to a reasonable size for the prompt — combined text can be 30K+ chars
        text_for_llm = combined_text[:6000]

        prompt = f"""You are summarising a multi-page medical conference website.

EVENT TITLE: {shell.get('title')}

CONTENT FROM SEVERAL PAGES OF THE CONFERENCE WEBSITE:
{text_for_llm}

Respond with valid JSON only:
{{
  "description": "30-50 word summary built only from the page text above" or null,
  "specialty": "General Practice"
}}"""
        raw = llm_call(prompt)
        if not raw:
            return {"specialty": "General Practice"}
        parsed = self._parse_soft_json(raw)
        if not parsed.get("specialty"):
            parsed["specialty"] = "General Practice"
        return parsed

    def _extract_rcgpac_metadata(self, page: Page) -> Dict[str, Any]:
        """
        Walk <strong>Label</strong> → next sibling text. RCGPAC uses this for
        Conference dates, Location, View the programme, etc.
        """
        try:
            data = page.evaluate(r"""() => {
                const labels = {};
                document.querySelectorAll('strong, b, h2, h3, h4').forEach(el => {
                    const label = (el.textContent || '').trim();
                    if (!label) return;
                    // The value is the immediate next sibling's text content
                    let next = el.nextElementSibling;
                    if (!next) {
                        // try parent's nextSibling
                        next = el.parentElement?.nextElementSibling || null;
                    }
                    if (next) {
                        const value = (next.textContent || '').trim().slice(0, 200);
                        if (value) labels[label] = value;
                    }
                });
                return labels;
            }""")
        except Exception as e:
            logger.warning(f"RCGPAC metadata extraction failed: {e}")
            return {}

        out: Dict[str, Any] = {}
        # Find the venue
        for label_key, value in data.items():
            if re.match(r"^location$", label_key.strip(), re.I):
                # value e.g. "SEC Glasgow"
                venue = value.split(",")[0].strip()
                out["venue_name"] = venue[:200]
                # Try to derive city
                if "glasgow" in venue.lower():
                    out["city"] = "Glasgow"
                    out["region"] = "Scotland"
                elif "london" in venue.lower():
                    out["city"] = "London"
                    out["region"] = "London"
                elif "," in value:
                    parts = [p.strip() for p in value.split(",") if p.strip()]
                    if len(parts) >= 2:
                        out["city"] = parts[1][:80]
                out["event_format"] = "in_person"
                break

        # Find the dates
        for label_key, value in data.items():
            if re.match(r".*(?:dates?)\s*$", label_key.strip(), re.I):
                # e.g. "29-30 October 2026"
                m = re.search(r"\b(\d{1,2})\s*[-–]\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", value)
                if m:
                    months = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,
                              "jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12}
                    mon = months.get(m.group(3).lower()[:3])
                    if mon:
                        out["start_date"] = f"{int(m.group(4)):04d}-{mon:02d}-{int(m.group(1)):02d}"
                        out["end_date"]   = f"{int(m.group(4)):04d}-{mon:02d}-{int(m.group(2)):02d}"
                break

        return out

    def _extract_soft_fields_rcgpac(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        text = page.evaluate("""() => {
            const main = document.querySelector('main, article, [role="main"]') || document.body;
            const clone = main.cloneNode(true);
            clone.querySelectorAll('nav, footer, script, style, noscript, header').forEach(n => n.remove());
            return clone.textContent.replace(/\\s+/g, ' ').trim();
        }""")[:5000]

        prompt = f"""You are summarising the RCGP Annual Conference homepage.

EVENT TITLE: {shell.get('title')}

PAGE BODY:
{text}

Respond with valid JSON only:
{{
  "description": "30-50 word summary built only from the page text" or null,
  "specialty": "General Practice"
}}"""
        raw = llm_call(prompt)
        if not raw:
            return {"specialty": "General Practice"}
        return self._parse_soft_json(raw)

    # ================================================================== #
    # Shared
    # ================================================================== #
    @staticmethod
    def _parse_soft_json(raw: str) -> Dict[str, Any]:
        raw = raw.strip()
        if raw.startswith("```"):
            parts = raw.split("```")
            if len(parts) >= 3:
                raw = parts[1]
                if raw.startswith("json"):
                    raw = raw[4:]
                raw = raw.strip()
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            raw = m.group(0)
        try:
            parsed = json.loads(raw)
            return {
                "description": parsed.get("description"),
                "specialty": parsed.get("specialty"),
            }
        except json.JSONDecodeError as e:
            logger.warning(f"RCGP soft-fields JSON parse failed: {e}")
            return {}
