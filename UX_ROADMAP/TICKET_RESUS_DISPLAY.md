# Ticket — Resus follow-up: how course-hub courses are shown (owner approved 2026-12-05)

**Status:** QUEUED. Start after `MISSION_BOARD_RESUS.md` is closed (its log scan, £31.57 delete, AFTER comparison, baseline and gate run all done).
**Run as:** an HQ mission (worker + blind reviewer + proof-check). Follow the standing checklist in `README.md`.
**May run alongside:** `TICKET_DESCRIPTIONS.md` (separate git worktree). The write sets barely overlap. If both need `resus.py`, this ticket merges first.

## Why
The course-hub fix (`8f54c3c`) works: all 22 Resus courses are live, and the 11 dated courses match resus.org.uk session for session (e-ALS 230 vs 235 on the site — the 5 extra site rows are exact duplicates, same centre and same day, merged correctly). The owner's 2026-12-05 review against the live site found four display problems the mission did not cover:

1. **Centre-list courses look wrong.** ILS 1542, ILS Recert 1543, e-ILS 1540, PILS 1555, PILS Recert 1556 and ePILS 1554 have no dates because resus.org.uk publishes none for them. Their pages list local course centres (town, centre, organiser contact; about 115 for ILS, 85 for PILS), and candidates book with a centre. MedConf shows:
   - ILS 1542 and PILS 1555 as "Online". PILS 1555 also has city London.
   - e-ILS 1540 as "Online".
   - ePILS 1554 as "Hybrid" with city London.
   - ILS Recert 1543 at "Barnsley Hospital".

   The event pages say "Date TBC". In fact these are face-to-face courses at many centres, with dates set locally. `resus.py` `_infer_format` already says "never online merely because no dates are listed", yet the stored rows still say online or London. The intended values are not reaching the database.
2. **Wrong specialty.** Every Resus course except Anaphylaxis (Allergy & Immunology) is stored as **Paediatrics**, including adult ALS, ILS, OH-ALS, FEEL and the instructor courses. Likely cause: `classify_specialty(course_name, body_text[:5000])` reads page text that includes the site menu and related-course links ("Paediatric…"). First match wins and the Paediatrics rule comes early, and there is no rule for life support or resuscitation.
3. **One centre shown as the location of a nationwide course.** Example: ALS 2-day 1535 shows "Manchester · 2222 Training Ltd" (its first session) but runs at about 50 centres. The directory card, the location line and the region filter all use that one city, so a doctor filtering for Yorkshire never sees ALS. The same applies to any course hub whose sessions are in several cities (check RCSEng courses 5, ALSG 24, Derma Medical 71, Interface Aesthetics 83, ATACC 82, others).
4. **Long session lists are hard to use.** The e-ALS page renders 230 session rows with no way to narrow them. EPALS has 107 and NLS 80.

## What to do

### 1. Courses whose dates are set by local centres
- Record the schedule type on the course row explicitly. Options:
  - a new column, e.g. `conferences.schedule_type text CHECK IN ('sessions','local_centres','none_published')`, nullable, default NULL = ordinary event;
  - or a better-fitting existing field.

  Choose one, record it in `supabase_schema.sql`, and add a migration plus rollback. If it needs to reach the website, it must also go through `directory_events`, `event_preview()` and `home_preview()`. Keep anon access unchanged: anon must still see nothing beyond what those functions return today.
- `resus.py` centre-directory layout → `schedule_type='local_centres'`. **Owner decision (2026-12-05): no centre list on MedConf.** Walk every pager page (ILS / ILS Recert / e-ILS about 24 pages × 5, PILS / PILS Recert / ePILS about 18) and store only the **number of centres** plus each centre's **town, region and country**, for the region filter. Use a small `course_centres` table (RLS: service writes only, never readable by anon; signed-in read only if the website needs it) or a column, and document the choice. **Never store centre organiser names, emails or phone numbers**; centre names aren't needed either. Sync rules match sessions: replace on a complete walk, keep on a partial walk, never wipe on an empty read. The extractor must also write:
  - `event_format = in_person`; `hybrid` for e-ILS and ePILS (online module + face-to-face day)
  - venue, city and region **NULL**
  - country United Kingdom
- Explicit-empty pages (ALS Modular 1536, NLS Recert 1551) → `none_published`. Pages with no course widget (Anaphylaxis, BLSi, GIC) keep their current behaviour.
- **Find why the stored values did not change.** The extractor already returns in_person for directory pages, but the database still says online/London. Trace the write path, for example:
  - the course-hub non-destructive or keep-stored-sessions path (`399b833`);
  - the remediator venue/city fixers;
  - `location.py` normalisation;
  - the CAS conditions.

  Fix the cause, not only these rows. Report which path it was and whether any other course-hub source has the same stale-field pattern (format, venue, city, region not updating after a re-detail).
