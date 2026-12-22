# Map research, dry run round 2 (19 Dec 2026)

Read-only research for step 4 (proper maps for basic-map sources). For each source I opened up to 5 live events (from 19 Dec) that have no price on MedConf, plus 1 that has one. Pages were rendered in a real browser from the Mac. Then I followed the event page's registration / booking links one or two steps. Pages that show prices are saved next to this file, with e-mails replaced and Google keys removed (the hygiene test passes: 453). The suggested maps use the fields of `extractors.pricing_map.PricingMap` on branch `pricing/dryrun-round2`.

"Live" is the number of live events from 19 Dec on; "priced" is how many have at least one price stored.

Main findings across sources:
- **Two hops.** For several sources the prices sit one step past the booking site's home page, under a "Registration" or "Pricing" link (IFOS congress sites, RCP Medicine, BMFMS conference, BIA). `booking_page` reads only the first page, so it needs either a second hop (follow `link_texts` on the booking page) or `url_patterns` on the booking host.
- **Price ranges.** BSGE and IFOS show "Price £540-£600" or "Cost: $335 – $670" in an event details box. These are ranges, not tiers; the full fees are on the outside site or in the programme PDF.
- **Not published.** Many unpriced events (webinars, partner-society listings, save-the-dates, "To be announced") genuinely show no price anywhere. A map won't fix those.
- **Blocked.** ESAIC (esaic.org and euroanaesthesia.org) returned 429 to the Mac's browser too.
- **JavaScript or sign-in shops.** extempore.info (Tilda shop), bethereglobal, iconference, Cvent, eventsair registration forms and my.aasld.org show prices only inside a booking flow or after sign-in.

## Per source

### 118 BAUS (live 27, priced 5)
- Unpriced: 3711 (page 404), 4410 (no fees, no booking link), 3636, 3348, 3349.
- The event pages have no fees. They carry a "Book online for this event" link to many different outside sites: uclhcharitycourses.com (fee on a "Course Fee" module page: £650, sold out), thegriffininstitute.arlo.co (£1,950.00 excl. VAT), registration.fedracongressi.com (sign-in only).
- The priced event (3347) has the fees as lines on its own page ("One day: £200 / Two Days: £250 / Three Days: £350"), with a Microsoft Forms "Registration link".
- Suggested map: `PricingMap(location="page", layout="lines", booking_link_texts=("Book online for this event",), booking_render=True, ai=True)`. Leave booking_hosts empty (hosts vary; the page must name the event). Arlo prices are "excl. VAT", so the VAT rule applies.

### 126 BTS (live 34, priced 24)
This source lists other organisers' courses, each on its own host.
- On-page prices exist but are not read for: 4190 / 4189 pleura.org.uk (WooCommerce product price "£200.00" / "£400.00" under the title), 4192 mededcoventry.org (booking row "… £300"), 4184 ACPRC ("General Admission Ticket Price: Free").
- 3266 points at an anchor on BTS's shared "other respiratory courses" page, which shows no fee for that course.
- The priced event (4182, Royal Papworth) has a ticket table on the page.
- Suggested map: `PricingMap(location="page", layout="lines", ai=True)`. A "lines" read plus the AI fallback should pick up the single product prices. Keep the "Free" ticket as £0.

### 4 RCP (live 67, priced 59)
- Own course pages have a "Price options" block on the page ("Non-member - (all grades): £595 …"). That already works (1913).
- Unpriced:
  - 6049 Medicine 2027: "Book now" leads to rcpmedicine.co.uk/2027, and the fees are on its "Pricing" page (rcpmedicine.co.uk/2027/pricing: day and 2-day, in person and online, by grade).
  - 5972 Call the medical registrar: rcpconferences.co.uk, no fees found on its home or programme page.
  - 6023 Meet your president, 3665 College day, 4093 Everyday leadership: no fees on the page.
- Suggested map: keep the page read (`layout="lines"`) and add `booking_link_texts=("Book now",)`, `booking_hosts=("rcpmedicine.co.uk", "rcpconferences.co.uk")`, plus a second hop to the "Pricing" link (or `url_patterns=("https://rcpmedicine.co.uk/{year}/pricing",)` if supported for booking pages).

### 54 IFOS (live 11, priced 3)
- IFOS's own event page shows only a range ("Cost: $335 – $670") for some events. The congresses link to their own sites (stored booking_url), with fees on a "Registration" page:
  - mediproduce.com/meniere2027/…/registration.html: JPY, "70,000JPY (approx. 450USD)"
  - mediproduce.com/orlhns2027/…/registration.html: page found, amounts not read
  - espo2027.com/registration (EUR table, plus dinner tickets)
  - chole2027.com/registration/ (EUR table, early / standard / onsite)
  - els2027.org/registration/ (EUR table)
