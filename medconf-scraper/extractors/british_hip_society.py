"""British Hip Society (britishhipsociety.com): meetings listed by the EasyDNNnews events module (DotNetNuke CMS).

Listing `/meetings/events` is server-rendered and shows every upcoming event as one `bhs-event-card`: a date tile (day / month / year),
the title link to `/meetings/events/<slug>`, a calendar line (`dd/mm/yyyy [HH:MM] - dd/mm/yyyy [HH:MM]`, UK day-first) and a location
line. No pagination. Past events drop off the list. Paths containing `/ctl/` (DotNetNuke control URLs) are disallowed by robots.txt and
are never followed.

Detail `/meetings/events/<slug>`: an info aside (Date & Time / Location / Organised by), an article body (`bhs-article-copy`) holding the
prose and ONE declared call-to-action link to the real registrar ("Find out more" -> rsm.ac.uk for the Trauma Symposium, "Meeting
details" -> bhsmeeting.com for the Annual Meeting), and a venue section.

Registrars are followed ONLY through that declared link, only when `robots_gate.allowed()` permits, and a registrar page is used only
when it names this edition's dates (provenance `strong`):
  * RSM event page: tabbed `m-price-table` grids (Member / Non-Member bands, one `<details>` per category, Day 1 / Day 2 cells).
  * bhsmeeting.com (Wix, MedX Events): the "Ticket Prices" link is a PDF holding two grids ("Option 1: In-Person" with 9 price columns,
    "Option 2: Live-stream" with 6), each row one attendee category. The PDF is accepted only when its "Friday 12th March" line matches
    the weekday of the event's last day.
Abstract status and venue are left to the shared pipeline (`_ensure_submission_info` / discovery), which stamps its own provenance.
"""
import html as html_lib
import re
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import money
import robots_gate
from logger import logger

from .abstract_classifier import _default_fetcher, pdf_bytes_to_text
from .base import BaseExtractor
from .http_fetch import fetch_html
from .tribe_events import html_to_lines
from .description_text import cut_at_sentence

ROOT = "https://britishhipsociety.com"
LISTING_URL = ROOT + "/meetings/events"
SOCIETY = "BHS"
SPECIALTY = "Trauma & Orthopaedics"

_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
_M3 = {m[:3]: i for m, i in _MONTHS.items()}
_MON_RX = "|".join(m[:3] for m in _MONTHS)
_UK_CITIES = {"london": "London", "manchester": "North West England", "liverpool": "North West England", "leeds": "Yorkshire and the Humber",
              "birmingham": "West Midlands", "bristol": "South West England", "newcastle": "North East England", "glasgow": "Scotland",
              "edinburgh": "Scotland", "cardiff": "Wales", "belfast": "Northern Ireland", "cambridge": "East of England",
              "oxford": "South East England", "nottingham": "East Midlands", "sheffield": "Yorkshire and the Humber",
              "harrogate": "Yorkshire and the Humber", "aberdeen": "Scotland"}
_POSTCODE_RX = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b")
_ONLINE_RX = re.compile(r"(?i)\b(online|virtual|webinar|zoom|teams)\b")
_CTA_RX = re.compile(r"(?i)find out more|meeting details|regist|book|ticket|more information|website|event page")
_UK_DATE_RX = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d{1,2}:\d{2}))?")
_TILE_MON = {m[:3]: i for m, i in _MONTHS.items()}


def _clean(s: Optional[str]) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _iso(y: int, m: int, d: int) -> Optional[str]:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


# ── listing ──────────────────────────────────────────────────────────────────────────────────────────────────
def parse_event_dates(text: str, tile: Optional[Tuple[int, str, int]] = None) -> Dict[str, Optional[str]]:
    """'01/02/2027 08:30 - 02/02/2027 18:00' / '10/03/2027 - 12/03/2027' -> start/end/start_time. UK day-first; when the listing's date
    tile (day, month-abbrev, year) is given the start must equal it (a month-first reading is tried, otherwise {}: fail closed). Pure."""
    found = _UK_DATE_RX.findall(text or "")
    if not found:
        return {}

    def read(day_first: bool) -> Optional[Dict[str, Optional[str]]]:
        pts = []
        for a, b, y, t in found[:2]:
            d, m = (int(a), int(b)) if day_first else (int(b), int(a))
            iso = _iso(int(y), m, d)
            if not iso:
                return None
            pts.append((iso, t))
        start, st = pts[0]
        end = pts[1][0] if len(pts) > 1 else None
        if end and end < start:
            return None
        return {"start_date": start, "end_date": end if end and end != start else None, "start_time": st or None}

    tile_iso = None
    if tile:
        tile_iso = _iso(tile[2], _TILE_MON.get(tile[1][:3].lower(), 0), tile[0]) if _TILE_MON.get(tile[1][:3].lower()) else None
    for day_first in (True, False):
        got = read(day_first)
        if got and (tile_iso is None or got["start_date"] == tile_iso):
            return got
    return {}


