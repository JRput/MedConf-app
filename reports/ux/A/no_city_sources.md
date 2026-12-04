# UX Brief A 4.4 — in-person rows without a city (T3b), 2026-12-04

Pages were fetched under `robots_gate.allowed()`, default User-Agent, at most one request a second.
Counts come from production today: rows where `city` is empty, format is not `online`, and
`location.normalise` still finds no city. RCPCH needed nothing: all 25 of its no-city rows
become `online` under the normaliser ("Location Online" venue text), none stay in person.

## Per source

| Source | Rows | Where the venue lives | Change | Expected effect |
|---|---|---|---|---|
| ACEP 59 | 23 | The ACEP page prints only a state (e.g. https://www.acep.org/master-calendar/emergency-procedures-two-day-course-20272). The organiser's registration page lists "March 13-14, 2027 / Phoenix, AZ" (https://hospitalprocedures.org/course-registration/). | `extractors/acep.py`: `_find_dated_location` (line 321) and `_dated_city_from_organiser` (line 675), called at the end of `_fill_location`. Same-host registration/schedule links only (max 2), robots-gated. A city is taken only when the line opens with the event's own start date and the state is the event's own state. | **Proven live: 23 to 9** (14 Hospital Procedures courses now have city and country). |
| RCGP 1 | 32 | "Primary venue" block on the engage page, rendered as label / venue name / address line in separate elements. textContent glued them: "ZoomZoom", "...VenueNew Road". | `extractors/rcgp.py`: `_extract_primary_venue` now reads innerText; new `_parse_primary_venue` (line 445) and `_STREET_RE`. Online rooms are recognised per line; an address line gives a city only through a comma part or a street word followed by a capitalised town. | 17 Zoom rows (13 "ZoomZoom", 4 "OnlineZoom") become `online` and leave the list; 1 row (East Malling, https://engage.rcgp.org.uk/event/a2kWS000000eqxZ) gets a city. Not re-scraped live: the proof is ACEP. |
| EANM 51 | 8 | The Stec API `excerpt` carries the place without a comma: "Vienna" (6 ESMIT onsite courses), "Val d’Isère (France)", "Congress Center Leipzig Seehausener Allee 1 04356 Leipzig Germany". `_location` only read comma forms. | `extractors/eanm.py`: `_excerpt_place` (line 470), called from `_location`. Three shapes only; sentences, links, "TBC", a bare country never yield a city. Checked against all 43 current shells: no other row changes. | 8 to 0. |
| Resus Council UK 29 | 4 | Nowhere. Parent course pages say fees and places are set by local Course Centres; no dated session is listed (https://www.resus.org.uk/training-courses/adult-life-support/als-modular-advanced-life-support). | None. Venue not published. | 4 stay. |
| RCSEd 28 | 3 | State or country only: "Where is this course held? View locations and dates Kerala" (https://services.rcsed.ac.uk/events-courses/surgical-anatomy-revision-day-anatomy-for-mrcs-osces-international-edition/); "United Arab Emirates"; the FLP page has a contact line. | None. The stored "city" is a region or country; the normaliser already moves it to region/country. Venue not published. | 3 stay (country is filled). |
| RCPCH 31 | 25 | "Location Online" venue text. | None; normaliser reclassifies to `online`. | 0 in person without city. |

## Left with more than 5 unexplained rows
None unexplained. Remaining after the fixes, all explained above:

- **RCGP 14**: 4 rows whose Primary venue is only "Royal College of General Practitioners" (e.g. https://engage.rcgp.org.uk/event/a2kWS000000e237) and 10 whose Primary venue is empty (e.g. https://engage.rcgp.org.uk/event/a2kWS000000ekKH). Follow-up: an institution-to-city alias for the college would need a `location.py` data change (out of this ticket).
- **ACEP 9**: Ohio chapter ultrasound courses (organiser link is the text "OHIO CHAPTER ACEP", not a URL), Rios Associates (schedule page did not match), Art of Medicine (ticketing host returns 403). Follow-up: Rios schedule format and the Ohio chapter page.

## Side finding
EANM LPCCC row stores city "6900 Lugano" (postcode in the city) from the body "Venue:" branch; the normaliser may clean it. Not changed.
