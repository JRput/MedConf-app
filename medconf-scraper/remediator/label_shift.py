"""ONE rule for a drifted fee label (ticket D4-ACP, 2026-12-14; fix wave 1).

The remediator's text readers (`explorer._flat_text_price_sweep`, `fixers.pricing._text_pricing_sweep`) label an amount
with the words BEFORE it. When a page writes a qualifier AFTER each price - what the price buys ("£270 for 1 Day", "£550
for the whole event") or its currency code ("£210 (GBP) Early Bird ...") - that qualifier ends up at the START of the next
price's label: ACPGBI #2880 stored "for 1 Day Student £500", "GBP Early Bird" x4, "Whole Event Consultant £80".

`shifted_label(label)` recognises such a label; it is judged on the label the reader actually computed (after its
card-break / noise / sentence clean-up), so no page layout can reach a stored label that starts with a qualifier.
`guard_tiers(tiers)` is the sweep-level decision used INSIDE both readers: one drifted label means the reader's label order
cannot be trusted on that page, so the whole sweep result is refused (correct beats complete). The one exception is a
lodging qualifier ("£120 for one night"): a single hotel line glues only onto the price after it, so only that tier is
dropped and the page keeps its other prices.

tools/repair_fee_shift.py uses the same `shifted_label` to find stored tiers written this way.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import money

_CODES = "|".join(sorted(money.KNOWN_CODES))
_NUM_WORD = r"(?:\d+|one|two|three|four|five|six|seven|a|an|each|half(?:\s+a)?)"
_UNIT = r"(?:full\s+|half\s+)?(?:days?|nights?|sessions?|modules?|weeks?)"
_SCOPE = r"(?:event|congress|meeting|course|conference|programme|program|week|symposium|summit|workshop)"
# Leading words the readers' clean-up does not always remove before the qualifier: a call to action ("Book now for 1 Day"),
# a VAT / per-person note of the previous price ("inc VAT GBP Early Bird", "per person for 1 Day").
_CTA = (r"(?:(?:(?:book|buy|register|order|pay|sign\s+up|select|choose|add\s+to\s+(?:cart|basket))(?:\s+(?:now|here|online|today))?"
        r"|(?:\+|plus|inc(?:l(?:uding|\.)?|\.)?|ex(?:cl(?:uding|\.)?|\.)?)\s*vat|per\s+(?:person|delegate|head))\s+)*")

SHIFT_RE = re.compile(
    r"^[\s\-–—:|,/*+.]*(?i:" + _CTA + r")(?:"
    r"\(?\s*(?:" + _CODES + r")\s*\)?(?![A-Za-z])"                                     # "GBP Early Bird", "(GBP) Fellow"
    r"|(?i:for\s+" + _NUM_WORD + r"\s+" + _UNIT + r"\b)"                               # "for 1 Day ...", "for one night"
    r"|(?i:(?:for\s+(?:the\s+)?|the\s+)(?:whole|full|entire|complete)\s+" + _SCOPE + r"\b)"   # "for the whole event ..."
    r")")
_LODGING_RE = re.compile(r"(?i)\bnights?\b")


def shifted_label(label: Optional[str]) -> Optional[str]:
    """The qualifier a drifted label starts with ("for 1 Day", "GBP", "(GBP)", "for the whole event"), else None."""
    m = SHIFT_RE.match(label or "")
    if not m:
        return None
    q = re.sub(r"\s+", " ", m.group(0)).strip(" -–—:|,/*+.")
    return q or None


def is_lodging(qualifier: Optional[str]) -> bool:
    return bool(qualifier and _LODGING_RE.search(qualifier))


def guard_tiers(tiers: List[Dict[str, Any]], *, reader: str = "", log=None,
                contexts: Optional[List[Optional[str]]] = None) -> List[Dict[str, Any]]:
    """The tiers a label-before reader may return: [] when any label is drifted by a ticket qualifier (day count, whole
    event, currency code); a tier drifted only by a lodging qualifier ("for one night") is dropped on its own.
    `contexts` (parallel to `tiers`, optional): the text the reader cut the label from - the words since the previous
    price's clause end plus the label - for readers that keep only the last few words ("for 1 Day Consultant" read as
    "Day Consultant")."""
    kept: List[Dict[str, Any]] = []
    for i, t in enumerate(tiers or []):
        q = shifted_label(t.get("tier_label"))
        if q is None and contexts is not None and i < len(contexts):
            q = shifted_label(contexts[i])
        if q is None:
            kept.append(t)
            continue
        if is_lodging(q):
            if log:
                log(f"{reader}: tier after a lodging price dropped (label starts {q!r})")
            continue
        if log:
            log(f"{reader}: label {str(t.get('tier_label'))[:80]!r} starts with the previous price's qualifier ({q!r}) - "
                f"label order uncertain, whole sweep refused")
        return []
    return kept
