"""British Thoracic Oncology Group — events extractor.

Listing strategy:
  BTOG's /events/ page has two anchored sections: `#future` and `#past`.
  We slice the HTML between them and grab btog.org anchor links (each
  event has its own WordPress-style URL like /25th-btog-annual-conference-2027/).
  No Tribe API here (returns 404).

Detail strategy:
  Each event page is a WordPress page. Structured fields we extract:
    - Title from H1
    - Dates from UK-format strings ("3rd-5th March 2027")
    - Fees inline via £NNN patterns with adjacent tier-label words
    - Description = first paragraph after title
    - Venue: mostly Sheffield (annual conference) or online (webinars);
      detect "webinar/webcast" in title/URL → online

Type classification:
  - "annual conference" in title → conference, is_flagship=true
  - "webinar" or "webcast" in title → workshop, online
  - "trials meeting" or generic → workshop
"""

import re
import html as _html
import time
from datetime import date
from typing import Dict, Any, Optional, Callable, List

from playwright.sync_api import Page

from .base import BaseExtractor, ONCOLOGY_TERMS_RX
from .http_fetch import fetch_html
from .specialty_classifier import classify_specialty
from logger import logger


LISTING_URL = "https://www.btog.org/events/"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
    "june": 6, "july": 7, "august": 8, "september": 9,
    "october": 10, "november": 11, "december": 12,
}


def _parse_uk_date_range(text: str, hint_year: Optional[int] = None) -> tuple:
    """Parse "3rd-5th March 2027" or "3rd to 5th March 2027" → (start_iso, end_iso)."""
    m = re.search(
        r"(\d{1,2})(?:st|nd|rd|th)?\s*(?:[-–]|to)\s*(?:[A-Za-z]+\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+"
        r"(January|February|March|April|May|June|July|August|September|October|November|December)"
        r"\s+(\d{4})",
        text, re.I,
    )
    if m:
        d1, d2, mon, y = int(m.group(1)), int(m.group(2)), _MONTHS[m.group(3).lower()], int(m.group(4))
        return f"{y:04d}-{mon:02d}-{d1:02d}", f"{y:04d}-{mon:02d}-{d2:02d}"
    m = re.search(
        r"(\d{1,2})(?:st|nd|rd|th)?\s+"
        r"(January|February|March|April|May|June|July|August|September|October|November|December)"
        r"\s+(\d{4})",
        text, re.I,
    )
    if m:
        d, mon, y = int(m.group(1)), _MONTHS[m.group(2).lower()], int(m.group(3))
        iso = f"{y:04d}-{mon:02d}-{d:02d}"
        return iso, iso
    return None, None


def _classify_event_type(title: str, url: str) -> str:
    t = (title + " " + url).lower()
    if "annual conference" in t or "annual congress" in t:
        return "conference"
    if "webinar" in t or "webcast" in t or "webinar" in url:
        return "workshop"
    if "trials meeting" in t or "trial meeting" in t:
        return "workshop"
    return "workshop"


def _detect_format(title: str, body_text: str) -> str:
    t = (title + " " + body_text[:2000]).lower()
    if "webinar" in t or "webcast" in t or "online only" in t:
        return "online"
    if "sheffield" in t or "in-person" in t or "in person" in t:
        return "in_person"
    return "in_person"


_REG_START_RX = re.compile(r"(?i)^\s*(?:(?:online\s+)?registration\s+)?(?:rates?|fees?|prices?)\s*:?\s*$")
_REG_END_RX = re.compile(
    r"(?i)^\s*(?:registration\s+)?(?:cancell?ation|refund)\b|^\s*(?:hotels?|accommodation|funding|scholarships?|sponsors?(?:hip)?|"
    r"exhibitors?|travel|venue)\b")


_PRICED_ROW_RX = re.compile(r"\t|[£$€]\s?\d")


