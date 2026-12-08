"""Organiser attribution (Brief F item 5): who ORGANISES an event, as the event's own page says it.

The website used to credit every event to the society whose calendar listed it (`scraper_sources.society`), so a Malaysian
RCOG congress listed by BSGE showed "BSGE". `conferences.organiser_name` holds the organiser the event's own page names;
this module is the shared, pure (no network, no database) helper that finds it.

    find_organiser(page_html, row, source_society=None) -> str | None

Order, first hit wins:
  1. JSON-LD / microdata `organizer` (EventsAir, Eventbrite, most WordPress event themes);
  2. The Events Calendar (Tribe): the shell/API field `row["organizer"]` (a name, a dict or the REST list), else the page's
     `tribe-organizer` / `tribe-events-meta-group-organizer` block;
  3. a labelled line in the MAIN CONTENT (header / nav / footer / aside are cut away first): "Organised by:", "Organized by:",
     "Organiser:", "Organizer:", "Hosted by:", "Run by:" (value on the same line, or alone on the next line);
  4. None.

Rules that hold for every step (Level 2 choices, recorded):
  - The listing society is NEVER a fallback: a source that merely listed the event is not its organiser. The name is returned
    only when the page itself says it (so "Organised by: BSGE" on a BSGE page is a legitimate hit).
  - Individuals are not organisers: a value that starts with a title (Dr / Prof / Mr / Mrs / Ms) or is one to three bare
    capitalised words with no organisation word (College, Society, Trust, Ltd, GmbH, an ALL-CAPS acronym, ...) is refused.
    So is any value with no organisation signal at all (has_org_signal: an organisation word or an acronym): a brand
    ("Arthrex") or a place ("Ashton-Under-Lyne") is not a verifiable organiser - no organiser beats a wrong one.
  - Self-references ("the Society", "the College", "us", "the organisers") and placeholders (TBC, N/A, see website) are refused.
  - E-mail addresses, URLs, phone numbers and values longer than 120 characters are refused.

`clean_organiser_name(raw)` applies the value rules to any string (ACEP `Sponsor`, a Tribe organizer, a table cell).
`organiser_from_host(url)` maps a registration / organiser URL to a body for the few hosts we know (rcog.org.uk -> the Royal
College of Obstetricians and Gynaecologists); it is a hint for callers that have no name on the page, not part of find_organiser.
"""
from __future__ import annotations

import html as html_lib
import json
import re
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlparse

__all__ = ["find_organiser", "clean_organiser_name", "organiser_from_host", "looks_like_person", "HOST_BODIES"]

MAX_NAME = 120

# host suffix (label boundary) -> the body that owns it. Only bodies whose events other calendars list.
HOST_BODIES: Dict[str, str] = {
    "rcog.org.uk": "Royal College of Obstetricians and Gynaecologists",
    "rcseng.ac.uk": "Royal College of Surgeons of England",
    "rcsed.ac.uk": "Royal College of Surgeons of Edinburgh",
    "rcr.ac.uk": "Royal College of Radiologists",
    "rcgp.org.uk": "Royal College of General Practitioners",
    "rcp.ac.uk": "Royal College of Physicians",
    "rcpe.ac.uk": "Royal College of Physicians of Edinburgh",
    "rcpsg.ac.uk": "Royal College of Physicians and Surgeons of Glasgow",
    "rcpsych.ac.uk": "Royal College of Psychiatrists",
    "rcpch.ac.uk": "Royal College of Paediatrics and Child Health",
    "rcoa.ac.uk": "Royal College of Anaesthetists",
    "rcem.ac.uk": "Royal College of Emergency Medicine",
    "rcophth.ac.uk": "Royal College of Ophthalmologists",
    "rcpath.org": "Royal College of Pathologists",
    "rsm.ac.uk": "Royal Society of Medicine",
    "esmo.org": "European Society for Medical Oncology",
    "estro.org": "European Society for Radiotherapy and Oncology",
    "escardio.org": "European Society of Cardiology",
    "ersnet.org": "European Respiratory Society",
    "asco.org": "American Society of Clinical Oncology",
    "aacr.org": "American Association for Cancer Research",
    "acep.org": "American College of Emergency Physicians",
}

_ORG_WORD_RX = re.compile(
    r"(?i)\b(?:society|societies|college|colleges|association|associations|academy|academies|university|universities|institute|"
    r"institution|hospital|hospitals|trust|foundation|group|network|council|federation|faculty|school|centre|center|department|"
    r"ltd|limited|llc|llp|inc|gmbh|plc|ag|sa|bv|nv|s\.?r\.?l|company|consultants|associates|partners|chapter|committee|"
    r"consortium|alliance|forum|collaborative|partnership|organi[sz]ation|congress|conference|conferences|events|event|"
    r"services|service|healthcare|nhs|royal|union|board|commission|agency|authority|clinic|clinics|laborator\w*|press|"
    r"publishing|international|national|european|american|british|world|global|unit|programme|program|campus|"
    r"office|bureau|secretariat|federation|league|guild|fellowship|college)\b")