- Website:
  - **Event page:** instead of "Date TBC · Online", show "In person · Dates set by local course centres · Run at {N} centres across the UK" and a clear button "Find a centre near you on the Resus Council site" (links to the course page, which has Resus's own distance search). **No list of centres.** When the visitor has a region filter selected, add one line, e.g. "9 centres in Yorkshire and the Humber".
  - **Directory card:** show "Local centres" where the date would be, not "Date TBC".
  - **Saved / calendar / reminders:** treat as undated, as today (no fake dates, no auto reminders).
  - **Region filter:** a local-centres course appears under a region when one of its stored centre towns maps to that region (`location.py` town → region). If that mapping is unreliable, show it only under "UK" and say so in the report.
  - `none_published`: "No courses currently listed on the Resus Council site — check back later", with a link to the course page.
- GIC 1547 (invitation only; the page says candidates are invited after a provider course): show "By invitation after an RCUK provider course" instead of "Date TBC". BLSi 1546 and Anaphylaxis 1545 have no schedule on the site: no date line, link to the course page.

### 2. Specialty
- Resus: set specialty from the course title, not body text, with this table (owner default):
  - **Emergency Medicine:** ALS 2-day, ALS Modular, ALS Recert, ALS Recert Short, e-ALS, OH-ALS, ILS, ILS Recert, e-ILS, FEEL, ILSi, BLSi
  - **Paediatrics:** EPALS, PILS, PILS Recert, ePILS, NLS, NLS Recert, OH-NLS, ARNI
  - **Medical Education:** GIC
  - **Allergy & Immunology:** Anaphylaxis essentials

  New Resus courses not in the table fall back to the classifier, which then reads the title plus the course's own main content only.
- Shared classifier (`extractors/specialty_classifier.py`):
  - add a resuscitation / life-support rule (Emergency Medicine), placed so "paediatric life support" still lands on Paediatrics and "advanced trauma life support" on Musculoskeletal & Trauma (as now);
  - make every caller that passes body text pass the page's main content, not menus, footers or "related courses" blocks.
- **Report-only first** for other sources: run the changed classifier over all live rows and write `reports/specialty_reclass_dryrun.md` (per source: how many rows would change, from → to, 10 examples each). Apply to the 22 Resus rows only. **Stop for owner review** before changing any other source's rows.

### 3. Courses run at many centres (all course-hub sources)
- Rule, for any course row with future sessions in **more than one city**:
  - the parent row's venue and city are NULL;
  - its region list = the regions of its future sessions;
  - the website location line reads "{N} locations · e.g. Manchester, London, Leeds +{M} more".

  A course whose future sessions are all in one city keeps that city and venue.
- Region filter: such a course matches a region if **any** future session is in it. Do this in the database (view / `directory_relevance_ids` / facets), not only in the browser, so counts and paging stay right. The region facet counts must not double-count a course.
- Re-apply the rule nightly from the synced sessions (same place the course dates are recomputed), so it stays right as sessions change.
- List every source the rule changes, with before → after for 3 rows each.

### 4. Session list on the event page
- **More than 20 future sessions:**
  - add a region filter (the course's own session regions only) and a town search box above the table;
  - show the first 20, then a "Show more" button;
  - add a link under the list: "See every date on the organiser's site" (the course page);
  - put "Next session in {region}" at the top when a region is picked.
- **Signed-in users with a home region:** pre-select it once Brief E adds home region. Until then, no pre-selection.
- Must work on phones (390 px). Tap targets ≥ 44 px.

### 5. Small data gaps in dated sessions
- About 18 Resus sessions have a venue but no town or region. Examples:
  - Gillingham and Cosford keep the town but have no region.
  - United Lincolnshire Hospitals and Wirral University Teaching Hospital have no town.

  Map these with `location.py` (town → region; a known NHS trust → its town only when the site gives no town, never guessed). This matters for the region filter in §3/§4.

## Must not break
- Session counts per course must stay equal to the AFTER comparison from the Resus mission.
- No course is archived or un-archived by this ticket.
- The coverage gate must not go red because of venue/city becoming NULL on multi-centre courses. Count `local_centres` and multi-location courses as "location published" in `coverage_report.py`, and refresh the baseline with a note.
- The £31.57 centre-charge block stays in place. If any £31.57 tier is present when this ticket starts, stop and report: it means the previous mission's delete was undone. (Last night's tidy-up run used the old code and was still running when that mission ended.)
- Brief A's location rules and Brief B's reminders keep their tests passing.

## Acceptance (owner checks these)
| # | Check |
|---|---|
| RD1 | ILS, ILS Recert, PILS, PILS Recert show "In person · Dates set by local course centres · Run at {N} centres across the UK" (N matches resus.org.uk) and the "Find a centre near you" button, with no centre list; e-ILS and ePILS show "Hybrid"; no single city on any of the six; no "Date TBC" or "Online"; the six appear under a region filter when a stored centre town is in that region; no organiser or centre names stored. |
| RD2 | ALS Modular and NLS Recert show the "No courses currently listed" line with a link. |
| RD3 | Specialties on all 22 Resus rows match the table in §2; dry-run report exists for other sources; no other source's rows changed. |
| RD4 | ALS 2-day, e-ALS, NLS, EPALS show "{N} locations · e.g. …" and appear under the Yorkshire, Scotland and London region filters when they have sessions there; facet counts correct. |
| RD5 | e-ALS page: region filter + town search + "Show more" work on desktop and on a 390 px phone screen. |
| RD6 | The stale-field root cause is named, fixed, and covered by a test that fails without the fix. |
| RD7 | Resus comparison against resus.org.uk re-run: dated courses unchanged, centre counts match the site. |
| RD8 | Tests, `next build && next start` check, migration + rollback, `supabase_schema.sql`, gate run green (except the known ERA/ARRS/FACE reds). |

## Report back
- What changed (files, migration).
- The stale-field root cause.
- Screenshots: ILS (with and without a region filter) and ALS 2-day event pages + directory cards (desktop and 390 px); e-ALS session filter.
- Specialty dry-run summary (top sources affected) for the owner's decision.
- Sources changed by the multi-centre rule.
- Anything that could not be done, and why.
