"""Recogniser for a per-candidate charge that a society makes to its COURSE CENTRES.

Evidence (2026-12-05, MISSION_BOARD_RESUS R3): every centre-run Resuscitation
Council UK course page (ALS, ILS, NLS, recertifications...) carries the sentence

    "Course fees are decided locally by the course centre; Resuscitation Council
     UK only charges the course centre GBP 31.57 per candidate registration and
     GBP 19.80 per NLS manual."

(also "Course fees are set locally by individual centres. Resuscitation Council
UK charges centres ...").  GBP 31.57 is what RCUK bills the CENTRE, never a fee
a candidate pays, yet the discovery fee-context sweep read the whole sentence as a
tier label and wrote it as a pricing tier on 10 live courses (conference ids 1535,
1536, 1537, 1538, 1539, 1544, 1550, 1551, 1552, 1553).

`is_centre_charge_text(text)` is True for that wording family and False for
ordinary candidate fees ("Course fee GBP 35 (incl. VAT)", "GBP 250 per candidate",
"Members GBP 120").  Pure and dependency free; every tier path and the cleanup tool
import it.
"""
from __future__ import annotations

import re

_CENTRE = r"(?:course\s+|training\s+)?centres?\b(?!\s+(?:for|of)\b)"

_PATTERNS = [
    # "Course fees are decided / set locally (by the course centre)"
    r"\bfees?\s+(?:are|is)\s+(?:set|decided|determined)\s+locally\b",
    # "RCUK only charges the course centre", "charges centres"
    r"\bcharges?\s+(?:only\s+)?(?:the\s+)?(?:individual\s+)?" + _CENTRE,
    # "per candidate charge/fee to / paid by / payable by the centre"
    r"\bper\s+candidate\s+(?:registration\s+)?(?:charge|fee)s?\s+(?:to|paid\s+by|payable\s+by|made\s+to)\s+(?:the\s+)?" + _CENTRE,
    # "centre registration fee"
    r"\bcentres?\s+registration\s+fees?\b",
    r"\bcentre\s+registration\s+(?:fee|charge)s?\b",
    # "<amount> per candidate registration and <amount> per NLS manual"
    r"\bper\s+candidate\s+registration\s+and\s+\S+\s+per\s+(?:\w+\s+){0,3}manual\b",
]
_RX = re.compile("|".join(f"(?:{p})" for p in _PATTERNS), re.I)


def is_centre_charge_text(text) -> bool:
    """True when `text` is wording about what a society charges its course centres."""
    if not text or not isinstance(text, str):
        return False
    return _RX.search(re.sub(r"\s+", " ", text)) is not None
