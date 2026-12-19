"""The per-source pricing map (pricing fix, Dec 2026).

A reader declares WHERE its site keeps fees and HOW they are laid out; the shared pricing step
(`extractors/pricing_step.py`) follows the map and nothing else. No map = the old way.

Rule: a pricing problem on one source is fixed in that source's map, never with a new site-wide rule.

Locations
  'page'          fee tables on the event page itself
  'tab'           fee tables inside a tab / section of the event page (the tab's content is in the page HTML);
                  `section` names the tab or heading text the fees sit under
  'subpage'       the event's own fee page on the same site, reached by `link_texts` (anchor text) or `url_patterns`
                  ({url} = the event page URL without a trailing slash, {base} = scheme://host)
  'page_data'     schema.org Event offers in the page's JSON-LD
  'pdf' / 'image' / 'booking_page'
                  a named fee document, fee image or outside booking page (`link_texts` / `url_patterns` name it).
                  Not read yet: the step reports the read as incomplete, so stored prices are kept.
  'none'          the event's own site publishes no prices: the event shows "see the organiser's site".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Optional, Tuple

LOCATIONS = ("page", "tab", "subpage", "page_data", "pdf", "image", "booking_page", "none")
LAYOUTS = ("table", "lines", "data", "payload_table")   # table: fee tables; lines: "Label: £N" lines; data: JSON-LD offers
NOT_YET_READ = ("pdf",)


@dataclass(frozen=True)
class PricingMap:
    location: str
    section: Optional[str] = None                 # tab / heading text the fees sit under ('tab', optional for others)
    link_texts: Tuple[str, ...] = ()               # anchor texts that lead to the fee page / document
    url_patterns: Tuple[str, ...] = ()             # URL templates for the fee page / document
    layout: str = "table"
    label_map: Mapping[str, str] = field(default_factory=dict)   # substring -> replacement in tier labels
    ignore: Tuple[str, ...] = ()                   # case-insensitive substrings: a tier whose label holds one is dropped
    default_currency: Optional[str] = None         # only when the site prints amounts without a currency
    applies_to: str = "event"                      # 'event' | 'shared' (one fee page covers several events)
    checked: Optional[str] = None                  # ISO date the map was verified against the live site
    notes: str = ""
    # subpage only: when the fee page does not exist (404/410), the fees are on the event page itself (ESMO summits)
    page_fallback: bool = False
    # amount prefixes this site uses that are not standard currency marks, e.g. {"R": "ZAR"} (ESMO Summit Africa "R 2200")
    currency_marks: Mapping[str, str] = field(default_factory=dict)
    # labels read "Timeframe · Category" on this source ("Early registration · ESMO Member"), as its stored prices do
    timeframe_first: bool = False
    # outside booking page (another organiser's site): anchor texts on the EVENT page that lead to it. Read when the
    # mapped place gives no prices (or location='booking_page'); the page must name this event (title / date) or it is refused
    booking_link_texts: Tuple[str, ...] = ()
    # the only booking sites this map may read (host or its subdomains, e.g. "eventbrite.co.uk"); empty = any site that
    # names the event. Production fetches also refuse internal / private addresses
    booking_hosts: Tuple[str, ...] = ()
    # the booking pages fill their prices in with JavaScript or refuse plain downloads: when the plain fetch gives no
    # prices, load the page in a real browser (only where the caller has one: the nightly scrape and the sign-off tool)
    booking_render: bool = False
    # round 2 (19 Dec 2026): the booking page names the event but its fees are one link further, on the same site
    # ("Registration", "Pricing", "Registration and fees"): link texts on the BOOKING page to follow once
    booking_fee_link_texts: Tuple[str, ...] = ()
    # round 2: 'lines' layout under ticket sub-headings ("1-Day ticket" / "Members: £50" / "Full event ticket" /
    # "Members: £100", BSG): the sub-heading joins each label so the two "Members" prices stay apart
    line_groups: bool = False
    # round 3: one page sells several formats, each under its own heading (RCP conference sites: "Watch in-person
    # prices" / "Watch online prices"). {event_format: heading text}: the read keeps only the part under the event's
    # own format heading (up to the next listed heading). A hybrid / unknown format, or a page without the event's
    # heading, keeps the whole page.
    format_headings: Optional[Mapping[str, str]] = None
    # fee tables published as PICTURES: when the mapped place has no text prices, its fee images are read by the vision
    # model (location='image' means the same on the event page). Only images inside the mapped place are sent.
    images: bool = False
    # last resort: when the mapped place has no prices the rules can read, an AI reads that page's text. Every price it
    # gives must appear on the page (amount as printed, label words nearby) and pass the non-ticket deny list
    ai: bool = False

    def __post_init__(self):
        if self.location not in LOCATIONS:
            raise ValueError(f"PricingMap.location {self.location!r} not in {LOCATIONS}")
        if self.layout not in LAYOUTS:
            raise ValueError(f"PricingMap.layout {self.layout!r} not in {LAYOUTS}")
        if self.location == "tab" and not self.section:
            raise ValueError("PricingMap(location='tab') needs `section` (the tab's text)")
        if self.location == "booking_page" and not (self.booking_link_texts or self.link_texts or self.url_patterns):
            raise ValueError("PricingMap(location='booking_page') needs booking_link_texts (or link_texts)")
        if self.location in ("subpage",) + NOT_YET_READ and not (self.link_texts or self.url_patterns):
            raise ValueError(f"PricingMap(location={self.location!r}) needs link_texts or url_patterns")
        if self.applies_to not in ("event", "shared"):
            raise ValueError("PricingMap.applies_to must be 'event' or 'shared'")
