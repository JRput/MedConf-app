"""Diabetes UK professional events (www.diabetes.org.uk), wave 4 source 169.

Listing: the "Professional diabetes conferences and events" diary table on
`/for-professionals/get-involved/conferences-and-events` (Drupal, server-rendered; the `/events` landing page named in the plan is
only three promo boxes, and `/professionals/conferences/all-events` redirects to the diary). One row per event: name (usually a
link), date text ("20 - 22 April 2027", "9-10 November 2026"), format ("In Person" / "Online"). Rows are kept only when upcoming
AND the link is a diabetes.org.uk page, because the rest of the diary are other organisers' events (EASD, PCDO, SAHF, BDA ...): they
are dropped and logged, and each of those hosts has its own terms.

TERMS STOP (Level 3, 2026-12-02): the flagship Professional Conference lives on dukpc.diabetes.org.uk, whose footer links the
Haymarket "Website Terms and Conditions" (haymarket.com/terms-and-conditions, clause 3.2): no text or data mining, screen scraping,
bots or scrapers, and no use of the material to train, test or improve any AI/LLM, without written consent. gate0.md recorded "no
terms link" for that host. So this extractor NEVER fetches dukpc.diabetes.org.uk, never stores a dukpc address, and the flagship
row is built from the www diary row alone (name, dates, city, format). Its fees, abstract deadline and venue stay absent until the
owner obtains Haymarket's written consent (then add a dukpc hop here). `DISCOVERY_ENABLED = False` keeps the shared discovery engine
from following any link off the row.

The flagship's diary link (`/for-professionals/diabetes-uk-professional-conference`) 301-redirects to dukpc, so the row's own address is
the diary URL plus a fragment: the browser lands on the diary page (www, allowed), never on dukpc.

Own-host event pages (e.g. the Diabetes in Pregnancy Conference page) are fetched with the default agent, `robots_gate.allowed()` and
the host's `Crawl-delay: 5` (robots_gate.pace). Date line, GBP registration fee ("Registration fee (including VAT) £36") and CPD
points are read deterministically. Past events and on-demand recordings are not emitted.
"""
import html as html_lib
import re
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import robots_gate
from logger import logger

from .base import BaseExtractor
from .http_fetch import fetch_html
from .tribe_events import html_to_lines

ROOT = "https://www.diabetes.org.uk"
DIARY_URL = ROOT + "/for-professionals/get-involved/conferences-and-events"
SOCIETY = "Diabetes UK"
SPECIALTY = "Diabetes & Endocrinology"

_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
_MON = "|".join(m[:3] for m in _MONTHS)
_M3 = {m[:3]: i for m, i in _MONTHS.items()}
_REGIONS = {"london": "London", "manchester": "North West England", "liverpool": "North West England", "leeds": "Yorkshire and the Humber",
            "birmingham": "West Midlands", "bristol": "South West England", "newcastle": "North East England", "glasgow": "Scotland",
            "edinburgh": "Scotland", "cardiff": "Wales", "belfast": "Northern Ireland", "cambridge": "East of England",
            "oxford": "South East England", "nottingham": "East Midlands", "sheffield": "Yorkshire and the Humber"}
_ROW_RE = re.compile(r"(?is)<tr\b[^>]*>(.*?)</tr>")
_CELL_RE = re.compile(r"(?is)<t[dh]\b[^>]*>(.*?)</t[dh]>")
_HREF_RE = re.compile(r'(?is)<a\b[^>]*href="([^"]+)"')
# a diabetes.org.uk path known to redirect to the terms-restricted conference subsite (see module docstring)
_SUBSITE_SLUGS = ("diabetes-uk-professional-conference",)
_SUBSITE_HOSTS = ("dukpc.diabetes.org.uk",)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", s or "")).replace("\xa0", " ")).strip()


def _iso(y: int, m: int, d: int) -> Optional[str]:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def parse_dates(text: str) -> Tuple[Optional[str], Optional[str]]:
    """'20 - 22 April 2027' / '28 September - 2 October 2026' / '26 November 2026' -> (start, end). An end before the start (the
    diary prints '26 - 22 November 2026') is dropped, never guessed. Pure."""
    t = _clean(text)
    m = re.search(rf"(?i)\b(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:({_MON})\w*)?\s*(?:-|–|—|to)\s*(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON})\w*\s+(20\d\d)\b", t)
    if m:
        y, mon2 = int(m.group(5)), _M3[m.group(4).lower()[:3]]
        mon1 = _M3[m.group(2).lower()[:3]] if m.group(2) else mon2
        a, b = _iso(y, mon1, int(m.group(1))), _iso(y, mon2, int(m.group(3)))
        if a and b and b < a:
            b = None
        return a, b
    m = re.search(rf"(?i)\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON})\w*\s+(20\d\d)\b", t)
    if m:
        return _iso(int(m.group(3)), _M3[m.group(2).lower()[:3]], int(m.group(1))), None
    return None, None


