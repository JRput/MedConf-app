# EV-L3 — online location fields, RCPath addresses, city from site chrome (2026-12-14)

Owner items 3, 4 and 5 of 2026-12-14 evening. Nothing was written to the database: the repair tool ran as a dry run only.

## Item 3: RCPCH (31) online events

**Page (fetched 2026-12-14):** the AAC Training Day page's location field reads:

```
<div class="field field--name-field-ev-location field--type-address field--label-inline">
  <div class="field--label">Location</div>
  <div class="field--item">Online</div>
```

The fee field says "This is a free, online event open to new and existing AAC Assessors". The old `-online-march` /
`-online-june` / `-online-october` URLs (rows 3128/3131/3133) and `...-training-days-online` (row 2997) now 301 to the new
slugs `...-training-day-march|june|october`. Those new slugs are already stored as rows 3643/3653/3656, which are online
with no place. The duplicates belong to EV-D7.

**Reader fault:** `_extract_venue` treated any non-empty location text as an address and set `in_person`. Its docstring said
online events have no location field, which is no longer true. `_read_fields` also took the field's whole textContent
("Location Online", label included) when there was no `.address`.

**Fix (`extractors/rcpch.py`):**
- An online event's location text is now read from the `.field--item` only.
- A value that is only an online marker sets `event_format='online'` and sets venue, city, region and country to NULL.
- The check is `location.is_online_location`, a new public helper on the shared marker vocabulary
  (`_MARKER_CORE` / `_MARKER_FILLER` / `_MARKER_LABELS`). It accepts: Online, Location Online, Virtual, Webinar, Zoom,
  Microsoft Teams, Online event, Live stream, Online via Zoom, and "Virtual event, United Kingdom" (a marker plus a
  country only).
- It rejects: "London, Online", "Teams Valley Conference Centre", "Online and in person", "Hybrid".
- The docstring is corrected.
- `LISTING_URL` is now `https://www.rcpch.ac.uk/news-events/events`.

**Listing switch (read-only walk, `list_shells_override()` called directly, 2.2 s between requests):**
- Pages 0–4 gave **35 shells**.
- **35/35 equal a stored live `source_url`, 0 differ, 0 match archived rows, 0 have no stored row.**
- 20 live rows are no longer on the listing. They are the old `-online` slugs (13 courses, plus AAC 2997/3128/3131/3133,
  3442/3457/3458), whose pages redirect to the new-slug rows. These are possible duplicates for EV-D7.

**Other live RCPCH/RCPath rows with the same pattern** (SQL over venue, city, format and title): only 2997 (venue "Online",
city "London", format online), 3128, 3131, 3133 and 5984. All of them are in the repair tool.

## Item 4: RCPath (26) rows without a location

Verdict for each row (page fetched 2026-12-14):

| id | verdict | page text |
|---|---|---|
| 5984 | **ONLINE — missed by reader** | `.event-panel` "Address: **Virtual event, United Kingdom**" |
| 5985 | **MISSED BY READER** | banner "To be held in London"; Address "The Knowledge Center - British Library, British Library, 96 Euston Road, London, NW1 2DB, United Kingdom" |
| 5986 | **MISSED BY READER** | banner "To be held in London"; Address "Cavendish Venues, 44 Hallam Street, London , W1W 6JJ, United Kingdom" |
| 5987 | **MISSED BY READER** | banner "To be held in London"; Address "Wellcome Collecftion , 183 Euston Road, London, NW1 2BE, United Kingdom" (the typo is on the page) |

**Reader fault:** external-event pages have no Location tab and no sidebar h3. The place sits in
`.event-panel li > label "Address:" + strong`, which `_extract_venue` never read. A banner hint other than a
country or region ("To be held in London") was dropped on purpose.

**Fix (`extractors/rcpath.py`):**
- The `.event-panel` Address `<strong>` is read after the Location tab and before the sidebar fallback. Only that element
  is read, never the "Also of Interest" carousel.
- `is_online_location` joins the online test.
- A banner "To be held in <known UK city>" now gives the city and region (venue NULL) when no address exists.
- The online branch also sets country to NULL.

Tests use reduced live fixtures, with contact e-mails removed.

