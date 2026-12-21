"""Per-source switches for the pricing-map method (pricing fix, Dec 2026).

Two GitHub variables, read on every call, same grammar as DATA_CONTRACT_SOURCES ('' | 'all' | comma-separated ids):

  PRICING_MAP_SOURCES      the pricing step OWNS the source's prices: it replaces the reader's fees, the sub-page
                           follower and the remediator no longer look for fees on that source.
  PRICING_COMPARE_SOURCES  compare only: the step runs and logs what it found next to what the old way found;
                           nothing it finds is saved and the old way keeps working unchanged.

A source on neither list behaves exactly as before. A source on both lists is treated as ON (compare is moot).
A malformed value is logged once and treated as an empty list (fail safe: the old way keeps running)."""
from __future__ import annotations

import logging
import os
from typing import Set

logger = logging.getLogger("medconf-scraper")

ENV_ON = "PRICING_MAP_SOURCES"
ENV_COMPARE = "PRICING_COMPARE_SOURCES"
ENV_FALLBACK = "PRICING_FALLBACK_SOURCES"
_LOGGED: Set[str] = set()


def _ids(env: str) -> object:
    raw = (os.environ.get(env) or "").strip()
    if not raw:
        return set()
    if raw.lower() == "all":
        return "all"
    ids: Set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if not part.isdigit():
            key = f"{env}={raw}"
            if key not in _LOGGED:
                _LOGGED.add(key)
                logger.error(f"{env}={raw!r} is malformed (expected '', 'all' or comma-separated source ids); "
                             f"treated as empty")
            return set()
        ids.add(int(part))
    return ids


def _member(env: str, source_id) -> bool:
    ids = _ids(env)
    if ids == "all":
        return True
    try:
        return int(source_id) in ids
    except (TypeError, ValueError):
        return False


def pricing_map_on(source_id) -> bool:
    """The pricing step owns this source's prices."""
    return _member(ENV_ON, source_id)


def pricing_compare_on(source_id) -> bool:
    """Compare only: run the step, log its result, save nothing from it."""
    return _member(ENV_COMPARE, source_id) and not pricing_map_on(source_id)


def pricing_fallback_on(source_id) -> bool:
    """PRICING_FALLBACK_SOURCES (18 Dec 2026, merge of the two methods): on a source the step owns, when the step finds
    no prices it did not refuse, the source's own reader's fresh result (map ignore words removed, then the data
    contract's usual checks) is saved instead of keeping the stored set. Only meaningful with pricing_map_on."""
    return _member(ENV_FALLBACK, source_id) and pricing_map_on(source_id)


ENV_AI_READER = "PRICING_AI_READER"


def ai_reader_off() -> bool:
    """PRICING_AI_READER=off (go-live of the new method + weekly Haiku, Rai 19-20 Dec 2026): the nightly scrape reads no
    prices with an AI model (no NVIDIA text or picture reads). An event only the AI could have read stays unproven, is
    flagged, and goes on the Sunday Haiku list (extractors/haiku_pricing.py). Unset = AI reader on (today's behaviour)."""
    return (os.environ.get(ENV_AI_READER) or "").strip().lower() == "off"
