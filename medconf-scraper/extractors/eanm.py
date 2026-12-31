# extractors/eanm.py
"""
EANM (European Association of Nuclear Medicine) — Calendar of Events.

Wave 2b source. The public calendar page
(/the-eanm-community/opportunities/calendar-of-events/) is rendered client
side by the Stachethemes "Stec" event-calendar plugin, but the plugin
exposes the complete event list as a public REST endpoint:

    https://eanm.org/wp-json/stec/v5/events?per_page=100&page=N

(`X-WP-Total` = 499, 5 pages of 100 on 2026-10-03.) The endpoint is NOT
date-filtered and is ordered by publication date, so we walk every page
(<= 1 req/s), dedupe by permalink and filter to upcoming events locally.
Only ~35 of the 499 are upcoming — the rest is the archive back to 2017.

Event pages (/stec_event/<slug>/) are JS-only shells that show nothing the
API doesn't already carry (and they print dates shifted into the viewer's
timezone), so every field is built from the API record carried on the
shell. `extract_detail` therefore never needs the loaded page.

What the calendar lists is a MIX:
  * EANM's own events — the Annual Congress and ESMIT (the EANM school)
    live webinars / onsite courses. society = "EANM".
  * Third-party events other organisers asked EANM to list (UCG
    Conferences, Scientex, EMUC, MELODI, …). Owner decision (as with
    ACPGBI): list everything the calendar lists, but tag the society
    correctly — `_society()` maps the organiser from the external link
    host / title, never "EANM".

Gotchas:
  * API start/end are sloppy for third-party entries (a conference on
    4-5 Feb 2027 is stored as 11 Aug 2026 -> 5 Feb 2027). When the body
    text states an explicit date range that lies INSIDE the API range we
    narrow to it; otherwise the API dates stand.
  * `all_day` events carry T00:00 — start_time only when not all_day.
  * Description is `content.rendered` (HTML); `excerpt` holds the location
    line ("Venue, City, Country") for third-party events and just a URL /
    scratch text for EANM's own. No fees are published anywhere on these
    pages: pricing_tiers=[] unless the text says the event is free.
  * EANM's own events have empty content; the Congress description comes
    from the meta description of its microsite (eanm26.eanm.org). ESMIT
    events point at one generic landing page, so they get no description
    (a per-event template would be invented text).
"""

from __future__ import annotations

import html as html_lib
import json
import re
import time
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from playwright.sync_api import Page

from .base import BaseExtractor
from . import organiser_page as _op
from .http_fetch import fetch_html
from . import http_fetch as _http_fetch
from .specialty_classifier import classify_specialty
from .description_text import cut_at_sentence
from location import is_known_place, normalise as location_normalise
from logger import logger

API_URL = "https://eanm.org/wp-json/stec/v5/events"
PER_PAGE = 100
MAX_PAGES = 12          # hard cap; real total is 5 pages
FETCH_DELAY_S = 1.0     # <= 1 req/s
FETCH_TRIES = 3

_MONTHS = {
    m.lower()[:3]: i
    for i, m in enumerate(
        ["January", "February", "March", "April", "May", "June", "July",
         "August", "September", "October", "November", "December"], start=1)
}
_MON = r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"

# "Feb 01-02, 2027" / "February 04–05, 2027"
_RANGE_MD = re.compile(rf"\b{_MON}\s+(\d{{1,2}})\s*[–—-]\s*(\d{{1,2}}),?\s+(\d{{4}})\b", re.I)
# "04–05 February 2027"
_RANGE_DM = re.compile(rf"\b(\d{{1,2}})\s*[–—-]\s*(\d{{1,2}})\s+{_MON},?\s+(\d{{4}})\b", re.I)
# "March 30 – April 2, 2027"
_RANGE_CROSS = re.compile(
    rf"\b{_MON}\s+(\d{{1,2}})\s*[–—-]\s*{_MON}\s+(\d{{1,2}}),?\s+(\d{{4}})\b", re.I)
# "February 4, 2027"
_SINGLE_MD = re.compile(rf"\b{_MON}\s+(\d{{1,2}}),?\s+(\d{{4}})\b", re.I)

# Organiser (society) by external-link host fragment, then by title text.
_HOST_SOCIETY = [
    ("ucgconferences.com", "UCG Conferences"),
    ("utilitarianconferences.com", "UCG Conferences"),
    ("scientexconference.com", "Scientex Conferences"),
    ("stressandbehavior.com", "Stress and Behavior Conference"),
    ("emuc.org", "EMUC"),
    ("nmn-society.org", "NMN Society"),
    ("radiationcarcinogenesismelodi.com", "MELODI Association"),
    ("esmit.eanm.org", "EANM"),
    ("eanm.org", "EANM"),
]
_TITLE_SOCIETY = [
    (re.compile(r"\bPakistan Society of Nuclear Medicine\b", re.I), "Pakistan Society of Nuclear Medicine"),
    (re.compile(r"\bICPO\b"), "ICPO"),
    (re.compile(r"\bESMIT\b"), "EANM"),
    (re.compile(r"\bEANM\b"), "EANM"),
]
FALLBACK_THIRD_PARTY_SOCIETY = "Third-party organiser (EANM calendar)"

