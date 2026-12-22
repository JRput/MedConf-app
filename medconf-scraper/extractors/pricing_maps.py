"""Pricing maps in use, by source id (pricing fix, Dec 2026).

A source listed here has a pricing map the shared pricing step can follow. The map does nothing until the source id is
on PRICING_COMPARE_SOURCES (read + log only) or PRICING_MAP_SOURCES (the step owns its prices) - see pricing_switch.py.
Each map was checked against the live site (reports/pricing_pilot/research_2026-12-15*.md); the drafts and the sources
that cannot use a map yet stay in pricing_maps_draft.py.
"""
from extractors.pricing_maps_draft import PRICING_MAPS as _DRAFT
from extractors.pricing_maps_test import TEST_MAPS as _TESTED

PILOT_IDS = (17, 86, 21, 30, 41, 26)      # ESMO, EURETINA, ESGO congress, RCPE, FICM, RCPath

# Rai 16 Dec 2026 21:25: switched on after the read-only test of the 48 shortlisted sources, where every price these
# maps read was checked on the live page and none made a stored price worse (reports/pricing_pilot/test48_serial/
# ACCURACY.md on the test branch). The maps are the ones that test used (extractors/pricing_maps_test.py).
TESTED_IDS = (60, 51, 122, 66, 58, 74, 7)  # ERS, EANM, BASL, BAPRAS, BSH, SAM, RCEM (On-Demand)

# 18 Dec 2026 (Rai handed the switch-on decisions to the pricing work): read compare-only first. A source here is
# switched on (PRICING_MAP_SOURCES) after a read-only live check with no wrong price and 2 clean compare-only nights.
COMPARE_IDS = (50,)                        # EAU (plain member / non-member tables, 9 of 10 right on 18 Dec)

MAPS = {sid: _DRAFT[sid] for sid in PILOT_IDS}
MAPS.update({sid: _TESTED[sid] for sid in TESTED_IDS + COMPARE_IDS})

# DRY-RUN BRANCH ONLY (pricing/dryrun-unified, 18 Dec 2026): every map we have is tried - the test maps of the 48
# shortlisted sources, then the researched drafts. A map that cannot prove a price hands the event to the society's own
# reader (llm_agent._pricing_fallback), unless the map refused something as unsafe.
MAPS.update({sid: m for sid, m in _TESTED.items() if sid not in MAPS})
MAPS.update({sid: m for sid, m in _DRAFT.items() if sid not in MAPS})
# round 2 (19 Dec 2026): researched maps for sources that were on the standard map
from extractors.pricing_maps_round2 import ROUND2_MAPS  # noqa: E402
MAPS.update({sid: m for sid, m in ROUND2_MAPS.items() if sid not in MAPS})

# DRY-RUN BRANCH ONLY: every other active source gets the standard map - fee tables on the event's own page, the
# non-ticket ignore list, no AI. When it proves nothing, the society's own reader decides (as above).
from extractors.pricing_map import PricingMap  # noqa: E402
from extractors.pricing_maps_test import _IGNORE as _STANDARD_IGNORE  # noqa: E402

# DRY-RUN ROUND 2 (19 Dec 2026): sources whose own tuned reader beat every map in the dry run and the held-change review
# (RSM: ticket tabs and In person / Virtual rates; ESP: course fee blocks incl. networking-dinner tickets; BSSH: one fee
# table per day option). No map: the reader's result goes through the usual save rules and the data contract.
READER_ONLY = frozenset({3, 49, 116})

STANDARD_MAP = PricingMap(location="page", layout="table", ignore=_STANDARD_IGNORE,
                          notes="dry-run standard map: fee tables on the event's own page, no AI")


def map_for(source_id, extractor=None):
    """The map for this source: the extractor's own PRICING_MAP if it declares one, else this table's entry."""
    own = getattr(extractor, "PRICING_MAP", None) if extractor is not None else None
    if own is not None:
        return own
    if getattr(extractor, "PRICING_READER_ONLY", False) is True:
        return None                           # the reader has read this event's own fee page itself (base.py)
    try:
        sid = int(source_id)
    except (TypeError, ValueError):
        return None
    if sid in READER_ONLY:
        return None
    if sid in MAPS:
        return MAPS[sid]
    return STANDARD_MAP if sid not in (40, 1000) else None
