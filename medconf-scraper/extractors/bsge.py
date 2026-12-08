"""BSGE (British Society for Gynaecological Endoscopy) events: WordPress family subclass.

The calendar mixes BSGE's own events with other bodies' ("Non-BSGE Events": RCOG World Congress 2027 in Kuala Lumpur, third-party
conferences). Each event page carries a details table (Start Date, End Date, Location, Website, Name, Email). The organiser of an
event BSGE only lists is read from that table (Brief F item 5):
  1. the Website host, when it belongs to a body we know (rcog.org.uk -> Royal College of Obstetricians and Gynaecologists);
  2. else the Name cell, only when it names an ORGANISATION (a society, college, company ...), never a person or a contact label
     ("Events Team", "Secretariat"); a person's name is not stored.
BSGE's own events print no organiser: `organiser_name` stays unset (the site never credits BSGE just for listing the event).
"""
import html as _html
import re
from typing import Any, Callable, Dict, Optional

from .organiser import _ORG_WORD_RX, clean_organiser_name, organiser_from_host
from .wordpress_generic import WordPressGenericExtractor

_ROW_RX = re.compile(r"(?is)<tr[^>]*>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>\s*</tr>")
_CONTACT_LABEL_RX = re.compile(r"(?i)\b(?:team|secretariat|office|admin\w*|support|enquir\w*|events?|bookings?|registration|desk)\b")


def _cell(html: str) -> str:
    h = re.sub(r'(?is)<div class="d-block[^>]*>.*?</div>', " ", html)           # the mobile duplicate of the value
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def event_table(html: str) -> Dict[str, Dict[str, str]]:
    """The `eventinfotable` rows as {label.lower(): {"text": ..., "href": ...}}. Pure."""
    m = re.search(r'(?is)<table[^>]*class="[^"]*eventinfotable[^"]*"[^>]*>(.*?)</table>', html or "")
    out: Dict[str, Dict[str, str]] = {}
    for rm in _ROW_RX.finditer(m.group(1) if m else ""):
        label = _cell(rm.group(1)).lower()
        href = re.search(r'(?is)href="([^"]+)"', rm.group(2))
        out[label] = {"text": _cell(rm.group(2)), "href": _html.unescape(href.group(1)) if href else ""}
    return out


def organiser_from_table(html: str) -> Optional[str]:
    """The organiser a non-BSGE event page names in its details table, else None. Pure."""
    t = event_table(html)
    site = (t.get("website") or {}).get("href") or (t.get("website") or {}).get("text") or ""
    name = organiser_from_host(site)
    if name:
        return name
    raw = (t.get("name") or {}).get("text") or ""
    n = clean_organiser_name(raw)
    if n and _ORG_WORD_RX.search(n) and not _CONTACT_LABEL_RX.search(n):
        return n
    return None


class BsgeExtractor(WordPressGenericExtractor):
    SOURCE_TYPE = "listing"

    LISTING_URL = "https://www.bsge.org.uk/event/"
    SOCIETY = "BSGE"
    DEFAULT_SPECIALTY = "Obstetrics & Gynaecology"
    PREFER_DEFAULT_SPECIALTY = True
    DEFAULT_CURRENCY = "GBP"

    def detail_from_html(self, html: str, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        out = super().detail_from_html(html, shell, llm_call)
        org = organiser_from_table(html)
        if org:
            out["organiser_name"] = org
        return out
