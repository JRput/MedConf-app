"""DRAFT pricing maps for the pricing-map pilot sources (research, 15 Dec 2026).

NOT WIRED INTO ANY EXTRACTOR. Nothing imports this module; it exists so the pilot research report
(reports/pricing_pilot/research_2026-12-15.md) can be re-run against the saved pages in
test_fixtures/pricing_pilot/<source_id>/.

Each map was drafted from 2-4 live events per source, checked on 2026-12-15. See the report for what the shared
pricing step (extractors/pricing_step.read_prices) returned with each map and where it matched or missed the live
site. Several sources need something a single per-source PricingMap cannot say yet; those gaps are noted on the map
and in EVENT_FEE_PAGES below.
"""
from __future__ import annotations

from extractors.pricing_map import PricingMap

CHECKED = "2026-12-15"

# Labels that are never a ticket price on these sites (cancellation, name change, badges, hotel, grants ...).
_NON_TICKET = ("cancellation", "name change", "handling", "spelling", "hotel", "accommodation", "dinner",
               "membership", "travel grant", "badge", "third party media", "eligible amount")

PRICING_MAPS = {
    # ACEP (59). The event page (/master-calendar/<slug>) carries no fees and does not link to the fee page.
    # ACEP-run events link (via /link/<guid>.aspx) to a microsite on www.acep.org whose fee page is a separate
    # same-site page (/accelerate/pricing/<track>-pricing). One Accelerate fee page holds several calendar events
    # (Reimbursement, Coding, EDDA tracks) under their own headings. A per-source map cannot name that page, so the
    # per-event fee page + section live in EVENT_FEE_PAGES. Third-party calendar entries: fees on the organiser's
    # own site (outside booking site). ACEP27 Scientific Assembly / LAC 2027: no fees published yet.
    59: PricingMap(location="subpage",
                   link_texts=("Observation Medicine Pricing", "Reimbursement & Coding Pricing",
                               "ED Directors Academy Pricing", "ACEP/CORD Teaching Fellowship Pricing",
                               "EM Biz Pricing", "Pediatric EM Assembly Pricing"),
                   ignore=_NON_TICKET, checked=CHECKED,
                   notes="fee page is two hops from the event page; needs a per-event fee URL (EVENT_FEE_PAGES)"),

    # ACPGBI (37). No fee is printed on any event page checked. "Book online for this event" goes either to an
    # internal /events/<id>/<slug>/book page that needs an ACPGBI login, or to an outside site (Eventbrite, the
    # organiser's own site, PDFs). Cannot be piloted: fees are not on the site in a readable place.
    37: PricingMap(location="booking_page", link_texts=("Book online for this event",),
                   ignore=_NON_TICKET, checked=CHECKED,
                   notes="fees behind login (/book) or on Eventbrite / organiser sites; not readable"),

    # EURETINA (86). Each meeting microsite has a same-site /registration/ page with one fee table.
    # WARNING: for meetings whose registration page is not built yet, /registration/ REDIRECTS to an old meeting's
    # page (euretinai-2027 and copenhagen-27 -> /eis23/registration/, the 2023 Innovation Spotlight). The step must
    # refuse a fee page whose final URL is not under the event URL, or this map stores 2023 fees on 2027 events.
    # link_texts must not be used: every page's menu carries several "Registration" links for other meetings.
    86: PricingMap(location="subpage", url_patterns=("{url}/registration/",), default_currency="EUR",
                   ignore=_NON_TICKET, checked=CHECKED,
                   notes="redirect to another meeting's page must be refused (see report)"),

    # ESMO (17). Congress fees are on the same-site /registration sub-page: main table (Early / Late / Full columns
    # with dates in the header) + an "Other registration fees" table (badges, media: not tickets).
    # Preceptorships have no /registration page (404): application-based, registration + hotel included; their
    # "travel grant" EUR table is NOT a price.
    17: PricingMap(location="subpage", url_patterns=("{url}/registration",), default_currency="EUR",
                   ignore=_NON_TICKET, checked=CHECKED,
                   notes="preceptorships: no fee page (404) -> read incomplete, stored kept"),

    # SCCM (52). No fees on sccm.org. Congress + pre-Congress courses: fees on congress2027.eventscribe.net (outside
    # booking site; renders fine in Playwright today). Hosted trainings: the host hospital's own site. The
    # "save up to $473" banner on every sccm.org page is not a price.
    52: PricingMap(location="booking_page", link_texts=("Register Now",), ignore=_NON_TICKET, checked=CHECKED,
                   notes="fees only on eventscribe / host sites"),

    # Resus Council UK (29). Centre-run courses: no candidate fee (set by each Course Centre); the "£31.57 per
    # Candidate registration / £35.89 per ALS manual" sentence is what RCUK charges the CENTRE, never a tier.
    # RCUK-sold e-learning: one price sentence inside a collapsed FAQ accordion panel on the event page
    # ("The BLSi course costs £80 inc VAT", "The course costs £35 (Incl. VAT)"). The accordion heading differs per
    # page, and the step reads only fee TABLES or JSON-LD, so no map can read these yet.
    29: PricingMap(location="tab", section="How much does the BLSi course cost?", default_currency="GBP",
                   ignore=_NON_TICKET + ("per candidate registration", "manual", "volume", "per licence (excl"),
                   checked=CHECKED,
                   notes="prices are sentences, not tables; section heading differs per course page"),
}

# Per-event fee pages the per-source map cannot express (ACEP: fee page two hops away, several events per page;
# Resus: a different accordion heading on each page). (event page URL) -> (fee page URL or None, section or None)
EVENT_FEE_PAGES = {
    "https://www.acep.org/master-calendar/observation-medicine-science-and-solutions-2027":
        ("https://www.acep.org/accelerate/pricing/obsmed-pricing", None),
    "https://www.acep.org/master-calendar/acep-accelerate-reimbursement-conference---12527":
        ("https://www.acep.org/accelerate/pricing/rc-pricing", "Reimbursement Course ONLY"),
    "https://www.acep.org/master-calendar/acep-accelerate-coding-conference":
        ("https://www.acep.org/accelerate/pricing/rc-pricing", "Coding Course ONLY"),
    "https://www.acep.org/master-calendar/acep-accelerate-edda-leadership-essentials":
        ("https://www.acep.org/accelerate/pricing/edda-pricing", "Leadership Essentials"),
    "https://www.resus.org.uk/training-courses/instructor-courses/basic-life-support-instructor-course":
        (None, "How much does the BLSi course cost?"),
    "https://www.resus.org.uk/training-courses/anaphylaxis-essentials":
        (None, "How much does the Anaphylaxis essentials course cost?"),
}