def _html_to_lines_text(html: str) -> str:
    """The page as text lines (blocks on their own lines, table cells TAB-separated) - the shape fee_rules scans.
    The flattened single-space text the rest of this extractor uses has no line structure to read a fee table from."""
    h = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html or "")
    # FW10: the SOURCE newlines are layout only - btog.org writes "<td>label</td>\n<td>£360 ...</td>", and splitting on
    # them put every price on its own line, so the label-only "Sponsor industry rate" row looked like a heading and cut
    # the table before the £360 non-sponsor row (the saved rendered-text fixture had TAB cells and passed). Lines come
    # from block ends only.
    h = re.sub(r"\s+", " ", h)
    h = re.sub(r"(?i)</t[dh]\s*>", "\t", h)
    h = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|tr|h[1-6]|section|table|ul|ol)\s*>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = _html.unescape(h).replace("\xa0", " ")
    return "\n".join(re.sub(r"[ ]+", " ", ln).strip() for ln in h.split("\n") if ln.strip())


def _registration_slice(lines_text: str) -> str:
    """The registration-rates section only: from the 'Registration Rates' heading to the cancellation policy /
    hotels / funding heading. '' when the page has no such heading (then no fee is read: hotels, the refund
    administration charge and dinners live elsewhere on the same page)."""
    lines = (lines_text or "").split("\n")
    for i, ln in enumerate(lines):
        if len(ln) <= 40 and _REG_START_RX.match(ln) and re.search(r"(?i)registration", ln):
            end = len(lines)
            for j in range(i + 1, len(lines)):
                # FW9 (owner ruling 2026-12-09): only a HEADING ends the section - a priced table row ("Sponsor industry
                # rate *outside sponsor level  £770 +VAT") is still the table; the non-sponsor industry ticket sits below it
                if len(lines[j]) <= 60 and _REG_END_RX.match(lines[j]) and not _PRICED_ROW_RX.search(lines[j]):
                    end = j
                    break
            return "\n".join(lines[i:end])
    return ""


def _extract_pricing(page: str, conf: Optional[dict] = None) -> List[dict]:
    """Delegate prices from the page's registration section, through the contract's ticket rule (Brief F item 3).

    BTOG puts fees in one 'Registration Rates' table; the same page carries hotel rates ('6 minute walk from the
    venue'), the conference dinner, a refund administration charge and sponsor / industry rates. The old regex read
    EVERY word-run before a pound sign as a tier (12 tiers for row 1628, 6 of them not tickets). Now only
    fee_rules.scan_ticket_amounts on the registration slice decides. Owner ruling 2026-12-09: BTOG's tickets are the
    £600 full, £330 concessionary, £330 non-profit / patient group, £220 per-day registration and £360 +VAT per day
    non-sponsor industry rates. The slice runs to the next HEADING (a priced row such as "Sponsor industry rate" does not
    end it); Level 2 (FW9): inside the table the sponsor / agency rows (£770, £275) and the £85 conference dinner are
    refused by the fee rules' deny-list (FEE_SPONSOR / FEE_SOCIAL), not by the slice; hotels, the £25 administration
    charge and the scholarship lie outside the slice. No BTOG-specific allow rule. `page` is the page HTML (or its line
    text)."""
    import fee_rules
    text = _html_to_lines_text(page) if "<" in (page or "") else (page or "")
    section = _registration_slice(text)
    if not section:
        return []
    kept, rejected = fee_rules.scan_ticket_amounts(section, conf=conf)
    for tier, code, detail in rejected:
        logger.info(f"BTOG fee not stored ({code}): {tier.get('tier_label', '')[:60]!r} {tier.get('price_gbp')} {detail}")
    tiers: List[dict] = []
    for t in kept:
        tiers.append({"tier_label": t["tier_label"], "price_gbp": t["price_gbp"], "currency": t["currency"],
                      "is_early_bird": t["is_early_bird"], "early_bird_deadline": t.get("early_bird_deadline"),
                      "evidence_text": t.get("evidence_text")})
    return tiers


def _parse_uk_date_to_iso(text: str) -> Optional[str]:
    """Parse "Monday 7th December 2026" → "2026-12-07"."""
    m = re.search(
        r"(\d{1,2})(?:st|nd|rd|th)?\s+"
        r"(January|February|March|April|May|June|July|August|September|October|November|December)"
        r"\s+(\d{4})",
        text, re.I,
    )
    if not m:
        return None
    d, mon_name, y = int(m.group(1)), m.group(2).lower(), int(m.group(3))
    mon = _MONTHS.get(mon_name)
    if not mon or not (1 <= d <= 31):
        return None
    return f"{y:04d}-{mon:02d}-{d:02d}"


