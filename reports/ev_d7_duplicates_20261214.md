# EV-D7: duplicate events after a site move (RCPCH), 2026-12-14

Owner request: "How to Manage: Common cardiac problems" (15 Dec) and "Statement and Report Writing: Level 3, England/Wales -
January 2027" each appear twice on MedConf and once on rcpch.ac.uk. Nothing has been written to the database. `--apply` has
not been run.

## 1. Evidence: the two owner-named pairs (source 31)

| pair | id | source_url (slug under `/education-careers/courses/rcpch-course/`) | created | last seen / last read | HEAD (one request, 2026-12-14) | on the listing now |
|---|---|---|---|---|---|---|
| Common cardiac problems, 2026-12-15 | **1884** | `how-manage-common-cardiac-problems-online` | 2026-09-21 | 2026-12-14 16:27 | **301** -> `…/how-manage-common-cardiac-problems-0` | no |
| | 3622 | `how-manage-common-cardiac-problems-0` | 2026-11-03 | 2026-12-14 16:26 | **200** | **yes** |
| Statement and Report Writing L3 E/W, Jan 2027, 2027-01-12 | **1887** | `statement-report-writing-level-3-englandwales-online-january` | 2026-09-21 | 2026-12-14 16:27 | **301** -> `…/statement-report-writing-level-3-englandwales-january-2027` | no |
| | 3625 | `statement-report-writing-level-3-englandwales-january-2027` | 2026-11-03 | 2026-12-14 16:26 | **200** | **yes** |

- `https://www.rcpch.ac.uk/news-events/events` and the old `/events` (which redirects to it) link only `-0` and `-january-2027`.
- Within each pair the title, dates, event type, format, booking URL and the pricing tiers (4 and 3, the same labels and amounts)
  are identical. The two rows differ in source_url, organiser_url, description text and specialty (1887 says 'Paediatrics',
  3625 says 'Child protection').
