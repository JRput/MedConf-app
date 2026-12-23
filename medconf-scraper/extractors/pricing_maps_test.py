"""Test-only pricing maps for the 48 shortlisted sources (Rai, 16 Dec 2026).

Used ONLY by the read-only sign-off tool (tools/pricing_signoff.py --maps test) and the manual "Pricing test (48
sources)" workflow. The nightly scrape never reads this table: it uses extractors/pricing_maps.MAPS, and only for ids on
PRICING_COMPARE_SOURCES / PRICING_MAP_SOURCES.

The 48 = reports/pricing_pilot/shortlist_2026-12-16.md (sources with wrong or missing prices). A source that already
has a researched map in pricing_maps_draft.py keeps it; every other source gets a starter map copied from the booking
survey's suggestion (reports/pricing_pilot/booking_survey/survey_2026-12-15.md): where the prices are, which booking
sites may be read, whether those need a browser. No per-site tuning: the run shows which starter maps work.
"""
from __future__ import annotations

import dataclasses

from extractors.pricing_map import PricingMap
from extractors.pricing_maps_draft import PRICING_MAPS as _DRAFT, _NON_TICKET

# shortlist order (most wrong events first)
TEST_SOURCES = (3, 52, 135, 122, 49, 60, 117, 51, 28, 37, 35, 7, 14, 66, 67, 163, 25, 81, 116, 79, 27, 124, 21, 55,
                74, 99, 110, 111, 151, 162, 166, 42, 119, 29, 83, 59, 26, 129, 2, 155, 50, 58, 78, 137, 33, 63, 88, 115)

# blocked on GitHub's runners (coverage_report KNOWN_BLOCKED): run these from the owner's Mac instead
RUNNER_BLOCKED = (42, 78)

# rows the shortlist found stored as tickets on these sources (RSM lunches, ACPGBI / EANM speaker and poster packages)
_IGNORE = _NON_TICKET + ("lunch", "exhibitor", "exhibition", "sponsor", "poster", "speaker package", "sponsorship")

_BOOK = ("book now", "book here", "book", "register now", "register here", "register", "registration", "tickets",
         "buy tickets", "booking")


def _starter(note: str, hosts=(), render=False, own_site=None) -> PricingMap:
    """Prices on the event page (tables, then the AI reader on that page); when the page has none, a booking link on
    it - only to the listed sites (own_site: the source's own site, for 'registration sub-page' suggestions)."""
    allowed = tuple(hosts) + ((own_site,) if own_site else ())
    return PricingMap(location="page", layout="table", ignore=_IGNORE, ai=True,
                      booking_link_texts=_BOOK if allowed else (), booking_hosts=allowed,
                      booking_render=render or bool(own_site), checked=None, notes="test starter map: " + note)


