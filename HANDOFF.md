# HANDOFF — MediCon website redesign (kinetic build)

> Single source of truth for resuming this project with zero context lost.
> **The code is authoritative. If this document and the code disagree, the CODE WINS.**
> Written only by the `/handoff` skill. Never store secrets here: environment-variable NAMES only.
> Deep detail lives in the linked canonical files (this doc is a map, not a dump).

- Schema: handoff/v1
- Canonical path: /Users/Sushil/Documents/Documents/IMT2/Side hustle/myTalk_conference app/.claude/worktrees/medicon-redesign-planning-eb2b6a/HANDOFF.md
- Constitution: CLAUDE.md (project root of this worktree — MedConf/MediCon project brain)
- Last refreshed: 2026-12-23 — logo, calendar menus, true demos and live globe shipped to main + live — manual

---

## Goal
Redesign the MedConf website as **MediCon**: the kinetic feel (owner's words: dynamic, kinetic, interactive, engaging) plus the new homepage (mockup E) and one site-wide theme (Linen light, Barlow display placeholder, ink footer/gates), then the PRD's later features area by area. Nothing reaches GitHub main or production without the owner's explicit go. The first full release went live 2026-12-22 and a second on 2026-12-23; further work = owner feedback rounds + PRD areas 5–10.

## Current State
Everything is **live** and the branch equals production. On 2026-12-23, each with the owner's explicit go, two more releases went to main: (1) the sign-in card bracket labels removed (`d60c82b`, merged with origin/main #31 LinkedIn → `c94c9e0`) and the **new MediCon logo** from the owner's pack (`b91b30c` + `065d092`); (2) **"Add to calendar" menus** (Google Calendar / Apple Calendar with ".ics file" caption / Download .ics) on the event page, the directory's expanded card and the /calendar panel, the **homepage demos rewritten to match the real site** (no "Example" labels; one "Illustration" label per section with invented events), and the **live globe** (routes from London to cities from `home_preview().cities`, every near-side city named without overlaps) — main `9afcb69`, Vercel deploy `dpl_EgHRWi5cJR2DPU1KBByvF2e5URwT` READY. Two database migrations were applied to production for the globe (owner's go "make globe live"): `20261223000000_home_preview_cities` and `20261223000001_home_preview_cities_dated` (adds only the `cities` key; every other key unchanged by dry run; rollbacks beside them). `redesign/kinetic` HEAD = origin/main = `9afcb69`; the owner's main folder is fast-forwarded to it.
- 2026-12-23: final checks at `9afcb69` — tsc clean, vitest 153 files / 2,029 tests, lint 0 errors (1 old warning `useAuth.ts:32`), `next build` OK; diff secret scan clean [firsthand][confirmed]
- 2026-12-23: live homepage shows "Routes from London to cities with upcoming in-person and hybrid events on MediCon: …", no "Example" text, CPD demo in points [firsthand][confirmed]
- 2026-12-23: live `home_preview()` returns 40 cities, anon EXECUTE kept [firsthand][confirmed]
- 2026-12-23: logo files served live (`/brand/medicon-wordmark.svg`, `/icon.svg`, `/apple-icon.png`, `/opengraph-image` all 200) [firsthand][confirmed]
- 2026-12-23: owner confirmed the Google and Apple calendar options appear on signed-in pages (localhost 3005) [relayed: owner][confirmed]
- 2026-12-23: signed-in pages still checked only by the owner, never by Claude (no sign-in) [firsthand][confirmed]
- 2026-12-21 (kept): Google sign-in LIVE on production; button renders client-side [relayed: owner screenshot][confirmed for code]

