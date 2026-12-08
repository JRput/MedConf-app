"""Event format fixer — online / in_person / hybrid.

Brief F4 (LINC, 2026-12-08): a booking-button label ("Book online for this event") is not a
statement about the event's format. Call-to-action phrases are removed before the keyword test.
"""

from __future__ import annotations
import re
from typing import Callable, Optional, Tuple

# Call-to-action / transaction wording: the word "online" there describes HOW TO BOOK or pay, never
# where the event happens ("Book online for this event", "Register online", "Pay online",
# "online booking", "online registration form" ...).
_CTA_VERB = (r"(?:book(?:ing)?|register(?:ing)?|registration|reserve|apply|application|pay(?:ment)?|"
             r"enrol(?:l)?(?:ment)?|buy|purchase|order|sign[- ]?up|submit|renew|complete|download|view|"
             r"check[- ]?out|donate|subscribe)")
_CTA_RE = re.compile(
    rf"\b{_CTA_VERB}\b[^.\n|]{{0,25}}?\bonline\b"          # "Book online", "Book your place online"
    rf"|\bonline\b[^.\n|]{{0,12}}?\b{_CTA_VERB}\b"          # "online booking", "online registration form"
    r"|\bonline\s+(?:shop|store|portal|account|login|form|basket|checkout|payment|ticketing|tickets?)\b",
    re.I,
)

_ONLINE_RE = re.compile(
    r"\b(online|virtual|webinar|live\s*stream|livestream|zoom|teams|remote|on-demand)\b")
_IN_PERSON_RE = re.compile(
    r"\b(in[- ]person|on[- ]site|onsite|face[- ]to[- ]face|attend\s+in[- ]person)\b")


def strip_booking_text(text: str) -> str:
    """Page text with every booking / payment call-to-action phrase removed."""
    return _CTA_RE.sub(" ", text or "")


def fix_event_format(
    row: dict,
    page_text: str,
    llm_call: Callable[[str], Optional[str]],
) -> Tuple[Optional[str], Optional[str]]:
    if not page_text:
        return None, None
    text = strip_booking_text(page_text[:8000]).lower()
    has_online = bool(_ONLINE_RE.search(text))
    has_in_person = bool(_IN_PERSON_RE.search(text))
    has_hybrid = bool(re.search(r"\bhybrid\b", text))

    if has_hybrid or (has_online and has_in_person):
        return "hybrid", "heuristic_keywords"
    if has_online:
        return "online", "heuristic_keywords"
    if has_in_person:
        return "in_person", "heuristic_keywords"

    # Venue presence implies in-person
    if row.get("venue_name") or row.get("city"):
        return "in_person", "heuristic_venue_implies"

    return None, None