_TITLE_RX = re.compile(r"(?i)^\s*(?:dr|prof|professor|mr|mrs|ms|miss|mx|sir|dame)\b\.?\s")
_PLACEHOLDER_RX = re.compile(
    r"(?i)^\W*(?:tbc|tba|tbd|n/?a|none|nil|unknown|various|multiple|see\s+\w+(?:\s+\w+){0,3}|to\s+be\s+(?:confirmed|announced|advised)|"
    r"the\s+(?:organi[sz]ers?|organi[sz]ing\s+committee|society|college|association|faculty|institute|academy|trust)|"
    r"organi[sz]ers?|us|ourselves|we|our\s+(?:team|members)|the\s+team|contact\s+\w+)\W*$")
_CONTACT_RX = re.compile(r"@|https?://|www\.|(?:\+?\d[\d\s().-]{7,})")
_CUT_RX = re.compile(r"\s+(?:[-–—]\s|\|\s?|•|·)\s*|;|\s{2,}|(?:(?<=[a-z]{3})|(?<=\)))\.\s+(?=[A-Z])|,\s*(?=(?i:tel|phone|e-?mail|contact|www|\d))")


def _collapse(s: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(s or "").replace("\xa0", " ")).strip()


def looks_like_person(name: str) -> bool:
    """True for a personal name: a title (Dr, Prof, Mr, ...), or 1-3 bare capitalised words with no organisation word,
    acronym or digit. Pure."""
    n = _collapse(name)
    if not n:
        return False
    if _TITLE_RX.match(n + " "):
        return not _ORG_WORD_RX.search(n)
    if _ORG_WORD_RX.search(n):
        return False
    toks = n.replace(",", " ").split()
    if not 1 <= len(toks) <= 3:
        return False
    for t in toks:
        if re.search(r"\d", t) or (len(t.rstrip(".")) >= 2 and t.isupper()):      # a digit or an acronym is an organisation
            return False
        if not re.fullmatch(r"[A-Z][a-z'’\-]+\.?|[A-Z]\.", t):
            return False
    return True


def has_org_signal(name: str) -> bool:
    """True when the name carries something that says "organisation": an organisation word (Society, College, Trust, Ltd, ...),
    an ALL-CAPS acronym of 2+ letters (ESMO, BTOG) or a digit-bearing code. A bare brand or a place name ("Arthrex",
    "Ashton-Under-Lyne") has none and is refused: no organiser is better than a wrong one. Pure."""
    n = _collapse(name)
    if _ORG_WORD_RX.search(n):
        return True
    return any(len(t.strip(".,()")) >= 2 and t.strip(".,()").isupper() and re.search(r"[A-Z]", t) for t in n.split())


def clean_organiser_name(raw: Any, source_society: Optional[str] = None) -> Optional[str]:
    """One organiser value -> a tidy name, or None when it is empty, a person, a placeholder, a self-reference, contact
    details or too long. `source_society` is accepted for symmetry with find_organiser; a name equal to it is returned
    (the page said so) - the society is never substituted for a missing name. Pure."""
    if raw is None:
        return None
    if isinstance(raw, dict):
        raw = raw.get("organizer") or raw.get("organiser") or raw.get("name")
    n = _collapse(re.sub(r"<[^>]+>", " ", str(raw)))
    if not n:
        return None
    n = _CUT_RX.split(n, 1)[0].strip(" \t:-–—,.;*\"'“”‘’[]")
    if n.count("(") > n.count(")"):
        n = n[:n.rindex("(")].strip(" \t:-–—,.;")
    n = re.sub(r"(?i)^(?:the\s+)?(?:organi[sz]ed|hosted|run)\s+by\s*:?\s*", "", n).strip()
    if len(n) < 3 or len(n) > MAX_NAME:
        return None
    if _PLACEHOLDER_RX.match(n) or _CONTACT_RX.search(n) or not re.search(r"[A-Za-z]{3}", n):
        return None
    if looks_like_person(n) or not has_org_signal(n):
        return None
    return n


def organiser_from_host(url: Optional[str]) -> Optional[str]:
    """The body that owns a URL's host (HOST_BODIES, host suffix on a label boundary), else None. Pure."""
    try:
        host = (urlparse(url or "").hostname or "").lower()
    except ValueError:
        return None
    for suffix, name in HOST_BODIES.items():
        if host == suffix or host.endswith("." + suffix):
            return name
    return None


