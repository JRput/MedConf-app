"""Shared reject list for site-wide / chrome text that is NOT an event description.

One module, used by every description path (ESMO extractor, remediator
description fixer, repair tool). Add a pattern only with evidence: name the
source and a row in the comment. A boilerplate description is written as
nothing (NULL), never as the sentence.
"""

from __future__ import annotations

import re

_PATTERNS = [
    # ESMO site-wide marketing line (ESMO Asia Congress 2026, conferences id 881,
    # source 17: "Follow live reporting, highlights, critical insights on data
    # presented at ESMO congresses, as well as expert opinions.").
    r"live reporting\b.{0,60}\bhighlights,\s*critical insights",
    r"critical insights on data presented at",
    r"data presented at \w+ congresses",
    # ESMO course disclaimer, 24 courses (source 17).
    r"bears no responsibility for any untoward events",
    # RCEM site nav menu leaked as description, 23 rows (source RCEM).
    r"dual / sub speciality out of programme",
    r"cct recalculations",
    # ERS network-restriction error page text, 21 rows (source ERS).
    r"try connecting from a different network",
    r"inform them of this restriction so they can adjust the network settings",
    # Bot-challenge interstitial, 7 rows (ABN, EANM-family/EANS).
    r"this website uses a security service to protect against malicious bots",
    # Placeholder text, 6 RCSEng course rows.
    r"lorem ipsum dolor sit amet",
    # Cookie banner, 6 BTOG rows.
    r"we use cookies to enhance your browsing experience",
    # AACR disclaimer shown on 7 events (source AACR).
    r"all presentations at this event represent the opinions of the presenter",
    # BTS society about-us blurb shared by 8 events (source BTS).
    r"the british thoracic society exists to improve standards of care",
    # Another organiser's (RSNA) advert on 5 EANM rows (source EANM).
    r"join your peers in chicago for rsna'?s annual meeting",
]
_RX = [re.compile(p, re.I | re.S) for p in _PATTERNS]
# Sign-in link text repeated: "Sign in Sign in…" on 16 RCEM rows.
_SIGNIN_RX = re.compile(r"^\W*(?:sign in\W*){2,}$", re.I)
# Raw CSS leaked from a <style> block (6 EAU rows, 6 RCGP rows).
_CSS_DECL_RX = re.compile(r"[a-z-]{3,}\s*:\s*[^;{}]{1,60};")


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").replace("’", "'")).strip()


def is_boilerplate(text) -> bool:
    """True when `text` is site-wide marketing / chrome, not an event intro."""
    t = _norm(text if isinstance(text, str) else "")
    if not t:
        return False
    if _SIGNIN_RX.match(t):
        return True
    if "{" in t and len(_CSS_DECL_RX.findall(t)) >= 3:
        return True
    return any(rx.search(t) for rx in _RX)
