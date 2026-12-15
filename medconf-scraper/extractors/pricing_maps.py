"""Pricing maps in use, by source id (pricing fix, Dec 2026).

A source listed here has a pricing map the shared pricing step can follow. The map does nothing until the source id is
on PRICING_COMPARE_SOURCES (read + log only) or PRICING_MAP_SOURCES (the step owns its prices) - see pricing_switch.py.
Each map was checked against the live site (reports/pricing_pilot/research_2026-12-15*.md); the drafts and the sources
that cannot use a map yet stay in pricing_maps_draft.py.
"""
from extractors.pricing_maps_draft import PRICING_MAPS as _DRAFT

PILOT_IDS = (17, 86, 21, 30, 41, 26, 74, 117, 35, 81, 37, 59, 52, 4, 3, 58, 60, 31)      # ESMO, EURETINA, ESGO congress, RCPE, FICM, RCPath; SAM, VascSoc (blind test)

MAPS = {sid: _DRAFT[sid] for sid in PILOT_IDS}


def map_for(source_id, extractor=None):
    """The map for this source: the extractor's own PRICING_MAP if it declares one, else this table's entry."""
    own = getattr(extractor, "PRICING_MAP", None) if extractor is not None else None
    if own is not None:
        return own
    try:
        return MAPS.get(int(source_id))
    except (TypeError, ValueError):
        return None
