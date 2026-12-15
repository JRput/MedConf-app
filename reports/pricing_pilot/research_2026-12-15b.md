# Pricing-map pilot, round 2: four more sources (15 Dec 2026)

Read-only research, same method as `research_2026-12-15.md`. Nothing was written to Supabase, no repo variable was
changed, the scraper was not run. Pages were rendered with Playwright on 15 Dec 2026 (a fresh browser context per
page, which FICM's Cloudflare needs) and saved under `medconf-scraper/test_fixtures/pricing_pilot/<source_id>/`
(`.html` rendered DOM, `.txt` visible text with final URL and status). E-mail addresses were replaced with
`redacted@example.invalid`, third-party Google Maps keys with `REDACTED_THIRD_PARTY_GOOGLE_MAPS_KEY`, and the ESGO
congress bank account / IBAN with `REDACTED_ACCOUNT` / `REDACTED_IBAN`.

Draft maps were added to `medconf-scraper/extractors/pricing_maps_draft.py` (still not imported by anything).
Re-run: `cd medconf-scraper && SUPABASE_URL=http://127.0.0.1:9 SUPABASE_KEY=offline python ../reports/pricing_pilot/run_pilot_check_b.py`
Run against main at af2fbec (the step now refuses redirected fee pages and drops hidden content).

## Summary

Of the 4 requested sources, 2 keep their fees on their own site (FICM, RCPath) and 2 do not (EANM, ALSG). Going down
the backup list: RCSEng and CRF also keep the fees elsewhere; RCPE and ESGO keep them on their own site. The 4 usable
sources are therefore **FICM, RCPath, RCPE, ESGO**.

| Source | Where the real fees live | Usable for the pilot? | Draft map read vs live site |
|---|---|---|---|
| RCPE (30) | "Fees" tab on the event page (`div#fees`, hidden until clicked), a real `<table>` | **Yes** | **Match on every paid fee** (4 events, all amounts right) but **£0 tiers dropped** (LMIC Fellow, Student Member, Collegiate/Associate on the trainees day). No early-bird on this site. |
| ESGO congress (21) | Same host sub-page `congress.esgo.org/attend/registration/`: member + non-member tables, 3 dated columns | **Yes** | **Match**: 48/48 tiers with correct early-bird flag and deadlines; additional fees, press and exhibition badge left out. With `default_currency="EUR"` it also read the **bank-details table** ("Bank Code: 4835" -> €4,835); the draft map leaves the currency unset, which drops it. Only one event per year. |
| FICM (41) | One line on the event page: "Registration fee: £55", "Price: £75", or "free" in the text | **Yes (own page)**, needs a step change | **Miss**: prices are text lines, not tables; 0 read on every event. Stored prices kept (safe). |
| RCPath (26) | "Registration Fees" tab on College events: "UK Member and Non-member: £155" text lines | **Yes (own page)**, needs two step changes | **Miss**: text lines, not tables; and the new hidden-content filter **removes the fee text** (it sits in a nested `mobile-accordion-content` that is `display:none`, inside the hidden tab panel). Stored prices kept (safe). |
| EANM (51) | Not on eanm.org: event pages are empty; ESMIT courses link to the generic `esmit.eanm.org` home, fee on that site's course page (Course Fee €950) | **No** (other site, not linked per event) | Not read (booking_page), stored kept. |
| ALSG (24) | Session table rows; fees set by each running centre, almost never shown (1 of ~60 APLS rows: "Cost of this two-day course is £650."); booking via centres' e-mail / sites | **No** (no per-event fee) | Not read, stored kept. Keep the existing Notes-cell reader. |
| RCSEng (2), backup | Event page shows only "From £85" / "Deposit: £10- £35"; the breakdown is on `rcseng.eventsair.com` | **No** (outside booking site) | Not read, stored kept. |
| CRF (80), backup | Each card links to the meeting's own domain (complexcoronarysummit.com, tctconference.com ...) | **No** (outside sites) | Not checked further. |

## What would need fixing in the pricing step

1. **Free tiers are dropped** (RCPE). `parse_pricing_tables` keeps only amounts > 0, so "£0" rows (members who
   attend free) vanish. A £0 row in a mapped fee table is a real, useful price ("free for students").
2. **Price text lines are not read** (FICM, RCPath; also Resus from round 1). "Label: £N" / "Registration fee: £N"
   lines inside the mapped place need a small line reader (one label, one amount, one currency). Three of the ten
   own-site sources researched so far publish fees this way.
3. **Nested hidden wrappers inside a mapped tab** (RCPath). `_drop_hidden(keep_root=True)` keeps the tab panel but
   drops the `div.mobile-accordion-content` (`style="display:none"`) inside it, which is where the desktop fee text
   also lives. For a mapped section, hidden wrappers inside it should be kept too (or only `hidden`-class leftovers
   dropped), otherwise any tab built this way reads as empty.
4. **`default_currency` turns bare numbers into prices** (ESGO). With EUR set, "Bank Code: 4835" in the bank-details
   table became a €4,835 tier. Leave `default_currency` unset when the site prints its currency, or skip label rows
   that are not fee words (bank, account, IBAN, code).
5. **`link_texts` unsafe again** (ESGO): the menu has two "Registration" links, the second to a draft page
   (`/sample-page/registration2/`) with a different fee grid. The map uses `url_patterns`.

Recommended pilot order: **RCPE and ESGO now** (with fixes 1 and 4 in the map or step), **RCPath and FICM after fixes
2 and 3**.

---

## RCPE (30)

Events checked (from https://www.rcpe.ac.uk/events):
- https://www.rcpe.ac.uk/events/public-health-health-and-obesity (online symposium, 28 Jan 2027)
- https://www.rcpe.ac.uk/events/acute-dermatology (online half-day course, 13 Jan 2027)
- https://www.rcpe.ac.uk/events/medical-trainees-conference-2027
- https://www.rcpe.ac.uk/events/medicine-older-people-1

Where fees live: the event page's "Fees" tab (`<a href="#fees">Fees</a>` -> `div#fees`, `display:none` until
clicked), a `<table>` headed "Fee £".

Real prices:

| Label | Health & Obesity | Acute Dermatology | Medicine of Older People | Medical Trainees 2027 |
|---|---|---|---|---|
| Standard Fee | £275 | £145 | £275 | £275 |
| RCPE Fellow, Collegiate & Associate Member | £175 | £95 | £175 | - |
| RCPE Fellow | - | - | - | £175 |
| RCPE Collegiate, Associate, Student & Foundation Member | - | - | - | £0 |
| Allied Health Professional | £175 | £95 | £175 | £175 |
| RCPE retired Fellow and RCPE Foundation Member | £80 | £45 | £80 | £80 (Retired Fellow) |
| RCPE Fellow in low or lower-middle income country | £0 | £0 | £0 | £0 |
| RCPE Student Member | £0 | £0 | £0 | - |
| Standard Fee - student | - | - | - | £25 |

No early-bird. Looks like a price but is not a ticket: "save up to 100% on event fees" (membership pitch), Fellows
vouchers, free places for unpaid posts / refugee doctors, Scotland Deanery block grant, cancellation within 4 days.

Draft map: `PricingMap(location="tab", section="Fees", default_currency="GBP", ignore=<non-ticket words>)`

read_prices returned: `complete=True`; Health & Obesity, Acute Dermatology, Older People 4 tiers each, Trainees 5;
every paid amount and label correct (labels prefixed "Registration fees · ", the step's own section heading). All £0
rows missing (2 per event, 2 on the trainees day).

**Match for paid fees; £0 tiers missing.** Ready to pilot once £0 rows are kept.

## ESGO congress (21)

Events checked: the source covers only the annual congress.
- https://congress.esgo.org/ (ESGO 2027 Congress, London, 25-27 Feb 2027) -> https://congress.esgo.org/attend/registration/
- also saved: https://congress.esgo.org/sample-page/registration2/ (a second "Registration" menu link: draft page with a different grid, e.g. €800 / €950 / €1,200 row)

Where fees live: same-host sub-page `/attend/registration/`, two fee tables (members, non-members) plus an "Additional
fees" table.

Real prices (EUR incl. VAT; Early-bird until 17 Dec 2026, Standard until 18 Feb 2027, Onsite from 19 Feb 2027):

| Category | Member early / std / onsite | Non-member early / std / onsite |
|---|---|---|
| Individual professional | €550 / €700 / €950 | €850 / €1,000 / €1,250 |
| Student | €125 / €225 / €375 | €225 / €325 / €475 |
| Resident | €175 / €275 / €425 | €275 / €375 / €525 |
| Fellow | €225 / €325 / €475 | €325 / €425 / €575 |
| Nurse | €175 / €275 / €425 | €275 / €375 / €525 |
| Country List A | €310 / €410 / €560 | €410 / €510 / €660 |
| Country List B | €160 / €260 / €410 | €240 / €340 / €490 |
| Industry (partner / other) | €950 / €1,100 / €1,300 | €1,250 / €1,400 / €1,600 |

Looks like a price but is not a ticket: Press registration €300; Exhibition visitor badge €400; environmental
sustainability contribution €10 and practice-management (card handling) €15 (mandatory add-ons); workshops €50, run &
walk €15, networking event €55 (optional); €50 cancellation admin fee; €20 badge reprint; the bank-details table.

Draft map: `PricingMap(location="subpage", url_patterns=("{base}/attend/registration/",), ignore=<non-ticket words + sustainability, practice management, workshop, run & walk, networking, press, exhibition visitor>)` (no default_currency).

read_prices returned: `complete=True`, 48 tiers = the 16 rows x 3 columns above, amounts, early-bird flag and
deadlines (2026-12-17, 2027-02-18) correct; press, exhibition and additional fees left out. With
`default_currency="EUR"` (first draft) it also returned "Group registration · Bank Code: · €4,835".

**Match** (with the currency left unset). Ready to pilot.

## FICM (41)

Events checked (from https://www.ficm.ac.uk/events, both pages):
- https://www.ficm.ac.uk/events/eeg-in-the-icu-0 (11 Mar 2027, Birmingham)
- https://www.ficm.ac.uk/events/fficm-oscesoe-exam-online-course-spring-2027
- https://www.ficm.ac.uk/events/preparing-for-your-first-icm-consultant-job-a-practical-guide-to-job-planning
- https://www.ficm.ac.uk/events/college-of-icm-clinical-leads-meeting-2027
- also saved: ACRE webinar (Zoom, no fee shown)

Where fees live: on the event page, as one text line in the body under "Key details" (no table, no tab). Booking
goes to eventsforce.net / events.rcoa.ac.uk / eu.eventscloud.com / Zoom (outside sites), which may show more.

Real prices:

| Event | Label | Amount |
|---|---|---|
| EEG in the ICU | Registration fee | £55 |
| FFICM OSCE/SOE Online Course | Price (access until March 2027) | £75 |
| First ICM consultant job webinar | "free evening webinar" | free |
| Clinical Leads Meeting 2027 | by invitation, no fee shown | - |

Draft map: `PricingMap(location="page", default_currency="GBP", ignore=<non-ticket words>)`

read_prices returned: `complete=False`, "no prices parsed at the mapped page; stored prices kept", all four (text
lines, not tables). The £55 line survives the hidden-content filter, so a line reader would find it.

**Miss.** Needs fix 2 (price text lines).

## RCPath (26)

Events checked (from https://www.rcpath.org/profession/conferences/events.html, upcoming blocks):
- https://www.rcpath.org/event/medical-examiner-virtual-training-2.html (College, 20 Jan 2027)
- https://www.rcpath.org/event/medical-examiners-officer-virtual-training-2.html (College)
- https://www.rcpath.org/event/autopsy-webinar-series-anaphylaxis.html (College webinar, no fee tab)
- https://www.rcpath.org/event/52nd-topics-in-infection.html (external event, no fee tab)
- also saved: Viral Hepatitis webinar (College, no fee tab)

Where fees live: College-run events have a "Registration Fees" tab (some pages "Registration fees"); its panel holds
`<p><strong>Label:</strong> £N</p>` lines. External events: fees on the organiser's site. College webinars: no fee
shown.

Real prices:

| Event | Label | Amount |
|---|---|---|
| Medical Examiner Virtual Training | UK Member and Non-member | £155 |
| Medical Examiners Officer Virtual Training | UK Member and Non-member | £155 |
| Autopsy webinar / Viral Hepatitis webinar | none shown | - |

Looks like a price but is not a ticket: "administrative charge of £10.00 ... on all cancellations".

Draft map: `PricingMap(location="tab", section="Registration Fees", default_currency="GBP", ignore=<non-ticket words + "administrative charge">)`

read_prices returned: both paid events `complete=False`, "no prices parsed at the mapped tab"; webinars and the
external event "section 'Registration Fees' not found". The tab is found, but after `_drop_hidden(keep_root=True)`
the £155 text is gone (nested `mobile-accordion-content style="display:none"`), and it is a text line anyway.

**Miss.** Needs fixes 2 and 3, and a case-insensitive section match ("Registration fees" on some pages).

## EANM (51) - not usable

Events checked (from `https://eanm.org/wp-json/stec/v5/events`, 500 records, about 40 upcoming):
- https://eanm.org/stec_event/esmit-onsite-course-breast-cancer/ (18-19 Mar 2027, Vienna)
- https://eanm.org/stec_event/esmit-onsite-course-which-dosimetry-for-which-treatment/
- https://eanm.org/stec_event/2027-trinational-congress-of-nuclear-medicine/ (third party)
- also saved: https://esmit.eanm.org/ and https://esmit.eanm.org/event/nuclear-medicine-in-breast-cancer/

Where fees live: the calendar event pages show nothing (JS shell; the API record has empty content and links every
ESMIT event to the generic `https://esmit.eanm.org/`). The fee is on `esmit.eanm.org`'s own course page
("Course Fee €950" for Nuclear Medicine in Breast Cancer, including course book, breaks and group dinner), another
host, not linked from the event. Third-party entries: organisers' sites.

Draft map: `booking_page` (not read). **Cannot be piloted.**

## ALSG (24) - not usable

Checked: https://www.alsg.org/coursedates/courseview.php?coursetype=APLS%202%20Day (about 60 sessions), MIMMS 2 Day,
ATLS, PLS (no sessions listed today).

Where fees live: one session table per course type; each session is run by a centre that sets its own fee. Only one
APLS row states a fee in its Notes cell ("Cost of this two-day course is £650.", Llandough Hospital, 10-11 Mar
2027); other rows give a centre e-mail or an outside booking site. There is no per-course fee to map, and the session
table has no fee heading.

Draft map: `booking_page` (not read). **Cannot be piloted**; the existing Notes-cell reader is the right tool.

## RCSEng (2) - backup, not usable

Events checked (from https://www.rcseng.ac.uk/news-and-events/events/calendar/):
- https://www.rcseng.ac.uk/news-and-events/events/calendar/sas-conference-2027/ ("From £85")
- https://www.rcseng.ac.uk/news-and-events/events/calendar/dental-research-symposium/ ("From £45")
- https://www.rcseng.ac.uk/news-and-events/events/calendar/international-womens-day-reception-2027/ ("Deposit: £10- £35")
- https://www.rcseng.ac.uk/news-and-events/events/calendar/interview-skills-masterclass-january-2027/ ("free and exclusively for RCS England members")

Where fees live: the event page has only the lowest price ("From £85") or a range in the highlights sidebar; the
per-category fees are on `rcseng.eventsair.com` (outside booking site). **Cannot be piloted** for full fees.

## CRF (80) - backup, not usable

Checked the calendar https://www.crf.org/crf/news-and-events/events-calendar: every card links to the meeting's own
domain (complexcoronarysummit.com/register, tctplusafrica.com/register, thtmeeting.com/register, tctconference.com
...). Fees are on those sites. **Cannot be piloted.**

## Saved files

`medconf-scraper/test_fixtures/pricing_pilot/`: `30/` RCPE (4 events + listing), `21/` ESGO (home, registration,
draft registration2), `41/` FICM (5 events + listing), `26/` RCPath (5 events), `51/` EANM (3 calendar events, ESMIT
home and course page), `24/` ALSG (4 course-type pages), `2/` RCSEng (4 events), `80/` CRF (listing).
`test_fixture_hygiene.py`, the fvf e-mail check and `test_pricing_map_step.py` pass with these files (431 passed).