# ---------------------------------------------------------------- 1. JSON-LD / microdata
_LD_RX = re.compile(r'(?is)<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>')


def _walk(node: Any) -> Iterable[Dict[str, Any]]:
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def _org_from_ld_value(v: Any) -> Optional[str]:
    if isinstance(v, list):
        for x in v:
            r = _org_from_ld_value(x)
            if r:
                return r
        return None
    if isinstance(v, dict):
        types = v.get("@type")
        types = [types] if isinstance(types, str) else list(types or [])
        if any(str(t).lower() == "person" for t in types):
            return None
        return clean_organiser_name(v.get("name"))
    if isinstance(v, str):
        return clean_organiser_name(v)
    return None


def _from_json_ld(html: str) -> Optional[str]:
    for m in _LD_RX.finditer(html or ""):
        try:
            data = json.loads(html_lib.unescape(m.group(1)).strip())
        except (ValueError, TypeError):
            continue
        for node in _walk(data):
            for key in ("organizer", "organiser"):
                if key in node:
                    r = _org_from_ld_value(node[key])
                    if r:
                        return r
    # microdata: <span itemprop="organizer" ...><span itemprop="name">X</span>
    m = re.search(r'(?is)itemprop=["\']organi[sz]er["\'][^>]*>(.*?)</(?:div|span|p|li|section)>', html or "")
    if m:
        inner = m.group(1)
        nm = re.search(r'(?is)itemprop=["\']name["\'][^>]*>(.*?)<', inner) or re.search(r"(?is)^(.*?)(?:<|$)", inner)
        return clean_organiser_name(nm.group(1) if nm else inner)
    return None


# ---------------------------------------------------------------- 2. Tribe
def _from_tribe(html: str, row: Dict[str, Any]) -> Optional[str]:
    val = (row or {}).get("organizer")
    if isinstance(val, list):                        # the REST payload: [{"organizer": "Name", ...}]
        val = val[0] if val else None
    r = clean_organiser_name(val)
    if r:
        return r
    m = re.search(r'(?is)class=["\'][^"\']*tribe-(?:events-)?organi[sz]er[^"\']*["\'][^>]*>(.*?)</(?:dd|div|p|span|li)>', html or "")
    return clean_organiser_name(m.group(1)) if m else None


# ---------------------------------------------------------------- 3. labelled lines in the main content
_CHROME_RX = re.compile(r"(?is)<(script|style|noscript|nav|footer|header|aside|form|svg|iframe)\b[^>]*>.*?</\1>")
_MAIN_RX = re.compile(r"(?is)<(main|article)\b[^>]*>(.*)</\1>")
_LABEL_RX = re.compile(r"(?i)^\s*(?:event\s+)?(?:organi[sz]ed\s+by|organi[sz]ers?|hosted\s+by|run\s+by)\b\s*(?P<sep>[:\-–—])?\s*(?P<val>.*)$")


def _main_lines(html: str) -> List[str]:
    h = _CHROME_RX.sub(" ", html or "")
    m = _MAIN_RX.search(h)
    if m and len(m.group(2)) > 200:
        h = m.group(2)
    h = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|tr|td|th|dd|dt|h[1-6]|section)>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = html_lib.unescape(h).replace("\xa0", " ")
    return [re.sub(r"[ \t]+", " ", ln).strip() for ln in h.split("\n") if ln.strip()]


def _from_labels(html: str) -> Optional[str]:
    lines = _main_lines(html)
    for i, ln in enumerate(lines):
        m = _LABEL_RX.match(ln)
        if not m:
            continue
        val = m.group("val").strip()
        if val:
            # without a separator only a short, sentence-free line is a label ("Hosted by Provascular GmbH"), never prose
            if not m.group("sep") and (len(ln) > 90 or re.search(r"[.!?]\s", val)):
                continue
        elif i + 1 < len(lines) and len(lines[i + 1]) <= 100:
            val = lines[i + 1]
        r = clean_organiser_name(val)
        if r:
            return r
    return None


def find_organiser(page_html: Optional[str], row: Optional[Dict[str, Any]], source_society: Optional[str] = None) -> Optional[str]:
    """The organiser the event's own page names, or None (see module docstring). Pure; never raises."""
    row = row or {}
    try:
        html = page_html or ""
        for step in (lambda: _from_json_ld(html), lambda: _from_tribe(html, row), lambda: _from_labels(html)):
            r = step()
            if r:
                return clean_organiser_name(r, source_society)
    except Exception:  # noqa: BLE001  (a malformed page must never break a scrape)
        return None
    return None
