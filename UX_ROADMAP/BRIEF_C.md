# Brief C — Email: build now, test mode until a domain exists

Goal: users who opt in get a weekly digest and their reminders by email, so the product reaches them without logging in (finding 1; PRD §4.4; owner decisions 3 and 9). Everything is built and tested now; real users receive nothing until the owner switches to live on a verified domain.

Read first: `UX_ROADMAP/README.md`. Depends on Brief B (reminder rows are the source for reminder emails). Also read `legal/CLAUDE_CODE_BRIEF.md` (email + Gmail notes, future-features checklist).

## Current state (checked)
- No email is sent anywhere except Supabase Auth mail (Gmail SMTP `hellomedicon@gmail.com`, `scripts/supabase_auth_setup.py`).
- `notification_preferences` columns: `email_new_conferences`, `email_abstract_deadlines`, `email_price_changes`, `email_frequency`. **`email_new_conferences` is actually the IN-APP specialty-alert switch** (Settings `SpecialtyAlertToggle`, `fire_specialty_alerts.py`). Do not repurpose it; add new columns.
- Settings → Notifications says "Email digests are coming soon" (`app/settings/page.tsx`).
- Jobs run as Python in GitHub Actions (`fire_reminders.py`, `fire_specialty_alerts.py` pattern).

## §1 Switches (single source of truth)
GitHub Actions **variables** (not secrets): `EMAIL_MODE` = `off` | `test` | `live` (default `off`); `EMAIL_FROM` — in test mode the owner sets it to an address on the owner's ALREADY-VERIFIED Resend domain `mediguide.co.uk` (e.g. `MedConf test <medconf-test@mediguide.co.uk>`; owner decision 2026-12-04, testers only), and to the MedConf domain at go-live; `EMAIL_DAILY_CAP` (default `100`, the Resend free-plan daily limit, shared with Mediguide's own sending on the same account).
GitHub Actions **secrets** (owner adds; never in files/logs): `RESEND_API_KEY` (a NEW key named for MedConf, sending access, not the Mediguide key); `EMAIL_TEST_RECIPIENTS` (comma-separated emails of the shared testers, owner included — personal data, so a secret). Resend is the ONLY transport — no Gmail, no admin/tester pages (owner decision 2026-12-04).
Website: `NEXT_PUBLIC_EMAIL_STATUS` = `coming_soon` | `live` in Vercel (default `coming_soon`).
Behaviour:
- `off`: jobs build nothing.
- `test`: build every email, but DELIVER only to MedConf users whose account email is in `EMAIL_TEST_RECIPIENTS`. Listed testers are treated as opted in to both digest and reminders while in test mode (being on the list is their consent to test emails; no website switch needed), built from their real profile and saved events. Every test email: subject prefixed `[TEST]` and a top banner "Test email from MedConf — sent from a Mediguide address while MedConf has no domain of its own". For everyone else write a "would send" line (user id, kind, subject — no email address in logs) to the run summary. A listed address with no MedConf account is reported and skipped.
- `live`: deliver to all opted-in users via Resend from `EMAIL_FROM`. Refuse to start (fail loudly) if `EMAIL_FROM` is `@resend.dev` or on `mediguide.co.uk` (test-only domain — keep these in one constant), or if `EMAIL_TEST_RECIPIENTS` is still set (forces a clean switch).

## §2 Data
- `notification_preferences`: add `email_digest boolean default false`, `email_reminders boolean default false`, `email_token uuid default gen_random_uuid()` (unsubscribe), `digest_last_sent_at timestamptz`.
- `email_outbox` (service-only, RLS on, no client policies): id, user_id, kind (`digest`|`reminder`), payload jsonb, subject, status (`queued`|`sent`|`failed`|`skipped`), mode, provider_message_id, error, created_at, sent_at. Unique (user_id, kind, period_key) for idempotency (period_key = ISO week for digests, reminder id for reminders).
- Retention: delete outbox rows older than 12 months in the existing purge step. Include both in `delete_my_account()`.

## §3 Jobs
1. `medconf-scraper/build_weekly_digest.py` + workflow `send-weekly-digest.yml` (Mondays, off the :00 minute, e.g. 06:23 UTC; `workflow_dispatch` inputs: `dry_run`, `only_user_email`). For each user with `email_digest = true`: new events in their specialty in the last 7 days (exclude non-clinical unless their specialty is leadership), abstract and early-bird deadlines in the next 14 days for saved events + specialty, saved events starting in the next 30 days. Skip a user whose digest would be empty (log it). Enqueue to `email_outbox`.
2. Reminder emails: `fire_reminders.py` keeps creating in-app notifications; when the user has `email_reminders = true` it also enqueues an email.
3. `medconf-scraper/send_email_outbox.py` (runs after both, and daily): sends `queued` rows up to `EMAIL_DAILY_CAP` per UTC day across all kinds (reminders first, then digests oldest-first); the rest wait for the next day. Retries transient failures twice, then `failed`. Respects `EMAIL_MODE` and the owner-only rule from §1.
4. HTML previews: every run uploads the rendered HTML of up to 5 emails per kind (built for real users, addresses removed) as a workflow artifact `email-previews-<run id>` so the owner/reviewer can check layout without sending.