_COUNTRIES = {
    "albania", "armenia", "australia", "austria", "bahrain", "belgium", "brazil", "bulgaria",
    "canada", "china", "croatia", "cyprus", "czechia", "czech republic", "denmark", "egypt",
    "estonia", "finland", "france", "georgia", "germany", "greece", "hong kong", "hungary",
    "iceland", "india", "indonesia", "ireland", "israel", "italy", "japan", "jordan", "kenya",
    "latvia", "lithuania", "luxembourg", "malaysia", "malta", "mexico", "monaco", "morocco",
    "netherlands", "the netherlands", "new zealand", "nigeria", "norway", "oman", "pakistan",
    "poland", "portugal", "qatar", "romania", "saudi arabia", "serbia", "singapore", "slovakia",
    "slovenia", "south africa", "south korea", "spain", "sri lanka", "st. lucia", "saint lucia",
    "sweden", "switzerland", "thailand", "turkey", "türkiye", "uae", "united arab emirates",
    "uk", "united kingdom", "usa", "united states", "vietnam",
}


def _strip_html(fragment: str) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", fragment or "")
    text = re.sub(r"(?i)</(p|div|li|h\d|br)\s*>|<br\s*/?>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text).replace("\xa0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _mon(name: str) -> int:
    return _MONTHS[name.lower()[:3]]


def _safe_date(y: int, m: int, d: int) -> Optional[date]:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _parse_json_body(body: Optional[str]) -> Optional[Any]:
    """The REST body, either raw JSON (httpx) or wrapped by the browser
    fallback in <html><pre>…</pre></html>."""
    if not body:
        return None
    body = body.strip()
    if not body.startswith(("[", "{")):
        m = re.search(r"(?is)<pre[^>]*>(.*?)</pre>", body)
        if m:
            body = html_lib.unescape(m.group(1)).strip()
        else:
            body = re.sub(r"(?s)<[^>]+>", "", body).strip()
    try:
        return json.loads(body)
    except Exception:
        return None


def _api_get(url: str) -> Tuple[bool, Optional[str]]:
    """(past_end, body). past_end is True for WordPress's HTTP 400
    rest_post_invalid_page_number; body is the JSON text on a 200, else None."""
    try:
        r = httpx.get(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
                      timeout=30, follow_redirects=True)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"EANM: API transport error: {e}")
        return False, None
    if r.status_code == 400:
        data = _parse_json_body(r.text)
        if isinstance(data, dict) and data.get("code") == "rest_post_invalid_page_number":
            return True, None
    if r.status_code == 200:
        return False, r.text
    return False, None


def _landed_url(url: str) -> str:
    """FW6 (LOW 4): the URL the last fetch_html landed on - the same URL http_fetch recorded the page under (browser landing
    page, else the httpx redirect target, else the requested URL)."""
    try:
        att = getattr(_http_fetch, "_attempt", {}) or {}
        u = att.get("landed_url") or att.get("final_url")
        return u if isinstance(u, str) and u.startswith(("http://", "https://")) else url
    except Exception:  # noqa: BLE001
        return url