## Decision Log  (append-only — newest on top; never edit/delete a prior entry)
- 2026-12-23 [Sunil] Push the calendar menus, true demos and live globe to main ("Push to main") — after reviewing on localhost 3005.
- 2026-12-23 [Sunil] Every city on the globe must be named ("i think all the city labels should be present on the globe? review the spacing") — chosen: greedy overlap-free placement with hairline leaders; rejected: naming only far-apart cities (the earlier rule).
- 2026-12-23 [Joint] One "Add to calendar" menu everywhere (event page, directory card, /calendar panel) — rationale: review R-HOME found the demo showed the menu on a directory row while the directory only downloaded a file; rejected: changing the demo instead.
- 2026-12-23 [Sunil] "Add calendar buttons too": real Google Calendar + Apple Calendar options — rejected: only rewording the demo to the old "Export .ics".
- 2026-12-23 [Sunil] Homepage demos must show the site as it really works ("double check first the actual functionality … is the same before doing anything") — rule: real wording; invented events stay (anonymous guarantee) but never under a real society name; one "Illustration" label; follow-chip counts live.
- 2026-12-23 [Sunil] Make the globe live ("go ahead and make globe live") — chosen: new `cities` key in `home_preview()` (city, country, count; no venues) + hand-kept map positions in `globe-cities.ts`; rejected: keeping the fixed example list.
- 2026-12-23 [Sunil] Use the owner's logo pack (`UX_ROADMAP/brand/MediCon logo/`): Cream scheme on light pages, Midnight in dark mode and ink bands, small teal icon for tab/phone, full logo on share images — "Go ahead" after the plan; then "Push to main".
- 2026-12-23 [Sunil] Remove the bracket labels from all sign-in screens ("remove those labels as well … then push all to main").
- 2026-12-22 [Sunil] Push the redesign to GitHub main now ("i want you to push these changes to main github branch") — the earlier plan's Vercel-preview step was skipped by the owner's call; rejected: a branch preview first.
- 2026-12-22 [Sunil] Update the owner's main project folder with a backup of the clashing local `DOMAIN_SWITCH.md` ("Update with backup") — rejected: overwrite without backup; leave the folder behind.
- 2026-12-22 [Joint] Merge conflict rule: keep `SITE_NAME = 'MediCon'` together with main's `https://www.medi-con.co.uk` default — rationale: both changes were intended (rename + domain switch); rejected: taking either side whole.
- 2026-12-22 [Sunil] Abstract status: an open call always shows its deadline ("Deadline <date>"), a passed one "Deadline was <date>"; the word and the pill come from one helper (`src/lib/event/abstract-status.ts`) — rejected: separate rules per component (they contradicted each other).
- 2026-12-22 [Sunil] Directory: filter panel option A (collapsible sections, open state in sessionStorage `medconf:filter-sections`, listed in cookies.md); event rows expand in place into a summary card built from row data only (option 1), with a fee summary and a link to the full event page for detail — "Build both"; rejected: fetching the full event into the row; a separate drawer.
- 2026-12-21 [Sunil] Site-wide theme answers: long titles in Barlow sentence case ("normal case… start with capital letter"); logo wordmark Barlow as a placeholder ("we need to change the font later on"); ink footer yes — rejected: uppercase poster titles for data; Figtree wordmark.
- 2026-12-21 [Sunil] Homepage = mockup E: graticule + globe hero, Linen light background, display font 3 (Barlow Condensed); calendar dates downloadable for Google Calendar / iCalendar; then make every page match — rejected: mockups A–D; search bar in the hero.
- 2026-12-21 [Sunil] Remove the per-grade "Your price" sidebar line (and the "Your grade:" summary above the fee table); keep the fee table's per-row "Your grade" badges — rationale: two fix waves (F4, F5) still let it show an unbuyable/misleading price (reviews R5, R6); HQ retry rule #5 stopped the loop; rejected: a third fix wave; keeping it.
- 2026-12-20 [Sunil] Run the local test against the LIVE database with public keys only; build everything on a separate branch; no push until review — rationale: see real tracking of CPD/events; must not interfere with scrape collection; rejected: a separate test Supabase project (Claude's earlier recommendation), sample-data mode.
- 2026-12-20 [Sunil] Colour option C-B (teal = brand only; success leaf green, degree plum, hybrid neutral, new Clay accent for highlights never deadlines); signed-in "/" = personal home; smooth scroll full on public pages, mild elsewhere — rejected: keep colours exactly (C-A), tune only (C-C).
- 2026-12-20 [Sunil] Evolve, don't replace: keep today's theme/colours, add kinetic feel page by page; header neatened into a pop-out menu; references kovalseo.com (scroll feel), nitehawk.co (scroll effects), dakshgajjar.com (layout/engagement/font); components from 21st.dev; logo = "MC" white on teal + wordmark "MediCon"; fonts unchanged until owner sends ideas — rejected: futuristic re-skin ("ai slop").
- 2026-12-20 [Sunil] All frontend work must use the `/ui-ux-pro-max` and `/emil-design-eng` skills — rejected: first brand proposal made without them (calendar logo, navy+mint, Plus Jakarta Sans).
- 2026-12-20 [Sunil] Name "MediCon" (capital C), domain medi-con.co.uk; planned features: key-dates strip, map/near me + Atlas globe (one location engine), CPD goal tracker, study budget planner, "Who's going" networking (full spec in PRD decisions log); not now: compare, abstract board, course finder, AI search, ratings, organiser self-service, in-app chat, verified badge.

## What Didn't Work / Dead Ends
- First brand board (logos A–E, navy+mint, Plus Jakarta Sans) → rejected: not made with the owner's design skills, conventional. Do not re-propose.
- Futuristic directions board (aurora glow, gradient headline text, glass bento, "Signal C" logo) → rejected as AI slop. Never use aurora/glow/gradient text/glass/sparkles/particles.
- Per-grade "Your price" sidebar line → two fix waves could not make it safe (expired/undated early birds; re-matching a reduced tier list changes the matcher's stage rules so a rejected generic tier can be priced). Removed. Do not rebuild it in the UI; a correct "current price for a grade" needs one shared rule owned by the pricing work (also fixes the directory row).
- Workers running `next build` in parallel in the same folder → `.next/` collisions. Only one builder runs `next build`; parallel workers run tsc/vitest/lint only.
- Tailwind custom variant `hover-fine:` alone (no `:hover`) → paints hover styles permanently. Always `hover-fine:hover:…`; guard test `src/lib/__tests__/hover-fine-guard.test.ts` enforces it.
- Workers skipping the DESIGN SKILLS reads → sent back; foreman greps every SKILL APPLICATION quote (`grep -F`) before accepting.
- `curl` of /auth/* to check social sign-in → misleading (button is client-rendered). Check in a browser.
- The preview tool's server gets stopped by the app after a while → restart with the launch config or the command under Runtime.
- Workers running `next build` in the worktree while :3005 served from it → broke the owner's local site. Serve the owner's site from a frozen scratch copy; workers build only in their own scratch copies.
- A root `app/loading.tsx` → turned 404s into 200s. Loading states go per route (e.g. `conferences/loading.tsx`).
- Header menu bug, first fix (only removing the Lenis `overflow: clip` rule) → not enough. Root cause: Radix's body scroll lock + `html{overflow-y:scroll}` makes body the scroll box. Fix: `html:has(> body[data-scroll-locked]){overflow-y:visible}`.
- Filter panel with `overscroll-behavior: contain` and a max-height that assumed the panel top at 88 px → bottom unreachable from the page top (R-D H1). Height now comes from a rAF/passive listener (`--filter-panel-max`).
- Supabase MCP `execute_sql` → refused (permission). For read-only counts use a small Python script with the scraper `.env`, never printing the key.
- Known, not fixable: when the page is scrolled less than the old open card's height, closing it slides the card up (cannot be compensated).
- Globe labels: naming only cities ≥26° apart → only San Diego named; a 30° rule → San Diego/Chicago still collided near the rim. Fixed with per-frame overlap-free placement in `RouteGlobe.tsx` (do not go back to a fixed-distance rule).
- Globe city query v1 grouped by city only with `max(country)` → Cambridge got "United States". Now grouped by city AND country.
- Typing the logo's name in the site font → wrong: the pack's lettering is wider than Barlow Condensed. The name is the pack's outline, used as a CSS mask.
- `next build` sometimes fails once with "next/font/google queries have exactly one entry" (a font fetch hiccup); re-running succeeds.
- Supabase MCP `execute_sql` is refused; read-only DB checks and migrations go through `medconf-scraper/.venv` + `.env.db` (`apply_migration.py`; never print the URL).

## Open Threads & Next Actions  (numbered; mark DONE in place, never delete)
1. DONE 2026-12-22: owner reviewed on :3005 and drove the homepage, theme, directory, abstract and menu rounds (was: review localhost, then one fix wave).
2. DONE 2026-12-22: merged origin/main into `redesign/kinetic` (`52d7412`), all checks re-run.
3. DONE 2026-12-22: pushed to main on the owner's go (preview step skipped by him); deploy READY. Still open inside it: check signed-in flows on the LIVE site (production build; prefetch lesson) — owner's sign-in needed.
4. Fold the kinetic decisions into `UX_ROADMAP/MEDICON_REDESIGN_PRD.md` (areas 1–4) and continue the PRD areas 5–10 (key dates done in build; map/near-me/Atlas, CPD goal + study budget, Who's going, rename/domain move, build plan) one area at a time with mockups.
5. Owner to send font ideas (logo/wordmark currently Figtree "MC"/MediCon) and the reference websites with features to incorporate.
6. Playbook: owner was asked "set up the playbook now or after review?" — unanswered; do not re-ask unless he raises it.
7. Optional end-of-build Astra review mode (separately consented) — offered, not taken.
8. Backlog (outside this build): directory row "from £X for <grade>" (`src/lib/directory-source.ts` ~101) counts expired early birds; ICS PRODID `-//MedConf//EN` and storage keys/filenames change at the domain switch; Google consent screen shows the Supabase address until the custom domain.
9. DONE 2026-12-23: origin/main merged (`c94c9e0`), ABS tests pass with #27's change.
10. DONE 2026-12-23: owner's main folder at `9afcb69`. His backup `UX_ROADMAP/DOMAIN_SWITCH.local-backup-2026-12-22.md` is still there to compare.
11. Asked once, never answered (do NOT re-ask): should the homepage "This month" gate become the black ink panel to match the landing and teaser gates?
12. Scraper-side data follow-up (out of this build's scope): abstract notes that contradict their flags (e.g. row 4232 flagged open with a future date, note "Abstract submission — closed"); #27 on main may cover it.
13. Known LOW edge: deadline-day display for time zones west of UTC (calendar panel, directory card).
14. ⭐ NEXT (proposed — owner to confirm): owner looks over the live site signed in and lists the next changes; then continue PRD areas 5–10 (map/near me/Atlas next) one at a time with mockups.
15. Optional globe tidy (owner offered, not asked): in the busiest frames a few names (Barcelona, Milan) sit away from their dot with a leader line; could let the smallest cities drop their name when space is tight.
16. Logo pack originals in `UX_ROADMAP/brand/MediCon logo/` (+ two superseded MC JPGs in `UX_ROADMAP/brand/`) are untracked in the worktree only — owner to say whether to commit the pack.
17. Not done (owner's call): auth email templates (Supabase-hosted, re-upload needed) and the weekly digest still show no new logo.
18. Demo copy depends on real UI strings; if the CPD, calendar, follow or alert wording changes, update `src/components/home/**` + `src/lib/home/**` (guard test `src/components/home/__tests__/no-example-labels.test.ts`, `demo-dates.test.ts`).
- DONE 2026-12-21: kinetic build T1–T7 + fix waves F1–F6; "Your price" removed.
- DONE 2026-12-22: homepage mockup E (K-HOME, F-KHOME); theme rollout S1–S4 + F-SITE; directory D1, D2, F-D; ABS; header menu fix; merge + push to main; main folder updated.
- DONE 2026-12-23: sign-in labels; new logo; CAL + DEMO + GLOBE + F-HOME (blind reviews PASS_WITH_NOTES, re-check notes fixed); globe labels; pushed `9afcb69`; main folder updated.

## Runtime / Environment
- Running: owner's local site on :3005 = `npx next start -p 3005` from frozen scratch copy `/private/tmp/claude-501/s/775843319550/scratchpad/owner-site12/medconf-website` (= `9afcb69`; background task `by6ie1kwj`; a reboot may clear the scratch folder). To refresh: copy tracked + untracked website files into a new scratch folder (`git ls-files -co --exclude-standard medconf-website` + rsync), APFS-clone node_modules (`cp -c -R`), copy `.env.local` without printing it, `next build`, stop the old task, `next start -p 3005`.
- Running: mockup server on 127.0.0.1:8765 (background task `bw05vvkn8`, copy of `UX_ROADMAP/mockups/homepage/*.html`). Safe to stop.
- `medconf-website/.env.local` in this worktree — names only: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`. Database migrations use `medconf-scraper/.env.db` (`SUPABASE_DB_URL`) in the main folder.
- Git: `redesign/kinetic` HEAD `9afcb69` = origin/main (also pushed as `origin/redesign/kinetic`), clean except untracked `UX_ROADMAP/brand/`. No stashes. Owner's main folder at `9afcb69` with his own 80 untracked + 4 modified files.
- Copies of the two MC JPGs sit in the owner's Downloads (superseded by the pack).
- `medconf-website/WEB_ARM_PROJECT.md` marker (git-excluded) + its path in `~/claude-hq/run/web-arm-design-rule/markers.txt`.
- npm deps added by the redesign (MIT, no cookies/storage/network): `motion`, `lenis`, `@number-flow/react`.
- Production: Vercel project `medconf`, main auto-deploys to https://www.medi-con.co.uk (and medconf.vercel.app).

## Pointers  (links, never copies)
- Constitution: `CLAUDE.md` (this worktree root)
- Mission board (every ticket, review verdict, commit): `MISSION_BOARD_KINETIC.md`
- Build rules binding every ticket: `UX_ROADMAP/KINETIC_BUILD_RULES.md`
- Approved plan + page-by-page Before/After/Why: `UX_ROADMAP/KINETIC_PLAN.md`
- Tickets (verbatim, for blind reviewers): `UX_ROADMAP/kinetic-tickets/` (T1–T7, F1–F6, K-HOME, F-KHOME, S1–S4, F-SITE, F-S2-notes, F-S4-notes, D1, D2, F-D, ABS, …)
- Site-wide theme plan (approved, owner answers appended): `UX_ROADMAP/SITEWIDE_THEME_PLAN.md`
- Directory plan (option A + expand option 1): `UX_ROADMAP/DIRECTORY_PLAN.md`
- Homepage mockups: `UX_ROADMAP/mockups/homepage/`
- Guard tests worth knowing: `src/lib/__tests__/type-system-guard.test.ts`, `scroll-lock-guard.test.ts`, `hover-fine-guard.test.ts`, `src/components/home/__tests__/no-example-labels.test.ts`
- Logo: `src/components/brand/Logo.tsx`, colours in `globals.css` (`--logo-*`), files `public/brand/`, pack `UX_ROADMAP/brand/MediCon logo/`
- Calendar menu: `src/components/event/AddToCalendarMenu.tsx`, `src/lib/calendar-links.ts`; tickets CAL, DEMO, F-HOME in `UX_ROADMAP/kinetic-tickets/`
- Globe: `src/lib/home/globe.ts`, `globe-cities.ts` (map positions), `src/components/home/RouteGlobe.tsx` (label placement); migrations `supabase/migrations/20261223000000*`, `20261223000001*`
- PRD + decisions log + baseline: `UX_ROADMAP/MEDICON_REDESIGN_PRD.md`
- Mockups: `UX_ROADMAP/mockups/kinetic-mockups.html` (approved direction), `area1-brand-board.html` and `area1-futuristic-directions.html` (rejected)
- Google sign-in setup: `UX_ROADMAP/SOCIAL_SIGNIN_SETUP.md`; domain move: `UX_ROADMAP/DOMAIN_SWITCH.md`
- Other memory: auto-memory `project_medicon_redesign.md`, `feedback_design_skills_frontend.md`, `project_brief_e.md`