- The priced example (4107) links to neckultrasound.com ("670 EUR … 50% discount (335 EUR)").
- Suggested map: `PricingMap(location="booking_page", booking_link_texts=("Website", "Registration", "Register"), booking_render=True, layout="table", ai=True)`, with a second hop to the "Registration" link on the congress site, and `currency_marks={"JPY": "JPY"}` if JPY is not already understood. Drop the dinner / social tickets with `ignore`.

### 61 BSGE (live 18, priced 10)
- The event details box shows "Price £540-£600" (6099, unpriced; 3623 shows £250-£600 and is priced). It is a range with no labels; the tiers are in the "Programme / Download" PDF or on the outside "Website".
- 2705 RCOG World Congress: RCOG registration page (sign-in; no fees in text).
- 3740 webinar: Zoom registration (no price shown). 2698 ACN: programme PDF only. 3624: no fees.
- Suggested map: `PricingMap(location="page", layout="lines", ai=True, notes="details box 'Price £X-£Y' is a range: store as From £X only if the contract allows ranges; fees otherwise in the programme PDF")`. pdf is not yet read (NOT_YET_READ).

### 87 AASLD (live 10, priced 3)
- AASLD's own meetings have a "Registration Information" table on the page (3022: Early Bird / Regular by member type). The "Register Now" link goes to my.aasld.org (sign-in).
- All 5 unpriced events (6063 TASL, 6064 APASL, 6066 KASL Liver Week, 6067 EASL, 6069 ALEH) are partner societies' meetings, listed with no fees and no booking link.
- Suggested map: `PricingMap(location="page", section="Registration Information", layout="table")`. The partner meetings are "none".

### 48 AAGL (live 6, priced 1)
- Unpriced: 6065 webinar, 4668 workshop, 2166 / 2171 international congresses, 2175 Global Congress. No fees and no registration link on the pages (save-the-date style).
- The priced example (2161) links to cmetracker.net ("USF CAMLS – MIGS 2027 Registration Link"), which lists "Fees: Physician - Main Course: $2,999.00 …".
- Suggested map: `PricingMap(location="booking_page", booking_link_texts=("Registration Link",), booking_hosts=("cmetracker.net",), booking_render=True, layout="lines")`. The rest are "none" until AAGL publishes fees.

### 130 BSG (live 14, priced 9)
- Own conference pages have a "Registration fees" block ("1-Day ticket Members: £50.00 … Non-Members: £100.00", 3170).
- Unpriced: 3169, 4626, 5962, 6014 are webinars registering through Teams / Demio (no price shown; free); 3894 trainees course goes to tfilodestar, then eventsair member / non-member forms with no fees in text.
- Suggested map: `PricingMap(location="page", section="Registration fees", layout="lines")`. Webinars: none.

### 125 BMFMS (live 10, priced 6)
- The event pages have no fees. "Book online for this event" leads to outside sites:
  - onsite / english.extempore.info: Tilda shop; prices load in the shop widget, not in page text
  - bmfmsconference.co.uk/bmfms27 → "Register" → a registration start page with no fees
  - nursing2027.spectrumconferences.com/registration/: 404
  - healthcareconferencesuk.co.uk (priced 4087): "Fee Options … £295.00 (£354.00)", the VAT-bracket format fixed in round 2
- Suggested map: `PricingMap(location="booking_page", booking_link_texts=("Book online for this event", "Full conference details and registration"), booking_render=True, layout="lines", ai=True)`. The extempore shops need `images` or a product-widget read; mark them unclear.

### 171 ENT UK (live 11, priced 7)
- Own pages show a "Ticket Price" block once tickets are on sale (4362: "ENT UK Members - SFO 2027 Webinar £0.00").
- The unpriced 4369 BOARS, 4370 SFO Conference, 4371 Global Health, 6020 BSHENT have no "Ticket Price" block yet (only the general membership text).
- Suggested map: `PricingMap(location="page", section="Ticket Price", layout="lines")`. Unpriced ones are not yet published.

### 39 CoSRH (live 5, priced 2)
- Own pages have a "Pricing" section (4349: "CoSRH members £353 Non-members £353").
- Unpriced: 4352 Essentials of Menopause Care ("Sign in or create an account to register"; no Pricing section), 4690 and 4662 "Save the date" conferences (no fees).
- Suggested map: `PricingMap(location="page", section="Pricing", layout="lines")`. Others: not published / sign-in.

