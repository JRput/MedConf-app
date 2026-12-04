# UX roadmap — user-flow and feature briefs for Claude Code

Written 2026-12-04 from a code + database + live-site review (signed in, production `medconf.vercel.app`) and the owner's decisions the same day. Every "current state" statement in the briefs was checked against the code on main `81b6827`; re-check anything that has changed since.

## How to run a brief
Paste into Claude Code, one brief at a time:

```
Read UX_ROADMAP/README.md and UX_ROADMAP/BRIEF_<X>.md and run brief <X> as an HQ mission. The owner has approved it.
```

Run as a normal HQ mission (CLAUDE.md §6): load COMMANDER / LESSONS / registry, open a board `MISSION_BOARD_UX_<X>.md`, workers/reviewer as usual. Do NOT start the next brief in the same mission.

## Order and dependencies
| Brief | Title | Depends on | Owner set-up needed before/while running |
|---|---|---|---|
| A | Quick fixes and data hygiene | — | none |
| B | Reminders that set themselves | A (notification changes) | none |
| C | Email — built now, test mode until a domain exists | B | new MedConf Resend API key (`RESEND_API_KEY`), `EMAIL_FROM` variable on mediguide.co.uk, `EMAIL_TEST_RECIPIENTS` secret |
| D | CPD log and subscribable calendar | — (can run in parallel with C) | none |
| E | Personalisation and growth | A, C | Google OAuth client + LinkedIn OIDC app (owner creates; guide produced by the brief) |

**Future plan, on hold until a domain is bought:** `UX_ROADMAP/DOMAIN_SWITCH.md` — moves email off the temporary Mediguide sender and tester list, switches the site address, contact email and Supabase auth emails.

Out of scope for this roadmap (PRD phases 3–4): organiser claim / self-service listings, sponsored listings, ads, affiliates (all need solicitor review first).

## Owner decisions (2026-12-04) — binding for every brief
1. Non-clinical events (leadership/management and social/membership events) are hidden by default under a "Non-clinical" category the user can switch on.
2. Saving an event sets reminders automatically: abstract deadline 7 days before, early-bird end 7 days before, event start 3 days before. Each can be switched off.
3. Weekly digest email = weekly update on new events in the user's specialty + upcoming deadlines + upcoming saved events. Opt-in, unticked by default, one-click unsubscribe.
4. CPD log: points fill automatically when the event clearly lists CPD points; otherwise the user is prompted to enter them. The log is also the record of conferences attended. Users can add events not listed on MedConf. Reflection box on every entry. Export as PDF and CSV.
5. Social sign-in: Google and LinkedIn (OAuth via Supabase). No Apple.
6. Public specialty and society pages: signed-out visitors see event names, dates, place and society; fees, CPD points and deadlines stay locked (same rule as event teaser pages).
7. Name is required at onboarding.
8. "For you" is a separate tab in the directory; "All" stays the default.
9. Email: no domain yet. Build everything now behind `EMAIL_MODE` (off/test/live) and `EMAIL_FROM`; test mode sends via Resend from the owner's already-verified `mediguide.co.uk` domain to a list of shared testers (`EMAIL_TEST_RECIPIENTS` secret), marked `[TEST]`; everyone else is logged as "would send". Real users only after MedConf's own domain is verified. Resend is the only transport — no Gmail, no tester pages. Real users receive nothing until the owner switches to live on a verified domain.

