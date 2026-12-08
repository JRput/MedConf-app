"""ENT UK (ear, nose and throat surgery): events calendar at https://www.entuk.org/events/ (source 171).

The site is a server-rendered ASP.NET CMS. The events module shows a MONTH calendar (`/events/calendar/date/<year>/<month>?view=month`);
every dated event is an anchor `<a title="<title> - 18 Mar 8:00AM – 19 Mar 6:00PM 2027" class="calendar_event ..." href="/events/<id>/<slug>">`
in the day cell it starts on (multi-day events repeat in every day cell, and in every month they touch, so shells are de-duplicated by event id).
The year view and the /events/ page itself carry no richer list, so the walk is one request per month.

LISTING
- Walks MONTHS_AHEAD months from the current month (15; ENT UK publishes about 11 months ahead, so the tail is empty) at >= 1 s spacing. Past
  events (end < today) are dropped.
- The calendar class is the owning ENT UK *group* (`entukevents`, `brsjuniors-...`), NOT the event type, so ENT UK / BACO vs "Third Party" cannot
  be read from the cell. The site's own type filter works on the calendar though: `...?view=month&type=89` is "Third Party Events"
  (90 = BACO, 88 = ENT UK Events). For every month that has events a second request with `type=89` yields the third-party ids; those go through a
  clinician-relevance gate (`is_relevant_third_party`), everything else (ENT UK, BACO, group meetings) is kept. If the typed request fails, the month's rows are
  kept ungated as ENT UK-owned (fail-open, WARNING logged; Third Party events are rare and clinical). Dropped titles are logged like BOA / BAAPS do.
- robots.txt disallows 444 stale `/events/<id>/` pages individually: every event URL goes through `robots_gate.allowed()`; refused ones are skipped
  and counted in the log line.

DETAIL (`/events/<id>/<slug>`, one server-rendered page)
- two `p.module_article_metadata` lines: the date line ("18 Mar 8:00AM – 19 Mar 6:00PM 2027") and the venue line (full address, or "Virtual Event",
  or a bare region, or empty).
- the `#event` tab is a free-text page with "Registration", "Abstracts" and "CPD/CME" headings; the `#prices` tab holds the bookable ticket table
  (`table-striped`: Ticket | Advance booking | Late booking) preceded by "Advance booking is available from X until Y" sentences, plus (often) an
  editorial member / non-member grid that duplicates it. The ticket table is authoritative; the editorial grid is used only when there is none.
  "This event is free for all delegates." gives one GBP 0 tier. Dinner / reception tickets are add-ons and are not fee tiers.
- fees are GBP (read from the pound sign by `pricing_tables`; a currency is never defaulted).
"""
import html as html_lib
import re
import time
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from logger import logger

import robots_gate
from browser import has_content_shape, looks_like_challenge
from .base import BaseExtractor
from .http_fetch import fetch_html
from .pricing_tables import parse_pricing_tables
from .tribe_events import html_to_lines
from .description_text import cut_at_sentence
from .organiser import _CONTACT_RX, clean_organiser_name, find_organiser, looks_like_person

ROOT = "https://www.entuk.org"
EVENTS_URL = ROOT + "/events/"
SOCIETY = "ENT UK"
SPECIALTY = "ENT"                                   # an existing raw string in specialties.ts -> ent-otolaryngology
MONTHS_AHEAD = 15                                   # current month + 14; the site publishes ~11 months ahead
THIRD_PARTY_TYPE = 89                               # "Third Party Events" in the site's own type filter (BACO = 90, ENT UK Events = 88)
REQUEST_GAP = 1.0                                   # seconds between requests to entuk.org (robots.txt has no Crawl-delay)

_MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_MON = "|".join(_MONTHS)
_MONTH_FULL = r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"
_TIME = r"\d{1,2}:\d{2}\s*[AP]M"
_ANCHOR_RE = re.compile(r'(?is)<a\s+title="([^"]*)"\s+class="([^"]*calendar_event[^"]*)"\s+href="(/events/(\d+)/[^"#?]*)"[^>]*>(.*?)</a>')
_LEFT_RE = re.compile(rf"(?i)^(\d{{1,2}})\s+({_MON})[a-z]*\.?\s*(\d{{4}})?\s*({_TIME})?$")
_RIGHT_RE = re.compile(rf"(?i)^(?:(\d{{1,2}})\s+({_MON})[a-z]*\.?\s*)?({_TIME})?\s*(\d{{4}})?$")
_POSTCODE_RE = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b")
_ONLINE_RE = re.compile(r"(?i)\b(virtual|online|webinar|zoom|teams)\b")
_STREET_TAIL_RE = re.compile(r"\s+[A-Z][A-Za-z']+\s+(?:Road|Street|Lane|Avenue|Square|Way|Drive|Place)$")
_UK_REGION = {"london": "London", "manchester": "North West England", "stockport": "North West England", "liverpool": "North West England",
              "leeds": "Yorkshire and the Humber", "sheffield": "Yorkshire and the Humber", "york": "Yorkshire and the Humber",
              "birmingham": "West Midlands", "coventry": "West Midlands", "bristol": "South West England", "bath": "South West England",
              "newcastle": "North East England", "glasgow": "Scotland", "edinburgh": "Scotland", "aberdeen": "Scotland", "cardiff": "Wales",
              "belfast": "Northern Ireland", "cambridge": "East of England", "oxford": "South East England", "winchester": "South East England",
              "nottingham": "East Midlands", "derby": "East Midlands", "leicester": "East Midlands", "southampton": "South East England",
              "harrogate": "Yorkshire and the Humber", "stratford-upon-avon": "West Midlands"}
_REGION_NAMES = {"west midlands", "east midlands", "north west", "north east", "south west", "south east", "yorkshire", "east of england",
                 "scotland", "wales", "northern ireland", "london", "midlands", "england", "united kingdom", "uk"}
_COURSE_RE = re.compile(r"(?i)\bcourse\b|simulation|induction|skills|masterclass|viva prep|training event|study day|workshop|cadaveric|dissection")
_WEBINAR_RE = re.compile(r"(?i)\bwebinar\b")
_ADD_ON_RE = re.compile(r"(?i)\b(dinner|gala|banquet|reception|drinks)\b")
_ADD_ON_KEEP_RE = re.compile(r"(?i)\b(delegate|registration|attendance)\b")

# ── third-party relevance gate (Level 2 decision: ENT cue, or CPD cue plus a clinical cue; admin / commercial items always dropped) ──
_ENT_CUE_RE = re.compile(
    r"(?i)\bent\b|bshent|entuk|temporal bone|otolaryng|\bear[, ]+nose|\bear\b|\bnose\b|\bthroat\b|otolog|neurotolog|rhinolog|rhinoplast|laryng|\bvoice\b|head\s*(?:and|&)\s*neck|"
    r"\bthyroid|parathyroid|skull\s*base|audiolog|audio-?vestibular|\bhearing\b|deaf|cochlear|tinnitus|vestibular|balance disorder|"
    r"sleep (?:apn|surg|medicine|disorder)|\bairway|tracheo|tonsil|adenoid|sinus|facial plastic|septorhin|salivary|\bdysphagia|swallow|"
    r"paediatric ent|\bpaed ent\b|\bfrcs\b.*\b(?:orl|ent)\b|\borl\b|\bhns\b|oral cancer|maxillofacial")
_CLINICAL_CUE_RE = re.compile(r"(?i)\bsurg|\bclinical\b|\bcadaver|\bdissection|\bsimulation|\bwet[- ]?lab|\bmasterclass|\bsymposium|\bupdate\b|"
                              r"\bcpd\b|\bcme\b|\btrauma\b|\bairway\b|\bendoscop|\bresuscitation|\bcancer\b|\boncolog|\btraining\b")
_ADMIN_RE = re.compile(r"(?i)\bexhibitors?\b|\bexhibition only\b|stand booking|sponsor(?:ship)? (?:pack|meeting)|\bagm\b|annual general meeting|"
                       r"\bcommittee\b|\bboard meeting\b|\bcouncil meeting\b|\btrustees?\b|\bfundrais|\bcharity\b|\bgolf\b|\bquiz\b|\bsocial\b|"
                       r"\bball\b|\bgala\b|\bdinner\b|\bmembers'? (?:meeting|forum)\b|\bplanning meeting\b|\bit systems?\b|\bprocurement\b|\btender\b")


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(s or "")).strip()


def _iso(y: int, m: int, d: int) -> Optional[str]:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def _time24(t: Optional[str]) -> Optional[str]:
    m = re.match(r"(?i)(\d{1,2}):(\d{2})\s*([AP])M", t or "")
    if not m:
        return None
    h = int(m.group(1)) % 12 + (12 if m.group(3).upper() == "P" else 0)
    return f"{h:02d}:{m.group(2)}"


