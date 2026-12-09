# extractors/resus.py
"""
Resuscitation Council UK — Courses extractor (source 29).

Site is Drupal 10 + Commerce, fully server-rendered (js_required=false).

Listing strategy
----------------
The hub /training-courses links ~22 course pages (plus a few non-course
info pages we denylist). list_shells_override() fetches the hub with
httpx and emits ONE shell per course page — no browser pagination walk.

Detail page structure (verified 2026-08-15 on 4 pages)
------------------------------------------------------
Each course page server-renders:
  - <h1> = canonical course name (e.g. "ALS: 2 Day Course (Advanced
    Life Support) Course")
  - A Drupal Views "course availability" table
    (`<table class="table table-hover table-striped">`) with columns:
    Course centre town | Course centre | Start date | Organiser | Availability
    Rows carry class "course-available"; dates render as
    "Tuesday <br /> 18 Aug. '26"; availability cell text is
    "Candidates: places available" or "Candidates: course full"
    (optionally "+ Faculty: required").
  - Pagination via ?page=0..N (5 rows/page, up to ~37 pages for e-ALS).
    Last page number is in `pager__item--last` → href="?page=N".
  - A separate CPD-points table listing points per course flavour
    (ALS two-day=10, e-ALS=5, ILS=5, ...). We longest-substring-match
    the row label against the h1 to pick the right row.
  - Pure e-learning pages (e.g. Anaphylaxis essentials) have NO
    availability table → parent row with sessions=[] and format=online.

FEES: centre-run courses (ALS/ILS/NLS/ARNI...) have NO public candidate
fee — each Course Centre sets its own. Those pages DO contain "£31.57 per
Candidate registration / £35.89 per manual", but that is what RCUK charges
the CENTRE, so it must never become a tier. Only RCUK-run e-learning
products sell directly ("The BLSi course costs £80 inc VAT", "The course
costs £35 (Incl. VAT)"); _direct_price() captures exactly that wording
and nothing else.

Session-table layouts (classified 2026-12-05 over all 22 course pages)
---------------------------------------------------------------------
A "dated"   5 columns: town | centre | Start date | organiser | availability.
            ALS 2-day / Recert / Recert Short, e-ALS, OH-ALS, ILSi, NLS,
            OH-NLS, ARNI, EPALS, FEEL. Each row is one real session.
B "centres" 3 columns: town | centre | organiser (NO date column). ILS, ILS
            Recert, e-ILS, PILS, PILS Recert, ePILS. The three ILS pages (119
            rows) and the three PILS pages (90 rows) serve ONE identical
            table each (verified 2026-12-05, every page compared). This is a DIRECTORY of
            the centres that run the course, not a schedule: dates are
            agreed with each centre. There are no sessions to extract, so the
            course gets sessions=[] and format in_person (hybrid for the
            blended e-ILS/ePILS). Not confirmed-empty (the page does not say
            there are no sessions) so stored sessions are never wiped.
C "empty"   availability form + "We could not find any courses matching your
            search criteria" (ALS Modular, NLS Recert today). Explicit "no
            scheduled sessions" -> _sessions_confirmed_empty True.
D "none"    no availability widget at all: RCUK-sold e-learning (Anaphylaxis
            essentials, BLSi; direct price on the page) and the invitation-only
            GIC (face-to-face, no schedule published).

Walk length comes from the page's own pager (last ?page=N + 1; e-ALS is 47);
MAX_SESSION_PAGES = 200 is only a hard ceiling, logged when hit, and a truncated or failed walk
omits `sessions` (stored sessions are kept) instead of publishing a partial list.

Session pages are fetched with httpx (server-rendered HTML, no JS
needed) so we never navigate the Playwright page away from the detail
URL (PLAYBOOK mistake #10). GitHub Actions runners get a 403 from
resus.org.uk on datacenter IPs, so both the hub fetch and the session
walk go through extractors.http_fetch.fetch_html(), which falls back
to a throwaway browser page (opened fresh from the same context, never
the caller's page) when httpx is blocked.
"""

import html
import re
from datetime import date
from types import MappingProxyType
from typing import Dict, Any, Optional, Callable, List, Tuple
from playwright.sync_api import Page

from .base import BaseExtractor
from .http_fetch import fetch_html
from .specialty_classifier import classify_specialty
from .description_text import cut_at_sentence
from logger import logger
import location as _location


BASE = "https://www.resus.org.uk"
HUB_URL = f"{BASE}/training-courses"
HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (MedConf scraper)"}