## Standing checklist — applies to EVERY brief (copy into the board and tick each line)
- [ ] **Legal moves with the code** (CLAUDE.md §5a): any new personal data, supplier/processor, cookie, localStorage key or third-party script → update `medconf-website/legal/privacy.md` and/or `cookies.md` in the same change and bump `last_updated`. Check `legal/CLAUDE_CODE_BRIEF.md` §4 (future-features checklist) for the feature you touch.
- [ ] **Database:** every schema change is a migration under `supabase/migrations/` (with a rollback file and a dry run, as the Oct/Nov migrations do), applied with `medconf-scraper/apply_migration.py`, AND reflected in `supabase_schema.sql` (hand-maintained source of truth). Never `supabase db reset` against prod.
- [ ] **Access:** RLS on every new table; user data owner-only via `auth.uid()`; anon gets nothing except through bounded SECURITY DEFINER functions (pattern: `home_preview`, `event_preview`, `sitemap_events`). No service-role key in the website or Vercel env — the website runs with the two public Supabase vars only.
- [ ] **Account deletion:** any new per-user table is removed by `public.delete_my_account()` (migration `20261101000000_account_deletion.sql`) — extend it and its checks.
- [ ] **Gate:** new routes classified in `src/lib/auth/gate.ts` (`isGatedPath` / `isProfileGatedPath`) with tests; `robots.ts` disallow list kept right.
- [ ] **Auth-state changes** tested against `next build && next start`, not `next dev` (prefetch lesson, CLAUDE.md).
- [ ] **Analytics:** nothing personal (user id, email, name, search text `?q=`) reaches GA; new custom events go through `sanitizeUrl()`.
- [ ] **UI quality:** light and dark theme; 390 px phone width and desktop; keyboard focus visible; empty, loading and error states written; copy in plain UK English.
- [ ] **Tests:** website `npm test` (vitest) + `npx tsc --noEmit` + `npm run lint`; scraper `./.venv/bin/python -m pytest -q --ignore=test_api.py` (includes `test_fixture_secrets.py` — never commit third-party keys in fixtures).
- [ ] **Workflows:** new crons off the :00 minute; scrape/remediator matrices untouched unless the brief says so (if touched, keep both identical).
- [ ] **Secrets:** only in GitHub Actions secrets / Supabase dashboard / macOS Keychain — never in files, logs or commit messages.
- [ ] **Screenshots:** for every changed screen, save desktop + 390 px screenshots (light and dark) under `reports/ux/<brief>/` from a production build, and list them in the report.
- [ ] **Docs:** update `CLAUDE.md` (production-state paragraph + relevant section) and close the board.

## Report back (every brief)
Commit range on main; migrations applied (names); each acceptance test with PASS/FAIL and evidence; screenshots folder; workflow run ids; anything deferred or decided differently, with the reason; anything the owner must do next.

## Traceability — every review finding → where it is handled
| # | Finding (2026-12-04 review) | Brief / section |
|---|---|---|
| 1 | No emails reach users; email toggles stored but unused | C |
| 2 | No CPD log / attendance tracking (PRD §3.1, §4.5) | D §1 |
| 3 | Reminders are manual; early-bird dates only visible inside the fee table | B |
| 4 | Directory ignores the profile; onboarding has no name/location | A §3 (name), E §1 (For you, home region) |
| 5 | Calendar export is a one-off .ics download | D §2 |
| 6 | Sign-up friction (email/password only) and no public landing pages | E §4, E §5 |
| 7 | Prices not tailored to the user's grade | E §2 |
| 8 | 994 of 1,892 events have no region — 631 online, 265 city known but unmapped, 98 no city; city field holds venues/addresses; 103 inconsistent region values; 64 extractors each with their own region table | A §4 (full location repair + UK/International/Online switch) |
| 9 | Alerts only for one specialty; no society follow / saved search | E §3 |
| 10 | Price bands stop at "Under £300" and ignore currency | A §5 |
| 11 | Sort lacks relevance / deadline soonest | A §6 |
| 12 | Stale notifications about deleted junk rows (e.g. "50 new Oncology conferences: Events Search and Views Navigation…") | A §1 |
| 13 | Non-clinical (Advance HE leadership, RCGP social events) dominate the homepage and directory | A §2 |
| 14 | Generic marketing descriptions (e.g. ESMO Asia 2026) | A §7 |
| 15 | "Welcome back, Dr" — no name collected | A §3 |
| 16 | Society count 148 (homepage) vs 156 (directory header) | A §8 |
| 17 | Mobile layout not verified | A §9 + standing checklist |
| — | Bell badge "99+" | Dropped: verified not a bug — badge caps at "9+" (`NotificationBell.tsx`) |

## Parked for later (owner, 2026-12-04, after Brief A)
- Signed-in phone-view review (dashboard, saved, settings, onboarding at 390 px) — run `reports/ux/A/capture_signed_in.py` when ready.
- 139 live events under specialty "Other" — review whether they should be sorted into specialties.
- Deferred from A: VerifyPanel "Resend" button 36 px on phones; event-teaser "Back to home" tap target.
