"""American Association of Gynecologic Laparoscopists (AAGL) — Tribe Events family.

aagl.org shows a "Human Verification" interstitial for the HTML listing from
runner IPs, but the Tribe JSON API answers plain HTTP. If the API is ever
challenged too, `fetch_html` falls back to the real browser automatically.
Some congress records have no API venue; their description carries a
"<dates> <year> <City>, <Country>" header that fills city/region.
"""

import json
import re
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from .tribe_events import TribeEventsExtractor, city_country_after_year


class AaglExtractor(TribeEventsExtractor):
    SOURCE_TYPE = "api_feed"

    API_URL = "https://aagl.org/wp-json/tribe/events/v1/events"
    SOCIETY = "AAGL"
    DEFAULT_SPECIALTY = "Women's Health"
    DEFAULT_CURRENCY = "USD"

    def location_from_text(self, text, shell):
        loc = city_country_after_year(text)
        return (None, loc[0], loc[1]) if loc else None

    # ------------------------------------------------------------------ #
    # Description rewrite: a save-the-date page points at the congress's own site
    # ------------------------------------------------------------------ #
    @classmethod
    def description_page_text(cls, row: Dict[str, Any], tools: Any) -> Optional[str]:
        """The event's own aagl.org page is usually enough (None: the generic path reads it). For an international
        congress it can be a save-the-date strip (title, affiliation, city) whose prose sits on the congress's own
        site, which the page prints as its "Website:" link: the Tribe record's `website` field, read from the same
        API the listing uses. That site is followed only when it is an external http(s) host, robots.txt allows it
        (PageTools, default fetch agent) and its text names the event; the identity / edition checks of the hook
        path then apply. Any trouble reading the record: None (the generic path runs)."""
        from description_pages import MIN_PROSE_CHARS, mentions_subject, prose_chars
        link = str(row.get("source_url") or row.get("booking_url") or "").split("#")[0].rstrip("/")
        start, end = str(row.get("start_date") or "")[:10], str(row.get("end_date") or row.get("start_date") or "")[:10]
        if not link or not start:
            return None
        body = tools.get(f"{cls.API_URL}?per_page={cls.PER_PAGE}&start_date={start}&end_date={end}", cache=True)
        rec = None
        try:
            data = json.loads(body) if body else None
            rec = next((e for e in (data or {}).get("events") or []
                        if str(e.get("url") or "").split("#")[0].rstrip("/") == link), None)
        except (ValueError, AttributeError):
            rec = None
        # a record that cannot be read is no reason to refuse the page: clear the flags, let the generic path run
        tools.failed, tools.refused = False, None
        if rec is None:
            return None
        own = tools.text_of_html(rec.get("description") or "")
        if prose_chars(own) >= MIN_PROSE_CHARS:
            return None
        site = str(rec.get("website") or "").strip()
        host = (urlparse(site).hostname or "").lower()
        if (not re.match(r"https?://", site, re.I) or not host or host.removeprefix("www.") == "aagl.org"
                or host.endswith(".aagl.org")):
            return None
        tools.url, tools.how = site, "extractor:aagl_event_website"
        page = tools.get(site)
        if not page:
            return None                  # robots-refused (tools.refused) or a failed fetch (tools.failed)
        text = tools.text_of_html(page)
        if text and mentions_subject(text, row.get("conference_name") or ""):
            return text
        tools.reason = "the event's website has no prose naming this event"
        return ""
