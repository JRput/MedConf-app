"""ONE rule for qualifier-after-price fee text (ticket D4-ACP, 2026-12-14; fix wave 2).

The remediator's two TEXT fee readers - `explorer._flat_text_price_sweep` and `fixers.pricing._text_pricing_sweep` - label
an amount with the words BEFORE it. A page that writes something AFTER a price that belongs to it - what the price buys
("£270 for 1 Day", "£270 1 Day", "£550 for the whole event", "£95 per day"), its currency ("£210 (GBP)", "£210 Sterling") or
a suffix-style category ("£300 Early Bird", "£270 In-person", "£300 members") - has that text glued onto the NEXT price's
label, so labels and amounts drift apart. ACPGBI #2880 stored "for 1 Day Student £500", "GBP Early Bird" x4, "Whole Event
Consultant £80".

`text_readers_refused(text)` is the ONE page-level verdict. Both readers call it first and return NOTHING for that text when
it trips (never a subset), so every caller of either reader - `_external_page_tiers` (which then reads only a markup fee
table), the own page, same-site sub-pages, the two-hop registration walk, documents, `fix_pricing` - gets the same answer
for the same text. It trips when

1. `page_drift(text)` finds, between two consecutive amounts, inside the LABEL ZONE (the gap's last clause with letters:
   after the last ". , ; : ! ?" + space or line break, at most 120 characters back - what a reader takes a label from):
   - a ticket qualifier ANYWHERE in the zone with words after it that are not just a ticket noun: day counts with or
     without "for" ("for 1 Day", "1 Day", "(1 Day)", "- 1 Day", "1-day", "for both days", "for all 3 days", "for Day 1",
     "one day only"), whole / full / entire + event, per day / course / module / session / week, a currency code
     (upper case, or gbp/eur/usd) or name (Sterling, pounds, euros, dollars). The bare forms ("1 Day", "Whole
     conference", no "for") are accepted when the previous price's label itself uses one followed by more words ("Whole
     conference member £795 Whole conference non-member £995 One day member £450" is a label-before scheme);
   - a suffix-style category word (Early Bird / Standard / Late / Regular / On-site / Advance; In-person / Virtual /
     Online; Members / Non-members) at the START of the zone, in the same clause as the previous price, with words after
     it - unless the previous price's own label uses that family the same way (a consistent "Early bird Member £300
     Early bird Non-member £400" scheme);
   a gap that crosses a line break into a line-form price (one amount ending its own line) is skipped: it cannot drift.
2. a final label of EITHER reader starts with a qualifier no genuine label starts with (`shifted_label`; line-form tiers of
   the inline reader exempt).

A lodging qualifier ("£120 for one night") is not a ticket scope: `clean_label` removes it from the next label and the page
keeps all its prices. A qualifier with nothing (or only a ticket noun: "Two-day pass") after it IS the next label
("One day £120 The whole event £300").

Guaranteed: neither text reader returns a label that `shifted_label` matches, nor anything for a text where 1. finds such a
qualifier / category. NOT guaranteed (known limits, reports/pricing/fee_shift_scan_20261214.md): a qualifier in an EARLIER
clause of the gap that a reader still glues on (the flat reader only cuts at ". : ! ?"; "£300 early bird, £350 standard"
pairs the wrong way), price-before-category layouts ("£270 Consultant £210 Fellow"), a qualifier wording outside the
vocabulary above, fee images read by the vision pass, and markup-table / matrix readers (they read cells, not running text).
tools/repair_fee_shift.py uses the same `shifted_label` to find stored tiers written this way.

EV-P1 (2026-12-14): neither flat reader feeds a stored tier any more. The remediator stores text prices only through
`fixers.pricing.labelled_fee_tiers` (labelled fee lines), which takes this same verdict first; the two readers are still
run here (raw forms) so the verdict - and every page it refuses - is unchanged.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Dict, List, Optional

import money

_CODES = "|".join(sorted(money.KNOWN_CODES))
_NUM = r"(?:\d+|one|two|three|four|five|six|seven|a|an|half(?:\s+a)?)"
_UNIT = r"(?:full\s+|half\s+)?(?:days?|sessions?|modules?|weeks?)"
_SCOPE = r"(?:event|congress|meeting|course|conference|programme|program|week|symposium|summit|workshop|forum)"
_NIGHT = r"(?:for\s+)?(?:\d+|one|two|three|four|five|six|seven|a|an)[\s-]+nights?\b"

# Ticket qualifiers: what a price buys / its currency. FOR_FORMS cannot begin a genuine label; BARE_FORMS can ("1 Day pass",
# "Whole event", "Early bird") so they count only inside a gap, never on a stored label alone.
_FOR_FORMS = (
    r"for\s+(?:the\s+)?" + _NUM + r"[\s-]+" + _UNIT + r"\b",                     # for 1 Day, for the 2-day ..., for two days
    r"for\s+(?:both|all(?:\s+(?:\d+|two|three|four|five|six|seven))?|each)\s+days?\b",   # for both days, for all 3 days
    r"for\s+day\s+\d+\b",                                                      # for Day 1
    r"for\s+(?:the\s+)?(?:whole|full|entire|complete)\s+(?:\d+[\s-]*days?\s+)?" + _SCOPE + r"\b",
    r"per\s+(?:day|course|module|session|week)\b",
    r"(?:sterling|pounds?\s+sterling)\b",
)
_BARE_NUM = r"(?:\d+|one|two|three|four|five|six|seven|half)"
_BARE_FORMS = (
    r"(?:the\s+)?" + _BARE_NUM + r"[\s-]+" + _UNIT + r"\b",                          # 1 Day, (1 Day), - 1 Day, 1-day, two days
    r"day\s+\d+\b",
    r"(?:the\s+)?(?:whole|full|entire|complete)\s+(?:\d+[\s-]*days?\s+)?" + _SCOPE + r"\b",
    r"one\s+day\s+only\b",
    r"(?:pounds?|euros?|dollars?)\b",
)
_QUAL_RE = re.compile(r"(?i)(?<![A-Za-z0-9])(?:" + "|".join(_FOR_FORMS + _BARE_FORMS) + r")")
_BARE_QUAL_RE = re.compile(r"(?i)(?<![A-Za-z0-9])(?:" + "|".join(_BARE_FORMS) + r")")
# Upper-case ISO codes; lower case only for the three seen in running text ("£270 gbp") - "try" / "pen" are words.
_CODE_RE = re.compile(r"(?<![A-Za-z])\(?\s*(?:" + _CODES + r"|gbp|eur|usd)\s*\)?(?![A-Za-z])")
_NIGHT_RE = re.compile(r"(?i)(?<![A-Za-z0-9])" + _NIGHT)

# Suffix-style categories, by family: a family word glued after a price drifts unless the previous label uses the family.
_FAMILIES = {
    "timeframe": r"(?:super[\s-]+)?early[\s-]*bird|early\s+(?:registration|rate|fee)|standard|regular|late|on[\s-]?site|advance",
    "attendance": r"in[\s-]?person|virtual(?:ly)?|online|on[\s-]?demand|face[\s-]to[\s-]face|onsite",
    "membership": r"non[\s-]?members?|members?",
}
_FAMILY_RE = {k: re.compile(r"(?i)(?<![A-Za-z])(?:" + v + r")(?![A-Za-z])") for k, v in _FAMILIES.items()}

_SHIFT_START_RE = re.compile(
    r"^[\s\-\u2013\u2014:|,/*+.(]*(?:(?:(?i:book|buy|register|order|pay|select|choose)(?:\s+(?i:now|here|online|today))?"
    r"|(?i:\+|plus|inc(?:l(?:uding|\.)?|\.)?|ex(?:cl(?:uding|\.)?|\.)?)?\s*(?i:vat)|(?i:per\s+(?:person|delegate|head)))\s+)*"
    r"(?:\(?\s*(?:" + _CODES + r")\s*\)?(?![A-Za-z])|(?i:" + "|".join(_FOR_FORMS) + r"))")

# Ticket nouns that complete a day-count / scope label: a zone that is only "<qualifier> <noun>" is the next label.
_TICKET_NOUNS_RE = re.compile(r"(?i)^[\s\-\u2013\u2014:()]*(?:(?:pass|ticket|rate|registration|attendance|delegate|package|"
                              r"fee|price|access|option|entry|place|booking)s?\b[\s\-\u2013\u2014:()]*)+$")
_CLAUSE_RE = re.compile(r"[.;,!?:](?=\s)|\n")
_FLAT_CLAUSE_RE = re.compile(r"[.!?:](?=\s)|\n")         # the flat reader's own sentence cut
_WORD_RE = re.compile(r"[A-Za-z]{3}")
_GAP_WINDOW = 120                       # the flat sweep's label window


def _words_after(s: str, end: int) -> bool:
    return bool(_WORD_RE.search(s[end:]))


def _label_zone(gap: str, clause_re: "re.Pattern[str]" = None) -> str:
    """The part of the text between two prices a label-before reader can take the next label from: its last clause that
    has letters in it."""
    parts = (clause_re or _CLAUSE_RE).split(gap[-_GAP_WINDOW:])
    for p in reversed(parts):
        if _WORD_RE.search(p):
            return p
    return ""


def _family_uses(s: str) -> set:
    """The families a label uses as a LEADING qualifier of other words ("Early bird Member": timeframe) - a family word that
    ends the label ("Consultant Early Bird") is a suffix, not a scheme."""
    return {k for k, rx in _FAMILY_RE.items() for m in rx.finditer(s or "") if _words_after(s, m.end())}


def zone_drift(zone: str, prev_label: str = "", same_clause: bool = True, closed_ok: bool = False) -> Optional[str]:
    """The qualifier / category glued into this label zone, else None (see the module docstring). A category word is not a
    drift when the previous price's label uses the same family the same way (followed by more words): "Early bird Member
    £300 Early bird Non-member £400" is a consistent label-before scheme, "Consultant Early Bird £270 Early Bird Fellow £210"
    is not."""
    # a label scheme that itself starts with a bare day count / scope ("Whole conference member £795 Whole conference
    # non-member £995 One day member £450") is read label-before; a "for ..." form, a code or "per ..." never is
    bare_scheme = any(_WORD_RE.search(_TICKET_NOUNS_RE.sub("", prev_label[m.end():], count=1))
                      for m in _BARE_QUAL_RE.finditer(prev_label or ""))
    for rx in (_QUAL_RE, _CODE_RE):
        for m in rx.finditer(zone):
            if bare_scheme and rx is _QUAL_RE and _BARE_QUAL_RE.fullmatch(m.group(0)):
                continue
            rest = zone[m.end():]
            if closed_ok and re.match(r"\s*\)?\s*[,;]", rest):
                continue                    # "£95 for one day, Student rate": the clause closes the qualifier (clean_label)
            if rx is _QUAL_RE:
                rest = _TICKET_NOUNS_RE.sub("", rest, count=1)   # "Two-day pass", "For 2 days attendance": the label itself
            if _WORD_RE.search(rest):
                return re.sub(r"\s+", " ", m.group(0)).strip(" ()")
    if not same_clause:
        return None                         # a sentence / clause end after the price: a category word starts a new label
    prev = _family_uses(prev_label)
    for fam, rx in _FAMILY_RE.items():
        if fam in prev:
            continue
        for m in rx.finditer(zone):
            # suffix-style: the word sits right after the price, before the next label's own words
            if not re.search(r"[A-Za-z0-9]", zone[:m.start()]) and _words_after(zone, m.end()):
                return re.sub(r"\s+", " ", m.group(0)).strip()
    return None


def _line_form(text: str, gap_start: int, amt) -> bool:
    """The amount ends its own line and the gap crosses a line break: a line-form price ("Label £100" on its own line)."""
    if "\n" not in text[gap_start:amt.span[0]]:
        return False
    nl = text.find("\n", amt.span[1])
    tail = text[amt.span[1]: nl if nl >= 0 else len(text)]
    return not _WORD_RE.search(re.sub(r"(?i)\b(?:\+|plus|inc\w*\.?|ex\w*\.?)?\s*(?:vat|gst|tax)\b", " ", tail))


def page_drift(text: str) -> Optional[str]:
    """The first qualifier / category glued between a price and the next label in `text`, else None."""
    if not text:
        return None
    try:
        found = [m for m in money.find_amounts(text)]
    except Exception:  # noqa: BLE001
        return None
    if len(found) < 2:
        return None
    # the previous price's label text, as far back as a reader may take it (for the category-scheme check)
    prev_label = text[max(0, found[0].span[0] - _GAP_WINDOW): found[0].span[0]]
    for a, b in zip(found, found[1:]):
        gap = text[a.span[1]: b.span[0]]
        if _line_form(text, a.span[1], b):
            prev_label = text[text.rfind("\n", 0, b.span[0]) + 1: b.span[0]]
            continue
        # Two readings of the label zone: the inline reader's (cut at ". , ; : ! ?") and the flat reader's (cut only at
        # ". : ! ?" - "Early Bird, Consultant" stays one label there). Either one glued -> drift.
        for rx, closed_ok in ((_CLAUSE_RE, False), (_FLAT_CLAUSE_RE, True)):
            zone = _label_zone(gap, rx)
            # the zone is still the price's own clause (no clause end or line break between the price and the zone)
            same_clause = bool(zone) and len(gap) <= _GAP_WINDOW and not rx.search(gap[: gap.rfind(zone)])
            q = zone_drift(_NIGHT_RE.sub(" ", zone), prev_label, same_clause=same_clause, closed_ok=closed_ok)
            if q:
                return q
        prev_label = gap[-_GAP_WINDOW:]
    return None


def clean_label(label: str) -> str:
    """Drop a leading lodging qualifier ("for one night Student" -> "Student") or a leading qualifier clause closed by
    "," / ";" ("for one day, Student rate" -> "Student rate"); anything else is returned unchanged."""
    s = label or ""
    m = re.match(r"^\s*" + _NIGHT + r"\s*", s, re.I)
    if m and _WORD_RE.search(s[m.end():]):
        s = s[m.end():]
    if re.search(r"[,;]\s", s) and _SHIFT_START_RE.match(s):
        s = re.split(r"[,;]\s+", s)[-1]
    return s.strip()


def shifted_label(label: Optional[str]) -> Optional[str]:
    """The qualifier a drifted label starts with ("for 1 Day", "GBP", "(GBP)", "per day", "Sterling"), when more words
    follow it; else None."""
    s = label or ""
    m = _SHIFT_START_RE.match(s)
    if not m or not _WORD_RE.search(_TICKET_NOUNS_RE.sub("", s[m.end():], count=1)):
        return None                         # nothing after, or only a ticket noun ("for 2 days attendance") = a label
    q = re.sub(r"\s+", " ", m.group(0)).strip(" -\u2013\u2014:|,/*+.")
    return q or None


def guard_tiers(tiers: List[Dict[str, Any]], *, reader: str = "", log=None,
                exempt: Optional[List[bool]] = None) -> List[Dict[str, Any]]:
    """Backstop on a reader's final labels: [] when any non-exempt label is a drifted one, else the tiers unchanged."""
    for i, t in enumerate(tiers or []):
        if exempt is not None and i < len(exempt) and exempt[i]:
            continue
        q = shifted_label(t.get("tier_label"))
        if q:
            if log:
                log(f"{reader}: label {str(t.get('tier_label'))[:80]!r} starts with a previous price's qualifier ({q!r}) - "
                    f"whole result refused")
            return []
    return list(tiers or [])


@lru_cache(maxsize=16)
def text_readers_refused(text: str) -> Optional[str]:
    """The ONE page-level verdict of both text readers for this text: why neither may be used, else None. Trips on
    `page_drift`, or on a drifted final label of EITHER reader (line-form tiers of the inline sweep exempt), so the two
    readers - and every caller of either - always agree."""
    if not text:
        return None
    q = page_drift(text)
    if q:
        return f"page_drift:{q}"
    from remediator.explorer import _flat_text_price_sweep_raw          # lazy: both readers import this module
    from remediator.fixers.pricing import _text_pricing_sweep_raw
    for t in _flat_text_price_sweep_raw(text):
        q = shifted_label(t.get("tier_label"))
        if q:
            return f"flat_label:{q}"
    tiers, line_form = _text_pricing_sweep_raw(text)
    for t, line in zip(tiers, line_form):
        q = None if line else shifted_label(t.get("tier_label"))
        if q:
            return f"inline_label:{q}"
    return None
