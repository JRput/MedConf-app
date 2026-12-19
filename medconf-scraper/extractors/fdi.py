"""FDI World Dental Federation events: constants-only family subclass.

The site is Drupal 10 (not WordPress): one `<article class="node--type-event">`
teaser per event on /all-events, links are root-level slugs, ?page=N pager.
"""
import re

from .wordpress_generic import WordPressGenericExtractor


class FdiExtractor(WordPressGenericExtractor):
    SOURCE_TYPE = "listing"

    LISTING_URL = "https://www.fdiworlddental.org/all-events"
    SOCIETY = "FDI"
    DEFAULT_SPECIALTY = "Dentistry"
    PREFER_DEFAULT_SPECIALTY = True
    DEFAULT_CURRENCY = "EUR"
    CARD_SPLIT_RE = re.compile(r"<article\b[^>]*node--type-event")
    EVENT_LINK_RE = re.compile(r"^/(?!all-events)[a-z0-9][a-z0-9-]*/?$")
    ONLINE_CATEGORY_RE = re.compile(r"CE programme", re.I)     # webinars; the card's place line is the speaker's country

    # Most "CE programme" items are webinars, but some are lectures given in person: the event page then says
    # "In Person" on its own line under the category and names the city under "Location" (flag 2026-12-18,
    # 'Urgences odontologiques', Ouagadougou, was stored as online).
    _IN_PERSON_LINE_RE = re.compile(r"^\s*in[\s-]person\s*$", re.I)

    def detail_from_html(self, html, shell, llm_call):
        # an in-person CE lecture: the card's place line is still the speaker's country, so the page's own
        # "Location" decides the place
        if self.ONLINE_CATEGORY_RE.search(shell.get("category") or "") and re.search(
                r">\s*In[\s-]Person\s*<", html or "", re.I):
            shell = {**shell, "venue_raw": None}
        return super().detail_from_html(html, shell, llm_call)

    def online_category(self, category, lines):
        if any(self._IN_PERSON_LINE_RE.match(ln or "") for ln in (lines or [])[:200]):
            return False
        return super().online_category(category, lines)