def parse_listing(html: str, today: Optional[date] = None) -> List[Dict[str, Any]]:
    """`bhs-event-card` blocks -> shells (upcoming only, own `/meetings/events/<slug>` pages only, never `/ctl/`). Pure."""
    today = today or date.today()
    shells: List[Dict[str, Any]] = []
    seen = set()
    for chunk in re.split(r'(?i)<div class="bhs-event-card\b', html or "")[1:]:
        chunk = re.split(r"(?i)<!--\s*ArticleEnd", chunk)[0]
        am = re.search(r'(?is)<h3\b[^>]*>\s*<a\s+[^>]*href="([^"]+)"[^>]*>(.*?)</a>', chunk)
        if not am:
            continue
        url = urljoin(LISTING_URL, html_lib.unescape(am.group(1)).strip())
        title = _clean(am.group(2))
        pu = urlparse(url)
        if "/ctl/" in pu.path.lower() or not pu.netloc.endswith("britishhipsociety.com") or "/meetings/events/" not in pu.path or not title:
            continue
        tile = re.search(r'(?is)class="[^"]*display-4[^"]*"[^>]*>\s*(\d{1,2})\s*<.*?text-uppercase"[^>]*>\s*([A-Za-z]+)\s*<.*?class="small"[^>]*>\s*(20\d\d)\s*<', chunk)
        cal = re.search(r'(?is)fa-calendar-days[^>]*></i>(.*?)</div>', chunk)
        dates = parse_event_dates(_clean(cal.group(1)) if cal else "",
                                  (int(tile.group(1)), tile.group(2), int(tile.group(3))) if tile else None)
        if not dates.get("start_date"):
            logger.warning(f"BHS: no usable date for {title!r}; dropped")
            continue
        if (dates.get("end_date") or dates["start_date"]) < today.isoformat() or re.search(r"(?i)cancel", title):
            continue
        if url in seen:
            continue
        seen.add(url)
        loc = re.search(r'(?is)fa-location-dot[^>]*></i>(.*?)</div>', chunk)
        shells.append({"title": title, "booking_url": url, **dates, "venue_raw": _clean(loc.group(1)) if loc else None})
    return shells


# ── place ────────────────────────────────────────────────────────────────────────────────────────────────────
def split_place(raw: Optional[str], hint: Optional[str] = None) -> Dict[str, Any]:
    """'Royal Society of Medicine, 1 Wimpole St, Marylebone, London, W1G 0AE, United Kingdom' -> venue 'Royal Society of Medicine', city
    London, region London. 'Manchester Central Petersfield M2 3GX' -> city Manchester; `hint` (a short line of the event's own article
    that starts with the same words, e.g. 'Manchester Central Convention Centre') supplies the venue name. Pure."""
    raw = _clean(raw)
    if not raw:
        return {}
    if _ONLINE_RX.search(raw) and len(raw) < 40:
        return {"event_format": "online"}
    txt = re.sub(r"(?i),?\s*\b(united kingdom|uk)\b\s*$", "", _POSTCODE_RX.sub("", raw)).strip(" ,")
    out: Dict[str, Any] = {"event_format": "in_person"}
    parts = [p.strip() for p in txt.split(",") if p.strip()]
    city = next((c for p in reversed(parts) for c in _UK_CITIES if re.search(rf"\b{c}\b", p, re.I)), None)
    if city:
        out["city"] = city.title()
        out["region"] = _UK_CITIES[city]
    venue = parts[0] if parts and not re.match(r"\d", parts[0]) and not (len(parts) == 1 and parts[0].lower() == city) else None
    if hint and venue:
        first_two = " ".join(venue.split()[:2]).lower()
        if hint.lower().startswith(first_two) and len(hint) <= 80:
            venue = hint
    if venue:
        out["venue_name"] = venue[:200]
    return out


