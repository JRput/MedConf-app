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
| T1 | Foundation: C-B tokens, motion tokens, press feedback, reveal, AnimatedNumber, smooth-scroll provider, Logo "MC"/MediCon + icons, EmptyState, remove ink accent switch | sonnet | 1 | DONE_WITH_CONCERNS → committed `e0fd445`; foreman verify: tsc 0, vitest 109/1,670, lint 0 err, build OK, write set clean, 3 skill quotes grep OK; worker read only 2 of 6 read-skills (noted; enforced on T2+) | `UX_ROADMAP/kinetic-tickets/T1.md` |
| T2 | Header + pop-out menu (desktop dropdown, phone sheet, keyboard) | sonnet | 2 | DONE_WITH_CONCERNS (tsc/vitest 111/1,680/lint OK; 9/9 skill quotes grep OK; write set OK; Level 2: useProfileSummary own-row read full_name+role; reduced-motion fade-only needs globals → F1) — awaiting T3 for build+commit | `UX_ROADMAP/kinetic-tickets/T2.md` |
| T3 | Homepage (public restructure: thread, bands, marquee, count-up) + signed-in personal home at "/" + dashboard redesign | sonnet | 2 | dispatched | `UX_ROADMAP/kinetic-tickets/T3.md` |
| T4 | Directory: one event row/card, tabs indicator, filter feedback, save + Undo | sonnet | 3 | pending | |
| T5 | Event page: key-dates timeline + add-all .ics, section rail, fee table collapse, sticky sidebar, teaser polish | sonnet | 3 | pending | |
| T6 | Remaining pages: dashboard, saved, calendar, CPD, settings, notifications, submit, onboarding/auth, societies, landing pages, empty states | sonnet | 4 | pending | |
| R1 | Blind design review of T1 @ e0fd445 | opus | 2 | DESIGN REVIEW: FAIL — H1 Lenis blocks nested scroll (allowNestedScroll), H2 no reset on navigation (stopInertiaOnNavigate + reset on pathname), H3 sparkle motif in EmptyState; M1 dark clay white-text 3.90:1, M2 .rv-in overrides persist, M3 --ease-in-out shadows Tailwind (sheet — T2 moved sheet to drawer curve); LOWs: print rule, icon middleware matcher, icon font weight, legal tests trivial, transition-smooth dead, prevent() cost, 36 hard-coded MedConf | report in transcript; fix → F1 |
| F1 | Fix wave for R1 findings (+ T2 concern: reduced-motion fade-only for dropdown/sheet) | sonnet | 3 | pending (after wave 2 commit) | |
| R2–R4 | Blind design review per wave | opus | after each wave | pending | |

## Wave log
- Wave 2 baseline: HEAD after tickets commit, tree clean. T2 ∥ T3 disjoint write sets; R1 (opus, read-only) reviews T1 at `e0fd445`.

## Cost
All on the plan pot (P1); no paid services. New npm deps (MIT, owner-approved in the plan): `motion`, `lenis`, `@number-flow/react`.

## Risks
- Live database: website keys only (anon/public); RLS blocks writes to scraped tables. Owner's own test-account clicks may create saves/CPD rows for that account only.
- Auth-state transitions must be checked on `next build && next start`, not `next dev` (prefetch lesson).

## Lessons Captured