def _extract_abstract_info(text: str) -> dict:
    """Extract abstract submission dates from BTOG-style text:
       'Abstract Submission Opens Tuesday 1st September 2026
        Abstract submission closes: Monday 7th December 2026 23:59 GMT
        Abstract notification: Monday 11th January 2027'
    Returns dict of fields to patch: abstract_open, abstract_deadline,
    abstract_deadline_note."""
    from datetime import date as _date
    out: dict = {}

    # Find deadline (closes / closing / submission deadline)
    close_m = re.search(
        r"(?i)abstract\s+(?:submissions?\s+)?"
        r"(?:closes?|closing|deadline|submission\s+closes?)[:\s]+"
        r"(?:[A-Za-z]+day\s+)?"
        r"(\d{1,2}(?:st|nd|rd|th)?\s+"
        r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
        r"\s+\d{4})",
        text,
    )
    deadline_iso: Optional[str] = None
    if close_m:
        deadline_iso = _parse_uk_date_to_iso(close_m.group(1))
        if deadline_iso:
            out["abstract_deadline"] = deadline_iso

    # Find opening date
    open_m = re.search(
        r"(?i)abstract\s+submission\s+opens?[:\s]+"
        r"(?:[A-Za-z]+day\s+)?"
        r"(\d{1,2}(?:st|nd|rd|th)?\s+"
        r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
        r"\s+\d{4})",
        text,
    )
    open_iso: Optional[str] = None
    if open_m:
        open_iso = _parse_uk_date_to_iso(open_m.group(1))

    # Compute abstract_open based on today vs open/deadline
    today = _date.today().isoformat()
    if deadline_iso:
        if deadline_iso < today:
            out["abstract_open"] = False
        else:
            # Deadline is future — abstract is/will be open
            out["abstract_open"] = True
            if open_iso and open_iso > today:
                # Not open yet but will be — surface via note
                out["abstract_deadline_note"] = (
                    f"Opens {open_m.group(1) if open_m else open_iso}"
                )
    elif open_iso and open_iso <= today:
        out["abstract_open"] = True
    return out


def _extract_og_image(html: str) -> Optional[str]:
    """Parse Open Graph image URL from HTML head, with sensible fallbacks
    for sites that don't use OG meta tags (BTOG is one)."""
    m = re.search(
        r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"',
        html, re.I,
    )
    if m:
        return m.group(1)
    m = re.search(
        r'<meta[^>]+name="twitter:image"[^>]+content="([^"]+)"',
        html, re.I,
    )
    if m:
        return m.group(1)
    # Fallback: first prominent content <img> that isn't a logo / icon /
    # tracking pixel. Prefer any image whose URL mentions BTOG /
    # conference / banner / hero — those are typically the event artwork.
    prefer_re = re.compile(r"btog|conference|banner|hero|event", re.I)
    reject_re = re.compile(r"logo|icon|favicon|\.svg$|thumbnail|small|avatar|wp-includes", re.I)
    prefer: Optional[str] = None
    fallback: Optional[str] = None
    for m in re.finditer(r'<img[^>]+src="(https?://[^"]+\.(?:png|jpg|jpeg))"', html, re.I):
        src = m.group(1)
        if reject_re.search(src):
            continue
        if prefer_re.search(src) and not prefer:
            prefer = src
        elif not fallback:
            fallback = src
        if prefer:
            break
    return prefer or fallback


