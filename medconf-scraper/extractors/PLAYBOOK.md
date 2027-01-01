# Per-Source Extractor Playbook

A working notes file capturing the patterns we keep hitting when building per-source detail-page extractors. Every new source we onboard goes through roughly the same checklist; this document codifies it so the next extractor takes 15 minutes, not an hour of trial-and-error.

---

## When to add a new extractor

Whenever `scraper_sources` gets a new active row that the FallbackExtractor doesn't handle accurately. Symptoms in the DB:

- `pricing_tiers` empty when the source clearly publishes prices
- `venue_name` / `city` / `region` null on most rows
- `event_format` stuck on `null` or wrong
- `cpd_points` always null while the source page shows them
- `description` is fabricated rather than summarised from page text

Each is a sign the source's HTML structure isn't being read correctly by the generic LLM path.

---

## Two layouts: single-page vs multi-page detail

Before building, classify the source's detail URLs into ONE of two layouts:

### Single-page detail (the usual)
Each event's detail URL renders a self-contained page with all the info — pricing tables, venue, dates, abstract status, all on one URL. Example: `engage.rcgp.org.uk/event/<id>`, `rsm.ac.uk/events/<faculty>/<year>/<slug>/`, `rcseng.ac.uk/news-and-events/events/calendar/<slug>/`.

**No special configuration needed.** Build a normal per-source extractor.

### Multi-page detail (flagship conferences with their own subsite)
Each event has a homepage that's mostly marketing — the actual data is on sub-pages like `/tickets`, `/programme`, `/programme/poster-abstract-submissions`, `/overview/why-attend`. Example: `rcgpac.org.uk` (RCGP Annual Conference).

**Configuration:**
1. In the `scraper_sources` row, set `detail_is_multipage = TRUE`.
2. The `FallbackExtractor` automatically walks same-domain sub-pages and concatenates text. URL allowlist:
   - **Visit**: `programme`, `ticket`, `venue`, `location`, `abstract`, `poster`, `overview`, `speakers`, `registration`, `whats-on`, `faqs`, `info`, `highlights`
   - **Skip**: `cookie`, `privacy`, `terms`, `accessibility`, `sponsor`, `exhibit`, `contact`
3. Capped at 8 pages per event. Adds ~15-30 sec per event in the cloud.

**How to detect during the probe phase:**
- Homepage has <2K chars of *real* content after stripping nav/footer
- Has 10+ same-domain navigation links with "info-looking" paths
- Things like prices/dates/abstracts are absent from the homepage but the page has a "Tickets" / "Programme" link

If a source has BOTH layouts within one site (like RCGP — most events are single-page via engage.*, but the Annual Conference is multi-page via rcgpac.*), handle the split inside the per-source extractor with URL-based branching, as `extractors/rcgp.py:_extract_rcgpac` does.

---

## The four-step build

### 1. Probe the listing page

Goal: confirm `browser.get_event_cards()` already extracts shells correctly for this source, OR identify what selectors need adding to it.

```bash
./.venv/bin/python -c "
from browser import BrowserController
b = BrowserController(); b.launch()
b.navigate('<source listing URL>')
b.page.wait_for_timeout(5000)
cards = b.get_event_cards()
print(f'{len(cards)} cards')
for c in cards[:3]: print(c)
b.close()
"
```

Check for:
- Card count matches what's visible on the page
- Each card has a real per-event `booking_url` (not the listing URL itself)
- `start_date`, `start_time`, `is_sold_out`, `location_hint` populate where the listing displays them
- No false positives (page-header containers, footer items)

If something's missing, the fix is usually in `browser.py:get_event_cards()` rather than the per-source extractor — that function is shared across all sources.

### 2. Probe ONE event detail page

Look at the rendered DOM for the fields that matter. Write a small probe script:

```python
diag = page.evaluate("""() => {
    return {
        # Pricing markup
        priceTables: document.querySelectorAll('.<source-pricing-class>').length,
        priceItems: document.querySelectorAll('.<source-item-class>').length,
        # Venue
        locationHeading: !!Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6'))
                          .find(h => /^location$/i.test(h.textContent.trim())),
        # CPD
        cpdMentions: (document.body.textContent.match(/CPD/gi) || []).length,
    };
}""")
```

