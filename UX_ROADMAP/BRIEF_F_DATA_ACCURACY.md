# Brief F — Data accuracy foundation (current and future sources)

Status: **NEXT** (owner, 2026-12-08). `TICKET_RESUS_COURSE_HUBS.md`, `TICKET_RESUS_DISPLAY.md` and `TICKET_DESCRIPTIONS.md` are closed. Brief D runs later, alongside the code tidy-up (owner, 2026-12-06).

Paste into Claude Code:
```
Read UX_ROADMAP/README.md and UX_ROADMAP/BRIEF_F_DATA_ACCURACY.md and run brief F as an HQ mission: build everything, run the 10-source trial straight away, then stop for the owner's review of the trial before switching on all sources. No report-only mode. The owner has approved it.
```

## Goal
MedConf must show information that is **correct and current**, not just filled in — for the 160 current sources and every source added later. This brief replaces "find and patch each error" with a system that (1) keeps every event fresh, (2) refuses wrong data at every write, (3) measures accuracy every night, (4) notices when a website changes, and (5) makes new sources prove accuracy before they go live.

## Why (owner review, 2026-12-05)
Every error found in the 4–5 Dec reviews traces to one of six design gaps:
| # | Gap | Evidence |
|---|---|---|
| 1 | Events are rarely re-read once stored: `scraper.py` re-details a row only when its listing-hash changes (`_compute_listing_hash`: title/date/time/location/description hint from the LISTING page) or when it has had no price for 7 days (`REFRESH_DETAIL_WHEN_NO_PRICING_DAYS`). | Resus courses frozen then archived; UKITE 2026 still describing UKITE 2025; previous-edition descriptions; deadline changes missed. |
| 2 | Archiving uses one end date (`database.archive_expired_conferences`: `end_date < today`), never `course_sessions`. | 7 Resus courses archived with hundreds of future sessions. |
| 3 | Checks measure presence, not correctness: `coverage_report.py` = fees/abstracts/venue/city/country/region %; `validator.py` = required fields, ISO dates, junk tier labels. | £31.57 centre charge counted as "has fees"; cookie/menu/fee text counted as descriptions; online events with venues. |
| 4 | Many writers, different rules: scraper (`database.py`), remediator (`remediator/runner.py` + 7 fixers incl. vision/explorer pricing), refresh hooks, and 10+ `tools/repair_*` scripts. | `resus.py` refuses the £31.57 figure but another path wrote it; RCPCH "Location Online" regressed after a location change. |
| 5 | 178 extractor modules / ~58,000 lines of site-specific parsing; layout changes fail quietly (less data, no error). | ILS session table never parsed; EAU, EADV, BCIS, FOM breakages; RCR descriptions chopped at 320 chars. |
| 6 | Sources signed off on saved snapshots + "few empty fields", not on live accuracy (`extractors/PLAYBOOK.md` step 6 is the only live check). | LESSONS #95 (nav item stored as venue after builder, harness and reviewer passed it). |
This brief generalises the two queued tickets: the Resus ticket's course-hub re-read becomes F1 for all sources; the description ticket's quality check becomes one rule set inside F3. Do not rebuild either — extend them.

## Principles (write these into CLAUDE.md as a new "Data contract" section)
1. **Correct beats complete.** An empty field is better than a wrong one; coverage may fall when wrong data is removed — that is success.
2. **One gate for every write.** No code writes `conferences`, `pricing_tiers` or `course_sessions` except through `database.py` functions that run the data contract.
3. **Freshness has a deadline.** Every live event is re-read from its own page on a schedule; nothing relies on the listing page changing.
4. **Accuracy is measured, not assumed.** Every night a rotating sample is checked against live pages and scored per source and per field.
5. **Silence is a failure.** A parser that suddenly finds less (0 sessions, a new table layout, fewer events) raises an error, not a quieter dataset.
6. **Structured data first.** Use a site's own API/feed/JSON-LD before reading HTML.
7. **A source is done when it is accurate on the live site,** not when its tests pass.

## Workstreams