class BTOGExtractor(BaseExtractor):
    """British Thoracic Oncology Group."""

    SOURCE_TYPE = "listing"
    SPECIALTY_V2 = True

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        # BTOG's WordPress host was intermittently slow (30-60s to
        # respond) during 2026-08-10 and 2026-08-14 scrape windows,
        # causing back-to-back failures. Widened timeout + added a
        # retry before giving up. Separately, on GitHub Actions runners
        # (datacenter IPs) the site answers with a 202 bot-challenge
        # interstitial instead of the real page — fetch_html() detects
        # that and falls back to a real browser page automatically.
        html: Optional[str] = None
        browser = getattr(self, "browser", None)
        for attempt in range(3):
            html = fetch_html(LISTING_URL, browser=browser, reuse_page=True,
                               headers={"User-Agent": USER_AGENT}, timeout=60.0)
            if html is not None:
                break
            logger.warning(f"BTOG listing fetch attempt {attempt + 1}/3 failed")
            if attempt < 2:
                time.sleep(5 * (attempt + 1))
        if html is None:
            logger.warning("BTOG listing fetch failed after 3 attempts")
            return None

        # Slice future section between #future anchor and #past
        future_idx = max(html.lower().find('id="future"'), html.lower().find(">future<"))
        past_idx = html.lower().find('id="past"')
        if past_idx < 0:
            past_idx = html.lower().find(">past<")
        section = html[future_idx:past_idx] if 0 <= future_idx < past_idx else html

        seen = set()
        shells: List[Dict[str, Any]] = []
        for m in re.finditer(
            r'href="(https?://(?:www\.)?btog\.org/([a-z0-9\-]+)/?)"[^>]*>([^<]+)</a>',
            section, re.I,
        ):
            url, slug, text = m.group(1), m.group(2), m.group(3).strip()
            text = re.sub(r"\s+", " ", text)
            if url in seen or not text or len(text) < 8:
                continue
            # Skip nav-style links
            if any(bad in slug for bad in (
                "events", "annual-reports", "membership", "about",
                "contact", "resources", "publications", "trials",
                "help-shape", "podcast", "guidelines",
            )) and "conference" not in slug and "webinar" not in slug \
                and "trial" not in slug and "meeting" not in slug \
                and "update" not in slug:
                continue
            if slug.endswith("archive"):
                continue
            seen.add(url)
            shells.append({
                "title": text,
                "booking_url": url,
                "source_url": url,
            })
            if len(shells) >= 30:
                break
        logger.info(f"BTOG: listed {len(shells)} future events")
        return shells if shells else None

    def extract_detail(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        title = shell.get("title") or ""
        url = shell.get("source_url") or shell.get("booking_url") or ""

        # `page` is already on this URL (navigated by the main browser, which
        # clears BTOG's CI-only challenge) — read it if httpx is blocked.
        html = fetch_html(url, loaded_page=page,
                           headers={"User-Agent": USER_AGENT}, timeout=30.0)
        if html is None:
            logger.warning(f"BTOG detail fetch failed for {url}")
            return out

        # H1 override title
        h1 = re.search(r"<h1[^>]*>([^<]+)</h1>", html, re.I)
        if h1:
            clean_title = _html.unescape(re.sub(r"\s+", " ", h1.group(1)).strip())
            if 5 < len(clean_title) < 200:
                title = clean_title
                out["conference_name"] = title

        # ORDER MATTERS: unescape BEFORE whitespace normalization so
        # &nbsp; (→ \xa0) gets collapsed by \s+. Doing it after leaves
        # \xa0 embedded and breaks any regex that expects normal spaces
        # (e.g. "London\xa0Join BTOG" fails our venue-boundary lookahead).
        txt = re.sub(r"<[^>]+>", " ", html)
        txt = _html.unescape(txt)
        txt = re.sub(r"\s+", " ", txt)

        # Event type + format
        et = _classify_event_type(title, url)
        out["event_type"] = et
        out["event_format"] = _detect_format(title, txt)

        # Flagship — only the annual conference
        if et == "conference" and "annual conference" in title.lower():
            out["is_flagship"] = True

        # Dates
        start, end = _parse_uk_date_range(txt)
        if start:
            out["start_date"] = start
            if end and end != start:
                out["end_date"] = end

        # Description — first 2 paragraph-shaped sentences after the title
        desc_match = re.search(
            r"<p[^>]*>([^<]{80,700})</p>", html, re.I,
        )
        if desc_match:
            desc = _html.unescape(re.sub(r"\s+", " ", desc_match.group(1))).strip()
            if 50 <= len(desc) <= 700:
                out["description"] = desc

        # Venue detection — anchor to phrases that indicate THE event's location
        # (not incidental city mentions elsewhere in the programme). Look for
        # patterns like "held at the EICC Edinburgh", "hosted at Sheffield City
        # Hall", "at the ICC Birmingham". Falls back to online for webinars.
        # Capture generously (up to 150 chars) then trim at any common
        # English sentence-start word. Trying to enumerate every possible
        # terminator in a regex lookahead was fragile — "Join" wasn't in
        # the list and killed the match entirely. This capture-then-trim
        # is more robust and generalises to other sources.
        venue_m = re.search(
            r"(?i)(?:will\s+be\s+held\s+at|held\s+at|hosted\s+at|takes?\s+place\s+at|"
            r"located\s+at|venue[:\s]+is|conference\s+venue[:\s]+|"
            r"Venue[:\s]+)\s*"
            r"(?:the\s+)?([A-Z][A-Za-z0-9 &,\-'.]{4,150})",
            txt,
        )
        if venue_m:
            venue = venue_m.group(1).strip()
            # Trim at the first common sentence-start word or field label.
            # Case-sensitive because these are almost always capitalized
            # (start of a new sentence or a field label like "Date:").
            # Terminators fall into three groups:
            #   - Days of the week (introduce a date range: "from Wednesday 3rd")
            #   - Prepositions (introduce a date/time: "from", "on")
            #   - Common event-page sentence-start words
            #   - Field labels ("Date:", "Time:")
            #   - Event/society names appearing after the venue
            SENTENCE_STARTS = (
                " from ", " on ", " between ",
                " Monday", " Tuesday", " Wednesday", " Thursday",
                " Friday", " Saturday", " Sunday",
                " Join ", " Please ", " Note ", " Overview ", " Programme ",
                " Registration ", " Book ", " This ", " These ", " The day ",
                " For ", " Cost", " Fee", " Speaker", " Times:", " Time:",
                " Date:", " Address:", " Tel:", " Email:", " Contact",
                " Free ", " Online ", " In-person ", " Poster ", " Format",
                " Sponsor", " CPD", " Abstract", " BTOG ",
            )
            for stop in SENTENCE_STARTS:
                idx = venue.find(stop)
                if idx > 4:
                    venue = venue[:idx]
                    break
            venue = venue.strip().rstrip(",.-")
            if 4 < len(venue) < 200:
                out["venue_name"] = venue
                # Extract city from the venue string itself
                for city in ("Edinburgh", "London", "Sheffield", "Manchester",
                             "Birmingham", "Belfast", "Glasgow", "Cardiff",
                             "Liverpool", "Bristol", "Leeds", "Newcastle"):
                    if city.lower() in venue.lower():
                        out["city"] = city
                        break
        if not out.get("city") and out.get("event_format") != "online":
            # Fallback: only use city name if it appears WITH a venue-anchor keyword
            for city in ("Edinburgh", "Sheffield", "Manchester", "Birmingham",
                         "Belfast", "Glasgow", "Cardiff", "Liverpool",
                         "Bristol", "Leeds", "Newcastle", "London"):
                if re.search(
                    rf"(?:held\s+at|at\s+the\s+[A-Z][^.]{{0,50}}?{re.escape(city)}|"
                    rf"in\s+{re.escape(city)}\b)",
                    txt, re.I,
                ):
                    out["city"] = city
                    break

        # Pricing (inline)
        tiers = _extract_pricing(html, {"conference_name": out.get("conference_name") or title,
                                        "start_date": out.get("start_date"), "end_date": out.get("end_date")})
        if tiers:
            out["pricing_tiers"] = tiers

        # Society + specialty. BTOG = British Thoracic Oncology Group —
        # every event is oncology-focused. classify_specialty defaults
        # unknown titles to "General Practice" which is wrong here, so
        # force Oncology for this source.
        out["society"] = "BTOG"
        out["specialty"] = self.specialty_or_default(title, "Oncology", ONCOLOGY_TERMS_RX)

        # Note: image_url extraction removed — the conferences schema
        # doesn't currently have an image column. Add one when the
        # frontend wants event artwork; the _extract_og_image helper
        # still exists and can be wired back in trivially.

        # Abstract status — extract opening + closing dates from BTOG-style
        # "Abstract Submission Opens X / Abstract submission closes: Y / GMT"
        # patterns. Falls back to explicit open/closed wording elsewhere.
        abstract_fields = _extract_abstract_info(txt)
        if abstract_fields:
            out.update(abstract_fields)
        elif "abstract" in txt.lower():
            tl = txt.lower()
            if re.search(r"submissions?\s+(?:are\s+)?(?:now\s+)?closed", tl):
                out["abstract_open"] = False
            elif re.search(r"submissions?\s+(?:are\s+)?(?:now\s+)?open", tl):
                out["abstract_open"] = True

        return out