def is_relevant_third_party(title: str, teaser: str = "") -> bool:
    """A third-party row is kept only when it is a clinical ENT / head-and-neck CPD event: an ENT cue in the title (or the page's lead text) and
    no admin / commercial cue in the title, or an explicit CPD cue together with a clinical cue and no admin cue. Pure."""
    t = title or ""
    if _ADMIN_RE.search(t):
        return False
    if _ENT_CUE_RE.search(t):
        return True
    lead = teaser or ""
    return bool(_ENT_CUE_RE.search(lead) and _CLINICAL_CUE_RE.search(f"{t} {lead}")) or bool(
        re.search(r"(?i)\bcpd\b|\bcme\b", lead) and _CLINICAL_CUE_RE.search(t) and _ENT_CUE_RE.search(lead))


def parse_date_text(text: str) -> Dict[str, Optional[str]]:
    """'18 Mar 8:00AM – 19 Mar 6:00PM 2027' / '3 Dec 2026 11:30AM – 5:00PM' / '10 May 2027 8:00AM – 5:00PM' -> start/end ISO + start_time. Pure.

    The year may sit after the start date, after the end time, or both; an end date in an earlier month than the start rolls into the next year.
    Returns {} when no complete start date (day, month and year) is present."""
    text = _clean(text).replace("–", "–").replace("—", "–")
    parts = [p.strip() for p in re.split(r"\s+–\s+|\s*–\s*", text, maxsplit=1)]
    lm = _LEFT_RE.match(parts[0])
    if not lm:
        return {}
    rm = _RIGHT_RE.match(parts[1]) if len(parts) > 1 else None
    year = lm.group(3) or (rm.group(4) if rm else None)
    if not year:
        return {}
    y, mon, day = int(year), _MONTHS[lm.group(2).lower()[:3]], int(lm.group(1))
    start = _iso(y, mon, day)
    if not start:
        return {}
    end = None
    if rm and rm.group(1) and rm.group(2):
        emon = _MONTHS[rm.group(2).lower()[:3]]
        ey = y + 1 if emon < mon else y
        end = _iso(ey, emon, int(rm.group(1)))
        if end and end <= start:
            end = None
    return {"start": start, "end": end, "start_time": _time24(lm.group(4))}


def parse_month(html: str) -> List[Dict[str, Any]]:
    """Calendar month page -> one dict per distinct event id: id, url, title, start_date, end_date, start_time, classes. Pure.

    The title attribute is '<anchor text> - <date text>'; the date text is cut by removing the anchor-text prefix (titles can contain ' - ')."""
    seen: Set[str] = set()
    out: List[Dict[str, Any]] = []
    for m in _ANCHOR_RE.finditer(html or ""):
        eid = m.group(4)
        if eid in seen:
            continue
        attr = _clean(m.group(1))
        text = _clean(re.sub(r"<[^>]+>", " ", m.group(5)))
        if text and attr.lower().startswith(text.lower() + " - "):
            date_text = attr[len(text) + 3:]
        else:
            date_text = attr.rsplit(" - ", 1)[-1]
            text = text or attr.rsplit(" - ", 1)[0]
        d = parse_date_text(date_text)
        if not d.get("start"):
            logger.info(f"ENT UK: event {eid} {text!r} has no parsable date ({date_text!r}) - skipped")
            continue
        seen.add(eid)
        out.append({"id": eid, "url": ROOT + m.group(3).rstrip("/"), "title": text, "start_date": d["start"], "end_date": d["end"],
                    "start_time": d.get("start_time"), "classes": m.group(2).split()})
    return out


def parse_third_party_ids(html: str) -> Set[str]:
    """Event ids on a `?type=89` month page. Pure."""
    return {e["id"] for e in parse_month(html)}


def month_url(year: int, month: int, third_party: bool = False) -> str:
    return f"{ROOT}/events/calendar/date/{year}/{month}?view=month" + (f"&type={THIRD_PARTY_TYPE}" if third_party else "")


def month_sequence(today: date, count: int = MONTHS_AHEAD) -> List[Tuple[int, int]]:
    y, m = today.year, today.month
    seq = []
    for _ in range(count):
        seq.append((y, m))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return seq


