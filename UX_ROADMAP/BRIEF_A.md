# Brief A — Quick fixes and data hygiene

Goal: remove the rough edges a signed-in user hits in the first five minutes, and make filtering trustworthy, before new features are layered on. Small, independent items — one mission, one gate.

Read first: `UX_ROADMAP/README.md` (owner decisions + standing checklist).

## §1 Stale notifications (finding 12)
**Current state (checked):** `medconf-scraper/fire_specialty_alerts.py` inserts ONE batched notification per user per run ("N new Oncology events"); the event names are baked into `title`/`body` text and the row carries no per-event ids. When rows are later deleted (e.g. the 60 BOPA junk rows "Events Search and Views Navigation" deleted 2026-11-20), the notification still advertises them. The owner's account shows "50 new Oncology conferences: Events Search and Views Navigation, …" among 57 unread. `purge_notifications.py` only deletes rows older than 12 months.
**Do:**
1. Add `notifications.conference_ids integer[]` (nullable) and have `fire_specialty_alerts.py` write the ids it counted.
2. Website (bell popover + `/dashboard/notifications`): for rows with `conference_ids`, show only names/links of ids that are still live (not archived, still exist); if none are live, hide the row and do not count it as unread.
3. One-off clean-up script (dry-run default, `--apply`): delete existing notifications whose body names rows that no longer exist / match the known junk titles; print counts per user. Run dry first, record the numbers on the board, then apply.
4. Housekeeping: when rows are deleted by repair tools in future, the hide-if-none-live rule covers it — note this in the tools' docstrings.
**Accept:** A1.1 new alert rows carry `conference_ids`; A1.2 a notification whose ids are all deleted/archived is not shown and not counted; A1.3 the owner's "Events Search and Views Navigation" notification is gone after the clean-up; A1.4 tests for both the job and the website filter.