The questions that always matter:
- What's the CSS class of the pricing container? (BEM-style classes like `m-price-table` are gold)
- Are prices in nested cells with labels, or flat in `<td>` with `data-th` for the role? (The two layouts we've seen on RSM)
- Where's the venue/address? (Almost always under a `Location` heading or in an `<address>` tag)
- Is there a tabbed UI for member/non-member? Are tabs in DOM at once or lazy-loaded?

### 3. Probe TWO MORE event detail pages with DIFFERENT shapes

This is the step we've been burned by skipping. **One source can have multiple layouts.** RSM uses:
- **Layout A** for multi-day events: `<div class="m-price-table__item">` + `<small class="__label">` per cell
- **Layout B** for single-fee events: `<td data-th="RoleName">£X</td>` flat, no item wrapper

Always probe at least:
- A multi-day priced event (Trauma Symposium pattern)
- A single-fee event (Cybersecurity pattern)
- A **free** event (e.g. a free webinar or member-only lecture) — pricing tables may exist but contain only £0 / "Free"
- An **online** webinar — venue handling may differ

If Step 2 only checked one shape, Step 3 will usually surface a new layout. Build the extractor to handle all of them.

### 4. Write the extractor module

File: `extractors/<source_slug>.py`. Subclass `BaseExtractor`. Implement `extract_detail()`.

Structure that has worked well:

```python
class XYZExtractor(BaseExtractor):
    def extract_detail(self, page, shell, llm_call):
        return {
            **self._extract_pricing(page),       # deterministic
            **self._extract_venue(page),         # deterministic
            **self._extract_cpd(page),           # regex
            **self._extract_dates(page, shell),  # regex / fallback to shell
            **self._extract_soft_fields(page, shell, llm_call),  # LLM (description + specialty)
        }
```

Each `_extract_*` method should be small, testable, and return a partial dict (so `**` merging works). The LLM call is one method, focused only on the genuinely-unstructured fields.

Then add to the registry in `extractors/__init__.py`:
```python
EXTRACTOR_REGISTRY = {
    1: RCGPExtractor,
    2: RCSEngExtractor,
    3: RSMExtractor,
    4: XYZExtractor,   # ← new line
}
```

### 5. Register the source — DB row, registry, CI groups, website taxonomy

Registration touches four places. Step 4 was missed on waves 2a–2d, so the new societies were invisible on the website until the owner noticed.

1. **`scraper_sources` INSERT** with a SHORT `society` code: an acronym or short brand, at most 25 characters. It is the filter chip label, the `?society=` URL value and the taxonomy key. Several rows of the same society share one code.
2. **`extractors/__init__.py`** registry entry.
3. **Identical CI groups** in `.github/workflows/scrape-daily.yml` and `remediator-daily.yml`.
4. **Add the society to `medconf-website/src/lib/taxonomy/societies.ts`** (name, kind, country). Until then the site shows the bare code under "Other" via the runtime fallback, and the daily `taxonomy-check` job fails red.
5. **Before pushing**, run `./.venv/bin/python check_taxonomy.py` (in `medconf-scraper/`) and `npm run check:societies` (in `medconf-website/`).
6. **Live scrape + stored-row diff (added 2026-11-09, HQ LESSONS #95).** The build harness reads static HTML; production reads the Playwright DOM, and the two can take different paths (BAD Annual Meeting: a slider plugin fails under Playwright, the extractor fell back to `/venue/` and shared heuristics stored a nav item as the venue and the late-breaking date as the deadline — after builder, harness and reviewer had all passed it). So the gate ends with one real `./.venv/bin/python main.py --run-now --source N`, then a field-by-field comparison of the stored row (`conferences` + `pricing_tiers` incl. `evidence_url`/`evidence_identity`) against the harness JSON, then `python -m remediator.audit --source N`. Any field that differs is a finding, not noise.
7. **Accuracy sign-off (Brief F, 2026-12-08) — mandatory before a source is set `active`.** A source is done when it is accurate on the live site, not when its tests pass.
   a) The extractor class declares `SOURCE_TYPE` (`listing` | `course_hub` | `single_congress` | `api_feed`; `test_source_type.py` fails otherwise) and any `FIELD_POLICY` (e.g. Resus `{"pricing": "centre_set_no_candidate_fee"}` — every writer honours it through the data contract). An extractor that builds detail from an API sets `DETAIL_NAVIGATION = False` and supplies `_evidence_texts`.
   b) Live run with the contract on for the new source (`DATA_CONTRACT_SOURCES=<id> ./.venv/bin/python main.py --run-now --source <id> --recheck-all`), then a **10-event side-by-side check by a reviewer who did not build it**: every stored field against the live page (dates, venue/city/format, fees + labels, abstract deadline, CPD, description, URLs, organiser). Pass = ≥ 95 % field match and zero contract violations (`data_quarantine` rows for the source explained). `./.venv/bin/python accuracy_report.py --sources <id> --scorecard 10 --dry-run` gives the machine half of the check.
   c) **Count check:** events (and sessions for course hubs) against the site's own listing / pager counts.
   d) **Structured data first:** run `python -m tools.structured_census --only <id> --force`; if the site publishes an API/feed/JSON-LD at least as complete as the HTML, read that (`extractors/structured.py`).
   e) Fixtures saved from the live DOM and redacted (`test_fixture_hygiene.py`).

---

## Masterlist v2 readers (2026-12-29)

Sources 173 onwards are small subclasses of `society_reader.SocietyReader`: every field comes from a fixed place on the society's own
pages, nothing searches other pages, a listing that no longer looks as expected fails instead of reading as empty. They are CI groups
T to EE and are left out of the remediator. Rules and lessons from the pilot:

- **Which events:** the society's own, plus UK and Irish events on its calendar. Not: overseas events of other bodies, exams, add-on
  sessions, events of a society that has its own source. 173 BGS and 260 PReS have readers but are NOT registered: their sites ask
  for a human check (`HUMAN_CHECK_HOSTS`).
- **Check before go-live, without the readers:** open every event, fee, abstract and booking page in a browser and compare each stored
  value with the page. The pilot's prices, dates and venues were all right; what was missing sat OUTSIDE the event page: a conference
  only in the site's menu (CAI), a course full on its booking page (UKKA), a town on another page (EPNS), UK events on a calendar
  thought to hold only foreign ones (EFIC), an abstract table read across its rows (ACNS), a poster call on a course (UKKA).