### 56 ISUOG (live 12, priced 9)
- Course pages have a "Registration" section with a "Course fees" table on the page (2517). "Register Now" goes to Cvent (no prices in text).
- Unpriced: 3553 Ultrasound Essentials → isuogue.bethereglobal.com (booking flow, no prices in text); 4350 has a "Registration" section with no amounts; 3139 World Congress page has no fees.
- Suggested map: `PricingMap(location="tab", section="Registration", layout="table")`. bethereglobal: unclear (flow only).

### 73 BIA (live 6, priced 3)
- Event pages link to an eventsairsite.com site. The link text is the bare URL; fees are on ".../registration-and-fees" (4265: Member / Non-member, full conference and one day, early / standard).
- Suggested map: `PricingMap(location="booking_page", booking_hosts=("eventsairsite.com",), booking_link_texts=("eventsairsite.com",), url_patterns=("{booking}/registration-and-fees",), booking_render=True, layout="table")`. If link texts must be words, match on the href host instead.

### 85 ESAIC (live 7, priced 4)
- esaic.org and euroanaesthesia.org returned HTTP 429 to the Mac browser on every try (blocked for automated visits).
- 2985 (St Anton symposium, own site st-anton-anaesthesie.de): no fees on the home page.
- Suggested map: none until the block is solved; keep stored prices.

### 64 ECCO (live 6, priced 4)
- Mixed hosts:
  - 6050: iconference.ae; tickets load in a JavaScript shop, no prices in text
  - 4647: icaregroup.org/meetings, no fees
  - 3672 (priced): the ESGAR workshop page now returns 404
- Suggested map: `PricingMap(location="page", ai=True)`. Little to gain.

### 84 BDIAP (live 3, priced 1)
- Study days have a "Registration" sub-page (registration.aspx) with a fee table:
  - 2969 Approach to Cut-Up: IAP member / non-member by grade
  - 2967 Molecular Pathology: full / concession rates (it also has Eventbrite "From £75")
- 2968 Belfast Pathology 2027: "Registration To be announced".
- Suggested map: `PricingMap(location="subpage", link_texts=("Registration",), layout="table")`.

### 121 ABS (live 10, priced 8)
- Own courses and meetings have a "Registration" page with a fee table (3372: "Non Members £210 / Members £210 / Early Rate …").
- Unpriced:
  - 4062 Mammary Fold Pre-ABS Meeting: its "Registration" link goes to the ABS Conference 2027 registration page (fee table: member upper / lower, early / standard / late). That page covers the conference, so check it applies to this pre-meeting before using it.
  - 3376: International Breast Cancer Congress → ibccdublin.ie/registration (EUR: early bird €725 / €625 / €450 / €325, dinner €100 + VAT).
- Suggested map: `PricingMap(location="subpage", link_texts=("Registration",), layout="table")`, with `booking_link_texts=("Register now",)` for outside congresses.

### 128 BAPM (live 4, priced 2)
- Own event pages have a "Book tickets" table ("Ticket Cost Quantity BAPM Member Ticket Free Members only …").
- The Spring Conference books through cfsevents.eventsair.com (no fees in text). Its page only says "Early Bird tickets … Book before 31 January".
- 3288 Measure with Confidence: no fees on the page.
- Suggested map: `PricingMap(location="page", section="Book tickets", layout="table")`. "Free" is £0 for members.

### 12 RCR (live 41, priced 24)
- my.rcr.ac.uk event pages.
- Unpriced:
  - 1696 / 1700 / 1701: Portfolio Pathway drop-in clinics ("open drop-in session; you're welcome to join without registering": free).
  - 6032: BSTI session.
  - 3514: SBA workshop.
- The priced 4578 is in "a free series of webinars". The site menu carries "2027 exam fees explainer" and "Exam fee reimbursement" links that must not be read as event prices.
- Suggested map: `PricingMap(location="page", layout="lines", ignore=("exam fee",), ai=True)`. Free sessions: £0 only where the page says free.

### 18 AACR (live 40, priced 28)
- Meeting pages have a "Registration" tab / section with the fee table (947: "Advance (by December 2) / Regular", by member type, USD).
- Unpriced:
  - 3929 / 3930 / 3934: AACR on Campus (no fees).
  - 2127: EORTC-ESMO-AACR workshop; fees on eortc.org.
  - 958: special conference; no registration table yet.
- Suggested map: `PricingMap(location="tab", section="Registration", layout="table", booking_link_texts=("visit the workshop website",))`.

