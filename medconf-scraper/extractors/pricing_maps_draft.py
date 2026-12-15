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
               "membership", "travel grant", "badge", "third party media", "eligible amount",
               "reimbursement")   # ESMO courses: "Up to 100 km · Reimbursement per return trip" (travel refunds, not tickets)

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
    17: PricingMap(location="subpage", layout="payload_table", page_fallback=True, currency_marks={"R": "ZAR"}, timeframe_first=True, url_patterns=("{url}/registration",), default_currency="EUR",
                   ignore=_NON_TICKET, checked=CHECKED,
                   notes="no /registration page (404, summits and preceptorships) -> the event page is read; rand amounts \"R 2200\""),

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

    # ---- round 2 (reports/pricing_pilot/research_2026-12-15b.md) ----

    # FICM (41). Fees, when published, are one line on the event page itself, in the "Key details" sidebar / body
    # ("Registration fee: £55", "Price: £75") or a "free" sentence. Not a table. Booking: eventsforce / RCoA events /
    # Zoom / eventscloud (outside). Whole site is behind Cloudflare: one fresh browser context per page load.
    41: PricingMap(location="page", layout="lines", default_currency="GBP", ignore=_NON_TICKET, checked=CHECKED,
                   notes="price is a 'Registration fee: £N' / 'Price: £N' line, not a table"),

    # EANM (51). Calendar event pages (/stec_event/<slug>/) are empty JS shells; EANM's own ESMIT courses link to the
    # generic esmit.eanm.org home page, and the fee is on that other site's course page (Course Fee €950). Third-party
    # entries: organisers' sites. Cannot be piloted.
    51: PricingMap(location="booking_page", url_patterns=("https://esmit.eanm.org/",), ignore=_NON_TICKET,
                   checked=CHECKED, notes="fees on esmit.eanm.org course pages (other site, not linked per event)"),

    # RCPath (26). College events: a "Registration Fees" Bootstrap tab (div.tab-pane, display:none until clicked)
    # whose content sits in a nested div.mobile-accordion-content that is ALSO display:none; fees are
    # "<p><strong>Label:</strong> £N</p>" lines, not a table, next to a "£10.00 administrative charge" cancellation
    # line. External events: fees on the organiser's site. Webinars: no fee shown.
    26: PricingMap(location="tab", section="Registration Fees", layout="lines", default_currency="GBP",
                   ignore=_NON_TICKET + ("administrative charge", "sponsorship", "exhibition package", "exhibitor"),
                   checked=CHECKED,
                   ai=True,     # booking pages print fees as sentences or "£160 + VAT (£192)" grids the rules miss
                   # Rai 15 Dec: most events print no fee; "Book Now" goes to Eventbrite (ticket data in the page's
                   # event data) or RCPath's own booking pages - read those two only (Zoom / forms carry no prices)
                   booking_link_texts=("book now",),
                   # Rai 15 Dec 22:57: also the organisers' and societies' sites that publish fees (survey of 40 events)
                   booking_hosts=("eventbrite.co.uk", "eventbrite.com", "rcpath.org", "hartleytaylor.co.uk",
                                  "collaborativeconferences.co.uk", "baup.org.uk", "rstmh.org", "bns.org.uk",
                                  "bsac.org.uk", "festivalofgenomics.com"),
                   booking_render=True,       # RCPath's own booking pages and several organisers need a browser
                   notes="label: £N lines inside a nested hidden accordion; some pages say 'Registration fees'"),

    # ALSG (24). One page per course type = a session table (date / location / centre / apply / phone / notes).
    # Fees are set by each running centre; a fee appears only in a few Notes cells ("Cost of this two-day course is
    # £650.", 1 of ~60 APLS rows); most sessions book through the centre or an outside site. Not a per-event fee.
    24: PricingMap(location="booking_page", link_texts=("Apply Here",), checked=CHECKED,
                   notes="centre-set per-session fees, mostly not published; keep the old Notes-cell reader"),

    # RCSEng (2) (backup). Event page shows only a summary "From £85" / "Deposit: £10- £35" in the highlights
    # sidebar; the fee breakdown is on rcseng.eventsair.com (outside booking site). Not piloted.
    2: PricingMap(location="booking_page", link_texts=("Book now", "Register here"), ignore=_NON_TICKET,
                  checked=CHECKED, notes="only a 'From £N' summary on the page; full fees on eventsair"),

    # CRF (80) (backup). Each calendar card links to the meeting's own site (tctconference.com, thtmeeting.com ...).
    # Fees live there: outside sites. Not piloted.
    80: PricingMap(location="booking_page", link_texts=("REGISTER",), ignore=_NON_TICKET, checked=CHECKED,
                   notes="fees on each meeting's own domain"),

    # RCPE (30) (backup). Every event page has a "Fees" tab (<a href="#fees">) whose panel (div#fees, display:none
    # until clicked) holds a real <table> "Fee £": Standard Fee / Fellow & Member / AHP / retired / LMIC / student.
    # Free-place, voucher and cancellation notes follow as prose.
    30: PricingMap(location="tab", section="Fees", default_currency="GBP", ignore=_NON_TICKET, checked=CHECKED),

    # ESGO congress (21) (backup). Event page = congress.esgo.org home; fees on the same host at
    # /attend/registration/: member and non-member tables (Early-bird until 17 Dec 2026 / Standard until
    # 18 Feb 2027 / Onsite from 19 Feb 2027) and an "Additional fees" table (sustainability contribution,
    # card-handling, workshops, run, networking). link_texts unsafe: a second "Registration" menu link goes to a
    # draft page (/sample-page/registration2/) with older figures.
    21: PricingMap(location="subpage", url_patterns=("{base}/attend/registration/",),
                   ignore=_NON_TICKET + ("sustainability", "practice management", "workshop", "run & walk",
                                         "networking", "press", "exhibition visitor"),
                   # short group names for the site's tabs, footnote markers "(1)".."(4)" dropped
                   label_map={"Congress registration fees for ESGO members": "ESGO members",
                              "Congress registration fees for non-members": "Non-members",
                              " (1)": "", " (2)": "", " (3)": "", " (4)": ""},
                   checked=CHECKED, notes="one event per year; additional-fees table is not tickets; NO default_currency: with EUR set, the bank-details table (Bank Code: 4835) is read as a EUR 4835 tier"),
    # BLIND TEST (owner 2026-12-15; structure only, amounts not looked at). Society for Acute Medicine (74). Event pages
    # (/sam-events/<slug>/, site refuses plain fetches: 403) carry an "Event details / About this event" text block; where
    # SAM shows a fee it is a "Cost: £N" line, not a table. Many events only link out ("More Information & Booking",
    # "register here") to the organiser's own site (eventsforce, course providers). JSON-LD Event has no offers.
    74: PricingMap(images=True, ai=True, location="page", layout="lines", ignore=_NON_TICKET, checked=CHECKED,
                   notes="blind test: 'Cost: £N' line on the event page; other events book on outside sites"),

    # BLIND TEST (owner 2026-12-15; structure only). Vascular Society (117). Own events (/events/<n>/<slug>) have a
    # "Prices" heading with a Ticket | Price table ("Please find a list of tickets for this event below") and a
    # "Book online for this event" link to /book. Listed outside meetings have no Prices section.
    117: PricingMap(images=True, ai=True, location="page", section="Prices", layout="table", ignore=_NON_TICKET, checked=CHECKED,
                    notes="blind test: Ticket | Price table under the 'Prices' heading on the event page"),

    # BLIND TEST 3 (owner 2026-12-15; structure only, own site only). FPM (35). Event pages (/event/<slug>/) show no
    # fee: a "Register Now" button goes to portal.fpm.org.uk (another host, not followed) and a members-only note. Read
    # as "label: £N" lines in case a page prints one.
    35: PricingMap(images=True, ai=True, location="page", layout="lines", ignore=_NON_TICKET, checked=CHECKED,
                   booking_link_texts=("register now",),
                   notes="blind test: no fee on the event page; tickets on portal.fpm.org.uk"),

    # BLIND TEST 3. EADV (81). EADV's own meetings (eadv.org/symposium/, eadv.org/congress/) keep fees on a same-site
    # /registration/ page: "Ticket types and fees" tables (member / non-member categories). Most calendar entries are
    # other organisers' congresses whose event link is their own site: left out (own site only).
    81: PricingMap(images=True, ai=True, location="subpage", url_patterns=("{url}/registration/",),
                   layout="table", ignore=_NON_TICKET,
                   booking_link_texts=("registration", "register"),
                   checked=CHECKED, notes="blind test: fee tables on the same-site /registration/ page"),
}

# Blind test (branch pricing-map/blind-test only, never main): one generic map, no per-site tuning.
_GENERIC_BLIND = PricingMap(location="page", layout="table", ignore=_NON_TICKET, ai=True,
                            booking_link_texts=("book now", "book", "register", "registration", "tickets", "buy tickets"),
                            booking_render=True, checked=None, notes="blind test: generic map")
PRICING_MAPS.update({i: _GENERIC_BLIND for i in (37, 59, 52, 4, 3, 58, 60, 31)})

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