- **First scrape:** the line in `new_sources.txt` reaching main runs `scrape-new-sources.yml` once; then compare the stored rows again.
- **Rehearsals cost website deployments:** Vercel allows 100 a day and builds every pushed commit, result commits included. A branch that
  rehearses must be switched off in `medconf-website/vercel.json` (`git.deploymentEnabled`) BEFORE its first push (29 Dec: 89 of 100 used).
- **Joint events:** the body that sells the tickets is the source. NACCS shows older fees for its joint seminar than the Association of
  Anaesthetists, which books it. A joint event already read from a partner's site is left out by name (187 `PARTNER_LISTS`).
- **A human check** on the site (NACCS) means the source is not built. A ticket page behind one (PMHA) is linked, not read.
- `points()` stores CPD/CME only when already given (not "applied for") and whole; `fully_booked()` needs a line about the whole event.
- **Map first** (owner, 2026-12-29): before writing a reader, fill in the source's entry in `source_maps.py` - where the event list,
  events OUTSIDE the list, dates, venue, prices, abstracts, "fully booked" and CPD points sit, or "none: why". A gap fails the tests.
- **Self-check every night** (`self_check.py`): the opened pages are searched again, loosely, and what they show but the read did not
  return becomes a flag (`contract_flags`, field `check:prices|full|cpd|venue|abstracts|events`, reason `page_shows_more`; log lines
  `SELF-CHECK`). It never stores a value. For each flag: open the page; if the reader missed something, correct the map and the reader
  and, when another source could miss it the same way, the shared step; if the line is rightly left out, name it in the class's `KNOWN`.
- `COURSE_ABSTRACTS = True` lets the nightly abstract reader read a society's courses too; `abstract_page()` hands it one page's dates
  in a form it reads.
