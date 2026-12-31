"""British Association of Endocrine and Thyroid Surgeons (BAETS) — Tribe Events family."""

import html as _html
import re
from datetime import date
from typing import Any, Callable, Dict, List, Optional

from .tribe_events import TribeEventsExtractor

# BAETS masterclasses are booked through RCS Edinburgh; the BAETS page and its Tribe record name no place (the only
# town on the BAETS page is the society's own office address in the footer). The RCSEd booking page lists the place
# per date under "Where is this event held?" (2026-12-31: 2159 / 2164 are in Birmingham, stored London / Edinburgh).
_RCSED_LINK_RE = re.compile(r'href="(https://services\.rcsed\.ac\.uk/events-courses/[A-Za-z0-9\-_/]+)"')
_WHERE_RE = re.compile(r"Where is this event held\?(.{0,6000}?)(?:How much does this event cost|Can I book online|$)",
                       re.S | re.I)
_TOWN_RE = re.compile(r"<strong>([^<]{2,60})</strong>\s*<ul[^>]*>(.*?)</ul>", re.S | re.I)
_DATE_RE = re.compile(r"\b(\d{1,2}) ([A-Z][a-z]{2}) (\d{4})\b")
_MONTHS = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun",
                                         "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}


def rcsed_place(page_html: str, start: Optional[str]) -> Optional[Dict[str, str]]:
    """{'city', 'line'} for the event's start date from an RCSEd course page, or None.
    Exactly one town must list that date (fail closed on none / several)."""
    if not page_html or not start:
        return None
    m = _WHERE_RE.search(page_html)
    if not m:
        return None
    try:
        want = date.fromisoformat(start[:10])
    except ValueError:
        return None
    hits: List[Dict[str, str]] = []
    for town, block in _TOWN_RE.findall(m.group(1)):
        town = _html.unescape(town).strip()
        for d, mon, y in _DATE_RE.findall(re.sub(r"<[^>]+>", " ", block)):
            if mon in _MONTHS and date(int(y), _MONTHS[mon], int(d)) == want:
                hits.append({"city": town, "line": f"Where is this event held? {town} {d} {mon} {y}"})
                break
    return hits[0] if len(hits) == 1 else None


def _page_text(page_html: str) -> str:
    try:
        import evidence
        return evidence.text_from_html(page_html)
    except Exception:  # noqa: BLE001
        return ""


class BaetsExtractor(TribeEventsExtractor):
    SOURCE_TYPE = "api_feed"

    API_URL = "https://www.baets.org.uk/wp-json/tribe/events/v1/events"
    SOCIETY = "BAETS"
    DEFAULT_SPECIALTY = "Surgery (General)"
    DEFAULT_CURRENCY = "GBP"

    def _fetch_rcsed(self, url: str) -> Optional[str]:
        from .http_fetch import fetch_html
        try:
            return fetch_html(url, timeout=20.0)
        except Exception:  # noqa: BLE001
            return None

    def extract_detail(self, page: Any, shell: Dict[str, Any],
                       llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        out = super().extract_detail(page, shell, llm_call)
        if shell.get("venue_name") or shell.get("city"):
            return out                                   # the Tribe venue record names the place
        links = sorted(set(_RCSED_LINK_RE.findall(shell.get("description_html") or "")))
        if len(links) != 1:
            return out
        page_html = self._fetch_rcsed(links[0]) or ""
        place = rcsed_place(page_html, shell.get("start_date"))
        if not place:
            return out
        # The booking page gives only the town: no venue name is stored (the college people book through is not
        # the place).
        out.pop("venue_name", None)
        out["city"] = place["city"]
        out["event_format"] = "in_person"
        out.setdefault("_evidence_texts", []).append(
            {"url": links[0], "identity": "strong", "kind": "subpage", "text": _page_text(page_html) or place["line"]})
        return out