def split_place(raw: Optional[str]) -> Dict[str, Any]:
    """Venue line -> venue_name / city / region / event_format. Pure.

    'Medical Education Centre for UCLH, 250 Euston Road, Euston, London NW1 2PB' -> venue 'Medical Education Centre for UCLH', city London.
    'The Derby Conference Centre London Road, Derby, DE24 8UX' -> venue 'The Derby Conference Centre', city Derby ('London Road' is a street).
    'Virtual Event on Teams' -> online. 'West Midlands' / 'TBC' / '' -> no venue (a region or placeholder is not a venue)."""
    raw = _clean(raw)
    raw = re.sub(r"(?i),?\s*\b(?:UK|United Kingdom)\b\.?$", "", raw).strip(" ,")
    if not raw or re.fullmatch(r"(?i)tbc|tba|to be (?:confirmed|announced)", raw):
        return {}
    if _ONLINE_RE.search(raw) and len(raw) < 50:
        return {"event_format": "online"}
    if raw.lower() in _REGION_NAMES:
        return {"event_format": "in_person", "region": raw.title()}
    out: Dict[str, Any] = {"event_format": "in_person"}
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    pc_idx = next((i for i, p in enumerate(parts) if _POSTCODE_RE.search(p)), None)
    city = None
    if pc_idx is not None:
        stripped = _POSTCODE_RE.sub("", parts[pc_idx]).strip()
        city = stripped if stripped else (parts[pc_idx - 1] if pc_idx > 0 else None)
        rest = parts[:pc_idx] if not stripped else parts[:pc_idx]
    else:
        rest = parts
        city = parts[-1] if len(parts) > 1 and parts[-1].lower() in _UK_REGION else None
    if city:
        city = re.sub(r"(?i)^(?:west|east|north|south)\s+", "", city) if city.lower() in ("westminster",) else city
        out["city"] = city.title() if city.islower() else city
        out["region"] = _UK_REGION.get(city.lower(), "United Kingdom")
        if rest and rest[-1].lower() == city.lower():
            rest = rest[:-1]
    venue = rest[0] if rest else None
    if venue:
        venue = _STREET_TAIL_RE.sub("", venue).strip()
        venue = re.sub(rf"(?i)\s+in\s+{re.escape(city)}$", "", venue) if city else venue
        if re.match(r"^\d+[A-Za-z]?\s", venue) and len(rest) > 1:          # lead part is a street number: the next part names the place
            venue = rest[1]
        out["venue_name"] = venue[:200]
    return out


def _tab(html: str, tab_id: str) -> str:
    m = re.search(rf'(?is)<div[^>]*\bid="{tab_id}"[^>]*>(.*?)(?=<div role="tabpanel"|<p><a href="/events">|\Z)', html or "")
    return m.group(1) if m else ""


def _lines(html: str) -> List[str]:
    html = re.sub(r"(?is)<(script|style|svg)\b.*?</\1>", " ", html or "")
    html = re.sub(r"\s*<sup>\s*(.*?)\s*</sup>", r"\1", html)                # 15<sup>th</sup> -> 15th
    return html_to_lines(html)


def _date_from_phrase(s: str, ref_year: Optional[int] = None) -> Optional[str]:
    m = re.search(rf"(?i)(\d{{1,2}})\s*(?:st|nd|rd|th|t\s*h)?\s*({_MONTH_FULL})\.?,?\s*(20\d\d)?", s)
    if not m:
        return None
    mon = _MONTHS[m.group(2).lower()[:3]]
    year = int(m.group(3)) if m.group(3) else ref_year
    return _iso(year, mon, int(m.group(1))) if year else None


def parse_ticket_table_dates(prices_html: str) -> Dict[str, str]:
    """'Advance booking is available from 4 November 2026 until 14 January 2027.' -> {'advance booking': '2027-01-14', 'late booking': ...}
    (the END date of each band; the Advance band's end is the early-bird deadline). Pure."""
    out: Dict[str, str] = {}
    text = " ".join(_lines(prices_html))
    for m in re.finditer(r"(?i)\b(advance|late|standard|early bird|on[- ]the[- ]day)\s+booking\s+is\s+available\s+from\s+(.+?)\s+until\s+(.+?)(?=\.\s|\.$|$)", text):
        end = _date_from_phrase(m.group(3))
        if end:
            out[f"{m.group(1).lower()} booking"] = end
    return out


_GENERIC_SECTIONS = {"prices", "price", "ticket prices", "tickets", "registration fees", "fees", "registration"}
_PRICE_WORDS = {"price", "prices", "fee", "fees", "cost", "amount", "ticket price"}


def _clean_category(cat: str) -> str:
    """Ticket name without the event name / year that ENT UK appends: '(Head & Neck Spring Meeting 2027)', ', BSO Annual Meeting 2027',
    ' for Annual meeting 2027', ' - SFO 2027 Webinar'. Pure."""
    cat = re.sub(r"\s*\([^()]*\b20\d\d\)\s*$", "", cat)
    cat = re.sub(r",\s*[^,]*\b20\d\d\s*$", "", cat)
    cat = re.sub(r"\s+for\s+[^,]*\b20\d\d\s*$", "", cat)
    cat = re.sub(r"\s+-\s+[^-]*\b20\d\d\b[^-]*$", "", cat)
    return cat.strip(" -,")