- Why both rows stayed live: the new address was inserted on 2026-11-03 because the dedupe key is the exact `source_url`. The old
  row is still due for the contract's freshness re-read. That re-read goes to its stored URL, follows the 301 and reads fine
  (outcome ok), so the old row is marked seen every night (its tiers' `evidence_url` already names the new page).
- **Verdict: both pairs are the same event stored under its old and its new address.** They should be merged.

No user data on any of the four rows: no saves, reminders, notifications, CPD entries or community rows.

## 2. Merge tool: `medconf-scraper/tools/merge_duplicate_events.py`

- Only reviewed pairs are merged. They are hard-coded: group `owner` (the default) holds the two pairs above; group
  `rcpch-redirects` is section 2b; `--group all` runs both. Dry run is the default. `--apply` writes with compare-and-swap.
- **Survivor rule (Level 2).** The survivor is the row that holds user data; if neither does, the older id survives. That gives
  **1884** and **1887**. The survivor keeps every stored value. Only its `source_url` moves to the new address.
- **Order of steps under `--apply`, per pair:**
  1. Re-read and re-check both rows: same source, both live, expected addresses, same title key and date, no place conflict.
  2. Write the holding copy to `data_quarantine` (run id `merge-duplicates-20261214`, reason `duplicate_merged`): the whole
     dropped row, its tiers and its sessions.
  3. Archive the dropped row and set its `source_url` to `<new>#merged-into-<keep>`. The row is never deleted (project
     convention). The fragment frees the unique address. The row is then never re-read, and `duplicate_of` still keys it to the
     survivor's page, so it is never un-archived beside it.
  4. Move the references.
  5. Set the survivor's `source_url` to the new address.
- **Writers.**
  - `conferences` writes go through `database.patch_conference` with a tool context.
  - User-table moves go through the new `database.conference_references`, `plan_reference_moves` and `apply_reference_moves`.
  - The holding copy goes through `database.hold_merged_event_copy`.
  - `test_single_writer.py` passes.
- **Tables enumerated.** Every foreign key to `conferences.id` was taken from `pg_constraint`; non-foreign-key id columns were
  found in `information_schema`.
  - **Moved to the survivor:**
    - `user_reminders`: if the survivor already has the same (type, lead) reminder, the dropped one is left on the archived row.
    - `saved_conferences`: a user who saved both keeps one save, the survivor's, with the earliest `saved_at`.
    - `notifications.conference_id`.
    - `notifications.conference_ids[]`: the dropped id is replaced, and no id ends up in the array twice.
    - `cpd_entries`: if the user has an entry on both rows, the dropped one is left on the archived row.
    - `cpd_prompt_dismissals`: a duplicate is deleted.
    - `community_contributions`, `community_facts`, `community_tiers`.
  - **Left on the archived row** (it is the row's own data or history): `pricing_tiers`, `course_sessions`, `course_centres`,
    `course_session_history`, `contract_flags`, `event_page_text`, `description_backups`, `field_checks`, `data_quarantine`,
    `event_type_degree_backfill`, `contradiction_runs.row_ids`. `email_outbox` was checked and holds no references.
- **Dry run, group `owner`, run alone: exit 0.**

| pair | before | after | references moved |
|---|---|---|---|
| keep 1884 / drop 3622 | 1884 live @ `…-online`; 3622 live @ `…-0` | 1884 live @ `…-0`; 3622 archived @ `…-0#merged-into-1884` | none (0 user rows); holding copy 1 row + 4 tiers |
| keep 1887 / drop 3625 | 1887 live @ `…-online-january`; 3625 live @ `…-january-2027` | 1887 live @ `…-january-2027`; 3625 archived @ `…#merged-into-1887` | none; holding copy 1 row + 3 tiers |

The contract check of both patches (read-only `check_conference`) refuses nothing.

## 2b. Group `rcpch-redirects` (foreman request, EV-L3 evidence)

The 20 live RCPCH rows that are no longer on the listing are the same 20 that EV-L3 found. Each address got one HEAD request,
2 s apart. Nine of them answer **301 to another live RCPCH row's address**, with the same start date and end date; the titles
differ only by the old "(online)" wording. These pairs match on the redirect plus both dates, with no title check. The survivor
rule is the same; no user data is on any of these rows, so the older id survives.

| keep (survives) | drop (archived) | start | 301 evidence (old slug -> new slug) |
|---|---|---|---|
| 1900 | 3645 | 2027-03-11 | `statement-report-writing-level-3-scotland-online-march-2027` -> `…-scotland-march-2027` |
| 1902 | 3648 | 2027-03-19 | `how-manage-paediatric-allergy-training-2-pat-2-online` -> `…-pat-2` |
| 1906 | 3650 | 2027-05-04 | `statement-report-writing-level-3-englandwales-online-may` -> `…-englandwales-may-2027` |
| 1908 | 3652 | 2027-06-15 | `effective-educational-supervision-online-june` -> `…-june` |
| 1909 | 3655 | 2027-06-23 | `statement-report-writing-level-3-englandwales-online-june` -> `…-englandwales-june-2027` |
| **3128** | 3643 | 2027-03-10 | `/news-events/events/advisory-appointments-committee-aac-training-day-online-march` -> `…-day-march` |
| **3131** | 3653 | 2027-06-17 | `…-aac-training-day-online-june` -> `…-day-june` |
| **3133** | 3656 | 2027-10-13 | `…-aac-training-day-online-october` -> `…-day-october` |
| 3457 | 3634 | 2027-02-01 | `how-manage-gastroenterology-online` -> `…-gastroenterology` |

- **Dry run, `--group rcpch-redirects`, run alone: exit 0.** All 9 pairs pass. No references to move. Holding copies are
  1 row + 1 to 4 tiers each. The contract check refuses nothing. `--pair KEEP:DROP` narrows the run to chosen pairs of the
  group.
- **For EV-L3's repair:** 3128, 3131 and 3133 are the **survivors**. They currently hold the wrong `in_person` / London values,
  which EV-L3 repairs to `online` with a NULL city. If these pairs are merged first, run that repair on 3128, 3131 and 3133
  only; 3643, 3653 and 3656 will be archived.
- The survivors keep their stored titles, which still carry "(online)". The contract re-read at the new address may correct
  them.
- **Not in the group** (reported only):
  - **2997** "AAC Training Days - online" is a multi-date series row (2027-03-10 to 2027-10-13). It also answers 301 to the March
    page that 3128 redirects to. It is not a one-to-one twin; the end-date check refuses it. If EV-L3's repair targets 2997, it
    stays a separate row; whether to archive it is the foreman's or owner's call.
  - **1892, 3442** answer 307 to the course index. The page is gone and there is no twin: archive candidates.
  - **1890, 1896, 1898, 1904, 2610, 3458** answer 200. Their own pages still exist and are only off the listing; they are not
    duplicates.

## 3. General guard (scraper insert path)

Before a **contract-on** scrape inserts a row, `scraper._dedupe_twin` looks for the stored row of the same source that is the
same event. If exactly one is found, that row is updated instead of inserting a new one: its `source_url` moves to the new
address, and every field change still goes through `update_conference` and the data contract. Each such update logs:
`DEDUPE source N: #old updated instead of inserting '<title>'`. The run-shape stat `dedupe_updates` counts them.

**Match rules:**

- **M1, redirect.** The page the read landed on (the browser's final URL, `_page_url`) is a stored row's `source_url`, and that
  row has the same title key or the same start date. The fetch path exposes **only the final URL of the read in hand**, not the
  redirect history of other stored URLs. So "an old stored URL now 301s to this new address" cannot be seen at insert time
  without probing stored URLs, which is not done. M2 covers that case when the title and date are unchanged.
- **M2, title and date.** Same `database.dedupe_title_key` (case, accents, whitespace and punctuation ignored; `&` = `and`)
  and same `start_date`.

**Safety rules (Level 2).** Any one of these blocks the match, and the row is inserted as before:

- S1: only live rows of the same source, and OR-FW10 is re-checked on the fresh row. A match never crosses sources.
- S2: exactly one candidate. Two or more are treated as ambiguous and logged.
- S3: the candidate's own address is not on tonight's listing. Two listed addresses mean two events.
- S4: never for `ALWAYS_REDETAIL` course hubs, or for courses with sessions. That means tonight's read has sessions, or the
  candidate has a future session or a `sessions` / `local_centres` schedule.
- S5: no match when both rows have a city and the cities differ, or both have a venue and the venues differ.
- S6: the candidate is unchanged since the start of the run (fresh lookup).
- S7: a failed, error-page or unknown-layout read updates nothing and inserts nothing.

**Other behaviour:**

- A row that was folded in tonight is not re-read from its old URL later in the same run, so its address cannot be moved back.
- A stored detail hash that matches tonight's does not cancel the address move.
- Contract-off sources keep their pre-Brief-F behaviour byte for byte (the switch-off equality test). Production runs
  `DATA_CONTRACT_SOURCES=all`, so every source is covered.
- The RD4 brake counts `source_url` like any other field. A run that folds more than max(4, live // 10) rows of one source
  holds them for the owner's approval.

**Limits:**

- Title-variant moves are not caught. The 9 pairs in 2b would not have been caught: different title, and the new address does
  not redirect. They are caught only by the merge tool.
- Course hubs such as RCPSG (25) are excluded.

Tests: `medconf-scraper/test_dedupe_guard.py` (23 tests). They cover the positive cases (M2, M1, unchanged hash) and the
negative cases: city, venue, both listed, date, ambiguous, hub, sessions in the new read, stored sessions, other source
(OR-FW10, both through the run and through the fresh-row check), archived, failed read, contract off, and unknown live rows.

## 4. Scan: live rows of one source with the same title key and start date (read-only, `--scan --probe`)

There are 32 groups across 14 sources, and **nothing besides the reviewed pairs was merged.** The probe sent one HEAD per
address that has no fragment.

| source | groups | ids | reading |
|---|---|---|---|
| 9 RCOG | 1 | 1563 / 3960 | **distinct**: Pune vs Abu Dhabi |
| 25 RCPSG (hub) | 1 | 4042 / 4106 | address move: 4042 301 -> 4106's address (hub, so the guard excludes it) |
| 30 RCPE | 1 | 4246 / 4563 | address move: 4246 301 -> 4563's address; 4246 last seen 12-11 |
| 31 RCPCH | 2 | 1884/3622, 1887/3625 | address moves (sections 1 and 2) |
| 32 RCOphth | 3 | 3490/3659, 3759/4263, 4022/4317 | address moves / WordPress `-2`/`-3` slugs: 3490 301 -> 3659; 4263 301 -> 3759; 4317 301 -> `?p=8782` |
| 38 ASGBI | 1 | 1773 / 4427 | address move: module id 263011 -> 311968; 1773 last seen 12-02 |
| 52 SCCM | 14 | 3744/3844, 3745/3846, 3746/3849, 3747/3865, 3748/3867, 3749/3873, 3750/3875, 3751/3878, 3752/3884; 3856/3857 | 9 address moves: calendar `#evt-` ids rotated 11-09 and the old rows were not seen since. 3856/3857 are both listed (review). |
| 52 SCCM | (in the 14) | 4390/4572, 2361/3851, 2388/2576, 3561/3872 | **distinct** by city/venue (some venues look polluted by `FCCS-Medsim…`) |
| 53 Advance HE | 3 | 2385/3039/3040, 2324/2417, 2644/2645 | all listed, `-2`/`-3` slugs, HEAD 403 from here: review (cohorts or copies) |
| 80 CRF | 1 | 2943 / 3948 | address move: listing anchor -> tctconference.com; 2943 last seen 12-02 |
| 88 BESS | 1 | 3026 / 4323 | address move: listing anchor -> /bess-2027/; 3026 last seen 11-30 |
| 93 EAPS | 1 | 3035 / 4232 | both 200 and both seen: two hosts (eaps2027 vs eaps.kenes.com); review |
| 116 BSSH | 1 | 3303 / 3661 | re-listing: old id 302 -> /default.aspx (gone); new id has the venue |
| 126 BTS | 1 | 3266 / 3596 | address move: listing anchor -> Eventbrite; 3266 last seen 10-30 |
| 159 EANS | 1 | 3979 / 3980 | marked "place differs" only because 3980 stores city = "Messe Erfurt" (bad data); very likely the same event |

Not in the scan, because the titles differ: RCPCH 1900/3645, 1902/3648, 1906/3650, 1908/3652, 1909/3655, 3128/3643,
3131/3653, 3133/3656 and 3457/3634 (section 2b).

## 5. Verification

- `cd medconf-scraper && ./.venv/bin/python -m pytest -q --ignore=test_api.py`: **8106 passed, 2 xfailed**. This includes
  `test_single_writer.py`, `test_scraper_contract.py` (switch-off equality) and the new
  `test_merge_duplicate_events.py` (16 tests).
- `--apply` was not run, and nothing was written to the database.
- To apply, foreman/owner:
  `./.venv/bin/python tools/merge_duplicate_events.py --group owner --apply`, then optionally `--group rcpch-redirects --apply`.
  Run with `DATA_CONTRACT_SOURCES=all` so the patches are judged as they are in production.
- To restore the holding copies: `tools/restore_quarantine.py --run-id merge-duplicates-20261214`.

## Fix wave EV-FX1 (review EV-R, 2026-12-14)

**HIGH-1 closed - the title + date fold (M2) no longer folds different events.** `scraper._fold_conflict` refuses M2 (and
M3) when: `event_format` is known on both sides and differs (unknown on either side is not a conflict); `start_time` or
`end_time` is present on both and differs; `city` or `venue_name` is present on ONE side only, or differs on both. M2 alone is
also refused for a generic title (`_generic_title`, Level 2: fewer than 3 significant words after stop-words and numbers, or
every remaining word in `DEDUPE_GENERIC_WORDS` - webinar, study day, conference, course, workshop, meeting, masterclass,
training, event, seminar, symposium, session, annual, update, online, virtual, lecture, module, ... plus month and weekday
names), when tonight's listing has more than one shell with that title key and date (`ambiguous_new`), and for a row already
folded tonight. Two or more stored candidates stay ambiguous (S2). The reviewer's probes now return: BSSH #3303 online vs
in-person Manchester -> `format_differs`; SCCM #3856 06:30 vs 12:00 -> `time_differs_start_time`; "Webinar" ->
`generic_title`. The RCPCH positive (same title, date, format, no city on either side) still folds. Changed existing test:
`test_dedupe_guard.py::test_one_side_without_a_city_is_no_conflict` became `..._is_a_conflict` (owner rule now refuses it).
M1 (the read landed on a stored address) keeps its S5 rule unchanged.

**MEDIUM-1 closed - M3 "a redirect from the old address".** Before inserting, if M1/M2 found nothing, live rows of the same
source that are NOT on tonight's listing, have the same `start_date` and a readable http(s) address are checked once each
(`http_fetch.final_url`: one HEAD, redirects followed, the scraper's normal `DEFAULT_HEADERS` agent, `robots_gate.allowed` +
Crawl-delay pacing; None on 4xx/5xx, transport failure, robots refusal or safe-fetch mode). A row whose stored address ends on
the new row's address is folded (rule `old_address_redirects`), subject to S2-S7 and the conflict rules above except title
equality and the generic-title rule (the redirect, not the title, is the evidence). Level 2: at most `DEDUPE_REDIRECT_CAP` =
25 requests per source per run, cached per row on the run (`_ContractRun.redirect_cache`); the cap is logged once.
`merge_duplicate_events.py`'s step-5 message now says the guard folds the address on the next read ONLY if the old address
redirects there (M3) or title + date still match (M2) and no conflict rule refuses - otherwise a new row is inserted.

Tests: `medconf-scraper/test_ev_fx1.py` HIGH-1 / MEDIUM-1 sections (16 + 9 tests; red on 5a9bcba except the 4 positive / stored-
ambiguity guards, green now). Dry run `DATA_CONTRACT_SOURCES=all tools/merge_duplicate_events.py --group all`: exit 0, 11 pairs,
11 checks OK, nothing written (same as the reviewer's run). Not changed (LOW-B, note only): the website has no route from a
merged-away id to its survivor.

## Owner night 2026-12-14 (NT-1): redirect rule only; title + date listed, never merged

Owner: "keep ONLY the redirect rule ... Remove the title + start-date fold entirely ... list same-source same-title same-date
live groups in the nightly report as possible duplicates - never merge them automatically." Standing rule: act automatically
only on unambiguous evidence. Done in `medconf-scraper/scraper.py` (EV-D7 / NT-1 comment block above `DEDUPE_REDIRECT_CAP`,
`_dedupe_twin`):

- **M3 is the only fold.** A live row of the same source, off tonight's listing, same `start_date` (kept only as the probe
  filter), whose stored `source_url` answers a redirect to the new row's address -> that row is updated (its `source_url`
  moves; every field still through the data contract). The `_fold_conflict` refusals no longer apply to it: format / time /
  place differences are field updates the contract judges, not grounds to insert a copy. Kept: same source + OR-FW10, exactly
  one candidate, both addresses listed, already folded tonight, course hubs / sessions (the new read's sessions are now
  checked before any request), fresh re-read (S6), failed read never folds (S7), cap 25 requests per source per run.
- **M2 (title + start date) removed** with its helpers and state: `_generic_title`, `DEDUPE_GENERIC_WORDS`,
  `DEDUPE_STOP_WORDS`, `_fold_conflict`, `_fmt_key`, `_ContractRun.shell_title_dates`, reason `ambiguous_new`.
- **M1 ("the page this read landed on is a stored address") removed too** - it is not the owner's named rule (the redirect
  there runs from the NEW listing link to the stored address, and it also matched on title OR date alone). With
  `_place_conflict` / `_place_key` gone, that case now inserts a row and shows up in the possible-duplicates list if the
  title and date match. `database.dedupe_title_key` stays (merge tool + report).
- **Possible duplicates (Level 2 format):** `medconf-scraper/coverage_report.py` adds the section "Possible duplicates (owner
  review - never merged automatically)": one count line ("N group(s) across M source(s)") and a table `source | start date |
  ids | title` (up to 200 groups; the JSON report has all), live rows grouped by source_id + title key (`title_key`, an
  equivalence-tested copy of `database.dedupe_title_key` - the CI job installs only supabase + dotenv) + start_date. It never
  adds to `problems` (never red); a read failure only drops the section; it is kept out of the baseline.
- Local read-only run (2026-12-14 ~20:08 UTC, output in the scratchpad only, no `--update-baseline`): exit 0,
  **30 groups across 13 sources** (52: 14, 32: 3, 53: 3, and one each for 9, 25, 30, 38, 80, 88, 93, 116, 126, 159);
  RCPCH 31: none (the 11 merged pairs are gone). The brief expected ~32 / 14.
- Tests: `test_dedupe_guard.py` (M1/M2 positives flipped to "inserted, not folded"; new
  `test_same_title_and_date_without_a_redirect_is_two_rows`; the place-conflict negatives became "a redirect folds even when
  place / format differ"; every test fakes the redirect check), `test_ev_fx1.py` (M2 section replaced by NT-1 tests; M3
  conflict test flipped), `test_nt1_possible_duplicates.py` (grouping, rendering, never red, title-key equivalence). Nothing
  written to the database; no `--apply`; no live scrape.