**Observed, not changed (owner's call):** older RCPath rows hold venue values with an "Also of Interest …" tail. Some also
have a city that contradicts their own venue:
- 1320: "SEC Glasgow … Glasgow …", stored city **Manchester**.
- 2877: "QEII Centre … London …", stored city **Liverpool**.

Tails also appear on 1325, 3670, 4256, 4315, 4329, 4332 and 4333. These are a different defect (a page-text "Address:"
window plus a dict-order city pick). They are not in the reviewed id list.

## Item 5: where "London" on 3128/3131/3133 came from

**Evidence:**
1. Scrape run 39560479455 (2026-10-21 07:16–07:19, group E) inserted the rows. The reader of that day read
   "Location Online" as an address, which set `in_person`. Its city table has no entry for that text, so the scrape wrote no
   city.
2. Remediator run 39573419666 (`gh run view --log`, group E), 2026-10-21:
   ```
   09:04:10 remediator source 31: first rows this run: [3128, 3131, 3133]
   09:04:10 remediator source 31: 14/38 rows have gaps
   09:04:12 GET .../advisory-appointments-committee-aac-training-day-online-march 200
   09:04:29 POST .../chat/completions 200
   09:04:30 PATCH conferences?id=eq.3128 (x3)
   ```
   Rows 3131 and 3133 got the same sequence at 09:04:51 and 09:05:14.
3. `remediator/fixers/venue.py` at that commit (6815173) did this:
   ```
   for city in _UK_CITIES:
       if re.search(rf"\b{re.escape(city)}\b", page_text):
           return city, "heuristic_known_city"
   ```
   The RCPCH footer on every page reads "Registered office: 5-11 Theobalds Road London WC1X 8SH".
4. The same writer did the same thing to RCPCH before. `reports/remediation/2026-09-21/source-31.json` shows
   `{'conference_id': 1831, (old AAC row) 'field': 'city', 'value_before': 'None', 'value_after': 'London', 'method': 'heuristic_known_city'}`,
   along with 1800, 1820, 1846, 1866, 1869, 1887, 1900, 1906 and 1909, all online.
5. The 2026-10-30 clean-up (`tools/repair_heuristic_city.py`) reads only local report files. There is no local
   `2026-10-21/source-31.json` (that run's artifact list is empty), so these rows were never seen.
6. No `data_quarantine` row and no `field_evidence` entry exists for the city. The only copies are the 12 Dec archive and
   un-archive entries.

**Conclusion:** the remediator city fixer took the city from the site footer (the organiser's registered office).

**Still open after the 30 Oct hardening (reproduced against HEAD):** with no labelled place, the model step saw the footer
line, because it has 7 words and counts as prose. `city_in_location_context` then accepted "London" because a postcode
follows it. Result: `fix_city(in_person row, page, llm→"London") == ("London", "llm_strict")`. Separately,
`fix_venue("Location: Online")` returned the venue "Online", which is how row 2997 got its venue.

**Block (shared code path, `remediator/fixers/venue.py`):**
- `location_says_online(page_text)`: a labelled location value ("Location: Online", or the label line "Location" followed
  by the line "Online") that is only an online marker stops `fix_venue` and `fix_city`.
- An online marker is never returned as a venue.
- The footer-signature pattern is wider: it now also matches registered office/address, "Incorporated by Royal Charter",
  "registered in England", charity number and VAT number. Lines that match it are removed from `main_content` (the model's
  input) and skipped by `city_in_location_context`.
- Labelled venue lines still work: "Venue: Leeds Town Hall, Leeds LS1 3AD" gives Leeds from the heuristic, and
  "Venue: Leeds Town Hall" gives Leeds when the model says Leeds. A model answer of "London" taken from the footer is refused.

The extractors read only their own location field, so they never see the footer.

## Repair tool: `medconf-scraper/tools/repair_online_location.py`

- The dry run is the default. It writes nothing.
- It covers only the reviewed ids: 2997, 3128, 3131, 3133, 5984–5987.
- It fetches each row's own page, runs the fixed reader and canonicalises the result with `location.normalise`.
- `--apply` writes through `database.patch_conference`:
  - with `tool_context` and an own-page evidence corpus;
  - compare-and-swap on the five place columns as read;
  - run id `repair-online-location-20261214`;
  - removed values are copied to `data_quarantine` (tested);
  - it refuses to run if the data contract is off for the source.
- `--apply` also makes the one-row `scraper_sources` 31 update (`base_url` and `pagination_template`), conditioned on the
  old values.

Dry run: **exit 0**. Rows read 8, rows to change 8, field changes 24, listing columns to change 2.

| id | change |
|---|---|
| 2997 | venue "Online" → ∅; city London → ∅ (format already online) |
| 3128 / 3131 / 3133 | event_format in_person → online; city London → ∅ |
| 5984 | event_format ∅ → online |
| 5985 | in_person; venue "The Knowledge Center - British Library, British Library, 96 Euston Road"; London / London / United Kingdom |
| 5986 | in_person; venue "Cavendish Venues, 44 Hallam Street"; London / London / United Kingdom |
| 5987 | in_person; venue "Wellcome Collecftion , 183 Euston Road"; London / London / United Kingdom |
| scraper_sources 31 | base_url `/events` → `/news-events/events`; pagination_template `/events?page={n}` → `/news-events/events?page={n}` |

## Fix wave EV-FX1 (review EV-R, 2026-12-14)

**LOW-D closed.** `remediator/fixers/venue.location_says_online` is now online-ONLY: it collects every labelled location value
(Venue: / Location: / Address: / held at windows outside the footer zone, and the line after a label-only line) and answers
True only when one is an online marker and none names something real (a value with letters that is neither an online marker
nor a notice such as TBC). "Location: Online\nVenue: RCP London" -> False (hybrid / unknown: the venue may be read);
"Location: Online" or "Location\nOnline\nVenue: TBC" -> still True. `location.is_online_location` accepts a UK nation after the
marker ("Online, Wales", "Online, Scotland", "Online, Northern Ireland", like "Online, Ireland" / "Online, England"; the
gazetteer has no entry for the three nations); the multi-line "Location: Online\nVenue: RCP London" was already False there.
Tests: `test_ev_fx1.py` LOW-D section (red on 5a9bcba for Wales / Scotland / Northern Ireland and the venue-line case). Dry run
`DATA_CONTRACT_SOURCES=all tools/repair_online_location.py`: exit 0, rows read 8, rows to change 8, field changes 24, listing
columns 2 - identical to the reviewer's run; nothing written.