def _zero_ticket_tiers(table_html: str) -> List[Dict[str, Any]]:
    """Rows of a ticket table priced at exactly £0.00 (member-only free places): `pricing_tables` drops zero prices, the page states them. Pure."""
    head = re.search(r"(?is)<thead>(.*?)</thead>", table_html)
    cols = [_clean(re.sub(r"<[^>]+>", " ", c)) for c in re.findall(r"(?is)<th[^>]*>(.*?)</th>", head.group(1))] if head else []
    cols = [c for c in cols if c.lower() != "ticket"]
    out: List[Dict[str, Any]] = []
    for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", table_html):
        cells = [_clean(re.sub(r"<[^>]+>", " ", c)) for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)]
        if len(cells) < 2 or not cells[0]:
            continue
        name = _clean_category(cells[0])
        if _ADD_ON_RE.search(name) and not _ADD_ON_KEEP_RE.search(name):
            continue
        for k, cell in enumerate(cells[1:]):
            if re.fullmatch(r"£\s*0(?:\.0+)?", cell):
                col = cols[k] if k < len(cols) and cols[k].lower() not in _PRICE_WORDS else None
                out.append({"tier_label": " · ".join(x for x in ("Registration", name, col) if x)[:200], "price_gbp": 0.0, "currency": "GBP",
                            "is_early_bird": bool(col and re.search(r"(?i)advance|early", col)), "early_bird_deadline": None})
    return out


def parse_fee_tiers(prices_html: str, event_text: str = "", today: Optional[date] = None) -> List[Dict[str, Any]]:
    """Fee tiers of an ENT UK event page (GBP only when the page shows a pound sign). Pure.

    1. 'free for all delegates' -> one GBP 0 tier.  2. The bookable ticket table (`table-striped`), Advance / Late columns -> 'Registration · <ticket> ·
    <column>' tiers; dinner / reception tickets are not fee tiers.  3. No ticket table: the editorial grids of the Prices tab.  4. No prices tab: a
    single 'the £500 fee' sentence in the event text -> 'Registration · Course fee'."""
    prices_html = prices_html or ""
    tiers: List[Dict[str, Any]] = []
    flat = " ".join(_lines(prices_html))
    if re.search(r"(?i)\bfree\s+(?:for\s+all\s+delegates|to\s+attend|of\s+charge)\b|\bno\s+charge\b|\bfree\s+event\b", flat) and not re.search(r"£\s*\d", flat):
        return [{"tier_label": "Registration · All delegates", "price_gbp": 0.0, "currency": "GBP", "is_early_bird": False, "early_bird_deadline": None}]
    tables = re.findall(r'(?is)<table[^>]*class="[^"]*table-striped[^"]*"[^>]*>.*?</table>', prices_html)
    band_ends = parse_ticket_table_dates(prices_html)
    source_html = ("<h2>Prices</h2>\n" + "\n".join(tables)) if tables else prices_html
    for t in parse_pricing_tables(source_html, max_tiers=300):
        segs = [x.strip() for x in t["tier_label"].split(" · ")]
        if segs[0].lower() in _GENERIC_SECTIONS:
            segs[0] = "Registration"
        else:
            segs = ["Registration"] + segs
        if len(segs) > 2 and segs[-1].lower() in _PRICE_WORDS:                 # single 'Ticket | Price' table: the column is not a timeframe
            segs = segs[:-1]
        if len(segs) < 2:
            continue
        if _ADD_ON_RE.search(segs[1]) and not _ADD_ON_KEEP_RE.search(segs[1]):
            continue
        segs[1] = _clean_category(segs[1]) or segs[1]
        t = dict(t, tier_label=" · ".join(segs)[:200])
        frame = segs[-1].lower()
        if t.get("is_early_bird") and not t.get("early_bird_deadline"):
            t["early_bird_deadline"] = band_ends.get(frame) or band_ends.get("advance booking")
        if not t.get("is_early_bird"):
            t["early_bird_deadline"] = None
        tiers.append(t)
    for table in tables:
        tiers.extend(_zero_ticket_tiers(table))
    seen, uniq = set(), []
    for t in tiers:
        key = (t["tier_label"], t["price_gbp"])
        if key not in seen:
            seen.add(key)
            uniq.append(t)
    if uniq:
        return uniq
    m = re.search(r"(?i)(?:\bfee\s+(?:is|of)\s+£\s*(\d[\d,]*(?:\.\d\d)?)|£\s*(\d[\d,]*(?:\.\d\d)?)\s+(?:registration\s+|course\s+)?fee\b)", event_text or "")
    if m:
        price = float((m.group(1) or m.group(2)).replace(",", ""))
        return [{"tier_label": "Registration · Course fee", "price_gbp": price, "currency": "GBP", "is_early_bird": False, "early_bird_deadline": None}]
    return []