- **Read the FULL calendar, not the home page's selection** (EVRS showed 2 of its 6 webinars and meetings on the home page), and look under
  every heading of the page the reader opens (the Fetal Medicine Foundation's lectures stood below its congress cards).
- **Try a reader on the plain page** (what `event_site.get` receives), not on a browser copy: ISICEM, ICRE and the ESBS congress site
  are empty without scripts. Those pages go through `world_societies.DrawnReader`; its selector must name the CONTENT that is read (a
  card, the price), never a heading that is there before it.
- **A site that answers the browser only under its own name** (the congress site of UENPS, 208): set `OWN_NAME = True`. The reader and the
  nightly abstract reader then send Playwright's own user agent. Never a borrowed bot name, never a way around a human check.
- **Events on the list whose pages do not open** go into `self.unread`; with nothing read at all the run is a failure, never "verified empty".
- An event known by a `#mark` on the list, with a page of its own elsewhere, is read on that page (`SocietyReader.extract_detail`).
- **On 1 January the pages change** (1 Jan 2027: three readers saw nothing, no wrong value). WordPress calendars ("The Events Calendar") leave the
  year out of the running year's days ("January 9"): use `society_reader.with_year`, or the month's heading. A calendar page of a further year
  opens, so a meeting known so far from a "future meetings" page gets a second address: give it ONE `source_url` all along (SCTS). A date that
  could not be stored yet must be left out with `in_reach`, by day and not by year (AACAP 2031). The quick check: live rows of 174 onwards whose
  `last_seen_at` is older than last night.
- **What the first live read of 110 sources missed (30 Dec: 13 events of 490, no wrong value).** Check these before a source goes live:
  - *The wait selector must match event cards only.* RCPI's matched words in the menu, the page was read before the calendar filled, and
    six events became "verified empty". A frame without cards is a FAILED read (`None`), never "no events".
  - *Is there a second page?* BAOMS grew past 25 rows overnight. Follow `?page=2` and onwards even when today's list fits on one page;
    `self_check.more_pages()` flags every linked list page that was not opened.
  - *Is there a separate "future meetings" page?* AEPC's 2028 meeting stood only there.
  - *Reach:* take meetings up to four years ahead with `society_reader.in_reach()`, never a limit of your own (three meetings in 2030 were cut).
- **"No price" is proven on the page that sells the tickets, not on the event page** (owner's flag of 30 Dec: BOMSS had a full table behind
  "Register here", and the map, the comparison and the self-check had all looked only at the pages on the map). Open EVERY registration,
  booking and fees link of an event before writing "prices: none". `self_check.unopened_fees()` flags an event without a price whose page
  has such a link nobody opened; when the link was looked at and shows none, name it in the class's `NO_PRICES_AT` with the reason.
- **A calendar that only announces others' courses** (BAOMS, BAHNO, British Pain Society): the price is on the organiser's page. Each such
  site has one small reader in `sellers.py`, used by every society that links to it. It must find the event's own day on that page first.
  Eventbrite stays linked, not read: it shows the lowest and highest price only, dinners included.
- **An abstract date is proven missing only on the page that gives it.** `abstract_step` follows links that speak of abstracts from the event's page. Eleven of the new events (30 Dec 2026) kept their date on a home page, a site behind a picture, a table by kind of proposal, or a list with the day above its meaning. Say where it is in the reader's `abstract_page` (`see_also`, `day_first` in `society_reader.py`) and name that page in the map.
- `ABSTRACT_LINKS` names the menu word under which a site keeps its abstract dates when the link itself does not say so (ESBS: "Registration").
- A site that answers with a human check is left out (WFH, EUGA, AMSSM), also when only the browser gets the check and a plain request
  does not: switching route to avoid it is a way around it. A ticket shop that does so (Ticket Tailor) is linked, not read.
- **Several years on one page** (`main_list_2.EditionsReader`): the next meeting gets its pages; later ones get days, town and hall only,
  never the next one's fees, abstract dates or notes. `MEETING` is how the pages name an edition.
- **One fee table for several events** (BritSpine, IPNA): every row belongs to one event; the others' amounts go to `sibling_prices`.
- **Prices printed without VAT** are stored with the VAT the page names, labelled "incl. N% VAT" (`ESNR`, `EPA`); the self-check knows both.
- **A leaflet** (a .pdf address) can be read with `self.get(url)`: one line of the PDF, one line of the page.
- **One website system, several societies** (`main_list_3.LightMediaReader`: BASO, BASHH, BAHNO, BAOMS, PCCS): a new society on it needs its
  address, its calendar path and the words above its calendar, then its own exceptions. Look for the same page shape before writing a reader.
- **The society's own annual meeting is often NOT in its calendar** (BASO, BAHNO: home page only). Compare the home page with the list each time.
- **Two dates on one page** (PCCS autumn meeting: heading 28-29, text 29-30 September): the event waits, with a flag, until the page agrees.
- **`ABOUT_ON_PAGE = False`** when the rest of the page is menus, cookies or notices: no description is better than a wrong one.
- **Last year's notice used again** keeps last year's year in its title; the dated row decides the year, never the title.
- **The big annual meeting is often missing from the events list** (IDA, BASO, BAHNO, CAI): always look on the home page and in the news for it.
- **Two dates for one meeting on one site** (BSCI's home page kept an old "save the date"): the programme decides. With no programme the event
  waits (PCCS). The older line goes into `KNOWN_EVENTS`.
- **Shortened days** ("30 - 2 July", BGCS): the last day's month is not the first day's. Read the event's own page; add the wrong reading to `left_out`.
- **A list is not the event.** Where a society's list has a link to each event's own page, open it, and the registration page behind that: the second day, the venue, the country and every price may stand only there (ANZSPM, AAEM, ASM, ACEM, 1 January 2027: 78 prices that the list never mentioned). "No price" is proven on the event's registration page, never on the list. The self-check now opens the own page and its registration links when a reader didn't (`one_click_further`) and flags what it finds.
- **Compare the country** as well as the town: a place name known in two countries (Newtown, Wales and Newtown, New Zealand) is settled by the page's own address, and the other country is added to `data/world_cities.json`.
- **Compare the stored town with the reader's town.** The location normaliser drops a town it does not know when its name has a small word in it ("Foz do Iguaçu", "Port of Spain"): add the town to `data/world_cities.json`. A town printed next to the day in a list is easily missed: read the lines around every event that ends up without one.
- **A site that answers the browser with a block page** ("The URL you requested has been blocked", 403, 406) refuses the reader, also when the plain reader gets through. It is left out and listed in `DIFFICULT_SOURCES.md`.
- **Tag every source with restrictive rules** in the admin-only table `source_restrictions` (kind `copying`, `robots` or `blocked`, the reason, who decided) in the same step that registers it.
- **A page's description** starts after its own heading; text before it is the site's menu (IDA, BGCS).
- **Hands-on courses of the day before, golf, dinners, hotel rooms and donation buttons** on a ticket page are not tickets: name them in `KNOWN`.

---

## Patterns we keep needing — copy these

### UK postcode regex (catches almost all of them)

```python
UK_POSTCODE_RE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$")
```

Always strip postcodes before picking the city from a comma-split address. Otherwise "London, W1G 0AE, United Kingdom" picks "W1G 0AE" as the city.

### Heading-based DOM lookup beats text-flatten regex

If the field has a clear semantic heading on the page, find that heading and walk forward through siblings. Far more robust than `body.textContent.match(/Label.../)` because flattened text has multiple "Location" / "Date" / etc. occurrences from different page sections.

```js
const headings = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6'));
for (const h of headings) {
    if (/^location$/i.test((h.textContent || '').trim())) {
        // Walk forward
        let cursor = h.nextElementSibling;
        let collected = '';
        while (cursor && !/^H[1-6]$/.test(cursor.tagName)) {
            collected += cursor.textContent.trim() + ' ';
            cursor = cursor.nextElementSibling;
        }
        return collected.trim();
    }
}
```

### `textContent` vs `innerText`

`innerText` respects CSS visibility — it skips collapsed `<details>`, hidden tabs, `display:none` content. `textContent` reads everything. **Always use `textContent` for pricing/venue/CPD extraction** — these often live behind tabs or accordions that aren't open by default.

### URL-depth check for non-event pages

Some sources have listing-page cards that link to faculty/year/topic pages instead of an actual event. Filter by URL depth in `get_event_cards`:

```js
// RSM real events: /events/<faculty>/<year>/<slug>/  (4+ segments)
// RSM faculty pages: /events/<faculty>/<year>/        (3 segments — skip)
const segs = u.pathname.split('/').filter(Boolean);
const eventsIdx = segs.indexOf('events');
if (eventsIdx >= 0 && segs.length - eventsIdx <= 3) continue;
```

### Two pricing layouts coexist within a source

Always check `len(items_layout_A) == 0` and try Layout B as a fallback in the same extractor. Don't write two separate extractors for the same source.

### Region inference for UK cities

The schema has a `region` field but most source pages don't print it explicitly. A small lookup table (`London → London`, `Manchester → North West England`, etc.) covers ~80% of UK cities. See `RSMExtractor._infer_uk_region` for the canonical list.

---

## Flagship detection (international/national major conferences)

`conferences.is_flagship` separates **international/national major conferences** (RCEM Annual Conference, RCOG World Congress, RCGP Annual Conference) from **regional/local conferences** (everything else with `event_type='conference'`). The directory's Type filter splits these into separate "Major" and "Regional" chips so users planning year-ahead CPD can find the big flagship events without scrolling through study days.

**Decision chain (in `llm_agent._merge_shell_and_detail`):**
1. `detail["is_flagship"]` — per-source extractor explicitly set it (RCEM source 8, RCOG source 10 do this for their dedicated flagship subsites)
2. Otherwise: title heuristic via `_is_flagship_from_title()` — matches `annual conference`, `world congress`, `international congress`, `annual meeting`, `annual scientific (meeting|conference)`, `national conference`, etc.
3. Only fires when `event_type == 'conference'` AND `is_on_demand == False`. Workshops named "Annual Skills Day" stay workshops; past-flagship on-demand recordings live on the On-Demand chip.

**When to set `is_flagship=True` in an extractor:**
- The source is dedicated to ONE event and that event is a flagship (RCEM Annual Conference 2027, RCOG World Congress 2027).
- The source publishes a category badge that specifically marks flagships (none of our current sources do).

Otherwise leave it to the title heuristic.

## 3-way event_type classification (conference / course / workshop)

Every row we store has `event_type` set to ONE of three values:

- **`conference`** — single dated event, plenaries + parallel sessions, usually one or multi-day. Default if nothing else fits.
- **`course`** — taught offering that re-runs across multiple sessions (see "Course-type sources" below).
- **`workshop`** — short focused training (½–2 days), usually one session. Includes webinars, seminars, masterclasses, study days, skills labs.

How the merge layer in `llm_agent._merge_shell_and_detail` decides:

```
detail.event_type            # what the per-source extractor explicitly returned
  or shell.category          # the listing-card badge ("Workshop"/"Conference"/"Course" — see rcp.py)
  or _event_type_from_title  # falls back to title keywords (masterclass, webinar, congress, …)
  or 'conference'            # default
```

**When writing a new extractor:**

1. If the source publishes a category/badge on its listing cards (RCP does), surface it into `shell["category"]` in `list_shells_override()` — the merge layer maps `"workshop"|"webinar"` → workshop, `"course"` → course, `"conference"` → conference.
2. If you have detail-page certainty (e.g. the URL pattern itself signals "course"), set `detail["event_type"]` directly in the extractor — it takes precedence over everything else.
3. Otherwise let the title heuristic in `llm_agent._event_type_from_title` handle it. The keyword lists live there — extend them if you find false positives/negatives in your source.

**Skip rule.** Application-based programmes (Chief Registrar scheme, fellowships requiring CV submission, leadership rotations etc.) are NOT events — they're job-track programmes. The extractor should not emit them. If you can't tell from a listing badge, filter on detail-page heuristics ("apply by", "selection process", "Chief Registrar", "Fellowship Programme" in title without a date range).

## Course-type sources (event_type = 'course')

Most existing sources publish ONE event per row — a conference on fixed
dates. Course-type sources publish ONE offering that runs on MANY dates
("Trauma Refresher: 14 Oct · 21 Nov · 12 Feb"). The data model splits
the parent (the course's shared metadata) from its child rows (the
scheduled sessions).

### Data shape

```
conferences (event_type = 'course') — the course itself
  + course_sessions[]                 — one row per scheduled run
    - start_date / end_date / start_time
    - duration_text         ("3 days", "Half day", "6 evenings")
    - availability_status   ('available' | 'limited' | 'sold_out' | 'unknown')
    - spots_left            (only when the source publishes a number)
    - booking_url           (per-session if it differs from the parent)
  + pricing_tiers[]                   — one of two shapes:
    - session_id = NULL → tier applies to ALL sessions (flat course pricing)
    - session_id = <uuid> → tier scoped to that one session (e.g. variable pricing)
```

The parent row's `start_date` should be set to the **earliest upcoming session's start_date** so the row sorts sensibly in the directory list view. The full date picture lives in `course_sessions`.

### When to flag a source as a course source

Add a row to `scraper_sources` with `default_event_type = 'course'`. The
per-source extractor then emits course parents + sessions. A source that
serves BOTH conferences and courses uses `'mixed'` and the extractor sets
`event_type` per row.

### What the extractor returns

In addition to the usual conference fields, a course extractor returns:

```python
{
    # ... all the usual conference fields (name, description, specialty,
    # CPD, format, venue, organiser_url, source_url) ...
    "event_type": "course",
    "sessions": [
        {
            "start_date": "2026-10-14",
            "end_date": None,
            "start_time": "09:00",
            "duration_text": "3 days",
            "availability_status": "available",   # or 'limited' / 'sold_out' / 'unknown'
            "spots_left": None,                   # set only when a number is published
            "booking_url": None,                  # only if it differs from parent
            "notes": None,
        },
        # ... more sessions
    ],
    # Pricing same shape as conferences. Add session_id only if the
    # source has per-session pricing.
    "pricing_tiers": [
        {"tier_label": "Member", "price_gbp": 295.0, "session_id": None},
        # ...
    ],
}
```

The scraper's upsert logic will:
1. Upsert the parent into `conferences` (by `source_url`).
2. Delete + insert child `course_sessions` rows for that course.
3. Delete + insert `pricing_tiers` rows (mixing flat and per-session as emitted).

### How to read availability text from a source page

Three patterns, in order of common-ness:

| Pattern | Example text | Map to |
|---|---|---|
| Plain labels | "Sold out" / "Book now" / "Fully booked" | `sold_out` / `available` |
| Limited-spots note | "Only 3 places left", "Last few spots" | `limited` + parse `spots_left` if possible |
| Live capacity widget | Booking iframe with seat count | `available`/`limited`/`sold_out` based on a numeric threshold (e.g. ≤5 → `limited`) |

If none of the above is unambiguously present on a session row, set
`availability_status = 'unknown'` — better than guessing.

### How to handle flat vs per-session pricing

- **Flat** (the common case): emit pricing tiers with `session_id = None`. One set of tier rows covers all sessions.
- **Per-session** (e.g. early bird per session): emit each tier row with the relevant session UUID. The frontend will display the tiers under the chosen session.

If unsure, start with **flat** and revisit if the source clearly shows different prices on different sessions.

### Reminders + saving

User-facing: a user **saves the course** (not a session), but **sets reminders on a specific session**. The schema already supports this — `saved_conferences.conference_id` references the parent; `user_reminders.conference_id` does too, with session info implicit in the reminder type/date. No schema changes needed when onboarding a course source.

---

## Soft-field architecture — every LLM-only field needs a deterministic fallback

The scraper used to treat `description` and `specialty` as LLM-only. That
broke any time NVIDIA's gateway 504'd: rows ended up with null fields,
and (worse) the listing-hash machinery stamped them as "done" so they
never retried. The cure is the same in every extractor:

| Field | Primary | Deterministic fallback |
|---|---|---|
| `description` | LLM summary (~50 words) | First paragraph of detail-page Overview, OR the listing card's `description_hint` (set automatically in the merge — RCGP, RSM, RCSEng all benefit) |
| `specialty` | LLM | `specialty_classifier.classify_specialty(title, body)` — already wired in every extractor |
| `venue_name` / `city` / `region` | Detail-page structured field (e.g. RCP `event-panel__item` Location, RCGP `Primary venue`) | Title-based city detection (RCP "Update in medicine – Exeter 2026") |
| `event_format` | Same detail-page field, OR listing-hint "Online" | Title regex for `online|webinar|virtual`; default to null only when genuinely unknown |
| `abstract_open` / `abstract_deadline` / note | **Do not extract** - see "Abstract dates" below | - |

**Rule of thumb for new extractors:** when you reach for `llm_call`, also write
the fallback in the same method. Never `return {"description": None}` and
hope it'll get retried — the row will lock in.

## Self-healing for late-published source data

Sources often publish details progressively — RCGP, for instance, posts an
event months ahead with the venue still TBC, then fills `Primary venue`
later. The listing-hash check in `scraper.py` would normally skip those
rows forever (the listing card text doesn't change when the detail page
updates). It now re-fetches whenever:

- `event_format IS NULL`, OR
- `event_format = 'in_person' AND (venue_name IS NULL OR city IS NULL)`

So **as long as your extractor leaves these fields null when the data
isn't on the page yet**, the next nightly run will pick up the update
automatically. Don't fabricate values to "complete" a row — null means
"come back next time," and that's now first-class behaviour.

For online events you should set `event_format = 'online'` even when
venue/city are correctly null, so the row fast-skips on subsequent runs.

## Common mistakes we've made (don't repeat)

1. **Picking second-to-last comma part as the city** — that's the postcode in UK addresses. Always filter postcodes first.
2. **Regex on flat textContent for fields that have semantic headings** — too many false matches. Use DOM heading lookup.
3. **Probing only one event detail page per source** — every source has multiple layouts. Always probe 3+.
4. **Trusting `innerText` for tabbed/accordion content** — it doesn't see hidden text. Use `textContent`.
5. **Trusting any `<a>` in a listing card as the booking URL** — some cards link to faculty pages. Add URL-depth filters.
6. **Asking the LLM to extract pricing from prose** — it fabricates. Give it the rendered HTML structure or skip the LLM entirely for that field.
7. **Hardcoding selectors deeply nested in `if`/`else`** — split each field into its own `_extract_X()` method so unit tests can cover them individually.
8. **Forgetting to deduplicate** — pricing tables often have responsive shadow copies in DOM (mobile + desktop versions). De-dupe by `(tier_label, price_gbp)` after extraction.
9. **Passing raw `document.body.innerText` to the LLM for description** — every detail page leads with a nav menu, the title (often duplicated), the date line and the venue line BEFORE the actual prose. The LLM (and the fallback truncate) ends up summarising contact details and registered-charity-numbers. **Always extract just the About/Overview section content before passing to soft fields.** Pattern that works on RCEM / RCP / RCOG / most others: find the `Overview` / `About this event` heading, walk siblings until the next `<h2>`/`<h3>`, collect their paragraph text, filter out noise rows (`Register`, `View programme`, `Disclaimer`, `T +44`, `Venue |`, email addresses). See `RCOGExtractor._extract_overview_text` for the reference implementation. Sanity check: print the cleaned text in your probe phase — if you'd happily read it as the description on a card, the LLM will produce a good summary too. If it contains menu items or contact lines, fix the extractor before going live.
10. **Reading `page` after navigating it away to a sub-page** — extracting `description` after walking to `/fees-and-how-to-book` means you're reading the empty fees page. Capture all detail-page content (Overview, sold-out flag, booking anchors) BEFORE any sub-page navigation, or navigate back afterwards.
11. **Trusting `shell["title"]` from the listing as the canonical event name** — JS-rendered listings (RCSEng calendar, RCOG events page, RCEM Elementor grid) can momentarily render their empty-state or error view during shell harvesting, so a card text might read "There are no results matching your search criteria." or "Loading…". Always set `result["conference_name"]` from the detail page's `<h1>` (the merge layer prefers `detail["conference_name"]` over the shell title). The merge also rejects junk shell titles via `_is_junk_title()` as a safety net — but extractors should not rely on the safety net; they should read h1 directly.

---

## Testing a new extractor before re-scraping

Always run a unit-style probe first:

```python
from browser import BrowserController
from extractors.<source_slug> import <Source>Extractor

ex = <Source>Extractor({"id": <id>, "source_name": "..."})
b = BrowserController(); b.launch()

for url in [test_url_1, test_url_2, test_url_3]:
    b.navigate(url); b.page.wait_for_timeout(3500)
    print(f"--- {url} ---")
    print(f"  Pricing: {len(ex._extract_pricing(b.page))} tiers")
    print(f"  Venue: {ex._extract_venue(b.page)}")
    print(f"  CPD: {ex._extract_cpd(b.page)}")
b.close()
```

If all three pages return reasonable data, run the full `python main.py --run-now`. If one page returns garbage, fix before scraping the whole source.

---

## Coverage checklist — the misses we have already paid for (2026-10-04)

Every one of these was found by the owner on a live source after the source had "passed".
They are now enforced in shared code + the nightly audit, but a new extractor must still
be checked against them before sign-off (`python -m remediator.audit --source N` must be
clean on these points, and the build JSON's `concerns` must say so explicitly).

| # | Pattern | Example | Where it is caught now |
|---|---|---|---|
| 1 | **Multi-day events collapsed to one day** — the detail extractor didn't return `end_date`, or a range regex only matched one date format | IFOS, Tribe sites (merge bug); RCGP, RSM, RCEM, RCPSG (range parsing) | `llm_agent._merge_shell_and_detail` keeps the shell's `end_date`; `end_date` is in the listing hash; `test_date_ranges.py` |
| 2 | **Fees on an external page linked with generic text** ("registration can be found *here*") | BSH Glasgow Surgical Forum → rcpsg.ac.uk | explorer Tier 3 scores links by the surrounding sentence; patches `organiser_url`/`booking_url` |
| 3 | **Fee table is an image** (incl. inline `data:image` base64), no currency text on the page | ISUOG / KSUOG course | audit flags "fee table appears to be an image"; explorer sends heading-adjacent images (incl. data URIs) to vision |
| 4 | **Fees on the site's own sub-page** reached via a real "Registration" nav link, not a guessable suffix | IFAD (via SCCM) | explorer follows same-host registration/fees links before guessing suffixes |
| 5 | **Two hops**: listing → external event site → its registration sub-page | uroweb ESSIC 2026 | extractor stores the external site as `organiser_url`; explorer applies the sub-page follow on external pages |
| 6 | **Poster / case competition** with a closing date but no "abstract" wording | BSH International Pathology Day | `extractors/abstract_reader.py` |
| 7 | **Call for papers with the deadline inside a linked PDF / portal**, extractor never set abstract fields | Advance HE Teaching & Learning Conf | `extractors/abstract_step.py` follows the page's own call / submission links and PDFs |
| 8 | **CTA text leaking into tier labels** ("Register and save Members") and duplicate tiers | BSH via RCPSG | validator strips CTA prefixes and dedupes (label, price) |
| 9 | **City/venue on the page but not stored** — API gives only a state/region; the page or microsite names the venue and city | ACEP (McCormick Place, Chicago) | `extractors/location_evidence.py` (JSON-LD `location`, Location/Venue/Where lines, address blocks, venue-keyword lines; footer/nav excluded) in the audit city/venue checks and `--coverage` (`LOCATION_ON_PAGE`) |
| 10 | **Fee grid whose only currency marker is inside the cells** ("550 EUR") and whose columns are timeframes (Early / Regular / Late) — the parser read the heading window only, found no currency, and the remediator dropped a complete 16-row grid rather than guess; the old last-cell rule would also have stored only the on-site rate | 27th IUSTI World Congress via EADV (iustiprague2026.com/registration/) | `extractors/pricing_tables.py`: currency by majority vote over the price cells when the heading has none; header rows of ≥ 2 fee columns expand to one tier per cell labelled `Section · Category · Column`, `is_early_bird` + `early_bird_deadline` from the column text (`test_pricing_tables.py`) |

Rules that follow from the table:
- `pricing_tiers = []` is only acceptable when the page, its images, its same-site registration link AND its external event site (one hop + sub-pages) have been checked. Say which in `concerns`.
- Never leave `end_date` to the merge step's fallback if the listing or page shows a range.
- Do not read abstract dates in an extractor: `abstract_nightly.py` is their only reader (see "Abstract dates").
- Run with `--coverage` before sign-off: `harness.py <mod> <Cls> <build.json> --details N --coverage` checks patterns 1-9 on real pages before the source is registered (exit 2 = a PRICE_*/SUBMISSION_* warning fired; resolve it or explain it in `concerns`).
- Run the harness twice (normal + `--force-fallback`) AND the audit; attach the audit summary to the build JSON.

## Abstract dates (one reader for every source, 2026-12-22)

- `abstract_nightly.py` (workflow `abstracts-nightly.yml`) is the only reader and `database.write_abstract_fields` the only writer of `abstract_open`, `abstract_deadline` and `abstract_deadline_note`. Whatever an extractor or the remediator returns for them is dropped in `database.py`. Exempt: community entries (source 1000) and owner tools.
- `extractors/abstract_step.py` finds the pages (the event page, then its own call / submission links). `extractors/abstract_reader.py` labels EVERY date on them (deadline, opens, notification, late-breaking, registration, other event, other year ...) and only a main-call deadline that fits this event is a result. `decide()` compares it with the stored value: a stored date is removed only when the pages show it is something else, never because nothing was found.
- A new, changed or removed date is saved only when Claude Haiku reads the same from the same text (`haiku_agrees`). More than max(4, 10 %) replaced or removed dates in one source on one night saves none of them (`BRAKE`, red job).
- Opening dates (2026-12-31) have their own columns: `abstract_opens` (an exact day) or `abstract_opens_text` (the organiser's words, "in June 2027", "soon"). Same reader, same Haiku check (`haiku_agrees_opens`). Only the main call of this edition counts, never late-breaking. The site shows them, filters on them ("Abstracts opening soon", view column `abstract_opening_soon`) and reminds people on the day (`user_reminders.reminder_type = 'abstract_opens'`).
- Every event is read weekly; nightly when it is new, near its deadline or waiting for its call to open. Held changes are the `HELD` lines of the save job's log.
- A wrong date: save the page as a fixture, add the case to `test_abstract_reader.py`, fix the reader's labels, and run `python -m tools.abstract_key_test` (67 hand-read events). Never add a per-source rule.

## Coverage gate (2026-10-27)

- **Nightly job:** `coverage-check` in `scrape-daily.yml` runs `coverage_report.py` after all scrape groups. Per active source it reports events, % with fee tiers, % of conferences and workshops with an abstract deadline or note, and % of in-person/hybrid rows with venue and with city. The JSON and Markdown go to the job summary and an artifact (`reports/coverage/<date>.json`).
- **Red only on regression:** a source with 10 or more events falling more than 10 percentage points on any metric against `reports/coverage/baseline.json`, or a source registered in the last 7 days with no live events. After an intended change run `python coverage_report.py --update-baseline` and commit the baseline.
- **Mandatory `coverage_run`:** `harness.py` now runs the coverage checks by default (`--no-coverage` opts out) and writes the warnings and exit code into the build JSON as `coverage_run`. The `taxonomy-check` job (`check_taxonomy.py`) fails when a source registered since 2026-10-28, within the last 7 days, has a build JSON without it. Resolve or explain warnings in `concerns`.


## Scrape-time discovery (X3, 2026-10-27)

Every source gets sub-page discovery during the scrape, with no per-extractor code. After `extract_detail`, `llm_agent._discover_missing` runs `extractors/discovery.py` for fees and venue+city that are still EMPTY, and fills only empty fields.

What it does, within strict budgets and with no text LLM:
- Reads the page the agent already holds, then follows at most 2 further HTML pages (10 s each, same site; plus one hop to `organiser_url` or to an external link whose address names this event; a ticketing-host page goes through the explorer's identity and date gated handler). A fetched page's own links lead the next pick, so an organiser homepage reaches its `/abstracts` page.
- Follows ONE PDF (fee, abstract or venue labelled; 8 MB, 20 pages, `%PDF`, child-process parse).
- Reads money-adjacent images (including inline `data:` images) with the vision chain inside a per-source, per-run ledger of 5 images and 120 s. Beyond it the result is `deferred: ["fee_image_pending"]`. Vision is skipped in safe-fetch mode.
- Wall clock 20 s without vision, 140 s with it (monotonic, checked between steps).
- Parsers: `pricing_tables`, then `fee_matrix`, then a `money.find_amounts` fee-context sweep; the explorer's place extractor with a `location_evidence` fallback. A tier with no currency is dropped, amount 0 is not a fee, and a label that appears at different prices is dropped as ambiguous (the page lists several editions).
- Records `_discovery_evidence` (steps with URL, found, elapsed ms, and what was deferred); `scraper.py` logs it and pops it before validation.

Per-extractor knobs on `BaseExtractor`: `DISCOVERY_ENABLED = False` opts out; `DISCOVERY_HINTS = DiscoveryHints(fees_suffixes=("/registration",), venue_urls=("{base}/{year}/venue",), anchor_words={"fees": ("delegate rates",)})` is tried before the shared pickers. Hints are optional; the engine never requires them.

Re-detail hook (`scraper.py`): `REFRESH_DETAIL_WHEN_NO_PRICING_DAYS` now defaults to 7 for every extractor (`None` opts out), at most `HOOK_REDETAIL_CAP_PER_RUN = 10` tier-less rows per source per run, oldest first. Re-details use the non-destructive update and `_evidence` rules, so a re-detail never erases stored location or type data.

Onboarding check: after registering a source, run one live detail through the engine (`discovery.discover(row, html, text, url)`) and read the `evidence` list. If a field is missing and the site has the sub-page, add a hint rather than extractor code.