def split_title_city(name: str) -> Tuple[str, Optional[str]]:
    """'Diabetes UK Professional Conference 2027, Liverpool' -> (title, 'Liverpool') when the tail is a known UK city. Pure."""
    m = re.match(r"^(.*?),\s*([A-Za-z ]+)$", name)
    if m and m.group(2).strip().lower() in _REGIONS:
        return m.group(1).strip(), m.group(2).strip().title()
    return name, None


def _format(raw: str) -> Optional[str]:
    r = (raw or "").lower()
    if "online" in r or "virtual" in r:
        return "online"
    if "hybrid" in r:
        return "hybrid"
    if "person" in r:
        return "in_person"
    return None


def parse_diary(html: str, today: Optional[date] = None) -> Dict[str, Any]:
    """Diary table -> {"table_found": bool, "shells": [...], "dropped": [(title, reason)]}. Pure.

    Kept: upcoming rows linking to a diabetes.org.uk page. The terms-restricted flagship subsite becomes a `diary_only` shell whose
    address is the diary URL plus a fragment (no fetch of the subsite). Everything else is dropped with a reason."""
    today = today or date.today()
    out: Dict[str, Any] = {"table_found": False, "shells": [], "dropped": []}
    for tm in re.finditer(r"(?is)<table\b[^>]*>(.*?)</table>", html or ""):
        rows = [[c for c in _CELL_RE.findall(r)] for r in _ROW_RE.findall(tm.group(1))]
        rows = [r for r in rows if len(r) >= 2]
        if not rows or not (re.match(r"(?i)^event$", _clean(rows[0][0])) and re.match(r"(?i)^date$", _clean(rows[0][1]))):
            continue
        out["table_found"] = True
        for cells in rows[1:]:
            name = _clean(cells[0])
            start, end = parse_dates(cells[1])
            if not name or not start:
                continue
            if (end or start) < today.isoformat():
                continue                                                   # past event
            fmt = _format(cells[2]) if len(cells) > 2 else None
            hm = _HREF_RE.search(cells[0])
            href = html_lib.unescape(hm.group(1)).strip() if hm else ""
            host = urlparse(href).netloc.lower() if href.startswith("http") else (urlparse(ROOT).netloc if href.startswith("/") else "")
            path = urlparse(href).path.rstrip("/") if href else ""
            if not href:
                out["dropped"].append((name, "no link: another organiser's event"))
                continue
            title, city = split_title_city(name)
            shell: Dict[str, Any] = {"title": title, "start_date": start, "end_date": end, "event_format": fmt, "city_hint": city, "category": "conference"}
            if host in _SUBSITE_HOSTS or path.rsplit("/", 1)[-1] in _SUBSITE_SLUGS:
                slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
                shell.update({"booking_url": f"{DIARY_URL}#{slug}", "diary_only": True})
            elif host in ("www.diabetes.org.uk", "diabetes.org.uk"):
                shell["booking_url"] = f"{ROOT}{path}"
            else:
                out["dropped"].append((name, f"other organiser ({host})"))
                continue
            out["shells"].append(shell)
    return out


def parse_event_page(html: str, today: Optional[date] = None) -> Dict[str, Any]:
    """Own-host event page -> {title, start, end, start_time, end_time, format, fee, cpd, past}. Pure; every value is read, never guessed."""
    today = today or date.today()
    body = re.sub(r"(?is)<(script|style|svg|nav|header|footer)\b.*?</\1>", " ", html or "")
    lines = html_to_lines(body)
    text = " ".join(lines)
    h1 = re.search(r"(?is)<h1\b[^>]*>(.*?)</h1>", body)
    info: Dict[str, Any] = {"title": _clean(h1.group(1)) if h1 else None}
    dm = re.search(r"(?i)\b(?:took|takes|will take) place\s+([^.]{0,120}?\b\d{1,2}(?:\s*(?:-|–|to)\s*\d{1,2})?\s+(?:%s)\w*\s+20\d\d)(?:,\s*(\d{1,2}):(\d{2})\s*(?:to|-|–)\s*(\d{1,2}):(\d{2}))?" % _MON, text)
    start = end = None
    past = False
    if dm:
        start, end = parse_dates(dm.group(1))
        past = bool(re.search(r"(?i)\btook place\b", dm.group(0)))
        if dm.group(2):
            info["start_time"], info["end_time"] = f"{int(dm.group(2)):02d}:{dm.group(3)}", f"{int(dm.group(4)):02d}:{dm.group(5)}"
        info["format"] = _format(dm.group(1))
    info["start"], info["end"] = start, end
    info["past"] = past or bool(start and (end or start) < today.isoformat())
    fm = re.search(r"(?i)registration fee(?:\s*\(([^)]*)\))?\s*£\s*(\d[\d,]*(?:\.\d{1,2})?)", text)
    if fm:
        info["fee"] = {"price": float(fm.group(2).replace(",", "")), "note": (fm.group(1) or "").strip()}
    cm = re.search(r"(?i)\b(\d+(?:\.\d+)?)\s*(?:category\s*\d\s*(?:\([^)]*\)\s*)?)?CPD\s*(?:points?|credits?)", text)
    if cm:
        info["cpd"] = float(cm.group(1))
    info["on_demand"] = bool(re.search(r"(?i)recording on-demand|access the recording", text))
    return info


