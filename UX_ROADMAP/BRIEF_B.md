# Brief B — Reminders that set themselves

Goal: saving an event is enough — the user is reminded before the abstract deadline, before the early-bird price ends and before the event starts, without setting anything by hand (PRD §4.4–4.5, owner decision 2). Early-bird deadlines become visible outside the fee table.

Read first: `UX_ROADMAP/README.md`. Depends on Brief A (notification display changes).

## Current state (checked on main `81b6827`)
- `user_reminders` (supabase_schema.sql ~line 245): `reminder_type` CHECK in (`abstract_deadline`, `conference_start`, `registration_deadline`), `lead_time_days`, `target_date`, `scheduled_for`, `status` (`scheduled`/`sent`/`cancelled`), UNIQUE (user_id, conference_id, reminder_type, lead_time_days).
- Reminders are created only by hand in `components/conferences/ReminderPanel.tsx`, which offers abstract deadline and conference/course-session start; `registration_deadline` exists in the schema and `lib/types.ts` but the panel never offers it.
- `medconf-scraper/fire_reminders.py` (workflow `fire-reminders.yml`, daily) turns due rows (`scheduled_for <= today`, `status='scheduled'`) into in-app notifications and cancels reminders on archived events.
- Early-bird deadlines live in `pricing_tiers.early_bird_deadline` (+ `is_early_bird`) and are shown only in the Notes column of `PricingTable.tsx`.
- Saving = insert into `saved_conferences` (`hooks/useSaved.ts`, `useSavedConferences.ts`); nothing else happens.

## §1 Auto-reminders on save
1. Preferences: add to `notification_preferences` three booleans, default TRUE: `auto_remind_abstract`, `auto_remind_early_bird`, `auto_remind_start`. Settings → Notifications gets three toggles with the lead times in the label ("7 days before an abstract deadline", "7 days before early-bird prices end", "3 days before the event starts").
2. On save (database trigger on `saved_conferences` INSERT, SECURITY DEFINER, so every client path gets it), create `scheduled` reminders the user's preferences allow:
   - `abstract_deadline`, lead 7, when `abstract_deadline` is in the future and the call is open;
   - `registration_deadline` (= early-bird end), lead 7, target = earliest FUTURE `early_bird_deadline` among the event's tiers;
   - `conference_start`, lead 3, target = `start_date` (courses with sessions: the next future session).
   Mark them `source = 'auto'` (new column, default `'manual'` for existing rows) so they can be told apart.
3. If `target_date - lead` is already past but the target is still in the future, schedule for the next run (fire once, "ends in N days"); if the target is past, create nothing.
4. On unsave (DELETE), cancel that user's `auto` reminders for the event; keep manual ones only if the user confirms in the UI (simple: cancel auto, leave manual, and say so in the toast).
5. Backfill: one-off script, dry-run default, creating auto reminders for existing saves (respecting defaults) — report counts per type before `--apply`.

## §2 Keep reminders right when dates change
Scraped dates move (editions published, early-bird extended). Daily, before firing, `fire_reminders.py` re-reads the current target for each `scheduled` `auto` reminder and updates `target_date`/`scheduled_for` (or cancels if the date disappeared or the call closed). Manual reminders keep the user's chosen target unless the event's date for that type changed — then update and note it in the notification text ("date changed to …").

## §3 Reminder panel and notifications
- `ReminderPanel.tsx`: show auto reminders ("Set automatically — change in Settings") with a per-event switch-off; add `registration_deadline` ("Early-bird price ends") as a manual option when the event has an early-bird date.
- Notification copy: "Early-bird price for <event> ends in 7 days (<date>) — <cheapest early-bird tier, currency>" ; "Abstract deadline for <event> in 7 days"; "<event> starts in 3 days — <city/online>". Links go to the event page.

## §4 "Closing soon" — early-bird visible outside the fee table
- `directory_events` exposes `next_early_bird_deadline` (earliest future early-bird date).
- Directory quick-filter chip "Early bird ending soon" (next 14 days) next to the existing chips in `QuickFilterChips.tsx`; event rows show a small "Early bird ends 12 Dec" label when within 30 days.
- Dashboard: section "Early-bird prices ending soon" (saved events first, then the user's specialty), max 5.
- Signed-out pages: no change (fees and deadlines stay locked).

## Acceptance tests
- B1 Saving an event with an open abstract deadline 20 days away creates one `auto` `abstract_deadline` reminder scheduled 13 days from today.
- B2 Saving an event whose earliest future early-bird date is 5 days away creates a `registration_deadline` reminder scheduled for the next run.
- B3 Saving with all three preferences off creates nothing; turning one back on affects only future saves (say so in the UI).
- B4 Unsave cancels auto reminders; manual ones stay.
- B5 A changed `abstract_deadline` moves the scheduled reminder on the next daily run (test with a fixture row).
- B6 `fire_reminders.py` produces the three notification texts; archived events still cancel.
- B7 "Early bird ending soon" chip count matches a SQL check; dashboard section renders, including its empty state.
- B8 Backfill dry-run report recorded, then applied; counts on the board.
- B9 Existing manual reminders untouched (`source='manual'`).

## Out of scope
Email delivery of reminders (Brief C adds email on top of these same rows). No change to the scrape/remediator matrices.