### 47 AANS (live 7, priced 0)
- Unpriced:
  - 4006 / 4007 / 4008 / 4319: webinars (Zoom registration, no price shown).
  - 2168: "Visit Event Website" → nmskullbase.org ("Registration fees • Attending physician. . . $2,500 • Trainee. . . $1,500 …").
- Suggested map: `PricingMap(location="booking_page", booking_link_texts=("Visit Event Website",), layout="lines", ai=True)`. Webinars: none.

## Saved pages (fixtures)

File names are `<event id>_<event|booking|outside>_<n>.html`. "outside" here means a page reached from the event page, which can be on the same site.

- 118: `3347_event.html` (https://www.baus.org.uk/professionals/events/4749/urogynaecology_urology_urodynamics_colorectal_procedures); `3349_outside_1.html` (https://thegriffininstitute.arlo.co/w/courses/1103-retziussparing-robotic-prostatectomy-masterclass/1510); `3347_outside_2.html` (https://forms.cloud.microsoft/pages/responsepage.aspx?id=58gaefuGGka2WUICx4h--6uhjPJftCRLrfB9hvXPQVlUODROM0lDN); `3636_outside_0.html` (https://www.uclhcharitycourses.com/module/course-fee-2027-01-18)
- 126: `4190_event.html` (https://www.pleura.org.uk/product/thoracoscopy-assistants-course-2027/); `4189_event.html` (https://www.pleura.org.uk/product/uk-thoracoscopy-course-2027/); `4182_event.html` (https://online.royalpapworth.nhs.uk/event/cardiothoracic-skills-course-cats-2027/)
- 4: `6049_outside_5.html` (https://rcpmedicine.co.uk/2027/pricing)
- 54: `4107_event.html` (https://ifosworld.org/event/basic-head-and-neck-ultrasound-course/); `4107_booking.html` (https://www.neckultrasound.com/basic-program); `2296_outside_6.html` (https://www.mediproduce.com/meniere2027/contents/register/registration.html); `4110_outside_9.html` (https://www.chole2027.com/registration/); `4553_outside_10.html` (https://www.els2027.org/registration/); `4108_outside_8.html` (https://www.espo2027.com/registration)
- 61: `6099_event.html` (https://www.bsge.org.uk/event/advanced-transvaginal-ultrasound-course-hands-on-endometriosis-masterclass/); `3623_event.html` (https://www.bsge.org.uk/event/bsge-state-of-the-art-endoscopic-practical-skills-course-and-certification-gesea)
- 87: `3022_event.html` (https://www.aasld.org/save-date-2027-spring-emerging-topic-conference)
- 48: `2161_outside_15.html` (https://cmetracker.net/USF/Publisher?page=pubOpen#/)
- 130: `3170_event.html` (https://www.bsg.org.uk/events/ibd-360-2027)
- 125: `4087_booking.html` (https://www.healthcareconferencesuk.co.uk/virtual-online-courses/saving-babies-lives-reducing-still-birth); `4087_outside_27.html` (https://www.healthcareconferencesuk.co.uk/virtual-online-courses/saving-babies-lives-reducing-still-birth)
- 39: `4349_event.html` (https://www.cosrh.org/Public/Event_Display.aspx?EventKey=FAHX270127)
- 56: `2517_event.html` (https://www.isuog.org/event/mastering-doppler-and-ultrasound-imaging-in-obstetrics.html)
- 73: `4265_outside_35.html` (https://fitwise-bia-spring-2027.eventsairsite.com/registration-and-fees)
- 84: `2969_outside_37.html` (https://bdiap.org/study_days/approach_to_cut_up/registration.aspx); `2967_outside_39.html` (https://bdiap.org/study_days/molecular_pathology/registration.aspx); `2967_outside_38.html` (https://www.eventbrite.co.uk/e/bdiap-molecular-pathology-study-days-2027-tickets-2003356701824?aff=oddtdtcreat)
- 121: `3372_outside_43.html` (https://associationofbreastsurgery.org.uk/courses-events/abs-courses-events-calendar/9th-abs-mdt-meeting-breas); `4062_outside_2.html` (https://associationofbreastsurgery.org.uk/abs-conference/abs-conference-2027/registration); `3376_outside_1.html` (https://www.ibccdublin.ie/registration)
- 18: `947_outside_58.html` (https://www.aacr.org/meeting/aacr-special-conference-in-cancer-research-cancer-biology-informed-radioligand-th)
- 47: `2168_outside_60.html` (https://www.nmskullbase.org/advanced-training)