### F1 — Freshness: every event re-read on a schedule
- Each source declares `SOURCE_TYPE` in its extractor: `listing` (events with dates on a listing), `course_hub` (one page per course with a session table), `single_congress`, `api_feed`. The type sets the default refresh policy; a source may tighten it, never loosen it below the floor.
- Re-detail schedule per live row (priority queue, oldest `last_detail_at` first): **daily** if it starts within 30 days, has an abstract/early-bird deadline within 14 days, or is a `course_hub` course; **at least every 7 days** for everything else. The listing hash remains a trigger to re-read sooner, never a reason to skip a due re-read.
- Store a hash of the extracted detail payload (not the listing) so unchanged re-reads skip the WRITE but still update `last_detail_at`.
- Budgets: plan re-reads within each group's time budget (≈ live rows/7 + near-term rows per night — about 500–600 detail fetches across 20 groups at current size); log `due / done / deferred` per source; anything deferred goes first the next night.
- **Owner schedule decision (2026-12-06):**
  - **Listing scans stay daily for every source.** These are cheap and catch new and removed events next day.
  - **Detail re-reads are tiered.** Daily for events starting within 30 days, deadlines within 14 days, and course pages. Everything else gets a **rolling weekly re-read: about one-seventh of the far-off rows each night**, oldest first, spread evenly across all sources. No fixed "source X on Monday" groups.
  - If a site exposes a last-updated date or a change feed, use it to re-read changed events sooner.
- **Page fingerprint (shared with `TICKET_DESCRIPTIONS.md`):** store a hash of each event page's own main content (menus, banners, cookie notices and related-event blocks stripped) at every re-read, together with the cleaned main text. The fingerprint decides whether anything downstream runs: parsing writes, the evidence check and the AI description rewrite. An unchanged fingerprint only updates `last_detail_at`. Descriptions, prices and dates all use the same stored page text; nothing re-fetches the page.
- **AI budget:** a nightly cap on AI calls per group, with a queue. New events and upcoming events go first; anything deferred goes first the next night; a slow NVIDIA night never fails a run. Log `ai_due / ai_done / ai_deferred` per source.
- Metric: `freshness_age_days` (median and max per source) in `coverage_report.py`; red if any live row is > 10 days since its last successful re-read (excluding sources marked blocked/unreachable, which already have their own alarms).

### F2 — Archiving and un-archiving that matches reality
- A row is "finished" when its **last** date has passed: for courses, the latest future `course_sessions.start_date`; for events, `end_date` (or `start_date` if no end). Never archive a course with any future session.
- A re-read that finds future dates **un-archives** the row (and logs it).
- Keep `archive_stale_conferences` (unseen 14 days + source-health guard) but count a row as "seen" when it is re-read successfully, not only when it appears on a listing.
- One-off repair: re-check every archived row in the last 90 days that has future sessions/dates on its live page and un-archive it in the same run; list every row changed in the after-run report.

