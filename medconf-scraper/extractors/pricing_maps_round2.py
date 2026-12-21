"""Dry-run round 2 (19 Dec 2026, branch pricing/dryrun-round2 only): maps for sources that were on the basic standard
map, from the Mac's read-only research (test_fixtures/pricing_pilot/MAPNOTES_round2.md). Only sources whose unpriced
events really show prices somewhere one map can reach are here; sources whose missing prices are unpublished, behind a
sign-in, in a JavaScript shop, a PDF or a bare range ("Price £540-£600") keep the standard map + their own reader.

A map that proves nothing still hands the event to the society's own reader (llm_agent._pricing_fallback), and a reader
that finds every amount the map found and more wins (llm_agent._reader_richer)."""
from extractors.pricing_map import PricingMap
from extractors.pricing_maps_test import _IGNORE

CHECKED = "2026-12-19"

ROUND2_MAPS = {
    # BAUS: fee lines on its own pages ("One day: £200"); other courses book on outside sites that name the course
    118: PricingMap(location="page", layout="lines", booking_link_texts=("Book online for this event",),
                    booking_render=True, ai=True, ignore=_IGNORE, checked=CHECKED,
                    notes="own-page fee lines; outside course sites (UCLH, Arlo) via 'Book online for this event'"),
    # BTS: lists other organisers' courses; the event page IS the organiser's page (WooCommerce product price, a
    # booking row, 'Ticket Price: Free')
    126: PricingMap(location="page", layout="lines", ai=True, ignore=_IGNORE, checked=CHECKED,
                    notes="organisers' own course pages: single product prices; AI fallback"),
    # RCP: course pages keep their own reader; Medicine 2027 books on rcpmedicine.co.uk whose fees are on its Pricing page
    4: PricingMap(location="page", layout="table", booking_link_texts=("Book now",),
                  booking_hosts=("rcpmedicine.co.uk", "rcpconferences.co.uk"), booking_fee_link_texts=("Pricing",),
                  booking_render=True, ignore=_IGNORE, checked=CHECKED,
                  # one rcpconferences page sells both formats: in-person and online price tables under their own headings
                  format_headings={"in_person": "Watch in-person prices", "online": "Watch online prices"},
                  notes="RCP conference sites: home page -> Pricing; one page per conference, a table per format"),
    # IFOS: congresses on their own sites, fees on the site's Registration page
    54: PricingMap(location="booking_page", booking_link_texts=("Website", "Registration", "Register"),
                   booking_fee_link_texts=("Registration fees", "Registration", "Fees"), booking_render=True,
                   layout="table", ai=True, ignore=_IGNORE + ("gala", "social", "accompanying"), checked=CHECKED,
                   notes="congress site -> Registration page"),
    # AASLD: own meetings have a 'Registration Information' table (whole page: the section name is also an in-page menu link); partner societies' meetings list no fees
    87: PricingMap(location="page", layout="table", ignore=_IGNORE,
                   checked=CHECKED),
    # AAGL: courses book on cmetracker.net ('Registration Link')
    48: PricingMap(location="booking_page", booking_link_texts=("Registration Link",), booking_hosts=("cmetracker.net",),
                   booking_render=True, layout="lines", ignore=_IGNORE, checked=CHECKED),
    # BSG: 'Registration fees' block on its own pages, 'Members: £50' lines under ticket sub-headings ('1-Day ticket'); webinars are free and say no price
    130: PricingMap(location="page", layout="lines", line_groups=True, ignore=_IGNORE, checked=CHECKED),
    # BMFMS: event pages link to the organiser's booking page (healthcareconferencesuk: '£295.00 (£354.00)')
    125: PricingMap(location="booking_page",
                    booking_link_texts=("Book online for this event", "Full conference details and registration"),
                    booking_render=True, layout="lines", ai=True, ignore=_IGNORE, checked=CHECKED),
    # BIA: eventsair conference site (the link text is its address); fees on 'Registration and fees'
    73: PricingMap(location="booking_page", booking_link_texts=("eventsairsite.com",),
                   booking_hosts=("eventsairsite.com",),
                   booking_fee_link_texts=("Registration and fees", "Registration & fees", "Registration"),
                   booking_render=True, layout="table", ignore=_IGNORE, checked=CHECKED),
    # BDIAP: study days have a 'Registration' sub-page with the fee table
    84: PricingMap(location="subpage", link_texts=("Registration",), layout="table", ignore=_IGNORE, checked=CHECKED),
    # ABS: courses have a 'Registration' page with the fee table
    121: PricingMap(location="subpage", link_texts=("Registration",), layout="table", ignore=_IGNORE, checked=CHECKED),
    # BAPM: 'Book tickets' table on its own event pages ('BAPM Member Ticket Free')
    128: PricingMap(location="page", section="Book tickets", layout="table", ignore=_IGNORE, checked=CHECKED),
    # AANS: courses on the organiser's own site ('Visit Event Website'); webinars list no price
    47: PricingMap(location="booking_page", booking_link_texts=("Visit Event Website",), booking_render=True,
                   layout="lines", ai=True, ignore=_IGNORE, checked=CHECKED),
}