## §2 Non-clinical category, hidden by default (finding 13; owner decision 1)
**Current state:** specialty parent `leadership-management` holds 173 live events (mostly Advance HE 53) and is the first chip on the homepage (`components/home/BrowseTiles.tsx` via `specialtyCounts` in `app/page.tsx`); social/membership events appear in the directory (e.g. RCGP "Later Career and Retired Members Festive Lunch").
**Do:**
1. Define ONE rule `is_non_clinical(conference)` = specialty parent is `leadership-management`, OR the title/type marks a social or membership-administration event (festive/Christmas lunch or dinner, reception, gala, AGM/annual general meeting, members' meeting/forum, networking drinks, quiz, fundraiser, awards ceremony). `medical-education` stays clinical (teaching CPD for clinicians). Keep the keyword list in one place.
2. Implement it like the degree rule precedent: Python `medconf-scraper/extractors/non_clinical_rule.py` == SQL `public.is_non_clinical(...)`, with an equivalence test; expose `is_non_clinical` on the `directory_events` view (and in `home_preview()` counts).
3. Directory: excluded by default; a "Non-clinical" toggle in the filter panel (Type or Other section) with its count ("Non-clinical (N) — leadership, management and society events") and a URL param so the state is shareable; active-filter chip when on.
4. Homepage: tiles/chips and counts exclude non-clinical; the headline event count may stay total — state which in the copy.
5. Dashboard feeds and specialty alerts exclude non-clinical unless the user's own specialty is `leadership-management`.
6. Log titles the rule catches in a dry-run report (`reports/ux/A/non_clinical_dryrun.md`) and list 20 random catches + 20 random non-catches for the reviewer — false positives on genuine clinical events are the risk.
**Accept:** A2.1 Python/SQL rule equivalence test; A2.2 default directory total drops by the non-clinical count and the toggle restores it; A2.3 homepage first chip is a clinical specialty; A2.4 RCGP festive lunch hidden by default; A2.5 no clinical event in the 20-sample is caught (or the keyword list is fixed).

## §3 Name at onboarding + greeting (findings 4, 15; owner decision 7)
**Current state:** `app/onboarding/page.tsx` has two steps (specialty, grade) and deliberately no name; the dashboard greets "Welcome back, Dr" when `full_name` is null.
**Do:** add a required first step "Your name" (first name + last name or a single full-name field — keep `user_profiles.full_name`), validated (1–100 chars, trimmed). Existing users with no name: a dismissible prompt on the dashboard linking to Settings (do not block them). Greeting falls back to "Welcome back" (no "Dr") when the name is empty; never assume a title.
**Accept:** A3.1 new sign-up cannot finish onboarding without a name; A3.2 existing nameless user sees the prompt, not "Dr"; A3.3 `profile_completed_at` logic unchanged for existing users.

## §4 Location data repair + UK / International switch (finding 8 — owner: "identify and fix")
**Measured 2026-12-04 (all 1,892 live events via `/api/directory`):** 994 have no region. Causes, largest first:
| # | Cause | Events | Examples / top sources |
|---|---|---|---|
| 1 | **Online events** — correctly have no place, but are counted as "unspecified" | 631 | — |
| 2 | **City known, region never set** — extractors only map their own short list of UK cities; international extractors leave region empty | 265 | ESMO 57 (Lugano, Singapore, Barcelona…), RCGP 16, ACPGBI 13, SCCM 13, RCSEng 10, EANS 9; cities incl. London 30, Oxford 8, Glasgow 6, Manchester 5 |
| 3 | **No city and no region** on in-person/hybrid/unknown-format rows | 98 | RCGP 32, RCPCH 25, EANM 8, Resus Council UK 6. Some are really online but stored as in-person (e.g. "RCPCH Grand Round webinars 2026-27", RCGP "Creative Writing for GPs taster session") |
| 4 | **City field holds something that is not a city** (inside causes 2–3 and in rows that do have a region) | — | venue names ("San Diego Convention Center", "Hilton San Diego Bayfront"), full addresses ("Woodland Grange, Royal Leamington Spa, CV32 6RN"), "Online & In-Person", "TBC", a country ("United Arab Emirates"), a county ("Kent") |
| 5 | **Region values are inconsistent** where they exist — 103 distinct values mixing UK regions, countries and US states, with duplicates | — | "United Kingdom" 73, "England" 32, "UK", "GB"; "Netherlands"/"The Netherlands"; "California"/"California, USA"; "DC"/"District of Columbia"; "IL", "LA"; "international", "Other" |
**Root cause:** 64 extractor modules each carry their own place→region table (`_infer_region`, `_infer_uk_region`, `_UK_REGIONS`…); `database.py` stores whatever they emit; the wave 2d follow-up "UK region map consolidation → `extractors/uk_regions.py`" (Conference_masterlist/wave2d/PLAN.md) was never done.

**Do:**
1. **One shared normaliser** `medconf-scraper/location.py`: input (venue_name, city, region, raw address text, format, title) → output (clean `city`, `region`, `country`, possibly moved `venue_name`, corrected `format`), plus a reason code. Rules:
   - Canonical vocabulary: `country` = English short country name (one spelling each); `region` = for the UK one of the 12 ONS-style regions (London, South East, South West, East of England, East Midlands, West Midlands, Yorkshire and the Humber, North West, North East, Wales, Scotland, Northern Ireland); outside the UK, region = state/province only where certain, otherwise null (filters work on country).
   - UK places → region from a bundled gazetteer of UK towns/cities (offline data file with its source/licence noted) and from UK postcodes (outward code → region); case and punctuation tolerant.
   - World cities → country from a bundled list (major congress cities at minimum: every city currently in the data).
   - Clean the city field: venue names move to `venue_name` when it is empty and the city is taken from the venue/address; address strings yield their city + postcode region; "TBC"/"Online…" → city null; a country or county in the city field moves to the right column.
   - Format correction: title or listing says webinar / online / virtual / e-learning and no physical venue → `online` (log every change).
   - Unknown stays unknown (fail-closed). Never guess "United Kingdom" from the society being British.
2. **Use it everywhere:** call it once in the shared insert/update path (`database.py`) so every source passes through it; remove the per-extractor tables where they only duplicate it (keep source-specific parsing of the page, not the mapping). Mirror the canonical region/country list in the website (`src/lib/taxonomy/regions.ts`) with an equivalence test, like the degree rule.
3. **Backfill** all live rows: dry-run report first (`reports/ux/A/location_dryrun.md`: before/after counts per society, every format change, every city cleaned, a random 50-row sample for the reviewer), then `--apply` with compare-and-swap (only rows unchanged since read), then re-run the coverage report.
4. **No-city rows (cause 3):** after the normaliser, list the remaining in-person/hybrid rows with no city per source. For RCGP, RCPCH, EANM and Resus Council UK, open the event page, find where the venue is printed and fix the extractor (or record "venue not published" on the board with one example URL). Any source left with > 5 such rows gets a follow-up ticket.
5. **Monitoring:** add `country_pct` and `region_pct` (in-person/hybrid only) to `coverage_report.py` and the baseline, so a source that stops producing places turns the coverage gate red like fees/venue/city do today.
6. **Website:**
   - Location section: segmented control **All / UK / International / Online** (URL param) above the region list; UK shows the 12 UK regions; International shows countries; Online = `format = online`.
   - Online events no longer count as "unspecified" anywhere; event rows show "Online" in place of a location.
   - Homepage/teaser pages and the For-you ordering (Brief E) read the canonical fields.

**Accept:**
- A4.1 every in-person/hybrid event with a known city has `country` set (report the count; target 100 % of those, exceptions listed with reason);
- A4.2 ≥ 95 % of UK in-person/hybrid events have a canonical UK region; remaining listed per source;
- A4.3 distinct region values = only the canonical list (SQL check), no "United Kingdom"/"England"/"GB"/"UK"/"international"/"Other" left;
- A4.4 zero wrong classifications in the reviewer's 50-row sample;
- A4.5 every format change listed in the dry-run report and spot-checked (10 rows);
- A4.6 RCGP/RCPCH/EANM/Resus no-city rows fixed or explained;
- A4.7 coverage report shows the new metrics and the baseline is refreshed after the backfill;
- A4.8 All/UK/International/Online works, is URL-shareable, and online events show "Online";
- A4.9 Python/TypeScript region list equivalence test.

## §5 Price bands and currency (finding 10)
**Current state:** `lib/directory-query.ts` buckets `priceFrom` as free / under-100 / under-300 / over-300 on the raw number, whatever the currency (SGD 156 counts as "under £300"); filters offer Free, Under £100, Under £300 only. Open follow-up since Oct ("directory price buckets ignore currency (view migration)").
**Do:**
1. `fx_rates` table (currency, rate_to_gbp, fetched_at) + a weekly workflow that refreshes it from the European Central Bank reference rates (free, no key); bucket on the GBP-equivalent of the lowest price; if a currency has no rate, bucket = unknown.
2. Bands: Free, Under £100, £100–£300, £300–£500, £500+ (PRD §4.3).
3. UI keeps showing the original currency; where a band uses conversion, a small "approx. in £" hint on hover/tap.
**Accept:** A5.1 an SGD/USD/EUR event lands in the right £ band (unit tests with fixed rates); A5.2 five bands in the filter with counts; A5.3 FX job dry-run + live run ids recorded.

## §6 Sorting (finding 11)
**Current state:** `components/directory/SortMenu.tsx` offers Date, Newest, Price.
**Do:** add **Relevance** (default only when a search term is present; Postgres `ts_rank` on `search_vector`) and **Deadline soonest** (open abstract deadlines first, ascending; events without an open deadline after). URL param, keyboard accessible.
**Accept:** A6.1 searching "ESMO" with Relevance puts ESMO congresses first; A6.2 Deadline soonest ordering verified by test.

## §7 Description quality — investigate, fix where cheap (finding 14)
**Current state:** ESMO Asia Congress 2026 (id 881) description is site-wide marketing ("Follow live reporting, highlights, critical insights on data presented at ESMO congresses…").
**Do:** find the source of that sentence in `extractors/esmo.py` / the remediator description fixer; add it to a boilerplate reject list (shared, not ESMO-only) so the event's own intro is used or the field stays empty; run a DB scan for descriptions shared verbatim by ≥ 5 events of different titles and report the top 20 (do not mass-edit — report for the next mission unless a fix is a one-line reject-list addition).
**Accept:** A7.1 ESMO Asia 2026 no longer shows the marketing sentence; A7.2 duplicate-description report saved under `reports/ux/A/`.

## §8 Society count mismatch (finding 16)
**Current state:** homepage = distinct societies with live events from `home_preview()` (148); directory header = `Object.keys(SOCIETIES).length` from the taxonomy map in `components/directory/DirectoryClient.tsx` (156, includes inactive/excluded codes).
**Do:** directory header uses the live count from facets (societies with ≥ 1 event matching nothing but the default filters) so both places agree.
**Accept:** A8.1 the two numbers match on a production build.

## §9 Phone layout check (finding 17)
Not verified visually in the review. Using Playwright at 390×844 against a production build (signed out and signed in), screenshot: home, directory (filters sheet open and closed), event page, saved, calendar, dashboard, settings, onboarding. Fix anything broken (overflow, tap targets < 44 px, hidden actions). Save screenshots under `reports/ux/A/mobile/`.
**Accept:** A9.1 screenshots saved; A9.2 every issue found is fixed or listed as deferred with a reason.

## Out of scope
Reminders (B), email (C), CPD/calendar feed (D), personalisation/sign-in/public pages (E). No scraper source changes beyond §4.4 and §7.
