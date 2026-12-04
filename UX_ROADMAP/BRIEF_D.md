# Brief D — CPD log (attendance record) and a subscribable calendar

Goal: give UK clinicians a reason to come back after the event — a personal CPD log that doubles as the record of conferences attended, exportable for appraisal (finding 2; PRD §3.1 "CPD tracking burden", §4.5; owner decision 4) — and make saved events appear in the user's own calendar automatically (finding 5).

Read first: `UX_ROADMAP/README.md`. Independent of B/C (can run in parallel with C).

## Current state (checked)
- `saved_conferences` = (id, user_id, conference_id, saved_at) — no attended status, no notes. Nothing anywhere records attendance or totals CPD.
- `conferences.cpd_accredited BOOLEAN`, `conferences.cpd_points INTEGER` (whole numbers only). Live facets 2026-12-04: 575 of 1,892 events `cpd_accredited = true`; fewer carry a points value — so the "please enter points" path will be common.
- Calendar: `lib/ics.ts` `generateIcs()` (event page "Export .ics") and `generateIcsFeed()` ("Export all (.ics)" on `/calendar`) create one-off downloads. No live feed URL.

## §1 CPD log
### Data
Table `cpd_entries` (RLS owner-only for select/insert/update/delete; included in `delete_my_account()`):
`id`, `user_id`, `conference_id` (nullable FK → conferences, ON DELETE SET NULL), snapshot fields so the record survives archive/deletion: `title`, `organiser`, `start_date`, `end_date`, `location`, `format` (in_person/online/hybrid), `event_type` (conference/course/workshop/webinar/other); `cpd_points numeric(5,1)` (allow halves — users' certificates often say 1.5), `points_source` (`event` | `user`), `points_status` (`confirmed` | `needs_input`), `cpd_category` (optional: clinical / non-clinical / personal — keep simple), `reflection text` (≤ 10,000 chars), `certificate_note text` (optional, e.g. certificate number), `created_at`, `updated_at`. UNIQUE (user_id, conference_id) where conference_id is not null.
### Logging an event as attended
- Event page (signed in), once `start_date` ≤ today: "I attended — add to CPD log". Before the event: not shown.
- `/saved`: past saved events show "Did you attend?" with Add / Dismiss (dismiss remembered per event).
- Dashboard: card "Log your CPD" listing saved events that ended in the last 60 days and are not logged/dismissed.
- On add: snapshot fields copied; if the event has `cpd_points` > 0 → prefilled, `points_source = event`, `points_status = confirmed` (user can still edit → becomes `user`); otherwise `points_status = needs_input` and the entry shows "Add your CPD points — check your certificate" until filled.
### Events not on MedConf
"Add an event" form on the CPD page: title (required), organiser, dates (required start), location/online, type, points, reflection. Same table, `conference_id` null.
### Reflection
Each entry has a reflection box with three optional prompts shown as placeholder guidance (What did you learn? How will it change your practice? Any further learning needed?) — one free-text field stored as `reflection`. Autosave with a visible "Saved" state.
### CPD page `/cpd` (gated, profile-gated like `/saved`)
- Year selector with two modes: calendar year, and appraisal year starting on a user-chosen month (default April; stored in `user_profiles.cpd_year_start_month`, smallint 1–12).
- Totals: points this year, number of events, entries needing points; breakdown by specialty (from the linked event, or "Other" for manual) and by type.
- List grouped by month; each entry editable/deletable (confirm delete).
- Nav: add "CPD log" to the Navbar (signed-in) and the footer.
### Export
- CSV: one row per entry, all fields incl. reflection (UTF-8 with BOM so Excel opens it cleanly).
- PDF: generated in the browser (no server, no new processor): header with the user's name and the period, totals, a table of entries; a checkbox "Include reflections" (default on). Pick one small, maintained library; justify the choice on the board; check bundle size impact on `/cpd` only (lazy-load).
- Both exports respect the selected year/period.

## §2 Subscribable calendar feed
- Per-user secret: `calendar_feed_tokens` (user_id PK, token uuid, created_at, last_used_at) — RLS owner-only; created on first request.
- Feed: `GET /api/calendar/<token>.ics` → bounded SECURITY DEFINER function `public.calendar_feed_events(p_token uuid)` (EXECUTE to anon; returns only that token owner's saved, non-archived events + their abstract deadlines + early-bird end dates if Brief B has landed; max 500 rows; updates `last_used_at`). Build the body with `generateIcsFeed()` so UIDs match the one-off exports (no duplicates if a user imported before). `Content-Type: text/calendar; charset=utf-8`, `Cache-Control: private, max-age=3600`. Unknown token → 404, no detail.
- `/calendar`: "Subscribe" panel — copy-link button, `webcal://` link, short how-to for Google Calendar, Outlook and Apple Calendar (Google refreshes slowly — say "updates can take up to a day in Google Calendar"), and "Reset link" (new token; old one stops working, with a confirm).
- Keep "Export all (.ics)" as is.
- `robots.ts`: `/api` already disallowed — confirm.

## §3 Legal
`privacy.md`: CPD entries and reflections (personal data the user enters; owner-only; deleted with the account; exports are generated on the user's device), calendar feed links (a secret link — anyone with it can see the user's saved events; how to reset). Bump `last_updated`.

## Acceptance tests
- D1 Past event with `cpd_points = 6` → "I attended" creates an entry with 6, source `event`, `confirmed`.
- D2 Past event without points → entry `needs_input`, flagged on `/cpd` and counted in "needing points".
- D3 Future event → no "I attended" button.
- D4 Manual entry for a non-MedConf event saves and counts in totals.
- D5 Appraisal year starting April groups a 2 March 2027 entry into 2026/27.
- D6 Reflection autosaves; survives reload.
- D7 CSV opens in Excel with correct characters; PDF downloads with totals and (toggle) reflections; both respect the period.
- D8 RLS: another user cannot read or write my entries (test with two sessions).
- D9 `delete_my_account()` removes `cpd_entries` and the feed token.
- D10 Feed URL returns valid iCalendar (validate with a parser in tests) containing my saved events only; reset invalidates the old URL; unknown token 404.
- D11 Archived/deleted event keeps its CPD entry (snapshot fields) with the link removed.
- D12 Screenshots of `/cpd` (empty, with entries, needs-points state), add-entry form, subscribe panel — desktop + 390 px, light + dark.

## Out of scope
Certificate file uploads (would need storage + a new privacy section — later). Sharing a CPD log with an appraiser by link (later).