# ── registrar dates / link ─────────────────────────────────────────────────────────────────────────────────────
def page_names_dates(text: str, start: Optional[str], end: Optional[str]) -> bool:
    """True when `text` states this edition's dates: '10th - 12th March 2027', '10-12 March 2027' or the start day alone
    ('Mon 1 Feb 2027'). Pure."""
    try:
        s = date.fromisoformat(start or "")
        e = date.fromisoformat(end) if end else s
    except ValueError:
        return False
    mon = rf"(?:{s.strftime('%b')}\w*)"
    sfx = r"(?:st|nd|rd|th)?"
    t = re.sub(r"\s+", " ", text or "")
    single = rf"\b{s.day}{sfx}\s+{mon}\s+{s.year}\b"
    if re.search(single, t, re.I):
        return True
    if e != s and e.month == s.month:
        return bool(re.search(rf"\b{s.day}{sfx}\s*(?:-|–|to)\s*{e.day}{sfx}\s+{mon}\s+{s.year}\b", t, re.I))
    return False


def declared_link(article_html: str) -> Optional[str]:
    """The article's one external call-to-action link (registration / 'find out more' / 'meeting details'), or None. Pure."""
    for m in re.finditer(r'(?is)<a\b[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>', article_html or ""):
        href = html_lib.unescape(m.group(1)).strip()
        host = urlparse(href).netloc.lower()
        if host.endswith("britishhipsociety.com") or "/ctl/" in href.lower() or re.search(r"(?i)facebook|twitter|linkedin|instagram|x\.com|mailto", host):
            continue
        if _CTA_RX.search(_clean(m.group(2))):
            return href
    return None


# ── fee grids ─────────────────────────────────────────────────────────────────────────────────────────────────
_CATS = [("Member consultant", r"^MEMBER CONSULTANT\b"),
         ("Member trainee CT1/ST9, allied health professional, nurse or scientist", r"^MEMBER TRAINEE\b"),
         ("Non-member consultant", r"^NON-MEMBER CONSULTANT\b"),
         ("Non-member trainee CT1/ST9, allied health professional, nurse or scientist", r"^NON-MEMBER TRAINEE\b"),
         ("Medical student / FY doctor", r"^MEDICAL STUDENT\b")]
_AMT_LINE_RX = re.compile(r"^£\s*\d[\d,]*(?:\.\d{1,2})?$")


def _deadline_year(day: int, mon: int, start: date) -> int:
    """Year of an early/mid deadline stated without one: the latest date not after the event's start."""
    return start.year if date(start.year, mon, day) <= start else start.year - 1