# Hub links that are NOT course pages (info / hub pages).
_NON_COURSE_SLUGS = {
    "instructor-courses",          # category hub (its children ARE courses)
    "information-instructors",     # instructor info page
    "dentalprofessionals",         # guidance page, not a bookable course
}

# Safety cap on ?page=0..N walking per course (5 sessions/page).
MAX_SESSION_PAGES = 200

# "18 Aug. '26" — Drupal short months with trailing dot ("May." included).
_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
_DATE_RE = re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3,4})\.?\s+'(\d{2})\b")

_AVAIL_TABLE_RE = re.compile(
    r'<table class="table table-hover[^"]*">.*?</table>', re.S
)
_ROW_RE = re.compile(r'<tr class="([^"]*)">(.*?)</tr>', re.S)
_LAST_PAGE_RE = re.compile(r'pager__item--last.*?href="\?page=(\d+)"', re.S)
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_tags(raw_html: str) -> str:
    text = re.sub(r"\s+", " ", _TAG_RE.sub(" ", raw_html or "")).strip()
    return html.unescape(text)


def _cell(row_html: str, header_id_fragment: str) -> Optional[str]:
    m = re.search(
        r'headers="view-' + header_id_fragment + r'-table-column"[^>]*>(.*?)</td>',
        row_html, re.S,
    )
    return _strip_tags(m.group(1)) if m else None


_EMPTY_PHRASE = "We could not find any courses matching your search criteria"
_EMPTY_CORE = "could not find any courses"


def _is_explicit_empty(page_text: str) -> bool:
    """True when the page shows the availability form AND its own 'could not find any
    courses' answer. Works on raw HTML and on rendered DOM text (innerText/textContent):
    tags and entities are dropped, case/whitespace/curly quotes/nbsp are normalised, so
    a line break, &nbsp; or text-transform inside the sentence cannot hide it."""
    t = html.unescape(_TAG_RE.sub(" ", page_text or "")).replace("\xa0", " ")
    t = re.sub(r"\s+", " ", t).lower()
    if _EMPTY_CORE not in t:
        return False
    return "course availability" in t or "widening your search" in t or "search criteria" in t


# Owner's specialty table (2026-12-05), keyed by the normalised course TITLE (text before the
# first "(" with "Course" dropped, "Recertification" -> "recert", ":" removed).
_EM, _PAED, _MEDED, _ALLERGY = ("Emergency Medicine", "Paediatrics", "Medical Education",
                                "Allergy & Immunology")
_SPECIALTY_TABLE: Dict[str, str] = {
    "als 2 day": _EM, "als modular": _EM, "als recert": _EM, "als recert short": _EM,
    "e-als": _EM, "oh-als 2 day": _EM, "oh-als": _EM, "ils": _EM, "ils recert": _EM,
    "e-ils": _EM, "feel": _EM, "ilsi": _EM, "blsi": _EM,
    "epals": _PAED, "pils": _PAED, "pils recert": _PAED, "epils": _PAED, "nls": _PAED,
    "nls recert": _PAED, "oh-nls": _PAED, "arni": _PAED,
    "gic": _MEDED,
    "anaphylaxis essentials": _ALLERGY,
}
# Courses whose name says "e-learning blended with face-to-face": e-ALS, e-ILS, ePILS.
# (EPALS = European Paediatric ALS is NOT one: "epals" does not match.)
_BLENDED_NAME_RE = re.compile(r"^\s*e-?(?:als|ils|pils)\b", re.I)