### F3 — One data contract for every writer
New `medconf-scraper/data_contract.py`, called by every `database.py` write function (`insert_conference`, `update_conference`, `insert_pricing_tiers`, `insert_course_sessions`) and by the remediator's `_patch_row` / tier RPC wrappers and every `tools/` script (which must use `database.py`, not raw table calls). It checks the row as it WILL be stored (merged with the existing row) and returns per-field verdicts: keep, reject-field (store NULL / keep old value), or reject-row. Every rejection is logged with a reason code and counted per source.
Rules (each with tests built from the real incidents named here):
- **Dates:** ISO; start ≤ end; event within −1…+4 years of today; an edition year in the title ("ESOC 2027", "UKITE 2026") must match the start year; a row is not inserted already finished (except on-demand rows); session dates fall inside the course window.
- **Fees — ticket prices only (owner, 2026-12-05):** a price is stored only when it is an **event ticket/registration price**. It must sit in the registration/fees section of the event's own page (or a STRONG-identity registration sub-page), and its label must name a ticket category: delegate, consultant/standard/full rate, trainee/resident/registrar/concession, student, nurse/AHP, member/non-member, full/day/virtual registration, early/late/standard rate, or the event's own named categories in its registration table. Anything else is not stored, whatever its currency symbol: hotels, dinners and social tickets, refund/admin/cancellation charges, deposits, sponsor/exhibitor packages, membership, exam fees, centre charges, travel grants, other years' prices. If nothing passes, the event shows the existing fallback ("Registration fees are listed on the organiser's site" + link). Replace the catch-all money sweep (`extractors/discovery.py` `_money_sweep`: "any amount with a fee word in the 12 lines above") with this rule, and apply it in the shared tier writer so every source and the remediator follow it. The deny-list below stays as a second safety net.
- **Show the evidence (all key facts):** a price, abstract deadline, registration/early-bird deadline, venue/city and CPD value is stored only if its exact text (amount, date or place) appears on the event's own page (or STRONG-identity sub-page) next to its label. Store that evidence snippet with the value (e.g. `evidence_text`, short, no personal data). No matching text means the value is not stored and the event shows its fallback.
- **NEW values vs STORED values — owner rule 2026-12-09 (overrides any wording above or below that conflicts):**
  - **New values** (a price, deadline, venue or CPD found on this read): saved only if they pass the contract and the evidence check. If they fail, they are not saved.
  - **Stored values are never removed because a run could not confirm them.** If a fee page or sub-page fails to load, a read is partial or degraded, the layout doesn't match, or the check is unsure, the stored values stay unchanged. They are flagged with the reason and re-read next run. There is no nightly "unconfirmed → remove" path. **This applies to every stored field, not only prices:** CPD points, venue, city, region, abstract/registration/early-bird deadlines, dates and format. A stored value is changed only when (a) a complete read finds a different value with evidence, or (b) a specific rule shows it is wrong (footer or registered-office address, another edition's page, online-with-venue contradiction, a related-events sidebar). Missing evidence alone never nulls a stored value; it is flagged. Values the reader can't yet see (a table row, a session feed) are a reader fix, not a removal. (Owner, 2026-12-10, after the trial removed Resus CPD on 21 courses and RCSEng London cities.)
  - **Stored prices are replaced only after a COMPLETE, successful read** of every page they came from (the event page and each fee sub-page loaded, the fee table parsed, the event identified). The fresh correct set then replaces the stored set; that is how real price changes (early-bird ending, new rates, withdrawn categories) reach the site.
  - **Record the real page each value came from** (`evidence_url` = the page it was read on, never pre-stamped with the booking URL), so a later run checks the right page.
  - **Old junk already stored** (non-ticket rows by the static fee rules: hotels, dinners, refund/admin charges, sponsor packages, travel grants, centre charges) is removed in a **one-off reported clean-up**, quarantined, with every removed price and its reason listed for the owner.
  - **When a read misses a price that is genuinely on the page, fix the reader** (e.g. RCSEng "Course fee £760", ACEP Accelerate's separate pricing pages). The fix never goes in a deletion rule.
  - **Source policies cover only what they say:** Resus's centre-set-fee policy applies to centre-run courses, not to RCUK-sold fixed-price courses (Anaphylaxis Essentials £35, BLSi £80).
  - **Users are not affected by a wrong removal:** restoring a value from the holding table also restores any automatic reminder its removal cancelled.
  - **Acceptance for any run:** no genuine ticket price lost on any source; every removed or replaced price listed with its reason.
- **Fees (existing):** provenance rule (`evidence_url` + `evidence_identity`) stays; shared **deny-list of non-candidate charges** as a second net — fees charged to centres ("per candidate registration … charged to the centre", "course fees are set locally"), membership/subscription, examination fees, sponsor/exhibitor packages, hotel/accommodation, gala/social tickets unless the event is social; a tier whose label or evidence names another year/edition is rejected; amount sanity per currency; currency required (no GBP default — `money.py` rule).
- **Fees — additions from the owner's MedicMess comparison (2026-12-05):**
  - Extend the deny-list with: administration / refund / cancellation charges ("minus a £25 administration charge"); deposits; per-day add-ons that are extras rather than a registration category; "minute walk from the venue" and other hotel or room listings; conference dinner / social tickets.
  - **Grid label alignment:** every price must carry the label of its own table row and column. Reject a tier set where one label maps to two different prices for the same timeframe, or where the label count does not match the grid's row count.
    - Named bug: ESMO Immuno-Oncology 2026 (row 883). Each row of the 9 × 3 fee grid got the previous row's label: €495 is stored as "Registration fee" (the header cell), and the industry €780–€950 is stored as "ESMO Member".
    - Fix every ESMO-family event and every other source that uses `pricing_tables.py` grids; report the counts fixed.
  - **Baseline evidence (2026-12-05 keyword count over 11,483 stored tiers; rough, some may be legitimate extras):** dinner 37 events, membership 22, sponsor/exhibitor 13, refund 12, deposit 9, hotel/accommodation about 10, per-day 7. BTOG 2027 (row 1628) is the worked example: 3 genuine prices plus 9 non-fee rows (hotels £105–£123, dinner £85, £25 refund/admin, sponsor rates). The after-run report must show these gone and no genuine ticket price lost.
- **Headline prices (website):**
  - The event page and directory card show a short summary above the full fee table, chosen from the stored tiers. Up to three of: standard/consultant, trainee/concession, student; member vs non-member only when both exist; the price for the current booking phase (early/late/full by today's date).
  - The full table stays underneath. An event whose tiers can't be mapped shows no summary rather than a guess.
  - Label mapping is shared with the directory price bands.
- **"Checked on" line (website):** each event page shows "Checked against the organiser's site on {date}", from the last successful detail read (F1 freshness). Per-field evidence dates are used where they exist (fees, abstract deadline). Show nothing, rather than an old date presented as fresh, when the last read failed.
- **Location/format:** run `location.normalise` on every write (already in `database.py` — extend to the remediator path, which the adversarial review found bypasses it); `online` ⇒ no physical venue/city; physical venue ⇒ not `online`; label+marker venues ("Location Online") handled by the shared rule.
- **Descriptions (owner 2026-12-06):** only the description writer may publish `conferences.description` (extractors and other writers supply source text only; static test); a published description must positively describe the event; a nightly code-only scan removes and requeues any live description that fails (count must be 0); no sentence-count limit, accuracy and presence first.
- **Descriptions:** every event has a brief, accurate description in our own words (2–3 sentences, no separate "Who it's for" section) written from the event's own page, every claim supported by the page text (see `TICKET_DESCRIPTIONS.md`); plus the quality check from `TICKET_DESCRIPTIONS.md` (`description_boilerplate.py` extended) — no templates, fee/admin text, menus/code/cookies/URLs, mid-sentence cuts, < ~20 words, wrong year/edition, other-event text; no dates/fees/venue inside the description.
- **Abstracts:** deadline ≤ event start; the same deadline on ≥ 5 events of one source (site-wide deadline, e.g. AACR 7 Dec 2026 on 21 rows incl. SABCS) ⇒ rejected unless each event's own page shows it.
- **CPD points:** 0 < points ≤ 10 per day of event (configurable); points only from the event's own page.
- **Titles/URLs:** title not navigation/listing text ("Events Search and Views Navigation"); `booking_url`/`organiser_url` http(s), not a document (existing `_is_document_url`), not another edition's page.
- **Classification:** non-clinical rule (`extractors/non_clinical_rule.py` ⇄ SQL) and degree rule applied on every write.
- **Carried in from `TICKET_RESUS_DISPLAY.md` (if it ran first):** specialty is classified from the title + the page's main content only (never menus / related-course blocks); a course with future sessions in more than one city has no single parent venue/city; a `local_centres` / `none_published` course never carries a date, a city or an "online" format it did not publish; a re-detail that returns new format/venue/city values must actually update the stored row (stale-field check in the nightly contradiction scan).
- **Follow-ups from the description ticket (closed 2026-12-08):**
  - **Description check gap:** a date-and-venue-only sentence still passes `describes_event` when it contains an event-kind word ("The course takes place at Bedruthan Hotel & Spa… on 12 and 13 January 2027", row 1654). A description must say what the event is or covers, not only where and when.
  - **ACEP 59 venue coverage** keeps falling (44.7 % → 32.6 % on 2026-12-07; it also dropped on 2026-12-05). Find the cause and fix it; it turns the coverage gate red.
  - **Bot-protection (Cloudflare) sources — owner decision 2026-12-08:** keep getting these sites' information, by an above-board route, and keep it checked regularly. The list is in `DIFFICULT_SOURCES.md` section 6 (MDDUS, FICM, Derma Medical, IAS, EANS, ABN, ARVO, RCoA, HIMSS). For each source:
    1. Use a public route that isn't behind the check, where the site offers one (RSS/iCal feed, public API, sitemap or JSON the site publishes), within robots.txt and the site's terms. EANS and ABN already have a matching RSS feed.
    2. Organiser permission requests are **not** part of this brief (owner, 2026-12-08: later).
    3. Report which sources still depend on `browser.py`'s `ALT_PROFILE` / fresh-context switch. Do not add any new challenge workaround, and do not remove the existing one without the owner's go.
    4. Any source with no regular above-board route stays in `DIFFICULT_SOURCES.md`, with its status updated.

  - **Stale live rows from inactive or blocked sources:** RCoA (source 40, inactive) still has 12 live events last read on 2026-09-28; ARVO last read 2026-10-05, ABN 2026-11-26, EANS 2026-12-02. **Owner decision 2026-12-08: do not hide events for being unchecked** (they may still be relevant). Focus on making every source re-checkable on schedule: the F1 alarm at > 10 days, the health page showing each source's oldest unchecked event, and the after-run report listing every live event past 10 days with the reason its source can't be read and the fix (or its `DIFFICULT_SOURCES.md` entry). Events still leave the site automatically when their date passes (`archive_expired_conferences`, all sources). **Undated ("Date TBC") events from sources that can't be read never expire by date**, and the stale rule's source-health guard keeps them too. Report how many there are and propose a rule for the owner.
- **Venue — full and clear (owner, 2026-12-11).** After the switch-on, fresh reads replaced full venues with fragments (ESC #1812 "the European Heart House in Sophia Antipolis, France" → "Sophia Antipolis"; ESP #2172 "European Society of Pathology Headquarters, Brussels" → "Sq. de Meeûs 18"; BSR #3272 "Newcastle upon Tyne" → "Newcastle"). The owner wants the full venue, as clear as possible, and never a less detailed version. One shared change in the venue reader + one comparison; no new AI:
  1. **Read the whole venue.** Use structured event data first (schema.org `Event.location`: `Place.name` + `PostalAddress`). Otherwise use the page's labelled venue line ("Venue:", "Location:", "Where:", "Held at"), keeping the whole line and never trimming it to the matched token. Split it into venue name (building or place, never dropped), address and city.
  2. **Replace only when the event has really moved.** If tonight's value is a shortened or contained version of the stored one and the stored full name still appears on tonight's page, keep the stored value. If the stored name no longer appears on the page, take the new value (the venue moved). If tonight's value adds detail, take it. This needs no guessing and can't keep last year's venue.
  3. **Full official city names** (Newcastle upon Tyne, Newcastle-under-Lyme, Stoke-on-Trent…) in the gazetteer and stored city; region filters unchanged.
  4. **Website display:** event page = **venue name** · address, city, country (no repeated city); directory card = venue name, city. Online / "N locations" unchanged.
  5. **Repair + guard rails:** restore the fuller venues replaced on 2026-12-11 (holding table, where the full name is still on the page); a one-off audit of every live event whose stored venue is less detailed than its page, filled from the page; tests from each source's saved pages (a shortened venue fails); an alarm when a source's venues get shorter or lose building names. Acceptance: no live venue shorter or less specific than before (dry run first, per-source before → after).
- **Prices written with the currency after the number (owner, 2026-12-11).** "130€ 250€" loses its first amount (about 11 IUSTI fee rows). The earlier fix guessed from free text and invented a £5 price from "Band 5 £ 100 £ TBC", so it was reverted. Clean version:
  1. **Fee tables are read cell by cell:** each cell parsed on its own with its own currency, prefix or suffix. Most fee grids, IUSTI's included, are tables, so this removes the ambiguity.
  2. **In plain text, a number is a price only when the currency is attached to it** (`£100`, `100 €`, `130€`, `EUR 130`). Never a number that belongs to a label ("Band 5", "Level 2", "Day 1", "Module 3", "Part 2", ordinals or years). "TBC" / "to be confirmed" never produce an amount.
  3. **Tests from the real lines:** IUSTI's rows (both amounts kept); "Band 5 £ 100 £ TBC" (no price, or only £100 if the page means it); BTOG/ESMO/RCSEng grids unchanged. Dry run across all sources: no new prices invented, no genuine price lost.
- **Organiser attribution:** the organiser shown must be the event's real organiser, not the source that listed it. Example: RCOG World Congress 2027 (row 2705) shows "British Society for Gynaecological Endoscopy" because it came through the BSGE source. Use the organiser named on the event's own page; where a society lists another body's event, store the real organiser and keep the listing society only as the source.
- **Location errors found by the description fact check (2026-12-06):** ATOM (row 1934) and LINC (row 3319): the stored place contradicts the event's own page. Fix both and add them as contract test cases.
- **Specialty:** apply the improved classifier (Resus mission, `reports/specialty_reclass_dryrun.md`: 757 rows / 110 sources would change, mostly old AI-vs-rule disagreement) together with the 139 live events tagged "Other". Specialty comes from the title and the event's own main content only. Include it in the 10-source trial and the after-run report (per source: from → to, 10 examples).
- **Extractor refusals are binding:** an extractor can declare `FIELD_POLICY` (e.g. Resus: `pricing = "centre_set_no_candidate_fee"`); the contract makes every other writer (remediator, refresh hooks, tools) honour it.
- Static test: fails if any module outside `database.py` calls `.table("conferences"|"pricing_tiers"|"course_sessions")` with insert/update/upsert/delete.
**Roll-out (owner, 2026-12-05): one trial, then everything.** No report-only cycle and no staged groups. As soon as everything is built, reviewed and released, switch it on immediately for **10 trial sources**: BTOG 14, ESMO 17, RCGP 1, Resus 29, Advance HE 53, AACR 18, RCSEng courses 5, SAM 74, EANM 51, ACEP 59. Existing rows for those sources are re-checked under the NEW vs STORED values rule: replace only after a complete read; never remove on an unconfirmed or partial read; old junk removed once with a report (real writes, old values in the holding table). Then write `reports/accuracy/trial_report.md` (before vs after per source and rule, 10 examples each, 20 trial events checked against the live pages) and **STOP for the owner's review**. On approval, switch on every source and writer at once, re-check all existing rows under the NEW vs STORED values rule in the same run, and deliver the after-run report. If the trial shows a problem, fix the rule, restore the affected trial values from the holding table, and re-run the trial. Safety nets that do not slow this down are required:
- **Nothing is lost:** every removed or replaced value (tiers, descriptions, deadlines, venues) is copied to a holding table (e.g. `data_quarantine`: table, row id, field, old value, reason code, removed_at; service-only RLS) for 30 days, with a one-command restore tool per source or per reason code.
- **Before/after report** for the owner after the run: per source and per rule, counts removed/changed/kept, with 10 examples each (`reports/accuracy/rollout_report.md`), plus a 50-row reviewer sample checked against the live pages.
- **Automatic alarm:** if a source loses > 30 % of its prices, events or descriptions in the run, or its accuracy sample is < 90 %, it is flagged red on the health page and in the report (values restorable from the holding table). It is not switched back automatically.
- Compare-and-swap writes as now; migrations with rollback scripts; independent reviewer + proof-check before release, as for every mission.

### F4 — Remediator discipline
- The remediator may only fill a field that is NULL or that the contract flagged, only from the event's own page or a STRONG-identity sub-page (existing `page_identity` rule — also apply it to the abstract/venue explorers, an open follow-up), and only through the contract.
- It never overwrites a value the extractor wrote and the contract accepts.
- Vision/LLM-derived values carry a lower confidence tag and are always in the accuracy sample (F5).

### F5 — Accuracy measured every night
- Promote `remediator/audit.py`'s per-field checks (`check_start_date`, `check_end_date`, `check_venue_name`, `check_city`, `check_event_format`, `check_cpd_points`, `check_abstract_status`, `check_pricing`, `check_description`, …) into `accuracy_report.py`: each night re-fetch a rotating sample (default 5 % of live rows per source, min 3, so every row is checked about monthly; all rows written by vision/LLM paths included) and record per-field verdicts `match / mismatch / unverifiable` in a new `field_checks` table (service-only, RLS on).
- Per source and per field: **accuracy %** = match / (match + mismatch). Gate: red if a source's overall accuracy < 90 % on two consecutive reports, or any single field < 80 %; amber otherwise below 95 %.
- **Contradiction scan** over the whole live DB nightly (cheap SQL, no fetching), each a counted reason code: live row whose next date is already past; course with future sessions that is archived; online with a physical venue; description year ≠ event year; fee label matching the deny-list; same abstract deadline on ≥ 5 events in a source; start after end; CPD points out of range; likely duplicates across sources (same normalised title ± 3 days). Any increase vs the previous night → red with the row ids.
- Mismatches create a re-read for that row the next night; a source with repeated mismatches on one field gets a follow-up ticket automatically listed in the report.
- Keep the presence metrics in `coverage_report.py` (they still catch breakages) — the gate now has three parts: coverage, accuracy, contradictions.

### F6 — Detect website changes instead of failing quietly
- Each extractor reports a **shape fingerprint** per run: shells found, detail pages parsed, sessions parsed, table header signatures seen, fields filled. Store per source per night.
- Red when, versus the 7-night median: shells drop > 30 %; sessions drop > 30 % or go to 0 where previously > 0; a never-seen table/header layout appears; a page has a pager (e.g. `pager__item--last`) but 0 rows were parsed. Log as ERROR naming the page.
- "Unknown layout" inside a parser raises (caught per row, logged, counted) instead of returning empty.
- One-off: run the fingerprint across all 160 sources now and list any already-silent failures (expected: the ILS-type cases).

### F7 — Structured data first (current and future sources)
- New shared helper `extractors/structured.py`: discover and read, in order, a site API/feed already known for the platform (WordPress REST incl. custom post types, Tribe Events API, YourMembership RSS, iCal), schema.org `Event` JSON-LD on detail pages, then HTML. Only 2 of 178 extractor modules read JSON-LD today.
- Census of all current sources: which offer structured data the extractor ignores; migrate where the structured data is at least as complete (compare 20 rows field-by-field) — e.g. Advance HE's `/wp-json/wp/v2/events` (matches the pages exactly on 20/20 fees, checked 2026-12-02; runner access must be probed first).

### F8 — Source sign-off: new sources and a retro-check of existing ones
- `extractors/PLAYBOOK.md` new mandatory step "Accuracy sign-off" before a source is registered active:
  a) declare `SOURCE_TYPE` and any `FIELD_POLICY`;
  b) live run, then a **10-event side-by-side check** by a reviewer that did not build it: every stored field vs the live page (dates, venue/city/format, fees + labels, abstract deadline, CPD, description, URLs) — ≥ 95 % field match, zero contract violations;
  c) **count check**: events (and sessions for course hubs) vs the site's own listing/pager counts;
  d) structured-data check (F7) done;
  e) fixtures saved from the live DOM and redacted (`test_fixture_hygiene.py`).