def parse_ticket_pdf(text: str, start_iso: str, end_iso: Optional[str]) -> List[Dict[str, Any]]:
    """BHS annual meeting ticket-price PDF text -> GBP tiers. Pure; [] unless the PDF's 'Friday 12th March' line matches the event's last
    day (weekday + day + month), five category rows carry 9 (in-person) or 6 (live-stream) prices and the three timeframe headers exist."""
    try:
        start = date.fromisoformat(start_iso)
        last = date.fromisoformat(end_iso) if end_iso else start
    except (TypeError, ValueError):
        return []
    lines = [re.sub(r"\s+", " ", l).strip() for l in (text or "").splitlines() if l.strip()]
    flat = " ".join(lines)
    ic = re.search(r"INSTRUCTIONAL COURSE\s+(\w+day)\s+(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)", flat)
    if not ic or ic.group(1).lower() != last.strftime("%A").lower() or int(ic.group(2)) != last.day \
            or _M3.get(ic.group(3)[:3].lower()) != last.month:
        return []
    heads = re.findall(r"(EARLY|MID|LATE)\s+(before|after)\s+(\d{1,2})\s+([A-Za-z]{3})", flat)
    seen_h: Dict[str, str] = {}
    for kind, rel, d, mon in heads:
        if kind not in seen_h and _M3.get(mon.lower()):
            seen_h[kind] = f"{rel} {int(d)} {mon.title()} {_deadline_year(int(d), _M3[mon.lower()], start)}"
    if set(seen_h) != {"EARLY", "MID", "LATE"}:
        return []
    frames = [("EARLY", "Early bird, " + seen_h["EARLY"], True), ("MID", "Mid, " + seen_h["MID"], False), ("LATE", "Late, " + seen_h["LATE"], False)]
    early_iso: Optional[str] = None
    for kind, rel, d, mon in heads:
        if kind == "EARLY" and rel == "before" and _M3.get(mon.lower()):
            early_iso = date(_deadline_year(int(d), _M3[mon.lower()], start), _M3[mon.lower()], int(d)).isoformat()
            break

    rows: List[Tuple[str, List[float]]] = []
    i = 0
    while i < len(lines):
        cat = next((name for name, rx in _CATS if re.match(rx, lines[i])), None)
        if not cat:
            i += 1
            continue
        i += 1
        while i < len(lines) and not _AMT_LINE_RX.match(lines[i]) and not any(re.match(rx, lines[i]) for _, rx in _CATS):
            i += 1                                              # wrapped label lines
        nums: List[float] = []
        while i < len(lines) and _AMT_LINE_RX.match(lines[i]):
            m = money.parse_amount(lines[i])
            if not m or m.currency != "GBP":
                return []
            nums.append(m.amount)
            i += 1
        rows.append((cat, nums))
    in_person = [r for r in rows if len(r[1]) == 9]
    live = [r for r in rows if len(r[1]) == 6]
    if len(in_person) != 5 or len(live) != 5 or len(rows) != 10 or "Single Day attendance" not in flat:
        return []
    tiers: List[Dict[str, Any]] = []

    def add(section: str, cat: str, vals: List[float]) -> None:
        for (_, fl, early), amt in zip(frames, vals):
            tiers.append({"tier_label": f"{section} · {cat} · {fl}", "price_gbp": amt, "currency": "GBP",
                          "is_early_bird": early, "early_bird_deadline": early_iso if early else None})

    for cat, v in in_person:                                    # columns: 3-day (E,M,L) | single day (E,M,L) | instructional course (E,M,L)
        add("In-person · 3-day meeting", cat, v[0:3])
        add("In-person · Single day", cat, v[3:6])
        add("In-person · Instructional course", cat, v[6:9])
    for cat, v in live:                                         # columns: 3-day (E,M,L) | instructional course (E,M,L)
        add("Live-stream · 3-day meeting", cat, v[0:3])
        add("Live-stream · Instructional course", cat, v[3:6])
    pm = re.search(r"BOMFA x BHS PARALLEL\s+MEETING\s+(\w+DAY)\s+(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s*£\s*(\d+)\s*\(Medical Students\)\s*\|\s*£\s*(\d+)\s*\(FY/SHO/CT\)", flat, re.I)
    if pm:
        for cat, amt in (("Medical students", pm.group(4)), ("FY / SHO / CT doctors", pm.group(5))):
            tiers.append({"tier_label": f"BOMFA x BHS parallel meeting ({pm.group(2)} {pm.group(3).title()}) · {cat}", "price_gbp": float(amt),
                          "currency": "GBP", "is_early_bird": False, "early_bird_deadline": None})
    return tiers


def parse_rsm_tickets(html: str) -> List[Dict[str, Any]]:
    """RSM event page 'Tickets' section -> GBP tiers: `o-tabs__tab` per band (Member / Non-Member), one `<details>` per category,
    `m-price-table__item` cells (price + small label 'Day 1' / 'Lunch (optional)'). Lunch is an add-on, emitted once per band when every
    category shows the same price. 'Early Bird pricing available until <date>' marks the prices as early-bird. Pure; [] with no grid."""
    em = re.search(r"(?i)early bird pricing available until\s+(\d{1,2})\s+([A-Za-z]+)\s+(20\d\d)", html or "")
    deadline = _iso(int(em.group(3)), _M3.get(em.group(2)[:3].lower(), 0) or 0, int(em.group(1))) if em else None
    early_txt = f" (early bird until {int(em.group(1))} {em.group(2)[:3].title()} {em.group(3)})" if deadline else ""
    tiers: List[Dict[str, Any]] = []
    for tab in re.split(r'(?i)<section class="o-tabs__tab"', html or "")[1:]:
        band_m = re.search(r'(?is)<h3 class="o-tabs__title">(.*?)</h3>', tab)
        if not band_m:
            continue
        band = "Non-member" if re.search(r"(?i)non", band_m.group(1)) else "Member"
        lunches: Dict[str, float] = {}
        ncat = 0
        for det in re.split(r"(?i)<details\b", tab)[1:]:
            det = det.split("</details>")[0]
            sm = re.search(r"(?is)<summary\b[^>]*>(.*?)</summary>", det)
            cat = re.sub(r"\s*-\s*", "-", _clean(re.sub(r"(?is)<svg.*?</svg>", "", sm.group(1)))) if sm else ""
            items = re.findall(r'(?is)<div class="m-price-table__item">\s*(.*?)\s*<small class="m-price-table__label">(.*?)</small>', det)
            if not cat or not items:
                continue
            ncat += 1
            for price_txt, lab in items:
                m = money.parse_amount(_clean(price_txt))
                label = _clean(re.sub(r"(?is)<em>.*?</em>", "", lab))
                if not m or m.currency != "GBP" or m.high is not None:
                    continue
                if re.match(r"(?i)lunch", label):
                    lunches.setdefault(cat, m.amount)
                    continue
                if not re.match(r"(?i)day \d+$", label):
                    continue
                tiers.append({"tier_label": f"{band} · {cat} · {label}{early_txt}", "price_gbp": m.amount, "currency": "GBP",
                              "is_early_bird": bool(deadline), "early_bird_deadline": deadline})
        if ncat and len(lunches) == ncat and len(set(lunches.values())) == 1:
            tiers.append({"tier_label": f"{band} · All categories · Optional lunch (per day)", "price_gbp": next(iter(lunches.values())),
                          "currency": "GBP", "is_early_bird": False, "early_bird_deadline": None})
    return tiers