def specialty_from_title(title: Optional[str]) -> Optional[str]:
    t = re.split(r"\(", title or "", maxsplit=1)[0].lower().replace(":", " ")
    t = re.sub(r"\brecertification\b", "recert", t)
    t = re.sub(r"\bshort course\b", "short", t)
    t = re.sub(r"\bcourse\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return _SPECIALTY_TABLE.get(t)


# JS run in the page: the course's OWN content only. Selector: the course node
# (`article.node--type-course`, falling back to `main`), minus the related-courses list
# (`.paragraph--type--related-content-list`), site chrome (nav, header, footer, aside),
# the availability view (`.view`), forms, scripts and styles.
_MAIN_CONTENT_JS = r"""() => {
    const root = document.querySelector('article.node--type-course')
              || document.querySelector('main, [role="main"]');
    if (!root) return '';
    const c = root.cloneNode(true);
    c.querySelectorAll('.paragraph--type--related-content-list, nav, header, footer, aside,'
        + ' .view, form, script, style').forEach(n => n.remove());
    return (c.textContent || '').replace(/\s+/g, ' ').trim();
}"""
_CENTRE_CHARGE_RE = re.compile(
    r"charges?\s+(?:the\s+)?(?:course\s+)?centres?|decided locally|set locally|"
    r"per\s+candidate\s+registration|per\s+(?:\w+\s+)?manual", re.I)
# Courses whose name says "e-learning blended with face-to-face": e-ALS, e-ILS, ePILS.
# (EPALS = European Paediatric ALS is NOT one: "epals" does not match.)
_FACE_TO_FACE_RE = re.compile(r"face[- ]to[- ]face|take place in a .{0,40}course cent", re.I)


def _organiser(row_html: str) -> Optional[str]:
    """Organiser NAME only: the cell also carries a phone number and an e-mail
    address, which are personal data and never stored."""
    m = re.search(r'headers="view-field-organiser-table-column"[^>]*>(.*?)</td>', row_html, re.S)
    if not m:
        return None
    first = re.split(r"<br\s*/?>", m.group(1), maxsplit=1)[0]
    name = _strip_tags(first)
    if not name or "@" in name or re.search(r"\d{5,}", name):
        return None
    return name[:80]


class ResusExtractor(BaseExtractor):

    SOURCE_TYPE = "course_hub"
    SPECIALTY_V2 = True          # the title-first / menu-proof classifier (it was the only v2 caller before the per-source switch)

    # Binding refusal (Brief F3): centre-run courses have NO public candidate fee; the GBP 31.57 per
    # candidate is what RCUK charges the CENTRE (centre_charge.py) and must never become a tier,
    # whichever writer (remediator, refresh hook, tool) is touching the row.
    # FW8 (owner 2026-12-09): the policy covers what it says - CENTRE-RUN courses. data_contract scopes it per row
    # (ROW_SCOPED_PRICING): a row with a centre schedule (local_centres / sessions / none_published) never carries a
    # tier; an RCUK-sold product with no centre schedule (Anaphylaxis Essentials £35, BLSi £80 - `_direct_price`) keeps
    # its price when the evidence next to it is RCUK's own purchase wording. The £31.57 centre charge stays refused
    # everywhere (centre_charge.py).
    FIELD_POLICY = MappingProxyType({"pricing": "centre_set_no_candidate_fee"})

    # Course hub: shells carry no dates, so every course page is re-read nightly.
    ALWAYS_REDETAIL = True

    # ------------------------------------------------------------------ #
    # Listing override — hub page instead of DOM walker
    # ------------------------------------------------------------------ #
    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        html = fetch_html(HUB_URL, browser=getattr(self, "browser", None),
                           headers=HTTP_HEADERS, timeout=30.0)
        if html is None:
            logger.warning("Resus: hub fetch failed (httpx + browser fallback); falling back to DOM")
            return None

        paths = sorted(set(re.findall(r'href="(/training-courses/[^"#?]+)"', html)))
        shells: List[Dict[str, Any]] = []
        for path in paths:
            slug = path.rstrip("/").split("/")[-1]
            if slug in _NON_COURSE_SLUGS:
                continue
            shells.append({
                "title": " ".join(w.capitalize() for w in slug.replace("-", " ").split()),
                "booking_url": BASE + path,
                "is_sold_out": False,      # tracked per-session
                "start_date": None,        # computed from sessions
                "start_time": None,
                "location_hint": None,
                "description_hint": None,
                "category": "Course",
                "page_index": 1,
            })

        if not shells:
            logger.warning("Resus: no course links found on hub; falling back to DOM")
            return None
        logger.info(f"Resus: {len(shells)} course pages found on hub")
        return shells

    # ------------------------------------------------------------------ #
    # Detail extraction
    # ------------------------------------------------------------------ #
    def extract_detail(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        detail_url = shell.get("booking_url") or ""

        # 1. Canonical course name from the detail h1 (never trust shell title)
        try:
            h1 = page.evaluate(
                "() => (document.querySelector('h1') || {}).textContent || ''"
            )
        except Exception:
            h1 = ""
        course_name = (h1 or "").strip() or shell.get("title")

        # 2. Body text (page 0) — CPD + specialty input. textContent, not innerText.
        try:
            body_text = page.evaluate("() => document.body.textContent || ''") or ""
        except Exception:
            body_text = ""

        # 3. Sessions — walk ?page=0..last via httpx (server-rendered)
        walk = self._walk_sessions(detail_url)
        sessions = walk["sessions"]

        # 4. CPD — course-specific row of the shared CPD-points table
        cpd_points, cpd_accredited = self._extract_cpd(page, course_name, body_text)

        # 5. Description — first real paragraph of the course prose, LLM last
        description = self._extract_description(page, course_name, llm_call)

        # 6. Specialty — the owner's title table is authoritative. A title that is not in
        #    the table falls back to the classifier fed the TITLE plus the course page's
        #    own main content (never the menu, footer or related-courses block).
        specialty = specialty_from_title(course_name)
        specialty_authoritative = specialty is not None
        if specialty is None:
            specialty = classify_specialty(course_name, self._main_content(page)[:5000], v2=self.SPECIALTY_V2)

        # 7. Parent fields from sessions: start = earliest FUTURE session,
        #    end = latest session end (the course spans its whole schedule).
        today_iso = date.today().isoformat()
        upcoming = sorted(
            (s for s in sessions if s["start_date"] and s["start_date"] >= today_iso),
            key=lambda s: s["start_date"],
        )
        for sess in upcoming:
            if not sess.get("end_date"):
                sess["end_date"] = self._end_from_duration(sess["start_date"], course_name)
        parent_start = upcoming[0]["start_date"] if upcoming else None
        parent_end = None
        if upcoming:
            parent_end = max((s.get("end_date") or s["start_date"]) for s in upcoming)

        # Venue/city come from the row whose date IS the event's start_date
        # (never a cross-row guess); no match / ambiguous -> absent.
        loc = self._location_for_start(upcoming, parent_start)
        parent_venue, parent_city, parent_region = loc["venue_name"], loc["city"], loc["region"]

        pricing = self._direct_price(body_text)
        out: Dict[str, Any] = {
            "conference_name": course_name,
            "event_type": "course",
            "description": description,
            "specialty": specialty,
            "start_date": parent_start,
            "end_date": parent_end,
            "venue_name": parent_venue,
            "city": parent_city,
            "region": parent_region,
            "event_format": self._infer_format(
                course_name, detail_url, upcoming, layout=walk["layout"],
                body_text=body_text, has_direct_price=bool(pricing)),
            "cpd_points": cpd_points,
            "cpd_accredited": cpd_accredited,
            "is_sold_out": False,   # per-session, never for the whole course
            "abstract_open": False,
            "abstract_deadline": None,
            # Centre-run courses: no candidate fee (see module docstring).
            # Direct-sale RCUK products: single tier from the stated price.
            "pricing_tiers": pricing,
        }
        layout = walk["layout"]
        if specialty_authoritative:
            out["_specialty_authoritative"] = True
        if layout == "centres":
            # Dates are set by local centres: no sessions, no dates, no single location.
            # Only town/region/country of each DISTINCT centre leaves this function.
            out.update({
                "schedule_type": "local_centres",
                "venue_name": None, "city": None, "region": None,
                "country": "United Kingdom",
                "start_date": None, "end_date": None,
                "_centres": walk["centres"],
                "_centres_complete": bool(walk["complete"]),
            })
        elif layout == "empty":
            out["schedule_type"] = "none_published"
            out.update({"venue_name": None, "city": None, "region": None})
        elif layout == "dated":
            out["schedule_type"] = "sessions"
        else:
            out["schedule_type"] = None
            if re.search(r"not open to applicants", body_text or "", re.I) and \
                    re.search(r"\binvit", body_text or "", re.I):
                out["_invitation_only"] = True
        if not walk["complete"]:
            # A failed / robots-blocked / capped walk has not classified the page: leave the stored
            # place and schedule type alone (keys omitted, scraper.py keeps the stored row).
            for k in ("schedule_type", "event_format", "venue_name", "city", "region"):
                out.pop(k, None)
            out["_walk_incomplete"] = True
        if walk["complete"] and layout != "centres":
            # A truncated / failed walk omits `sessions` so the pipeline keeps
            # the stored list instead of replacing it with a partial one.
            out["sessions"] = upcoming
            if walk["confirmed_empty"] and not upcoming:
                out["_sessions_confirmed_empty"] = True
        return out

    @staticmethod
    def _main_content(page: Page) -> str:
        """The course page's own text (see _MAIN_CONTENT_JS for the selector)."""
        try:
            txt = page.evaluate(_MAIN_CONTENT_JS)
        except Exception:
            return ""
        return txt if isinstance(txt, str) else ""

    @staticmethod
    def _direct_price(body_text: str) -> List[Dict[str, Any]]:
        """Candidate price for RCUK-sold courses only. Requires 'purchase'
        context via the Learning Portal wording; ignores centre charges and
        volume/licence prices."""
        text = re.sub(r"\s+", " ", html.unescape(body_text or "")).replace("\xa0", " ")
        if "Learning Portal" not in text:
            return []
        m = (re.search(r"course (?:costs|is)\s*£\s?(\d+(?:\.\d{2})?)\s*\(?\s*(?:inc|incl)", text, re.I)
             or re.search(r"cost of the e-learning course is\s*£\s?(\d+(?:\.\d{2})?)", text, re.I))
        if not m:
            return []
        # Never a centre charge, even if the wording ever overlaps.
        ctx = text[max(0, m.start() - 120): m.end() + 120]
        if _CENTRE_CHARGE_RE.search(ctx):
            return []
        return [{
            "tier_label": "Course fee (incl. VAT)",
            "price_gbp": float(m.group(1)),
            "is_early_bird": False,
            "early_bird_deadline": None,
            "currency": "GBP",
        }]

    # ------------------------------------------------------------------ #
    # Sessions — httpx walk of the Drupal Views availability table
    # ------------------------------------------------------------------ #
    def _extract_sessions(self, detail_url: str) -> List[Dict[str, Any]]:
        return self._walk_sessions(detail_url)["sessions"]

    def _walk_sessions(self, detail_url: str) -> Dict[str, Any]:
        """Walk the availability view. Returns sessions, the page layout
        (dated|centres|empty|none), whether the page explicitly shows no
        sessions (confirmed_empty) and whether the walk covered every page."""
        res: Dict[str, Any] = {"sessions": [], "layout": "none",
                               "confirmed_empty": False, "complete": False,
                               "pages": 0, "last_page": 0,
                               "centres": [], "centre_rows": 0}
        # Centre directory: dedupe on (town, centre name) in memory ONLY; the centre
        # name is never copied into the result (owner decision 2026-12-05).
        centre_keys: set = set()
        if not detail_url:
            return res
        import robots_gate
        seen: set = set()
        browser = getattr(self, "browser", None)
        try:
            last_page = 0
            page_no = 0
            while page_no <= last_page:
                if page_no >= MAX_SESSION_PAGES:
                    logger.warning(f"Resus: {detail_url} has more than {MAX_SESSION_PAGES} "
                                   f"pages; walk truncated, sessions left untouched")
                    return res
                url = f"{detail_url}?page={page_no}"
                if not robots_gate.allowed(url):
                    logger.warning(f"Resus: robots disallows {url}")
                    return res
                robots_gate.pace(url)
                html = fetch_html(url, browser=browser, headers=HTTP_HEADERS, timeout=30.0)
                if html is None:
                    logger.warning(f"Resus: session page fetch failed {url}")
                    return res
                layout, rows = self._parse_page(html)
                if page_no == 0:
                    res["layout"] = layout
                    m = _LAST_PAGE_RE.search(html)
                    last_page = int(m.group(1)) if m else 0
                    res["last_page"] = last_page
                    if layout == "empty":
                        res["confirmed_empty"] = True
                elif not rows:
                    # page_no <= last_page: the site's own pager says this page exists, so an empty
                    # table is a truncated/odd response, not the end. Incomplete -> sessions omitted.
                    logger.warning(f"Resus: page {page_no} of {last_page} returned no rows {url}; "
                                   f"walk incomplete, sessions left untouched")
                    return res
                if res["layout"] == "centres":   # page 0 decides the layout of the walk
                    for c in rows:
                        res["centre_rows"] += 1
                        key = ((c.get("city") or "").strip().lower(),
                               (c.get("venue_name") or "").strip().lower())
                        if key in centre_keys or not c.get("city"):
                            continue
                        centre_keys.add(key)
                        res["centres"].append(
                            {"town": c["city"], "region": self._centre_region(c["city"]),
                             "country": "United Kingdom"})
                    res["pages"] = page_no + 1
                    page_no += 1
                    continue
                for s in rows:
                    key = (s["start_date"], s.get("venue_name"), s.get("city"), s.get("notes"))
                    if key in seen:
                        continue
                    seen.add(key)
                    res["sessions"].append(s)
                res["pages"] = page_no + 1
                page_no += 1
            res["complete"] = True
        except Exception as e:
            logger.warning(f"Resus: session walk failed for {detail_url}: {e}")
            res["complete"] = False
        return res

    def _parse_page(self, html: str) -> Tuple[str, List[Dict[str, Any]]]:
        """Classify the layout of one availability page and parse its rows."""
        m = _AVAIL_TABLE_RE.search(html)
        if not m:
            if _is_explicit_empty(html):
                return "empty", []
            return "none", []
        if "view-field-start-date-1-table-column" not in m.group(0):
            return "centres", self._parse_centre_rows(m.group(0))
        return "dated", self._parse_rows(html)

    def _parse_centre_rows(self, table_html: str) -> List[Dict[str, Any]]:
        out = []
        for row_html in re.findall(r"<tr[^>]*>(.*?)</tr>", table_html, re.S):
            centre = _cell(row_html, "field-course-centre")
            town = _cell(row_html, "field-course-centre-town")
            if centre or town:
                out.append({"venue_name": centre, "city": self._clean_city(town)})
        return out

    def _parse_rows(self, html: str) -> List[Dict[str, Any]]:
        m = _AVAIL_TABLE_RE.search(html)
        if not m:
            return []  # pure e-learning course — no availability table
        out: List[Dict[str, Any]] = []
        for row_cls, row_html in _ROW_RE.findall(m.group(0)):
            town = _cell(row_html, "field-course-centre-town")
            centre = _cell(row_html, "field-course-centre")
            date_text = _cell(row_html, "field-start-date-1")
            organiser = _organiser(row_html)
            avail_text = _cell(row_html, "nothing") or ""

            start_date = self._parse_date(date_text or "")
            if not start_date:
                continue  # undated row is unusable
            if "cancel" in f"{row_cls} {avail_text}".lower():
                continue  # cancelled sessions are not listed

            avail = "unknown"
            low = avail_text.lower()
            if "course full" in low or "sold out" in low or "fully booked" in low:
                avail = "sold_out"
            elif "places available" in low:
                avail = "available"
            elif "limited" in low or "last few" in low:
                avail = "limited"
            if "course-full" in row_cls:
                avail = "sold_out"

            city = self._clean_city(town)
            out.append({
                "start_date": start_date,
                "end_date": None,      # only start dates are published
                "start_time": None,
                "duration_text": None,
                "availability_status": avail,
                "spots_left": None,    # never published as a number
                "booking_url": None,   # booking is via the organiser contact
                "venue_name": (centre or None),
                "city": city,
                "region": self._infer_uk_region(city) if city else None,
                "notes": (f"Organiser: {organiser}" if organiser else None),
            })
        return out

    _region_cache: Dict[str, Optional[str]] = {}

    @classmethod
    def _centre_region(cls, town: str) -> Optional[str]:
        """Canonical region of a centre town via location.py (None when unmapped)."""
        k = (town or "").strip().lower()
        if k not in cls._region_cache:
            try:
                cls._region_cache[k] = _location.normalise(city=town).region
            except Exception:
                cls._region_cache[k] = None
        return cls._region_cache[k]

    UK_POSTCODE_RE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$", re.I)

    @classmethod
    def _clean_city(cls, town: Optional[str]) -> Optional[str]:
        if not town:
            return None
        t = town.strip()
        if not t or cls.UK_POSTCODE_RE.match(t):
            return None
        return t[:80]

    @staticmethod
    def _parse_date(text: str) -> Optional[str]:
        m = _DATE_RE.search(text)
        if not m:
            return None
        day, mon, yy = m.groups()
        month = _MONTHS.get(mon.lower()[:3])
        if not month:
            return None
        try:
            return f"{2000 + int(yy):04d}-{month:02d}-{int(day):02d}"
        except ValueError:
            return None

    # ------------------------------------------------------------------ #
    # CPD — pick the right row of the shared CPD-points table
    # ------------------------------------------------------------------ #
    def _extract_cpd(
        self, page: Page, course_name: str, body_text: str
    ) -> Tuple[Optional[int], bool]:
        try:
            rows = page.evaluate(r"""() => {
                const out = [];
                for (const tbl of document.querySelectorAll('table')) {
                    const head = (tbl.querySelector('thead') || {}).textContent || '';
                    if (!/CPD\s*points/i.test(head)) continue;
                    for (const tr of tbl.querySelectorAll('tbody tr')) {
                        const tds = Array.from(tr.querySelectorAll('td'))
                            .map(td => (td.textContent || '').trim());
                        if (tds.length >= 2) out.push(tds);
                    }
                }
                return out;
            }""") or []
        except Exception:
            rows = []

        points = self._match_cpd_row(rows, course_name)
        accredited = points is not None or bool(
            re.search(r"\bCPD\b|continuing professional development", body_text, re.I)
        )
        return points, accredited

    @staticmethod
    def _match_cpd_row(rows: List[List[str]], course_name: str) -> Optional[int]:
        """
        Row labels look like "ALS (two day course)", "e-ALS (one day course)",
        "NLS / OH-NLS / NLS recertification". Normalise both sides and pick
        the LONGEST label variant that appears in the course name — so
        "ALS Recertification" prefers the recert row over the plain ALS row,
        and "e-ALS" prefers e-ALS over ALS.
        """
        def norm(s: str) -> str:
            s = re.sub(r"\([^)]*\)", " ", s or "")           # drop parentheticals
            s = re.sub(r"[^a-z0-9\- ]", " ", s.lower())
            return re.sub(r"\s+", " ", s).strip()

        name = norm(course_name)
        best: Tuple[int, Optional[int]] = (0, None)  # (label_len, points)
        for row in rows:
            label, points_text = row[0], row[1]
            m = re.search(r"\d+", points_text or "")
            if not m:
                continue
            points = int(m.group(0))
            for variant in label.split("/"):
                v = norm(variant)
                if not v:
                    continue
                # match as a whole token sequence inside the course name
                if re.search(r"(?:^| )" + re.escape(v) + r"(?: |$)", name):
                    if len(v) > best[0]:
                        best = (len(v), points)
        return best[1]

    # ------------------------------------------------------------------ #
    # Description — first substantial prose paragraph, LLM last resort
    # ------------------------------------------------------------------ #
    def _extract_description(
        self,
        page: Page,
        course_name: str,
        llm_call: Callable[[str], Optional[str]],
    ) -> Optional[str]:
        try:
            paragraphs = page.evaluate(r"""() => {
                const root = document.querySelector('main, article, [role="main"]')
                             || document.body;
                return Array.from(root.querySelectorAll('p'))
                    .map(p => (p.textContent || '').replace(/\s+/g, ' ').trim())
                    .filter(t => t.length > 60);
            }""") or []
        except Exception:
            paragraphs = []

        _noise = re.compile(
            r"cookie|privacy|charity (no|number)|registered charity|sign up|"
            r"newsletter|©|\bT\s*\+?44|@resus\.org", re.I,
        )
        first = next((p for p in paragraphs if not _noise.search(p)), None)
        if first:
            return self._truncate_to_sentence(first, 320)

        if llm_call:
            try:
                text = (page.evaluate("""() => {
                    const main = document.querySelector('main, article, [role="main"]')
                                 || document.body;
                    return (main.textContent || '').replace(/\\s+/g, ' ').trim();
                }""") or "")[:4000]
                prompt = (
                    "Summarise this resuscitation training course in 30-50 words. "
                    "Return ONLY the summary text, no JSON, no prefix.\n\n"
                    f"COURSE: {course_name}\n\nPAGE BODY:\n{text}"
                )
                raw = llm_call(prompt)
                if raw:
                    raw = raw.strip().strip('"').strip("'")
                    if 40 < len(raw) < 600:
                        return raw
            except Exception as e:
                logger.warning(f"Resus: LLM description failed: {e}")
        return None

    # ------------------------------------------------------------------ #
    # Format / dates
    # ------------------------------------------------------------------ #
    @staticmethod
    def _infer_format(
        course_name: str, url: str, upcoming: List[Dict[str, Any]],
        layout: str = "none", body_text: str = "", has_direct_price: bool = False,
    ) -> Optional[str]:
        """in_person: centre-run courses (dated sessions, or a directory of
        centres, or an explicit face-to-face programme). hybrid: the blended
        e-ALS / e-ILS / ePILS (online module + face-to-face at a centre).
        online: only RCUK-sold e-learning (direct price via the Learning
        Portal). Never online merely because no dates are listed."""
        blended = bool(_BLENDED_NAME_RE.search(course_name or ""))
        if upcoming or layout in ("dated", "centres", "empty"):
            if layout == "empty" and not upcoming and not _FACE_TO_FACE_RE.search(body_text or ""):
                return None
            return "hybrid" if blended else "in_person"
        if has_direct_price:
            return "online"  # sold directly as e-learning, no centre
        if _FACE_TO_FACE_RE.search(body_text or ""):
            return "hybrid" if blended else "in_person"
        return None  # unknown -> retry next run (self-healing)

    @staticmethod
    def _end_from_duration(start_iso: Optional[str], course_name: str) -> Optional[str]:
        """'ALS: 2 Day Course' → start + 1 day. Anything else → same day/None."""
        if not start_iso:
            return None
        m = re.search(r"\b(\d)\s*[- ]?day\b", course_name, re.I)
        if m and int(m.group(1)) > 1:
            from datetime import datetime, timedelta
            try:
                d = datetime.strptime(start_iso, "%Y-%m-%d").date()
                return (d + timedelta(days=int(m.group(1)) - 1)).isoformat()
            except ValueError:
                pass
        return start_iso

    # ------------------------------------------------------------------ #
    # Region + utils
    # ------------------------------------------------------------------ #
    _UK_REGIONS: Dict[str, str] = {
        "london": "London",
        "manchester": "North West England", "liverpool": "North West England",
        "warrington": "North West England", "preston": "North West England",
        "blackpool": "North West England", "bolton": "North West England",
        "leeds": "Yorkshire and the Humber", "sheffield": "Yorkshire and the Humber",
        "york": "Yorkshire and the Humber", "doncaster": "Yorkshire and the Humber",
        "hull": "Yorkshire and the Humber", "bradford": "Yorkshire and the Humber",
        "newcastle": "North East England", "middlesbrough": "North East England",
        "sunderland": "North East England", "durham": "North East England",
        "birmingham": "West Midlands", "coventry": "West Midlands",
        "wolverhampton": "West Midlands", "stoke": "West Midlands",
        "bristol": "South West England", "exeter": "South West England",
        "plymouth": "South West England", "bath": "South West England",
        "truro": "South West England", "gloucester": "South West England",
        "cardiff": "Wales", "swansea": "Wales", "newport": "Wales",
        "wrexham": "Wales", "bangor": "Wales",
        "edinburgh": "Scotland", "glasgow": "Scotland", "aberdeen": "Scotland",
        "dundee": "Scotland", "inverness": "Scotland", "stirling": "Scotland",
        "belfast": "Northern Ireland", "derry": "Northern Ireland",
        "cambridge": "East of England", "norwich": "East of England",
        "ipswich": "East of England", "luton": "East of England",
        "chelmsford": "East of England", "peterborough": "East of England",
        "oxford": "South East England", "brighton": "South East England",
        "reading": "South East England", "southampton": "South East England",
        "portsmouth": "South East England", "guildford": "South East England",
        "milton keynes": "South East England", "canterbury": "South East England",
        "kettering": "East Midlands", "leicester": "East Midlands",
        "nottingham": "East Midlands", "derby": "East Midlands",
        "northampton": "East Midlands", "lincoln": "East Midlands",
    }

    @classmethod
    def _infer_uk_region(cls, city: str) -> Optional[str]:
        c = (city or "").lower()
        for key, val in cls._UK_REGIONS.items():
            if key in c:
                return val
        return None

    @classmethod
    def _location_for_start(cls, sessions: List[Dict[str, Any]], start_date: Optional[str]) -> Dict[str, Optional[str]]:
        """Centre/town of the availability row dated exactly start_date.
        Several rows on that date with different centres -> unknown (None)."""
        rows = [s for s in sessions if start_date and s.get("start_date") == start_date]
        return {
            "venue_name": cls._uniform([s.get("venue_name") for s in rows]),
            "city": cls._uniform([s.get("city") for s in rows]),
            "region": cls._uniform([s.get("region") for s in rows]),
        }

    @staticmethod
    def _uniform(values: List[Optional[str]]) -> Optional[str]:
        cleaned = [v for v in values if v]
        if not cleaned:
            return None
        unique = set(v.strip().lower() for v in cleaned)
        return cleaned[0] if len(unique) == 1 else None

    @staticmethod
    def _truncate_to_sentence(text: str, max_chars: int = 320) -> str:
        text = text.strip()
        if len(text) <= max_chars:
            return text
        cut = text[:max_chars]
        last_end = max(cut.rfind(p + " ") for p in (".", "!", "?"))
        if last_end > max_chars * 0.5:
            return cut[: last_end + 1].rstrip()
        return cut_at_sentence(text, max_chars) or ""