def parse_abstract(event_lines: List[str], today: Optional[date] = None) -> Dict[str, Any]:
    """The 'Abstracts' heading of the Event tab -> abstract_deadline / abstract_open. Pure. 'have now closed' -> open False, no deadline."""
    today = today or date.today()
    try:
        i = next(k for k, l in enumerate(event_lines) if re.match(r"(?i)^(?:call for )?abstracts?\s*:?$", l))
    except StopIteration:
        i = None
    chunk_lines = event_lines[i + 1:i + 6] if i is not None else []
    if i is None:
        chunk_lines = [l for l in event_lines if re.search(r"(?i)abstract submission deadline|deadline[^.]{0,40}abstract", l)][:2]
    chunk = " ".join(chunk_lines)
    for stop in ("CPD/CME", "Programme", "Sponsors"):
        chunk = chunk.split(stop)[0]
    if not chunk:
        return {}
    if re.search(r"(?i)\b(?:now )?closed\b", chunk):
        note = re.search(r"[^.]*\bclosed\b[^.]*\.?", chunk)
        return {"abstract_open": False, "abstract_deadline_note": _clean(note.group(0))[:160] if note else "Call for abstracts has closed"}
    m = re.search(r"(?i)deadline[^.]{0,80}?(\d{1,2}\s*(?:st|nd|rd|th|t\s*h)?\s*" + _MONTH_FULL + r"\.?,?\s*20\d\d)", chunk)
    if m:
        iso = _date_from_phrase(m.group(1))
        if iso:
            return {"abstract_deadline": iso, "abstract_open": iso >= today.isoformat()}
    return {}


_LOGISTICS_RE = re.compile(r"(?i)registration (?:will|is|portal|opens?)|save the date|click here|download the|more information will|^(?:please )?(?:note|join us)\b[^.]{0,80}"
                           r"(?:take place|will be held)|will take place (?:on|in|at)|is taking place|refreshments|@|©|cookie")


def _description(event_html: str, title: str) -> Optional[str]:
    """First real paragraph of the Event tab: a descriptive one if there is one, else the first paragraph that is long enough. Pure."""
    paras: List[str] = []
    for pm in re.finditer(r"(?is)<p\b[^>]*>(.*?)</p>", event_html or ""):
        txt = _clean(re.sub(r"(?is)<[^>]+>", " ", re.sub(r"\s*<sup>\s*(.*?)\s*</sup>", r"\1", pm.group(1))))
        txt = re.sub(r"\s+([.,;:])", r"\1", txt)
        if len(txt) >= 80 and txt != title and not re.search(r"(?i)registration (?:will|is|portal)|save the date|more information will|@|©|cookie|click here|post-event survey|attendance certificate|sponsoring this event|excellent benefits|ENT UK community", txt):
            paras.append(txt)
    pick = next((t for t in paras if not _LOGISTICS_RE.search(t)), paras[0] if paras else None)
    if not pick:
        return None
    if len(pick) <= 380:
        return pick
    cut = pick[:380]
    idx = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[:idx + 1] if idx >= 150 else cut_at_sentence(pick, 380) or ""