class DiabetesUkExtractor(BaseExtractor):
    SOURCE_TYPE = "listing"

    FORBIDDEN_HOSTS = ("dukpc.diabetes.org.uk",)   # terms-barred subsite: the abstract reader and the description reader never go there
    DISCOVERY_ENABLED = False            # never let the shared engine follow a link off a row (the flagship's links lead to a terms-restricted host)

    def __init__(self, source: Dict[str, Any]):
        super().__init__(source)
        self.verified_empty = None
        self.dropped: List[Tuple[str, str]] = []

    def _fetch(self, url: str) -> Optional[str]:
        if urlparse(url).netloc.lower().endswith("dukpc.diabetes.org.uk") or not robots_gate.allowed(url):
            logger.info(f"Diabetes UK: not fetching {url} (terms/robots)")
            return None
        robots_gate.pace(url)                                                 # Crawl-delay: 5 on www.diabetes.org.uk
        return fetch_html(url, browser=getattr(self, "browser", None))

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        self.verified_empty = None
        html = self._fetch(DIARY_URL)
        if not html:
            logger.warning("Diabetes UK: diary fetch failed")
            return []
        res = parse_diary(html)
        self.dropped = res["dropped"]
        for title, why in res["dropped"]:
            logger.info(f"Diabetes UK: dropped '{title}' ({why})")
        if not res["table_found"]:
            logger.warning("Diabetes UK: diary table not found on the page (layout change?)")
            return []
        if not res["shells"]:
            self.verified_empty = "the Diabetes UK diary table lists no upcoming Diabetes UK event"
        logger.info(f"Diabetes UK: {len(res['shells'])} upcoming shells, {len(res['dropped'])} third-party rows dropped")
        return res["shells"]

    def extract_detail(self, page, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        out: Dict[str, Any] = {"society": SOCIETY, "specialty": SPECIALTY, "event_type": "conference", "pricing_tiers": [],
                               "conference_name": shell.get("title")}
        if shell.get("start_date"):
            out["start_date"] = shell["start_date"]
        if shell.get("end_date"):
            out["end_date"] = shell["end_date"]
        city = shell.get("city_hint")
        if city:
            out["city"], out["region"] = city, _REGIONS.get(city.lower())
        if shell.get("event_format"):
            out["event_format"] = shell["event_format"]
        if shell.get("diary_only"):
            # Flagship: the diary row is the only permitted source. is_flagship is set because "Professional Conference" is the charity's
            # annual national conference but matches no title keyword.
            out["is_flagship"] = True
            out["booking_url"] = out["organiser_url"] = shell["booking_url"]      # own-host www address only, never a dukpc URL
            return out

        url = shell.get("booking_url") or ""
        out["booking_url"] = out["organiser_url"] = url
        html = self._fetch(url) if url else None
        if not html:
            return out
        info = parse_event_page(html)
        if info.get("start") and not info["past"]:
            out["start_date"], out["end_date"] = info["start"], info["end"]
        if info.get("title"):
            out["conference_name"] = info["title"]
        if info.get("start_time"):
            out["start_time"] = info["start_time"]
        if info.get("format"):
            out["event_format"] = info["format"]
        if info.get("cpd") is not None:
            out["cpd_points"], out["cpd_accredited"] = info["cpd"], True
        fee = info.get("fee")
        if fee and not info.get("on_demand") and not info["past"]:
            out["pricing_tiers"] = [{"tier_label": "Registration", "price_gbp": fee["price"], "currency": "GBP",
                                     "is_early_bird": False, "early_bird_deadline": None}]
        if re.search(r"(?i)webinar|workshop|masterclass", shell.get("title") or ""):
            out["event_type"] = "workshop"
        return out