## §4 Templates
HTML + plain-text parts; works in light and dark mail clients; brand from `SITE_NAME`; links to medconf.vercel.app (base URL from one setting so the domain switch is one change). Footer on every email: why you're receiving it, "Manage email settings" link, one-click unsubscribe, contact email. Headers `List-Unsubscribe` (https URL) and `List-Unsubscribe-Post: List-Unsubscribe=One-Click`. No open/click tracking, no tracking pixels. Fees/deadlines may appear (recipients are signed-up users).

## §5 Website
- Settings → Notifications: new "Email" block with two switches, both unticked by default: "Weekly digest (Mondays)" and "Email me my reminders". When `NEXT_PUBLIC_EMAIL_STATUS != live`, non-admin users see them disabled with "Coming soon"; admins (`useIsAdmin`) can switch them on for testing (with a small "Test mode — emails only reach the shared testers" note). Testers on `EMAIL_TEST_RECIPIENTS` do not need these switches — the list itself opts them in during test mode. Fix the "Email digests are coming soon" sentence accordingly.
- Onboarding: optional, unticked "Send me a weekly digest" on the last step — hidden until live.
- `/email/unsubscribe?t=<token>&k=<digest|reminders|all>`: GET shows a confirmation page with a button; POST performs it (also the one-click target). Implemented with a bounded SECURITY DEFINER function `public.email_unsubscribe(p_token uuid, p_kind text)` granted to anon — no service key on Vercel. Works signed out. Add to `robots.ts` disallow.

## §6 Legal
- `privacy.md`: Resend as email processor (what is sent, where it is processed, safeguards), digest/reminder purposes and lawful basis (consent / service the user requested), retention of `email_outbox`, how to unsubscribe. Bump `last_updated`. `cookies.md`: no change expected — confirm.
- Note for the owner: UK e-commerce info (operator legal name + postal address) is still owed on the site (CLAUDE.md §5a) — add to the go-live checklist.

## §7 Go-live checklist (Claude Code writes `UX_ROADMAP/EMAIL_GO_LIVE.md`)
Exact owner steps: buy domain → add to Vercel → add domain in Resend (use a sending subdomain, e.g. `mail.<domain>`) → add the DNS records Resend lists (Vercel DNS) → wait for "verified" → delete the `EMAIL_TEST_RECIPIENTS` secret → set `EMAIL_FROM` (e.g. `MedConf <updates@mail.<domain>>`), `EMAIL_MODE=live`; optionally replace the API key with one restricted to the MedConf domain; check the Resend plan allows the extra domain, Vercel `NEXT_PUBLIC_EMAIL_STATUS=live` → redeploy (a Git push; a plain `vercel redeploy` reused the cached build last time) → send one digest with `only_user_email` → switch Supabase Auth SMTP from Gmail to Resend with `scripts/supabase_auth_setup.py` → replace `hellomedicon@gmail.com` / `medconf.vercel.app` references (CLAUDE.md §5a) → decide Resend plan if opted-in users > ~100 (free plan 100/day).

## Acceptance tests
- C1 `EMAIL_MODE=off`: jobs exit cleanly, nothing queued.
- C2 `test`: each listed tester with a MedConf account receives their own digest (subject `[TEST] …`, banner shown) from the mediguide.co.uk sender; every other opted-in user appears only as a "would send" line; no address in logs.
- C3 `test`: an opted-in user not on `EMAIL_TEST_RECIPIENTS` receives nothing; a listed address with no MedConf account is reported and skipped.
- C4 `live` refuses to run with a `@resend.dev` or `mediguide.co.uk` sender, or while `EMAIL_TEST_RECIPIENTS` is set.
- C5 Idempotency: running the digest twice in a week queues once.
- C6 Daily cap: with cap = 3 and 5 queued, 3 send today, 2 tomorrow; reminders before digests.
- C7 Empty digest is skipped.
- C8 Unsubscribe link works signed out (GET confirm + POST), flips only the chosen kind, is idempotent, and a bad token shows a neutral message.
- C9 Settings switches: unticked by default; disabled "Coming soon" for non-admins until live; admin can toggle.
- C10 HTML previews artifact present on a test run; plain-text part present; renders in light/dark (screenshots of the preview HTML).
- C11 `privacy.md` updated; `delete_my_account()` removes outbox rows and the new preference columns go with the row.
- C12 Unit tests for digest selection (specialty expansion via `specialty_taxonomy.py`, non-clinical exclusion, saved-event deadlines).
- C13 `EMAIL_GO_LIVE.md` written.

## Owner actions while this runs
You already have a Resend account with `mediguide.co.uk` verified. Create a NEW API key named "MedConf" (sending access, domain unrestricted) and add it as the `RESEND_API_KEY` secret. Add the variable `EMAIL_FROM` = `MedConf test <medconf-test@mediguide.co.uk>` and the secret `EMAIL_TEST_RECIPIENTS` = your email plus each shared tester's email (each tester has a MedConf account and knows these are test emails).