- **Retro-check of all current sources** (in one run, not batches) using the same 10-event check (5 events for sources with < 10 live rows): a per-source scorecard (`reports/accuracy/source_scorecards.md`), worst sources fixed first; sources that cannot reach 90 % are paused (inactive) with a reason in `DIFFICULT_SOURCES.md` rather than left publishing wrong data.

### F9 — Source health page for the owner
- Admin-only page `/admin/sources` (gated like `/admin/moderation`; data from a service-written `source_health` table or an admin-only SECURITY DEFINER function — no service key in the website): per source — status of last run, live events, sessions, freshness (median/max days), accuracy % (last 7 nights), open contradictions, coverage, last structural alarm; red/amber/green; sortable; link to the source's events. Include the share of events with a good description per source (red if it drops) and AI due/done/deferred.
- Weekly in-app notification to admins: "3 sources red, 5 amber" with links (email once live, via Brief C's outbox).

### F10 — Guard rails so this stays true
- CI: the static writer test (F3), contract tests, and a test that every extractor declares `SOURCE_TYPE`.
- CLAUDE.md: the Data contract section + "how to add a source" pointing to the new PLAYBOOK step; HQ LESSONS entry.
- Any new writer, fixer or repair tool must go through `database.py` + contract (reviewers reject otherwise).

## Delivery: build once, trial immediately, then everything (owner, 2026-12-05)
Build everything (F1–F10) as one mission and release it once. Run the 10-source trial immediately, report, and stop for the owner. On approval, run it on all sources and report again. Suggested build order inside the mission (no owner stops between them): baseline snapshot of accuracy/contradictions → contract + ticket-prices-only + evidence rule + remediator discipline → freshness/archiving → alarms + nightly accuracy + fingerprints → structured-data migrations + retro-check of all sources → health page + guard rails → release → **10-source trial (immediately) → trial report → owner review** → full run on all sources → after-run report. Take the baseline snapshot before switching anything on, so the report can show before vs after.

## Owner decisions (defaults)
- Accuracy thresholds: red < 90 % overall or < 80 % any field; amber < 95 %.
- Freshness: listing scans daily for all sources; detail re-reads daily for events ≤ 30 days away / deadlines ≤ 14 days / course hubs; otherwise a rolling weekly re-read (one-seventh per night); alarm at > 10 days; unchecked events are **not** hidden (owner 2026-12-08). Dated events leave automatically when their date passes.
- Nightly accuracy sample: 5 % of live rows per source (min 3).
- Sources that cannot reach 90 % after a fix attempt are paused, not left live.

## Standing rules (owner, 2026-12-11 — wave RD; binding on every writer and on any later code tidy-up)
1. **Specialty is fill-only** for every source until the owner decides the specialty review: a re-read may fill an empty specialty but never changes a stored one (a different proposal is copied to the holding table as refused, never applied). Owner restore tools may still write it.
2. **Format is never blanked.** A marker or virtual venue/city ("Location Online", "Virtual event", "Zoom", …) → format online and the venue/city cleared; a real venue plus online evidence → hybrid; otherwise the stored format is kept and flagged.
3. **Archiving follows the event, not the listing.** A future-dated event is never archived only because it left the society's listing. It is archived only when its own page is gone or says cancelled, or its date passes; if its page is unreadable it is kept and flagged.
4. **Mass-change brake.** If a run (nightly or one-off) would change the same field on more than 10 % of a source's live events (minimum 5 rows), those changes are held — not applied, kept in the holding table as "held" — and listed in the run report. They apply only after the owner approves them, by source and field. Every field.

5. **Act only on unambiguous evidence (owner, 2026-12-14 night).** A writer, repair tool or nightly job may change, merge, archive or price a row automatically ONLY on unambiguous evidence: a redirect (the stored address answers a redirect to the new address), a 404/410, a fee table, a labelled fee line ("Registration fee: £100"), structured data, or a date passing. Anything that needs a wording or similarity guess (same-title rows, prices read from running text or by the AI pricing pass, cancellation wording, a city or venue guessed from page text) is FLAGGED and REPORTED for the owner — never applied. Applied with this rule: the duplicate guard folds only on a redirect (same-title same-date groups are listed as "possible duplicates" in the nightly coverage report), and neither the flat text readers, the AI pricing pass (`llm_full_context`) nor the document plain-number fallback stores a new price (£0 from explicit "free" wording is kept).

## Acceptance (numbered; report PASS/FAIL with evidence)
- F-1 Every extractor declares `SOURCE_TYPE`; CI fails otherwise.
- F-2 After one week, no live row has `last_detail_at` older than 10 days (excluding blocked sources); freshness metrics in the coverage report.
- F-3 No live course with a future session is archived; un-archive path tested; 90-day repair report applied.
- F-4 Static test proves only `database.py` writes the three tables; remediator and tools go through the contract.
- F-5 Contract unit tests cover every rule with the real incidents (Resus £31.57 centre charge, UKITE 2025 text on a 2026 event, ESOC/BIASP text, RCPCH "Location Online", ILS "online" with sessions, AACR site-wide deadline, ESMO marketing sentence, BIA/ICS VAT text, "Events Search and Views Navigation" title).
- F-15 Fee additions: deny-list extensions + grid label-alignment check live; ESMO IO 883 labels correct (matches esmo.org grid); BTOG 1628 shows only its genuine fees; headline price summary and 'Checked on' line on event pages (desktop + 390 px).
- F-6 Trial: 10-source trial report reviewed and approved by the owner before the full run. Full roll-out: after-run report per source/rule delivered; holding table populated and restore tool tested; 50-row reviewer sample shows no correct value removed (any found are restored and the rule fixed).
- F-16 Ticket-prices-only rule and evidence rule live in the shared writer (catch-all money sweep replaced); tests from real pages (BTOG hotels/dinner/refund dropped, ESMO grid kept with correct labels, Resus centre charge dropped, a plain one-price event kept).
- F-7 `field_checks` populated nightly; accuracy % per source and field in the report; gate wired (red/amber) and tested.
- F-8 Contradiction scan runs nightly; each reason code tested; counts in the report.
- F-9 Shape fingerprints stored; a simulated layout change (fixture) turns the run red; ILS-type silent failure detected on the real data.
- F-10 Structured-data census done; migrations listed with 20-row comparisons.
- F-11 PLAYBOOK accuracy sign-off step written; all current sources have a scorecard; sources below 90 % fixed or paused with reasons.
- F-12 `/admin/sources` live (admin-only, gate tests, screenshots desktop + 390 px); weekly admin notification fires.
- F-13 CLAUDE.md Data contract section + HQ LESSONS entry.
- F-14 Runtime: nightly scrape + remediator still finish within their job limits (report times per group before/after).

## Out of scope
New sources (masterlist v2), website features (Briefs D/E), the blocked hosts in `DIFFICULT_SOURCES.md` (except pausing/scorecards).

## Report back (after the trial, then after the full run)
Commit range, migrations, workflow run ids, the after-run report, the before vs after accuracy baseline, PASS/FAIL per acceptance item, sources flagged red, anything that needs an owner decision.