# ── detail page ────────────────────────────────────────────────────────────────────────────────────────────────
def parse_event_page(html: str) -> Dict[str, Any]:
    """BHS event detail HTML -> {title (og:title), when, where, organiser, article_html, lines}. Pure."""
    def info(label: str) -> Optional[str]:
        m = re.search(rf'(?is)bhs-event-info-label">\s*{label}\s*</span>\s*<strong>(.*?)</strong>', html or "")
        return _clean(m.group(1)) if m else None

    og = re.search(r'(?is)<meta property="og:title" content="([^"]+)"', html or "")      # the page has no <h1>; the title is an <h2>
    art = re.search(r'(?is)<div class="bhs-article-copy">(.*?)</div>\s*<div class="clear_content">', html or "")
    article = art.group(1) if art else ""
    return {"title": _clean(og.group(1)) if og else None, "when": info(r"Date &amp; Time"), "where": info("Location"),
            "organiser": info("Organised by"), "article_html": article,
            "lines": [l for l in html_to_lines(article) if l]}


def _description(lines: List[str]) -> Optional[str]:
    for l in lines:
        if len(l) < 70 or re.match(r"(?i)^(about the event|registration|find out more|meeting details)", l):
            continue
        if len(l) <= 400:
            return l
        cut = l[:400]
        idx = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        return cut[:idx + 1] if idx >= 150 else cut_at_sentence(l, 400) or ""
    return None


def _registrar_description(lines: List[str], title: str) -> Optional[str]:
    """First 80-500 char line of the registrar page sharing at least two distinctive words with the event title. Pure."""
    words = {w for w in re.findall(r"[a-z]{3,}", title.lower()) if w not in {"the", "and", "20"}}
    for l in lines[:60]:
        if 80 <= len(l) <= 500 and len(words & set(re.findall(r"[a-z]{3,}", l.lower()))) >= 2 and not re.search(r"(?i)cookie|©|login", l):
            return l
    return None


def event_type_for(title: str) -> str:
    if re.search(r"(?i)webinar|workshop|masterclass|study day", title):
        return "workshop"
    if re.search(r"(?i)\bcourse\b", title):
        return "course"
    return "conference"