def parse_event_page(html: str, today: Optional[date] = None) -> Dict[str, Any]:
    """One /events/<id>/<slug> page -> the detail dict (title, dates, place, fees, abstract, CPD, description). Pure."""
    today = today or date.today()
    out: Dict[str, Any] = {}
    tm = re.search(r'(?is)<h1 class="module_article_title"[^>]*>(.*?)</h1>', html or "")
    if tm:
        out["title"] = _clean(re.sub(r"<[^>]+>", " ", tm.group(1)))
    meta = [_clean(re.sub(r"<[^>]+>", " ", m)) for m in re.findall(r'(?is)<p class="module_article_metadata"[^>]*>(.*?)</p>', html or "")]
    d = parse_date_text(meta[0]) if meta else {}
    if d.get("start"):
        out["start_date"], out["end_date"], out["start_time"] = d["start"], d.get("end"), d.get("start_time")
    out.update(split_place(meta[1] if len(meta) > 1 else None))
    event_html = _tab(html, "event")
    event_lines = _lines(event_html)
    event_text = " ".join(event_lines)
    out["pricing_tiers"] = parse_fee_tiers(_tab(html, "prices"), event_text, today)
    out.update(parse_abstract(event_lines, today))
    cm = re.search(r"(?i)\b(\d+(?:\.\d+)?)\s*CPD\s*(?:points?|credits?)|(\d+(?:\.\d+)?)\s*points?\s*awarded", event_text)
    if cm:
        out["cpd_points"], out["cpd_accredited"] = float(cm.group(1) or cm.group(2)), True
    desc = _description(event_html, out.get("title") or "")
    if desc:
        out["description"] = desc
    if re.search(r"(?i)\b(?:sold out|fully booked|no (?:places|tickets) (?:remaining|available))\b", event_text):
        out["is_sold_out"] = True
    return out


def usable_loaded_page(page) -> Optional[Any]:
    """The browser page handed to extract_detail, or None when it is an error / challenge / empty page. Pure-ish."""
    if page is None:
        return None
    try:
        if str(getattr(page, "url", "") or "").startswith("chrome-error"):
            return None
        html = page.content()
    except Exception:  # noqa: BLE001
        return None
    return page if has_content_shape(html) and not looks_like_challenge(html) else None


_ORGANISED_BY_RX = re.compile(r"(?is)<strong>\s*Organi[sz]ed\s+by\s*:?\s*</strong>(.*?)(?:<br|</p>|</div>|</li>|<strong|$)")
_CONTACT_WORD_RX = re.compile(r"(?i)\b(?:team|secretariat|office|admin\w*|events?|bookings?|desk|support)\b")


def _squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def organiser_of_page(html: str) -> Optional[str]:
    """The organisation behind an ENT UK event page: the CPD box line 'Organised by: <contact> of <organisation>'
    ("Events Team of ENT UK" -> ENT UK; "Organised by: ENT UK"; a third party's "<name> of <society>"). A contact label or
    a person before ' of ' is dropped in favour of the organisation after it; a name that carries no organisation word
    on its own side of ' of ' ("Royal College of Surgeons") is kept whole. Falls back to the shared page helper (JSON-LD,
    labelled lines). None when nothing organisation-like is named. Pure."""
    m = _ORGANISED_BY_RX.search(html or "")
    if m:
        text = re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))).strip()
        head, sep, tail = text.partition(" of ")
        if sep and (_CONTACT_WORD_RX.search(head) or looks_like_person(head) or _CONTACT_RX.search(head)
                    or _squash(head) in _squash(tail) or _squash(tail) in _squash(head)):
            text = tail
        got = clean_organiser_name(text, SOCIETY)
        if got:
            return got
    return find_organiser(html, {}, SOCIETY)