class EanmExtractor(BaseExtractor):
    """European Association of Nuclear Medicine — Calendar of Events (Stec REST API)."""

    SOURCE_TYPE = "api_feed"
    SPECIALTY_V2 = True

    # ------------------------------------------------------------------ #
    # Phase A — walk the REST API
    # ------------------------------------------------------------------ #

    def _fetch_page(self, page_no: int) -> Optional[List[Dict[str, Any]]]:
        """One API page: a list (possibly empty past the last page) or None
        on persistent failure. 3 tries, polite delay between attempts."""
        url = f"{API_URL}?per_page={PER_PAGE}&page={page_no}"
        for attempt in range(1, FETCH_TRIES + 1):
            # 2026-10-16: the catalogue hit exactly 500 events = 5 full pages,
            # so page 6 was requested and WordPress answered HTTP 400
            # rest_post_invalid_page_number. fetch_html drops any 4xx before
            # the parser can read the code, so the walk aborted and the
            # source went red. Read the API directly first; fall back to
            # fetch_html (browser retry) only when that gives nothing.
            past_end, body = _api_get(url)
            if past_end:
                return []
            if body is None:
                body = fetch_html(
                    url,
                    browser=getattr(self, "browser", None),
                    headers={"Accept": "application/json"},
                )
            data = _parse_json_body(body)
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and data.get("code") == "rest_post_invalid_page_number":
                return []           # walked past the end
            logger.warning(f"EANM: API page {page_no} attempt {attempt}/{FETCH_TRIES} failed")
            time.sleep(FETCH_DELAY_S * attempt)
        return None

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        today = date.today()
        records: Dict[str, Dict[str, Any]] = {}
        total_seen = 0
        for page_no in range(1, MAX_PAGES + 1):
            if page_no > 1:
                time.sleep(FETCH_DELAY_S)
            rows = self._fetch_page(page_no)
            if rows is None:
                logger.warning(f"EANM: API page {page_no} unreachable; aborting listing")
                return None         # partial walk is worse than none — keep old rows
            if not rows:
                break
            total_seen += len(rows)
            for r in rows:
                link = r.get("link") or ((r.get("guid") or {}).get("rendered"))
                if link and link not in records:
                    records[link] = r
            if len(rows) < PER_PAGE:
                break

        shells: List[Dict[str, Any]] = []
        for link, r in records.items():
            shell = self._shell_from_record(link, r, today)
            if shell:
                shells.append(shell)
        shells.sort(key=lambda s: (s["start_date"] or "9999", s["title"]))
        logger.info(f"EANM: API {total_seen} records ({len(records)} unique) -> {len(shells)} upcoming shells")
        return shells or None

    def _shell_from_record(self, link: str, r: Dict[str, Any], today: date) -> Optional[Dict[str, Any]]:
        if r.get("status") != "publish":
            return None
        meta = r.get("meta") or {}
        status = str(meta.get("event_status") or "EventScheduled")
        title = _flat(html_lib.unescape((r.get("title") or {}).get("rendered") or ""))
        if not title or status != "EventScheduled" or re.search(r"(?i)\b(cancel+ed|postponed)\b", title):
            return None

        start_raw = str(meta.get("start_date") or "")
        end_raw = str(meta.get("end_date") or "") or start_raw
        start = start_raw[:10]
        end = end_raw[:10] or start
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", start):
            return None
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):
            end = start

        content_html = (r.get("content") or {}).get("rendered") or ""
        body_text = _strip_html(content_html)
        # Narrow sloppy third-party ranges to the explicit dates in the text.
        narrowed = self._narrow_dates(body_text, start, end)
        if narrowed:
            start, end = narrowed
        if end < today.isoformat():
            return None

        all_day = bool(meta.get("all_day"))
        m_time = re.search(r"T(\d{2}:\d{2})", start_raw)
        start_time = None if all_day or not m_time or m_time.group(1) == "00:00" else m_time.group(1)

        ext = meta.get("external_link")
        ext_url = (ext.get("url") if isinstance(ext, dict) else None) or None
        if not ext_url:
            ex = _flat(_strip_html((r.get("excerpt") or {}).get("rendered") or ""))
            if re.fullmatch(r"https?://\S+", ex):
                ext_url = ex
        if ext_url and not re.match(r"https?://", ext_url, re.I):
            ext_url = "https://" + ext_url.lstrip("/")

        # Third-party entries carry the calendar's default 08:00/09:00, not a
        # time the organiser published — only EANM's own events keep a time.
        if self._society(title, ext_url or "") != "EANM":
            start_time = None

        return {
            "title": title,
            "booking_url": link,
            "source_url": link,
            "start_date": start,
            "end_date": end if end != start else None,
            "start_time": start_time,
            "description_html": content_html,
            "excerpt_raw": _flat(_strip_html((r.get("excerpt") or {}).get("rendered") or "")),
            "external_url": ext_url,
        }

    @staticmethod
    def _narrow_dates(text: str, api_start: str, api_end: str) -> Optional[Tuple[str, str]]:
        """First explicit date range in the body text that lies inside the
        API's [start, end] window (±1 day). None when nothing qualifies."""
        flat = _flat(text)
        lo = datetime.strptime(api_start, "%Y-%m-%d").date() - timedelta(days=1)
        hi = datetime.strptime(api_end, "%Y-%m-%d").date() + timedelta(days=1)
        cands: List[Tuple[int, date, date]] = []
        for m in _RANGE_MD.finditer(flat):
            mo, d1, d2, y = _mon(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
            a, b = _safe_date(y, mo, d1), _safe_date(y, mo, d2)
            if a and b and a <= b:
                cands.append((m.start(), a, b))
        for m in _RANGE_DM.finditer(flat):
            d1, d2, mo, y = int(m.group(1)), int(m.group(2)), _mon(m.group(3)), int(m.group(4))
            a, b = _safe_date(y, mo, d1), _safe_date(y, mo, d2)
            if a and b and a <= b:
                cands.append((m.start(), a, b))
        for m in _RANGE_CROSS.finditer(flat):
            m1, d1, m2, d2, y = _mon(m.group(1)), int(m.group(2)), _mon(m.group(3)), int(m.group(4)), int(m.group(5))
            a, b = _safe_date(y, m1, d1), _safe_date(y, m2, d2)
            if a and b and a <= b:
                cands.append((m.start(), a, b))
        for m in _SINGLE_MD.finditer(flat):
            a = _safe_date(int(m.group(3)), _mon(m.group(1)), int(m.group(2)))
            if a:
                cands.append((m.start(), a, a))
        for _, a, b in sorted(cands, key=lambda c: c[0]):
            if lo <= a and b <= hi:
                return a.isoformat(), b.isoformat()
        return None

    # ------------------------------------------------------------------ #
    # Description rewrite: the event's text from the same REST record the extractor reads
    # ------------------------------------------------------------------ #
    @classmethod
    def description_page_text(cls, row: Dict[str, Any], tools: Any) -> Optional[str]:
        """/stec_event/<slug>/ pages are JS-only shells (title, date, place). The text lives in the REST
        record's `content`; EANM's own events have none (-> ""), a third-party entry may point at the
        organiser's own site, whose meta description the extractor also uses (never esmit.eanm.org's
        one generic blurb)."""
        link = str(row.get("source_url") or row.get("booking_url") or "").split("#")[0]
        if not link:
            return None
        tools.url = link
        tools.how = "extractor:eanm_rest_record"
        rec = None
        for page_no in range(1, MAX_PAGES + 1):
            body = tools.get(f"{API_URL}?per_page={PER_PAGE}&page={page_no}", cache=True)
            data = _parse_json_body(body)
            if not isinstance(data, list) or not data:
                break
            rec = next((r for r in data if str(r.get("link") or "").rstrip("/") == link.rstrip("/")), None)
            if rec is not None or len(data) < PER_PAGE:
                break
        if rec is None:
            if tools.refused:
                return None
            tools.failed = True          # a lookup miss is a fetch_failed (row left alone), not "no usable text"
            tools.reason = tools.reason or "record not found in the REST listing"
            return None
        text = _strip_html((rec.get("content") or {}).get("rendered") or "")
        if len(_flat(text)) >= 80:
            return text
        ext = (rec.get("meta") or {}).get("external_link")
        ext_url = (ext.get("url") if isinstance(ext, dict) else None) or ""
        stored = {str(row.get(k) or "").rstrip("/") for k in ("organiser_url", "booking_url")}
        host = (urlparse(ext_url).netloc or "").lower()
        if ext_url and ext_url.rstrip("/") in stored and host != "esmit.eanm.org":
            page = tools.get(ext_url)
            if not page:
                return None              # robots-refused (tools.refused) or a failed fetch (tools.failed)
            if page:
                tools.url, tools.how = ext_url, "extractor:eanm_organiser_page"
                # the same identity / related-events / edition rules the generic path applies to a stored page: a
                # related-events strip naming other years or editions is not this event's own text (R2)
                reason, cleaned = tools.judge_page(row, ext_url, page)
                if reason is None:
                    return cleaned
                if reason == "fetch_failed":
                    tools.failed = True
                    return None
                if reason != "no_usable_text":
                    tools.refused = reason
                    return None
                tools.reason = "organiser page has no prose naming this event"
                return ""
        tools.reason = ("EANM calendar entry carries only title, dates and place"
                        + ("; its organiser link is the generic ESMIT page" if host == "esmit.eanm.org" else ""))
        return ""

    # ------------------------------------------------------------------ #
    # Phase B — everything derives from the API record on the shell
    # ------------------------------------------------------------------ #

    def extract_detail(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        title = shell.get("title") or ""
        body = _strip_html(shell.get("description_html") or "")
        body_flat = _flat(body)
        excerpt = shell.get("excerpt_raw") or ""
        ext_url = shell.get("external_url") or ""

        society = self._society(title, ext_url)
        own = society == "EANM"

        out: Dict[str, Any] = {
            "society": society,
            "event_type": self._event_type(title, body_flat),
            "organiser_url": ext_url or None,
        }
        if title.startswith("EANM") and "Annual Congress" in title:
            out["is_flagship"] = True

        # Location: title "(in Valencia, Spain)", then excerpt line, then body.
        out.update(self._location(title, excerpt, body))
        if own and not out.get("city"):
            out.update(self._microsite_location(ext_url))
        fmt = self._event_format(title, excerpt, body_flat, out)
        if fmt is None and out.get("city"):
            fmt = "in_person"
        # The calendar lists no online/hybrid hint: a conference/course is
        # assumed in-person (never left null — audit gate requires it).
        out["event_format"] = fmt or "in_person"
        if out["event_format"] == "online":
            for k in ("venue_name", "city", "region"):
                out.pop(k, None)

        # CPD (third-party bodies state hours/credits).
        cpd = self._cpd(body_flat)
        if cpd:
            out["cpd_accredited"] = True
            if cpd[0] is not None:
                out["cpd_points"] = cpd[0]

        # Fees: nothing published; "free" only if the text says so.
        out["pricing_tiers"] = self._pricing(body_flat)
        # FW10: a UCG Conferences event publishes its passes on its own site's /registration page, one tab per price
        # phase (Earlybird / Final / Virtual). Read every tab there; discovery's sweep of the homepage summary list (no
        # tab names: the in-person label appears twice) could only keep the Virtual rows.
        if not out["pricing_tiers"] and not own:
            ucg = self._ucg_pricing(title, ext_url)
            if ucg:
                out["pricing_tiers"], ev = ucg
                if ev:
                    out["_evidence_texts"] = ev

        # Soft fields.
        out.update(self._soft_fields(title, body, ext_url, own, llm_call, shell, society,
                                     out["event_format"], out.get("city"), out.get("region")))

        final = {k: v for k, v in out.items() if v not in (None, "")}
        if not own and ext_url and out["event_format"] != "online":
            self._organiser_wins(final, shell, ext_url)
        return final

    def _organiser_wins(self, final: Dict[str, Any], shell: Dict[str, Any], ext_url: str) -> None:
        """OA2 (owner 2026-12-12): a third-party entry (society != EANM, external organiser link) takes its dates and place
        from the organiser's own page when that page is a strong match (extractors/organiser_page.py). The API's dates for
        these entries are sloppy (see `_narrow_dates`). EANM's own events and ESMIT never reach this."""
        def _region(res: Dict[str, Any], facts: Dict[str, Any]) -> None:
            res["region"] = facts.get("country")

        _op.apply_organiser_page(
            final, ext_url, shell.get("title") or "", own_hosts=("eanm.org",), fetch=lambda u: _organiser_fetch(u), label="EANM",
            start_date=shell.get("start_date"), strict=True, after=_region, shell=shell)

    # -- helpers ---------------------------------------------------------

    @staticmethod
    def _society(title: str, ext_url: str) -> str:
        for rx, name in _TITLE_SOCIETY:
            if rx.search(title):
                # An "EANM" word inside a third-party title is not enough
                # when the link goes to an unrelated organiser.
                if name == "EANM" and ext_url:
                    host = (urlparse(ext_url).netloc or "").lower()
                    if host and "eanm.org" not in host:
                        continue
                return name
        host = (urlparse(ext_url).netloc or "").lower()
        for frag, name in _HOST_SOCIETY:
            if frag in host:
                return name
        return FALLBACK_THIRD_PARTY_SOCIETY

    @staticmethod
    def _event_type(title: str, body_flat: str = "") -> str:
        t = title.lower()
        if re.search(r"\bwebinar\b|\bworkshop\b|\bsummit\b", t) and "conference" not in t:
            return "workshop"
        if re.search(r"\b(?:is|a) (?:free,? )?(?:online )?webinar\b", body_flat[:400].lower()):
            return "workshop"
        if re.search(r"\bcourse\b|\btraining\b|\bschool\b", t):
            return "course"
        return "conference"

    @staticmethod
    def _location(title: str, excerpt: str, body: str) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        # "(in Valencia, Spain)" in the title (ESMIT onsite courses).
        m = re.search(r"\(\s*in\s+([^,()]+),\s*([^()]+?)\s*\)", title)
        if m:
            out["city"], out["region"] = m.group(1).strip(), m.group(2).strip()
            return out

        parts = [p.strip() for p in excerpt.split(",") if p.strip()] if excerpt and "http" not in excerpt else []
        if len(parts) >= 2 and len(excerpt) < 160 and not re.search(r"(?i)teams|zoom|webinar|event:", excerpt):
            if parts[-1].lower() in _COUNTRIES:
                out["region"] = parts[-1]
                out["city"] = parts[-2]
                if len(parts) >= 3:
                    out["venue_name"] = ", ".join(parts[:-2])[:200]
            else:
                # "Novotel Al Barsha, Dubai": venue + city, no country given.
                out["city"] = parts[-1]
                out["venue_name"] = ", ".join(parts[:-1])[:200]
        if "city" not in out:
            out.update(EanmExtractor._excerpt_place(excerpt))
        # Body "Venue: X" line is the most explicit venue name.
        m = re.search(r"(?im)^\W*(?:conference\s+)?venue\s*:\s*([^\n]{3,160})$", body)
        if m:
            venue = re.sub(r"\s*&\s*Online\s*$", "", m.group(1)).strip(" .")
            vparts = [p.strip() for p in venue.split(",") if p.strip()]
            if "city" not in out and len(vparts) >= 2:
                if vparts[-1].lower() in _COUNTRIES:
                    out["region"], out["city"] = vparts[-1], vparts[-2]
                    if len(vparts) >= 3:
                        out["venue_name"] = ", ".join(vparts[:-2])
                else:
                    out["city"] = vparts[-1]
                    out["venue_name"] = ", ".join(vparts[:-1])
            elif "city" not in out and len(vparts) == 1:
                out["city"] = vparts[0]
            elif "venue_name" not in out and vparts and out.get("city", "").lower() not in vparts[0].lower():
                out["venue_name"] = ", ".join(vparts[:-2] or vparts[:1])[:200]
        return out

    _STREET_WORDS = r"(?:Allee|Stra(?:ß|ss)e|Str\.|Platz|Weg|Road|Street|Avenue|Boulevard|Rue|Via|Calle|Strada)"
    _CITY_TOKENS = r"[^\W\d_][\w'\u2019.\-]*(?: [^\W\d_][\w'\u2019.\-]*){0,3}"

    @staticmethod
    def _excerpt_place(excerpt: str) -> Dict[str, Any]:
        """Place carried by the calendar's excerpt when it holds no comma.

        Shapes seen on eanm.org (2026-12-04): "Vienna"; "Val d\u2019Is\u00e8re (France)";
        "Congress Center Leipzig Seehausener Allee 1 04356 Leipzig Germany" (venue, street,
        postcode, city, country). Only these three shapes are read, so an excerpt that is a
        sentence, a link or a meeting-room note never yields a city (LESSON #93).
        """
        ex = _flat(excerpt or "")
        if not ex or "," in ex or "http" in ex or len(ex) > 160 \
                or re.search(r"(?i)teams|zoom|webinar|online|event:|tba|tbc|to be|soon|detail|announce|website|venue|location|programme|register", ex):
            return {}
        m = re.fullmatch(rf"({EanmExtractor._CITY_TOKENS}) \(([^()]+)\)", ex)
        if m and m.group(2).strip().lower() in _COUNTRIES:
            return {"city": m.group(1).strip(), "region": m.group(2).strip()}
        # a bare 1-3 word excerpt is a city only when the gazetteers know it ("Postponed", "Cancelled" are not places)
        if re.fullmatch(rf"{EanmExtractor._CITY_TOKENS}", ex) and ex.lower() not in _COUNTRIES \
                and len(ex.split()) <= 3 and is_known_place(ex):
            return {"city": ex}
        cc = "|".join(sorted((re.escape(c) for c in _COUNTRIES), key=len, reverse=True))
        m = re.fullmatch(
            rf"(?P<head>.+?)\s+(?P<zip>\d{{4,5}})\s+(?P<city>{EanmExtractor._CITY_TOKENS})\s+(?P<country>{cc})",
            ex, re.I)
        if m:
            out: Dict[str, Any] = {"city": m.group("city").strip(), "region": m.group("country").strip()}
            v = re.match(rf"(?P<venue>.+?)\s+\S+\s+{EanmExtractor._STREET_WORDS}\s*\d+\w*$", m.group("head"), re.I)
            if v:
                out["venue_name"] = v.group("venue").strip()[:200]
            return out
        return {}

    @staticmethod
    def _event_format(title: str, excerpt: str, body_flat: str, loc: Dict[str, Any]) -> Optional[str]:
        t = title.lower()
        if re.search(r"(?i)\bhybrid\b", body_flat) or re.search(r"(?i)venue\s*:[^.]{0,120}&\s*online", body_flat):
            return "hybrid"
        if re.search(r"\bwebinar\b|\bvirtual\b|\bonline\b", t) or re.search(
                r"(?i)microsoft teams|\bzoom\b|\bis a free, online\b", excerpt + " " + body_flat[:400]):
            return "online"
        if re.search(r"(?i)\bonsite\b|\bon-site\b", t) or loc.get("city") or loc.get("venue_name"):
            return "in_person"
        return None     # e.g. EANM Annual Congress: calendar doesn't say

    @staticmethod
    def _cpd(body_flat: str) -> Optional[Tuple[Optional[float], bool]]:
        if not re.search(r"(?i)\b(?:CME|CPD)\b", body_flat):
            return None
        for pat in (r"(\d{1,3})\s*(?:CPD|CME)\s*(?:hours?|credits?|points?)",
                    r"(\d{1,3})\s*(?:CPD|CME)\b",
                    r"(?:earn|gain)\s+(\d{1,3})\s+(?:continuing|credit|hours)"):
            m = re.search(pat, body_flat, re.I)
            if m:
                return float(m.group(1)), True
        return None, True

    @staticmethod
    def _pricing(body_flat: str) -> List[Dict[str, Any]]:
        if re.search(r"(?i)\bis a free,?\s+(?:online\s+)?(?:webinar|event|conference|course)\b|\bfree to attend\b",
                     body_flat):
            return [{
                "tier_label": "Registration · Free",
                "price_gbp": 0.0,
                "currency": "GBP",
                "is_early_bird": False,
                "early_bird_deadline": None,
            }]
        return []

    # ------------------------------------------------------------------ #
    # FW10: UCG Conferences registration page (third-party events)
    # ------------------------------------------------------------------ #
    _UCG_HOSTS = ("ucgconferences.com", "utilitarianconferences.com")
    _UCG_PASS_HEAD = re.compile(r"(?i)^\s*1\s*·\s*choose your pass")
    _UCG_PASS_END = re.compile(r"(?i)^\s*(?:2\s*·\s*add-?ons|order summary|continue to your details)")
    _UCG_PRICE = re.compile(r"^\s*([$€£])\s?([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)\s*$")
    _UCG_ENDS = re.compile(r"(?i)^\s*ends\s+\w+")
    _UCG_NOISE = re.compile(r"^\s*(?:[−+-]|\d{1,2})\s*$")
    # Level 2 (FW10): mandatory side items, add-on credits and trade packages are not tickets; a CME/CPD pass that
    # includes attendance is ("30 CME/CPD Credits + Attendance").
    _UCG_SIDE = re.compile(r"(?i)\bcertificate\b|\babstract\b|\breview fee\b|\bpublication\b|\bvisa\b|\bexhibit|"
                           r"\bsponsor|\bsubtotal\b|\btotal\b|\bvoucher\b")
    _UCG_CREDITS_ONLY = re.compile(r"(?i)\bcredits?\b")

    @classmethod
    def ucg_registration_url(cls, ext_url: str) -> Optional[str]:
        """https://<event>.ucgconferences.com/registration for a UCG event subdomain, else None."""
        host = (urlparse(ext_url or "").netloc or "").lower().split(":")[0]
        for h in cls._UCG_HOSTS:
            if host.endswith("." + h):
                sub = host[: -len(h) - 1]
                if sub and sub not in ("www", "register", "api"):
                    return f"https://{host}/registration"
        return None

    @classmethod
    def ucg_tab_names(cls, text: str) -> List[str]:
        """The price-phase tab names of the pass picker: the lines right above an "ends <date>" line, between the
        "1 · Choose your pass" heading and the first ticket."""
        lines = [ln.strip() for ln in (text or "").split("\n") if ln.strip()]
        start = next((i for i, ln in enumerate(lines) if cls._UCG_PASS_HEAD.match(ln)), None)
        if start is None:
            return []
        names: List[str] = []
        for i in range(start + 1, min(len(lines) - 1, start + 16)):
            if cls._UCG_ENDS.match(lines[i + 1]) and not cls._UCG_PRICE.match(lines[i]) and len(lines[i]) <= 30:
                names.append(lines[i])
        return names

    @classmethod
    def ucg_pass_tiers(cls, tab: str, text: str) -> List[Dict[str, Any]]:
        """Tickets of one tab of the pass picker (the tab's rendered page text): each '<name> / [(note)] / $N' card under
        "1 · Choose your pass", up to "2 · Add-ons" (visa letter, paper publication, co-author, rooms, breakfast) or the
        order summary (subtotal / total) - those are never read. Labels (Level 2): "In person · <tab> · <ticket>" for a
        price-phase tab, "Virtual · <ticket>" for the Virtual tab (its tickets already say Virtual; the word is not
        repeated)."""
        lines = [ln.strip() for ln in (text or "").split("\n") if ln.strip()]
        start = next((i for i, ln in enumerate(lines) if cls._UCG_PASS_HEAD.match(ln)), None)
        if start is None:
            return []
        virtual = bool(re.search(r"(?i)\bvirtual\b|\bonline\b", tab))
        tab_names = set(cls.ucg_tab_names(text))
        tiers: List[Dict[str, Any]] = []
        buf: List[str] = []          # the text lines of the card being read: name, then note / description lines
        for ln in lines[start + 1:]:
            if cls._UCG_PASS_END.match(ln):
                break
            if cls._UCG_ENDS.match(ln) or cls._UCG_NOISE.match(ln) or ln in tab_names:
                continue
            m = cls._UCG_PRICE.match(ln)
            if not m:
                buf.append(ln)
                continue
            card, buf = buf, []
            if not card:
                continue
            note = next((x for x in card[1:] if x.startswith("(") and x.endswith(")")), "")
            ticket = f"{card[0]} {note}".strip()
            if cls._UCG_SIDE.search(ticket):
                continue
            if cls._UCG_CREDITS_ONLY.search(ticket) and not re.search(r"(?i)\battendance\b", ticket):
                continue
            label = ("Virtual · " + re.sub(r"(?i)^virtual\s+", "", ticket)) if virtual else f"In person · {tab} · {ticket}"
            tiers.append({"tier_label": label, "price_gbp": float(m.group(2).replace(",", "")),
                          "currency": {"$": "USD", "€": "EUR", "£": "GBP"}[m.group(1)],
                          "is_early_bird": bool(re.search(r"(?i)\bearly", tab)) and not virtual,
                          "early_bird_deadline": None})
        return tiers

    @staticmethod
    def _names_event(title: str, text: str) -> bool:
        norm = lambda s: re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()  # noqa: E731
        t = norm(title)
        return len(t) >= 12 and t in norm(text)

    @classmethod
    def ucg_tiers_from_tabs(cls, title: str, url: str, tabs: Dict[str, str]) -> Tuple[List[Dict[str, Any]], List[dict]]:
        """(tiers, evidence texts) from {tab name: that tab's page text}. Fail closed: nothing when a tab's text does not
        name the event or when two tabs show the same pass list (the click did not switch the phase)."""
        tiers: List[Dict[str, Any]] = []
        ev: List[dict] = []
        seen_lists = []
        for tab, text in tabs.items():
            if not cls._names_event(title, text):
                logger.info(f"EANM/UCG: {url} tab {tab!r} does not name {title[:60]!r}; fees not read")
                return [], []
            lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
            s = next((i for i, ln in enumerate(lines) if cls._UCG_PASS_HEAD.match(ln)), None)
            e = next((i for i, ln in enumerate(lines) if s is not None and i > s and cls._UCG_PASS_END.match(ln)), None)
            block = tuple(lines[s:e]) if s is not None else ()
            if not block or block in seen_lists:
                logger.info(f"EANM/UCG: {url} tab {tab!r} shows no pass list of its own; fees not read")
                return [], []
            seen_lists.append(block)
            got = cls.ucg_pass_tiers(tab, text)
            for t in got:
                t["evidence_url"] = url
                t["evidence_identity"] = "strong"
            tiers.extend(got)
            # the evidence is the tab's pass picker itself ("1 · Choose your pass" up to the add-ons): the page header
            # above it (the event name "... Conference & Exhibition" reads as an exhibitor heading to fee_rules) and the
            # add-ons / order summary below it are not where a ticket price is read
            ev.append({"url": url, "identity": "strong", "kind": "subpage", "text": "\n".join(block)})
        return tiers, ev

    def _ucg_pricing(self, title: str, ext_url: str) -> Optional[Tuple[List[Dict[str, Any]], List[dict]]]:
        """FW10: read the UCG registration page's pass tabs in the run's browser (a fresh tab, closed after). robots.txt
        is respected; nothing but tab clicks (no form, no checkout). None when the page cannot be read."""
        url = self.ucg_registration_url(ext_url)
        if not url:
            return None
        cache = self.__dict__.setdefault("_ucg_cache", {})
        if url in cache:
            return cache[url]
        cache[url] = None
        try:
            import robots_gate
            if not robots_gate.allowed(url):
                return None
        except Exception:  # noqa: BLE001
            return None
        held = getattr(getattr(self, "browser", None), "page", None)
        if held is None:
            return None
        tabs: Dict[str, str] = {}
        p = ctx = None
        try:
            # the production fetch path's fresh context and its DEFAULT agent (http_fetch._fetch_via_browser): the held
            # page comes from Browser.new_page(), whose context refuses a second page
            ctx = held.context.browser.new_context(user_agent=_http_fetch.DEFAULT_USER_AGENT)
            p = ctx.new_page()
            p.goto(url, wait_until="load", timeout=30000)
            p.get_by_text("Choose your pass").first.wait_for(timeout=15000)   # the picker renders client-side
            first = p.evaluate("() => document.body.innerText") or ""
            for name in self.ucg_tab_names(first)[:4]:
                p.get_by_text(name, exact=True).first.click(timeout=5000)
                p.wait_for_timeout(1200)
                tabs[name] = (p.evaluate("() => document.body.innerText") or "")[:60000]
        except Exception as e:  # noqa: BLE001
            logger.info(f"EANM/UCG: {url} not read ({type(e).__name__}: {str(e)[:160]})")
            return None
        finally:
            for obj in (p, ctx):
                try:
                    if obj is not None:
                        obj.close()
                except Exception:  # noqa: BLE001
                    pass
        if not tabs:
            return None
        tiers, ev = self.ucg_tiers_from_tabs(title, url, tabs)
        try:
            import evidence
            if not evidence.capturing():
                ev = []
        except Exception:  # noqa: BLE001
            ev = []
        cache[url] = (tiers, ev) if tiers else None
        return cache[url]

    @staticmethod
    def _first_paragraph(body: str) -> Optional[str]:
        for line in re.split(r"\n+", body):
            line = _flat(line)
            if len(line) < 60 or line.lower().startswith(("http", "dear", "greetings")) or "@" in line:
                continue
            return cut_at_sentence(line, 450)
        return None

    def _page(self, url: str) -> str:
        """Organiser/microsite HTML, fetched once per URL per run."""
        cache = self.__dict__.setdefault("_page_cache", {})
        landed = self.__dict__.setdefault("_page_landed", {})
        if url not in cache:
            cache[url] = fetch_html(url, browser=getattr(self, "browser", None)) or ""
            landed[url] = _landed_url(url)
        elif cache[url]:
            try:                     # fix wave 3 (C2): a cached page parsed again for this event is evidence again
                import evidence
                # FW6 (LOW 4): under the URL the fetch LANDED on (as http_fetch recorded it the first time), never the
                # requested one - a redirect to the society homepage must not become the requested event page
                evidence.record_page(landed.get(url) or url, cache[url])
            except Exception:  # noqa: BLE001
                pass
        return cache[url]

    def _page_meta(self, url: str) -> Optional[str]:
        """Meta description of the event's own / organiser's landing page."""
        if not url:
            return None
        doc = self._page(url)
        m = (re.search(r'(?i)<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']{40,500})["\']', doc)
             or re.search(r'(?i)<meta[^>]+content=["\']([^"\']{40,500})["\'][^>]+name=["\']description["\']', doc))
        if not m:
            return None
        text = _flat(html_lib.unescape(m.group(1)))
        return None if re.search(r"(?i)just a moment|access denied|coming soon", text) else text

    # "The EANM'27 Congress will take place from October 9 to 13, 2027, at the Congress Center Hamburg in Hamburg,
    # Germany." - the date clause and the venue clause are both optional; the sentence is the only thing read.
    _TAKE_PLACE_RX = re.compile(
        r"will take place (?:from [^.]{3,60}?\s*,?\s*)?"
        r"(?:at (?:the )?(?P<venue>[A-Z][\w .'\u2019&-]{2,70}?) )?"
        r"in (?P<city>[A-Z][\w .'\u2019-]{1,40}?)"
        r"(?:\s*,\s*(?P<country>[A-Z][\w .'\u2019-]{2,30}?))?\s*\.(?:\s|$)")

    def _microsite_location(self, url: str) -> Dict[str, Any]:
        """EANM-run microsite (the Congress site) states 'It will take place in Vienna (Austria) on ...' or
        'will take place from <dates>, at the <venue> in <city>, <country>.' Only that sentence is read (never
        menus or footers) and the city must be a gazetteer place that location.normalise keeps as the city."""
        host = (urlparse(url or "").netloc or "").lower()
        if not host.endswith("eanm.org") or host in ("esmit.eanm.org", "www.eanm.org", "eanm.org"):
            return {}
        return self._location_from_microsite_text(_flat(_strip_html(self._page(url))))

    @classmethod
    def _location_from_microsite_text(cls, text: str) -> Dict[str, Any]:
        m = re.search(r"take place in ([A-Z][\w .'-]{2,40}?) \(([A-Z][\w .'-]{2,30})\)", text)
        if m:
            return {"city": m.group(1).strip(), "region": m.group(2).strip()}
        m = cls._TAKE_PLACE_RX.search(text)
        if not m:
            return {}
        city, country = m.group("city").strip(), (m.group("country") or "").strip() or None
        venue = (m.group("venue") or "").strip() or None
        if not is_known_place(city):
            return {}
        res = location_normalise(venue, city, country)
        if not res.city or res.city.lower() != city.lower() or not res.country:
            return {}
        if country and country.lower() not in _COUNTRIES:
            country = None
        out: Dict[str, Any] = {"city": res.city}
        if country:
            out["region"] = country
        if venue and re.search(r"(?i)\b(?:center|centre|hall|hotel|congress|convention|forum|messe|palais|palace|arena|"
                               r"university|museum|theat(?:er|re))\b", venue):
            out["venue_name"] = venue[:200]
        return out

    def _soft_fields(self, title: str, body: str, ext_url: str, own: bool,
                     llm_call: Callable[[str], Optional[str]],
                     shell: Optional[Dict[str, Any]] = None, society: str = "EANM",
                     fmt: Optional[str] = None, city: Optional[str] = None,
                     region: Optional[str] = None) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        text = body[:3000]
        description: Optional[str] = None
        specialty: Optional[str] = None

        if len(text) >= 200:
            prompt = f"""You are summarising one listing from a medical conference calendar. Extract ONLY two fields.

EVENT TITLE: {title}

LISTING TEXT:
{text}

Respond with valid JSON only, no markdown, no extra text:
{{
  "description": "concise 30-50 word summary built only from the listing text" or null,
  "specialty": "primary clinical specialty (e.g. Cardiology, Pathology, Nuclear Medicine)" or null
}}"""
            raw = llm_call(prompt)
            if raw:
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
                    try:
                        parsed = json.loads(m.group(0))
                        description = (parsed.get("description") or "").strip() or None
                        specialty = (parsed.get("specialty") or "").strip() or None
                    except Exception as e:
                        logger.warning(f"EANM soft-fields JSON parse failed: {e}")

        if not description:
            description = self._first_paragraph(body)
        if not description:
            meta = self._page_meta(ext_url)      # event microsite / organiser landing page
            host = (urlparse(ext_url or "").netloc or "").lower()
            # esmit.eanm.org carries one generic school blurb for every ESMIT event: not a summary of this event.
            description = None if host == "esmit.eanm.org" else meta

        if own:
            specialty = "Nuclear Medicine"      # EANM's own events: the whole society's field
        elif re.search(r"(?i)\bradiological society\b|\bRSNA\b", title):
            specialty = "Radiology"             # RSNA 2027 to 2030 were filed under Cardiology, the first example in the AI's question
        # Backstops are TITLE-only: these bodies are promotional boilerplate
        # (accreditation blurbs, topic lists) that mis-tag when classified.
        if not specialty and re.search(r"(?i)nuclear medicine|theranost|\bPET\b|radioligand|radiopharm|isotope", title):
            specialty = "Nuclear Medicine"
        if not specialty and re.search(r"(?i)patholog", title):
            specialty = "Pathology"
        if not specialty and re.search(r"(?i)neuroscience|neurolog", title):
            specialty = "Neurology"
        if not specialty:
            specialty = self.classify_specialty_for_source(title)

        if description and len(description) >= 40:
            result["description"] = cut_at_sentence(description, 700)
        elif description and shell is not None:
            result["description"] = description
        result["specialty"] = specialty
        return result

# OA security fix 2026-12-12: the organiser hop checks every redirect hop (organiser_page.safe_get); same headers as
# the static fetch (http_fetch.DEFAULT_HEADERS). Module level so tests can replace it.
def _organiser_fetch(url):
    from . import organiser_page as _opg
    return _opg.safe_get()(url)
