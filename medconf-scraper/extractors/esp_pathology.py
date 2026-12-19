"""European Society of Pathology (ESP) — Tribe Events family.

The API record has no venue for most events; the description opens with a
header line "<Title> <dates> <City>, <Country>" and sometimes "Venue: ...".
Fees are listed as "Registration Fees / ESP Members* ... / EUR 380" lines.
"""

import re
from .tribe_events import TribeEventsExtractor, city_country_after_year, html_to_lines
from logger import logger

# "We are pleased to announce the EScoP Course on Haematopathology to take place from 6 – 9 March 2026 in Oslo"
_ANNOUNCE_RE = re.compile(r"pleased to announce the\s+(.{4,120}?)\s+to take place\b(.{0,60})", re.I | re.S)
_COMMON_WORDS = {"escop", "esp", "course", "courses", "on", "of", "in", "the", "and", "for", "to", "pathology",
                 "european", "school", "society", "advanced", "basic", "tutorial", "slide", "seminar", "update", "2026",
                 "2027", "2028"}


def announces_other_course(title: str, start_date: str, text: str) -> bool:
    """18 Dec 2026 batch-1 check: the Lung and Thymic (4328) and Uropathology (4331) pages carry, word for word, the
    Haematopathology course's text (Oslo, March 2026, its fee list). A page whose own announcement names a course that
    shares no distinctive word with this event's title, or is dated in an earlier year, describes another course: its
    fees are not this event's."""
    m = _ANNOUNCE_RE.search(text or "")
    if not m:
        return False
    words = lambda s: {w for w in re.findall(r"[a-z]{3,}", s.lower()) if w not in _COMMON_WORDS}
    named, own = words(m.group(1)), words(title or "")
    if named and own and not (named & own):
        return True
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", m.group(2))]
    return bool(years and start_date and max(years) < int(start_date[:4]))


class EspPathologyExtractor(TribeEventsExtractor):
    SOURCE_TYPE = "api_feed"

    API_URL = "https://www.esp-pathology.org/wp-json/tribe/events/v1/events"
    SOCIETY = "ESP"
    DEFAULT_SPECIALTY = "Pathology"
    DEFAULT_CURRENCY = "EUR"
    PREFER_DEFAULT_SPECIALTY = True   # every ESP event is pathology ("Perinatal" etc. must not retag)

    def location_from_text(self, text, shell):
        loc = city_country_after_year(text)
        v = re.search(r"\bVenue:\s*(.+)", text)
        venue = v.group(1) if v else None   # trimmed by clean_prose_venue downstream
        if not (loc or venue):
            return None
        return venue, (loc[0] if loc else None), (loc[1] if loc else None)

    def extract_detail(self, page, shell, llm_call):
        out = super().extract_detail(page, shell, llm_call)
        text = " ".join(html_to_lines(shell.get("description_html") or ""))
        if out.get("pricing_tiers") and announces_other_course(shell.get("title") or "", shell.get("start_date") or "",
                                                               text):
            logger.info(f"  ESP: fees not read - the page describes another course ({shell.get('title')!r})")
            out.pop("pricing_tiers", None)
        return out
