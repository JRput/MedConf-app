# Adversarial Review — UX Brief C email + extra ticket (ad83a30..3d6bf1b; migration 20261205000003 applied) (2026-12-05)
Independence achieved: fresh-agent only — blind verifier + skeptic (opus, ux-c-V1) and security lens (hq-security-reviewer, opus) + the automated commit security review; cross-vendor Astra unavailable (no Astra plan).
Archetype(s): auth/secret handler (unsubscribe capability token, RESEND key, tester list), outbound call (Resend), state mutator (outbox, migration), parser (unsubscribe route), security gate (EMAIL_MODE off/test/live), any-archetype.
Blast radius: two workflows on a PUBLIC repository (logs + artifacts world-readable to signed-in GitHub users), fire_reminders.py nightly path, website Settings/unsubscribe/event page, privacy policy.

## 🔴 CRITICAL — none
## 🟠 HIGH
- Dispatch input `only_user_email` in a step `env:` → address printed in a public Actions log — FIXED `3d6bf1b` (UUID input `only_user_id`, validated, never echoed). Re-check PASS. Residual LOW: a mistakenly pasted address would still show in the step header (input description + GO_LIVE warn).
## 🟡 MEDIUM
- Sender filtered `notification_preferences` by `user_id` (key is `id`) → first real send would fail; fixtures shared the error — FIXED + regression test.
- Email previews from real users uploaded as public artifacts; would-send lines tied user ids to subjects/saved-event titles — FIXED: synthetic sample profile only, 3-day retention, 8-char ids, no subjects/titles in logs.
- Tester-lookup failure crashed the whole reminder run incl. in-app — FIXED (email disabled for the run, in-app continues).
## 🟢 LOW
- Fixed: fire-reminders.yml permissions/timeout; `email-send` concurrency group; stale reminder emails skipped (> 2 days); skipped rows don't consume the cap; test banner explains testers keep receiving; GO_LIVE step 4 and privacy.md 'your name' corrected.
- Open (follow-ups): mask a mistakenly pasted address via `::add-mask::`; a manual reminder re-armed after firing gets no second email (outbox key = reminder id); `fire_reminders.py:333` prints schema-probe exception text (schema only); browser network check that GA never sends the raw unsubscribe URL (code sanitises `t`/`k`).
## ✅ Solid (verified)
- Mode safety double lock: test-mode delivery re-resolves testers from the CURRENT secret at send time + per-row mode check → a non-tester row can never be delivered; off mode builds/sends nothing; live refuses resend.dev / mediguide.co.uk (incl. subdomains) and refuses while the tester list exists; no address ever stored.
- Unsubscribe: GET never acts; form POST 303; RFC 8058 one-click 200; anon key only; bounded SECURITY DEFINER function (pg_temp last), only the chosen switch flips, idempotent; neutral invalid page; GA `sanitizeUrl` drops `t`/`k`; Referrer-Policy strict-origin-when-cross-origin.
- Outbox RLS on, zero policies, service role only; account deletion removes outbox rows; 12-month purge covers it; idempotency backed by the real unique constraint + Resend Idempotency-Key; templates escape every scraped string, no tracking.
- Extra ticket: unsaved event hides auto-cancelled rows and shows the save prompt immediately (window event after save/unsave, re-fetch).
## Contract coverage
[x] fail closed (mode gate) [x] secrets never logged [x] personal data not in logs/artifacts (after FV1) [x] least privilege [x] outbound timeout [x] idempotent mutators [x] regression tests fail on the old code (24) [ ] add-mask residual — LOW
Verdict covers: Brief C §1–§7 (C-sql, C-build, C-send, C-web, FV1) + the extra ticket. Proof-check: PASSED (0 CRITICAL / 0 HIGH open).
