# Adversarial Review — UX Brief B + extras (71bab18..4e8d4e5; migrations 20261205000000–000002 applied) (2026-12-04)
Independence achieved: fresh-agent only — blind verifier + skeptic lens (opus, ux-b-V1) and security lens (hq-security-reviewer, opus); cross-vendor Astra unavailable (no Astra plan for this task).
Archetype(s): state mutator (save/unsave triggers, resync, backfill, repair/retag tools, migrations) + security gate (SECURITY DEFINER functions, grants, RLS) + parser (FOM/MDU verified-empty, location normaliser, non-clinical rule) + any-archetype (regression tests, parallel-path agreement).

## 🔴 CRITICAL
- none
## 🟠 HIGH
- Switched-off automatic reminder revived by re-save or a backfill re-run (`ReminderPanel.tsx` switch-off kept `source='auto'`; `auto_reminders_for_save` re-schedules cancelled auto rows) — FIXED `4e8d4e5`: switch-off writes `source='manual'`; backfill skips any (user, event) with a reminder row. Re-check PASS.
## 🟡 MEDIUM
- Manual course-session reminder rewritten to the next session — FIXED (pick kept while its session exists). Re-check PASS (reproduced case).
- Manual reminders re-checked only when due (brief §2) — FIXED (daily re-schedule). Re-check PASS.
- `reminder_target` `>` vs `>=` elsewhere → day-before reminders cancelled by the next resync — FIXED by migration 20261205000002 (APPLIED, dry run passed). Re-check PASS live.
- MDU verified-empty fails open when the API drops `dates` — FIXED (missing key = unparsed). Re-check PASS.
## 🟢 LOW
- Fixed: date-changed text duplicated; GBP default on a missing currency; empty start body (venue fallback); `_fetch_in` 1000-row cap; resync failure green (now an error; purge `if: always()`); silent `source` fallback (logged); raw Supabase text in the panel (mapped); 23505 on a different-target cancelled row (unique-key matcher); "Molecular Tumour Board Meeting" non-clinical (v4 exclusion); privacy.md wording.
- Open (follow-ups): when a picked session disappears, the manual reminder moves to the nearest future session even if earlier than the pick (prefer first session ≥ stored date); a silently re-scheduled manual reminder later fires without the "date changed" note (Level 2, accepted); firing-day test for the session-pick case; authenticated users can UPDATE `source` on their own rows (own data only); supabase-py default timeouts (pre-existing); useSaved errors not reverted (pre-existing).
## ✅ What's solid (verified)
- Five SECURITY DEFINER functions with fixed search_path; EXECUTE service_role only (checks on production); triggers scoped by saved_conferences RLS — nobody can save, and so create reminders, for another user; the save trigger never fails a save; unsave cancels auto rows only; sent rows never modified; resync never moves manual or cancelled rows.
- Grants after DROP/CREATE of facets/relevance correct; anon nothing new; rollback restores prior definitions.
- Acceptance B1–B9 asserted in a rolled-back dry run against production and re-checked live (B7 facet 4 == SQL 4).
- Extras held against adversarial inputs: label+marker online venues with Teams Valley protection; TBC placeholder (Tbilisi/TBC Bank Arena negatives); non-clinical v3/v4; Medical Education re-tag (leadership titles kept); FOM fail-closed template check.
- Regression tests fail on the old code (X1 'Location Online', ReminderPanel lint, FB-py's 18 new tests).
## Contract coverage
- [x] gate fails closed / least privilege / not bypassable from the client   [x] mutators idempotent, single-statement upserts, CAS tools, dry-run defaults   [x] no PII in logs   [x] Python ⇄ SQL non-clinical (equivalence test parses 0002)   [x] target-date rule agrees across SQL / Python / view / TS (`>=`)   [ ] shared table-driven fixture across the three target-rule implementations — follow-up   [ ] explicit timeouts on supabase-py jobs — pre-existing
## Loose ends / not interrogated: live pg_policies were queried for user_reminders only; signed-in UI not exercised in a browser (owner driver from Brief A covers the screens); trigger WARNINGs land in the DB log only.
Verdict covers: Brief B §1–§4 (B1, B2, B3 + fix wave FB-sql/FB-py/FB-web) and extras X1–X5 + the description clean-up.
Proof-check: PASSED (0 CRITICAL / 0 HIGH open).