_STARTERS = {
    3: _starter("own page"),
    135: _starter("outside: Jotform", hosts=("form.jotform.com",)),
    122: _starter("own page"),
    49: _starter("own page + espcongress.org", hosts=("espcongress.org",)),
    # ERS (flag review 22 Dec 2026, all 32 live events read): only the course pages hold a fee table, and it sits in the
    # "Fees" tab, which is hidden until clicked - the whole-page starter map saw hidden price tables and refused, which
    # also blocked ERS's own reader. Every other page type (conference, academy, seminar, webinar) has no "Fees" tab:
    # nothing is refused there and ERS's own reader (extractors/ersnet.py) gives the prices.
    60: PricingMap(location="tab", section="Fees", layout="table", ignore=_IGNORE, checked="2026-12-22",
                   notes="course pages: table in the hidden 'Fees' tab"),
    28: _starter("own page"),
    # RCEM: one page heads its table "Fees"; RCEM's own reader stores the row labels alone (flag review 18 Dec)
    7: dataclasses.replace(_starter("own page"), label_map={"Fees · ": ""}),
    14: _starter("own page + eventscloud", hosts=("na.eventscloud.com",), render=True),
    66: _starter("own page + nstcsurg.org", hosts=("nstcsurg.org",), render=True),
    # ESICM: the Humanitas booking page labels member tickets "ESICM Member (2027 membership required)". That is who
    # may buy the ticket, not a membership fee, so the plain 'membership' ignore word dropped 7 of 9 rows (conference
    # 2765, 21 Dec 2026). Here only real membership charges are ignored.
    67: dataclasses.replace(_starter("own page + humanitasedu.it", hosts=("humanitasedu.it",)),
                            ignore=tuple(w for w in _IGNORE if w != "membership")
                            + ("membership fee", "annual membership", "membership dues", "membership subscription",
                               "become a member", "join esicm")),
    # ESE: the Obesity and Endocrinology School's only charge is a "contribution towards the cost of your stay" for
    # successful applicants - accommodation, not a ticket (dry-run round 2 unclear, 19 Dec 2026)
    163: dataclasses.replace(_starter("own page"), ignore=_IGNORE + ("cost of your stay", "towards the cost of", "accommodation")),
    25: _starter("own page"),
    116: _starter("own page + booking sites", hosts=("services.rcsed.ac.uk", "bssh.eventsair.com", "bookwhen.com")),
    79: _starter("own page + Eventbrite", hosts=("eventbrite.co.uk",)),
    27: _starter("own page"),
    124: _starter("same-site registration page", own_site="bsir.org"),
    55: _starter("own page"),
    99: _starter("own page"),
    110: _starter("same-site registration page", own_site="bpna.org.uk"),
    111: _starter("own page"),
    151: _starter("same-site registration page", own_site="digitalhealthrewired.com"),
    162: _starter("same-site registration page", own_site="esgedays.org"),
    166: _starter("own page"),
    42: _starter("blocked in the survey: event page only"),
    119: _starter("own page"),
    83: _starter("own page"),
    129: _starter("outside booking sites", hosts=("qssimulationcentre.com", "uk.aesculap-academy.com"), render=True),
    155: _starter("own page"),
    50: _starter("own page + orsi-online.com", hosts=("orsi-online.com",)),
    58: _starter("own page + Eventbrite", hosts=("eventbrite.com",)),
    78: _starter("own page"),
    137: _starter("own page"),
    33: _starter("own page"),
    63: _starter("outside: congress site", hosts=("2027.world-dental-congress.org",), render=True),
    88: _starter("own page"),
    115: _starter("own page"),
    # earlier blind-test maps (branch pricing-map/blind-test), copied here
    74: PricingMap(images=True, ai=True, location="page", layout="lines", ignore=_IGNORE,
                   booking_link_texts=_BOOK, booking_hosts=("theemroute.co.uk", "cambridgemedicalultrasound.co.uk",
                                                            "bromleyemergency.com"),
                   notes="blind-test map: 'Cost: £N' line on the event page + survey booking sites"),
    117: PricingMap(images=True, ai=True, location="page", section="Prices", layout="table", ignore=_IGNORE,
                    booking_link_texts=_BOOK, booking_hosts=("nstcsurg.org",), booking_render=True,
                    notes="blind-test map: Ticket | Price table under 'Prices' + nstcsurg.org"),
    35: PricingMap(images=True, ai=True, location="page", layout="lines", ignore=_IGNORE,
                   booking_link_texts=("register now",), booking_hosts=("fpm.org.uk",), booking_render=True,
                   notes="blind-test map: no fee on the event page; same-site booking only"),
    # EADV: own meetings' /registration/ page; other organisers' congress sites too (Rai 15 Dec: read them)
    81: PricingMap(images=True, ai=True, location="subpage", url_patterns=("{url}/registration/",), layout="table",
                   ignore=_IGNORE, booking_link_texts=_BOOK, booking_render=True,
                   notes="blind-test map: /registration/ page, then the congress's own booking page"),
}

# researched maps already in pricing_maps_draft.py: 52 SCCM, 51 EANM, 37 ACPGBI, 21 ESGO, 29 Resus, 59 ACEP, 26 RCPath,
# 2 RCSEng
TEST_MAPS = {sid: _STARTERS.get(sid) or _DRAFT[sid] for sid in TEST_SOURCES}
