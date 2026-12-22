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
| T2 | Header + pop-out menu (desktop dropdown, phone sheet, keyboard) | sonnet | 2 | DONE_WITH_CONCERNS → committed `75c96ce` (9/9 quotes OK; build OK; phone sheet checked in browser) | `UX_ROADMAP/kinetic-tickets/T2.md` |
| T3 | Homepage (public restructure: thread, bands, marquee, count-up) + signed-in personal home at "/" + dashboard redesign | sonnet | 2 | DONE_WITH_CONCERNS → committed `d462537` (9/9 quotes OK; build OK; browser check signed-out OK) | `UX_ROADMAP/kinetic-tickets/T3.md` |
| T4 | Directory: one event row/card, tabs indicator, filter feedback, save + Undo | sonnet | 3 | DONE_WITH_CONCERNS → committed `e86bbc7` (9/9 quotes OK; New chip needs createdAt in mapper → T7; toast wording → T7; calendar double Undo → T6a) |
| T5 | Event page: key-dates timeline + add-all .ics, section rail, fee table collapse, sticky sidebar, teaser polish | sonnet | 3 | DONE_WITH_CONCERNS → committed `ed421e1` | `UX_ROADMAP/kinetic-tickets/T5.md` |
| T6a | Calendar, saved, CPD log, notifications | sonnet | 4 | DONE_WITH_CONCERNS → committed `22d3c9d` | `UX_ROADMAP/kinetic-tickets/T6a.md` |
| T6b | Settings, submit, auth/onboarding, societies, public landing pages | sonnet | 4 | DONE_WITH_CONCERNS → committed `2c77c4d` (societies page now one A–Z list + kind chips — show owner) | `UX_ROADMAP/kinetic-tickets/T6b.md` |
| T7 | Brand sweep: visible hard-coded "MedConf" → SITE_NAME | sonnet | 5 | pending | |
| R1 | Blind design review of T1 @ e0fd445 | opus | 2 | DESIGN REVIEW: FAIL — H1 Lenis blocks nested scroll (allowNestedScroll), H2 no reset on navigation (stopInertiaOnNavigate + reset on pathname), H3 sparkle motif in EmptyState; M1 dark clay white-text 3.90:1, M2 .rv-in overrides persist, M3 --ease-in-out shadows Tailwind (sheet — T2 moved sheet to drawer curve); LOWs: print rule, icon middleware matcher, icon font weight, legal tests trivial, transition-smooth dead, prevent() cost, 36 hard-coded MedConf | report in transcript; fix → F1 |
| F1 | Fix wave for R1 findings (+ T2 concern: reduced-motion fade-only for dropdown/sheet) | sonnet | 3 | DONE → committed `c47876d` (sent back once: skills unread → read, 5/5 quotes grep OK; vitest 1,750) | `UX_ROADMAP/kinetic-tickets/F1.md` |
| R2 | Blind design review of T2+T3 @ d462537 | opus | 3 | DESIGN REVIEW: FAIL — H1 [T2] hover-fine without :hover paints hover permanently (header only; T4 clean); M1 dashboard Get-set-up flash (useSaved no loaded flag), M2 marquee not pausable by keyboard (WCAG 2.2.2), M3 bell 36 px on tablets; LOWs ⌘K below lg, menu a11y, 40 px targets, double profile read, phone search label, marquee gap, "00 /" captions, Next up not advancing, sign-out flash check. T3 middleware + anonymous guarantee confirmed solid | fix → F2 |
| F2 | Fix wave for R2 findings | sonnet | 4 | DONE → committed `bd547d9` (+ hover-fine guard test) | `UX_ROADMAP/kinetic-tickets/F2.md` |
| R3 | Blind review T4+T6a @ 22d3c9d | opus | 4 | DESIGN REVIEW: PASS_WITH_NOTES — 3 MEDIUM (Undo double-click, keyboard month buttons slide, week strip no slide) + LOWs; hover bar on rows: KEEP (hover-only, owner-approved) | fix → F3 |
| F3 | Fix wave for R3 notes | sonnet | 5 | DONE → committed `4e96139` | `UX_ROADMAP/kinetic-tickets/F3.md` |
| R4 | Blind review T5+F2 @ bd547d9 | opus | 5 | DESIGN REVIEW: FAIL — H1 rail order ≠ page order; H2 "Your price" bypasses grade-pricing rules (member £0 / expired early bird); MEDIUM: Reminders missing from rail, sidebar under chip row 1024–1279, dashboard flash remains, timeline draw flash, marquee button jump, key-dates .ics drops may-be-cancelled, rail click focus/hash; LOWs | fix → F4 |
| T7 | MediCon wording sweep + New chip data + Saved toast wording | sonnet | 6 | DONE → committed `c56bbf0` | `UX_ROADMAP/kinetic-tickets/T7.md` |
| F4 | Fix wave for R4 findings | sonnet | 7 | DONE → committed `6ae8e56` | `UX_ROADMAP/kinetic-tickets/F4.md` |
| R5 | Verify F4 | opus | 7 | FAIL — H-1 "Your price" can still be an expired early bird (flag-only / label-dated); M-1 empty-state flash on saved/calendar; M-2 scripting media feature gaps | fix → F5 (final allowed wave on this finding) |
| F5 | Final fix wave | sonnet | 8 | DONE → committed `d673826` (owner rule "correct beats complete" applied: undated early birds excluded) | `UX_ROADMAP/kinetic-tickets/F5.md` |
| R6 | Verify F5 | opus | 8 | FAIL — H-1 removing matched tiers changes the matcher's event-level context (a rejected generic "Trainee" tier can become Your price); H-2 non-early-bird tiers with a closed window (label "until <past>" / past deadline column) still count; M-1 early-bird regex false positives (hides, never misprices). Retry rule #5 (two consecutive failed fix waves on the same finding) → STOPPED; owner decided 2026-12-21: "remove the your price highlight" | evidence in R6 report (transcript) |
| F6 | Remove the Your price line + grade summary line | sonnet | 9 | DONE (tsc, vitest 1,820, lint 0 err, build OK; pricing files identical to main) | `UX_ROADMAP/kinetic-tickets/F6.md` |

## Wave log
- Wave 2 baseline: HEAD after tickets commit, tree clean. T2 ∥ T3 disjoint write sets; R1 (opus, read-only) reviews T1 at `e0fd445`.

## Backlog (outside this build)
- Directory row "from £X for <grade>" (src/lib/directory-source.ts ~101) still counts expired early birds — same rule as F5 should apply; pre-existing on live.
- A non-early-bird tier labelled "until <past date>" is not excluded from "Your price".
- ICS PRODID still `-//MedConf//EN` (technical id) — change at the domain switch.

## Cost
All on the plan pot (P1); no paid services. New npm deps (MIT, owner-approved in the plan): `motion`, `lenis`, `@number-flow/react`.

## Risks
- Live database: website keys only (anon/public); RLS blocks writes to scraped tables. Owner's own test-account clicks may create saves/CPD rows for that account only.
- Auth-state transitions must be checked on `next build && next start`, not `next dev` (prefetch lesson).

## Lessons Captured
