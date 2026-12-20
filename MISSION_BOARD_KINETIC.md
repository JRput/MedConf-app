# MISSION BOARD — MediCon kinetic redesign build

## Brief
WHAT: build the approved kinetic plan (`UX_ROADMAP/KINETIC_PLAN.md`) in full on branch `redesign/kinetic`, run locally against the live database (public website keys only) for the owner's review.
FOR WHOM: the owner (review), then clinicians using MediCon.
CONSTRAINTS: front end only; no effect on scrape collection, data, gate or flows; same look + colour option C-B; design skills mandatory; no push/deploy until the owner reviews. Rules: `UX_ROADMAP/KINETIC_BUILD_RULES.md`.

## Success criteria — Definition of Done
- Every row of KINETIC_PLAN §4–§5 implemented or explicitly deferred with a reason.
- tsc 0 errors, vitest green, lint 0 errors, `next build` succeeds; site runs locally (`next start`) and every page loads signed out and signed in.
- Blind Opus design review PASS / PASS_WITH_NOTES per wave.
- Owner reviews on localhost.

## Baseline (2026-12-20)
Branch `redesign/kinetic` from `feea51e` (planning commit on top of main `836b71f`). `git status` clean. tsc 0; vitest 107 files / 1,657 tests pass; lint 0 errors, 1 warning.

## Plan (waves; ≤ 2 writers at once, disjoint write sets)
| Ticket | Scope | Tier | Wave | Status | Evidence |
|---|---|---|---|---|---|
| T1 | Foundation: C-B tokens, motion tokens, press feedback, reveal, AnimatedNumber, smooth-scroll provider, Logo "MC"/MediCon + icons, EmptyState, remove ink accent switch | sonnet | 1 | pending | |
| T2 | Header + pop-out menu (desktop dropdown, phone sheet, keyboard) | sonnet | 2 | pending | |
| T3 | Homepage (public restructure: thread, bands, marquee, count-up) + signed-in personal home at "/" | sonnet | 2 | pending | |
| T4 | Directory: one event row/card, tabs indicator, filter feedback, save + Undo | sonnet | 3 | pending | |
| T5 | Event page: key-dates timeline + add-all .ics, section rail, fee table collapse, sticky sidebar, teaser polish | sonnet | 3 | pending | |
| T6 | Remaining pages: dashboard, saved, calendar, CPD, settings, notifications, submit, onboarding/auth, societies, landing pages, empty states | sonnet | 4 | pending | |
| R1–R4 | Blind design review per wave | opus | after each wave | pending | |

## Cost
All on the plan pot (P1); no paid services. New npm deps (MIT, owner-approved in the plan): `motion`, `lenis`, `@number-flow/react`.

## Risks
- Live database: website keys only (anon/public); RLS blocks writes to scraped tables. Owner's own test-account clicks may create saves/CPD rows for that account only.
- Auth-state transitions must be checked on `next build && next start`, not `next dev` (prefetch lesson).

## Lessons Captured