class BritishHipSocietyExtractor(BaseExtractor):

    SOURCE_TYPE = "listing"

    def _fetch(self, url: str) -> Optional[str]:
        return fetch_html(url, browser=getattr(self, "browser", None))

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        html = self._fetch(LISTING_URL)
        if not html or "bhs-event-card" not in html and "bhs-events-list" not in html:
            logger.warning("BHS: events listing not fetched or not the events module")
            return []
        shells = parse_listing(html)
        logger.info(f"BHS: {len(shells)} upcoming events listed")
        return shells

    # -- registrar --------------------------------------------------------------------------------------------
    def _fetch_registrar(self, link: str, return_to: str) -> Optional[str]:
        """Registrar page HTML. fetch_html first; when it reports nothing (rsm.ac.uk answers httpx with 403 and its browser fallback
        misreads the page as a challenge) a plain browser navigation is used, and the browser is put back on the event's own page so the
        pipeline steps that follow (submission info, discovery) read the BHS page, not the registrar's."""
        html = self._fetch(link)
        if html and len(html) > 3000:
            return html
        b = getattr(self, "browser", None)
        if b is None:
            return html
        try:
            b.navigate(link)
            b.page.wait_for_timeout(2500)
            html = b.page.content()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"BHS: registrar navigation failed for {link}: {e}")
            html = None
        try:
            b.navigate(return_to)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"BHS: could not return to {return_to}: {e}")
        return html

    def _registrar(self, link: str, shell: Dict[str, Any], start: Optional[str], end: Optional[str], return_to: str) -> Dict[str, Any]:
        """Follow the row's declared registration link (never a guessed one). Returns {tiers, description, note}."""
        res: Dict[str, Any] = {"tiers": [], "description": None}
        if not robots_gate.allowed(link):
            logger.info(f"BHS: registrar {link} disallowed by robots; fees left absent")
            return res
        robots_gate.pace(link)
        html = self._fetch_registrar(link, return_to)
        if not html:
            return res
        text = " ".join(html_to_lines(re.sub(r"(?is)<(script|style|svg)\b.*?</\1>", " ", html)))
        if not page_names_dates(text, start, end):
            logger.info(f"BHS: registrar {link} does not name {start}..{end}; not used")
            return res
        res["description"] = _registrar_description(html_to_lines(re.sub(r"(?is)<(script|style|svg)\b.*?</\1>", " ", html)), shell.get("title") or "")
        host = urlparse(link).netloc.lower()
        tiers: List[Dict[str, Any]] = []
        evidence = link
        if "rsm.ac.uk" in host:
            tiers = parse_rsm_tickets(html)
        else:
            pdf = None
            for m in re.finditer(r'(?is)<a\b[^>]*href="([^"]+\.pdf[^"]*)"[^>]*>(.*?)</a>', html):
                if re.search(r"(?i)ticket|price|fee|rates", _clean(m.group(2))):
                    pdf = urljoin(link, html_lib.unescape(m.group(1)))
                    break
            if pdf and robots_gate.allowed(pdf):
                robots_gate.pace(pdf)
                got = _default_fetcher(pdf)
                if got and got[0] == "pdf":
                    tiers = parse_ticket_pdf(pdf_bytes_to_text(got[1]), start or "", end)
                    evidence = pdf
            elif pdf:
                logger.info(f"BHS: ticket PDF {pdf} disallowed by robots; fees left absent")
        for t in tiers:
            t["evidence_url"], t["evidence_identity"] = evidence, "strong"
        res["tiers"] = tiers
        return res

    # -- detail -----------------------------------------------------------------------------------------------
    def extract_detail(self, page, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        url = shell.get("booking_url") or ""
        html = ""
        try:
            html = page.content() if page is not None else ""
        except Exception:  # noqa: BLE001
            html = ""
        if "bhs-event-info" not in html:
            html = fetch_html(url, browser=getattr(self, "browser", None), loaded_page=page) or html
        info = parse_event_page(html)
        title = info["title"] or shell.get("title") or ""
        out: Dict[str, Any] = {"society": SOCIETY, "specialty": SPECIALTY, "conference_name": title,
                               "event_type": event_type_for(title)}
        dates = parse_event_dates(info["when"] or "")
        start = dates.get("start_date") or shell.get("start_date")
        end = dates.get("end_date") or shell.get("end_date")
        if start:
            out["start_date"] = start
        if end:
            out["end_date"] = end
        if dates.get("start_time"):
            out["start_time"] = dates["start_time"]

        hint = next((l for l in info["lines"] if len(l) <= 80 and info["where"] and l.lower().startswith(" ".join(info["where"].split()[:2]).lower())), None)
        out.update(split_place(info["where"] or shell.get("venue_raw"), hint))
        if re.search(r"(?i)\bannual (?:scientific )?meeting\b", title):
            out["is_flagship"] = True
        desc = _description(info["lines"])

        link = declared_link(info["article_html"])
        if link:
            out["organiser_url"] = link
            out["booking_url"] = link
            reg = self._registrar(link, shell, start, end, url)
            if reg["tiers"]:
                out["pricing_tiers"] = reg["tiers"]
            desc = desc or reg["description"]
        if desc:
            out["description"] = desc
        return out