class EntUkExtractor(BaseExtractor):

    SOURCE_TYPE = "listing"

    def _get(self, url: str) -> Optional[str]:
        """robots-checked, paced fetch of an entuk.org page; None when disallowed or unreachable."""
        if not robots_gate.allowed(url):
            return None
        robots_gate.pace(url)
        gap = REQUEST_GAP - (time.monotonic() - getattr(self, "_last_hit", 0.0))
        if gap > 0:
            time.sleep(gap)
        self._last_hit = time.monotonic()
        return fetch_html(url, browser=getattr(self, "browser", None))

    def _get_month(self, url: str, tries: int = 3) -> Optional[str]:
        """A calendar month page, retried (a browser-fallback fetch occasionally returns a half-rendered or empty page): it counts as fetched only
        when it contains the calendar grid, even if that grid has no events."""
        for attempt in range(tries):
            html = self._get(url)
            if html and "calendar_week" in html:
                return html
            if html is None and not robots_gate.allowed(url):
                return None
            if attempt + 1 < tries:
                time.sleep(2.0 * (attempt + 1))
        return None

    def _lead_text(self, url: str) -> str:
        """First 600 characters of a third-party event's own description, to judge relevance when the title alone is not enough."""
        html = self._get(url)
        return (_description(_tab(html or "", "event"), "") or "")[:600] if html else ""

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        today = date.today()
        events: Dict[str, Dict[str, Any]] = {}
        third_party: Set[str] = set()
        gate_all_months: Set[Tuple[int, int]] = set()
        fetched = failed = 0
        for y, m in month_sequence(today):
            html = self._get_month(month_url(y, m))
            if html is None:
                failed += 1
                logger.warning(f"ENT UK: month {y}-{m:02d} fetch failed")
                continue
            fetched += 1
            month_events = parse_month(html)
            for e in month_events:
                events.setdefault(e["id"], e)
            if month_events:
                tp = self._get_month(month_url(y, m, third_party=True))
                if tp is None:
                    # Level 2 rationale: Third Party events on this calendar are rare (zero today) and clinical, so on a
                    # failed filter request keeping the month's rows ungated (fail-open on ENT UK's own rows, e.g. the
                    # "Leadership Webinar") is the lesser error than dropping them for lacking an ENT word.
                    logger.warning(f"ENT UK: third-party filter unavailable for {y}-{m:02d}; rows kept ungated")
                    gate_all_months.add((y, m))
                else:
                    third_party |= parse_third_party_ids(tp)
        if not fetched:
            logger.warning("ENT UK: no calendar month could be fetched")
            return None
        shells: List[Dict[str, Any]] = []
        dropped: List[str] = []
        robots_refused = 0
        for e in events.values():
            if (e["end_date"] or e["start_date"]) < today.isoformat():
                continue
            if not robots_gate.allowed(e["url"]):
                robots_refused += 1
                continue
            if e["id"] in third_party and not is_relevant_third_party(e["title"]):
                lead = self._lead_text(e["url"]) if not _ADMIN_RE.search(e["title"]) else ""
                if not is_relevant_third_party(e["title"], lead):
                    dropped.append(e["title"])
                    logger.info(f"ENT UK: dropped off-topic third-party row: {e['title']!r}")
                    continue
            kinds = " ".join(e["classes"]).lower()
            category = "webinar" if _WEBINAR_RE.search(e["title"]) else ("course" if ("courses" in kinds or _COURSE_RE.search(e["title"])) else "conference")
            shells.append({"title": e["title"], "booking_url": e["url"], "source_url": e["url"], "start_date": e["start_date"],
                           "end_date": e["end_date"], "start_time": e["start_time"], "category": category,
                           "third_party": e["id"] in third_party})
        shells.sort(key=lambda s: (s["start_date"], s["title"]))
        logger.info(f"ENT UK: {len(shells)} upcoming shells from {fetched} months ({failed} failed); {len(dropped)} third-party rows dropped; "
                    f"{robots_refused} urls refused by robots.txt")
        return shells

    def extract_detail(self, page, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        url = shell.get("booking_url") or ""
        html = None
        if url and robots_gate.allowed(url):
            html = fetch_html(url, browser=getattr(self, "browser", None), loaded_page=usable_loaded_page(page))
        if not html and page is not None and usable_loaded_page(page) is not None:
            html = page.content()
        parsed = parse_event_page(html or "")
        title = shell.get("title") or parsed.get("title") or ""
        category = shell.get("category")
        webinar = category == "webinar" or bool(_WEBINAR_RE.search(title))
        out: Dict[str, Any] = {"society": SOCIETY, "specialty": SPECIALTY, "pricing_tiers": parsed.get("pricing_tiers") or [],
                               "event_type": "workshop" if webinar else ("course" if category == "course" else "conference")}
        for k in ("start_date", "end_date", "start_time", "venue_name", "city", "region", "event_format", "description", "cpd_points",
                  "cpd_accredited", "abstract_deadline", "abstract_deadline_note", "abstract_open", "is_sold_out"):
            if parsed.get(k) is not None:
                out[k] = parsed[k]
        if not out.get("start_date"):
            out["start_date"], out["end_date"] = shell.get("start_date"), shell.get("end_date")
        if not out.get("start_time") and shell.get("start_time"):
            out["start_time"] = shell["start_time"]
        if webinar and not out.get("event_format"):
            out["event_format"] = "online"
        if shell.get("third_party"):
            out["organiser_url"] = url
        org = organiser_of_page(html or "")
        if org:
            out["organiser_name"] = org           # what the page itself names (a Third Party event's real organiser)
        for t in out["pricing_tiers"]:
            t["evidence_url"], t["evidence_identity"] = url, "own_page"
        if out.get("venue_name") or out.get("city"):
            out["venue_evidence_url"], out["venue_evidence_identity"] = url, "own_page"
        if out.get("abstract_deadline") or out.get("abstract_deadline_note") or out.get("abstract_open") is True:
            out["abstract_evidence_url"], out["abstract_evidence_identity"] = url, "own_page"
        return out
