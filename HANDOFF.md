# HANDOFF — MediCon website redesign (kinetic build)

> Single source of truth for resuming this project with zero context lost.
> **The code is authoritative. If this document and the code disagree, the CODE WINS.**
> Written only by the `/handoff` skill. Never store secrets here: environment-variable NAMES only.
> Deep detail lives in the linked canonical files (this doc is a map, not a dump).

- Schema: handoff/v1
- Canonical path: /Users/Sushil/Documents/Documents/IMT2/Side hustle/myTalk_conference app/.claude/worktrees/medicon-redesign-planning-eb2b6a/HANDOFF.md
- Constitution: CLAUDE.md (project root of this worktree — MedConf/MediCon project brain)
- Last refreshed: 2026-12-21 — kinetic build complete, awaiting owner review — manual

---

## Goal
Redesign the MedConf website as **MediCon** without changing its look or behaviour: keep today's theme and colours, make every page feel dynamic, kinetic, interactive and engaging (owner's words), plan the later features in a PRD, and only go live after the owner reviews a local build. Done = owner approves the local build → branch preview on Vercel → owner approval → merge/deploy.

## Current State
The full "kinetic" redesign is built and committed on branch `redesign/kinetic` in this worktree (24 commits on top of main `836b71f`, HEAD `1d7126f`), **not pushed**. It runs locally at http://localhost:3005 (`next start`) against the LIVE Supabase project using only the website's public keys, by the owner's decision; it cannot write scraped data. Every page got the treatment (header pop-out menu, homepage thread/ink band/count-up/marquee, signed-in "/" = personal home via a middleware rewrite, dashboard Next-up/Get-set-up, directory 3-line rows + Undo, event page key-dates timeline + add-all .ics + section rail + collapsible fee table, calendar/saved/CPD/notifications/settings/submit/auth/onboarding/societies/public pages), plus colour option C-B (teal brand + clay highlights) and the "MC" logo + MediCon wording. Six blind Opus design reviews ran; all findings fixed except the per-grade "Your price" sidebar line, which failed two fix waves and was **removed** on the owner's instruction. Signed-out pages were browser-checked; signed-in pages were NOT (needs the owner's sign-in). Main has since moved to `d1d6b3f` (separate pricing work), so the branch must be updated from main before any preview/merge.
- 2026-12-21: final verify — tsc 0 errors, vitest 129 files / 1,820 tests, lint 0 errors (1 old warning in useAuth.ts), `next build` OK [firsthand][confirmed]
- 2026-12-21: `grade-pricing.ts` and `headline-prices.ts` identical to main `836b71f`; nothing outside `medconf-website/` changed since main (`git diff 836b71f HEAD -- medconf-scraper supabase supabase_schema.sql scripts .github` empty) [firsthand][confirmed]
- 2026-12-21: signed-out pages (home, event teaser, /specialties/oncology, /societies/ESMO, /auth/login, phone menu) render in MediCon branding with no console errors [firsthand][confirmed]
- 2026-12-21: signed-in pages (personal home "/", dashboard, directory, full event page, calendar, saved, CPD, settings, menu) not seen in a browser [firsthand][unconfirmed]
- 2026-12-21: Google sign-in is LIVE on production (owner screenshot); the button renders client-side, so curl cannot see it; the redesign did not touch `SocialSignIn`/`oauth.ts`; locally it is hidden because `.env.local` lacks `NEXT_PUBLIC_AUTH_GOOGLE` [relayed: owner screenshot][confirmed for code]
- 2026-12-21: main moved to `d1d6b3f` after this branch was cut from `836b71f` — not yet merged into the branch [firsthand][confirmed]

## Decision Log  (append-only — newest on top; never edit/delete a prior entry)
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

## Open Threads & Next Actions  (numbered; mark DONE in place, never delete)
1. ⭐ NEXT (proposed — owner to confirm): owner reviews http://localhost:3005 signed out, then signed in with his own account (email + password; Google won't complete from localhost), and lists changes. Then run one fix wave for his feedback (same ticket + blind review process).
2. Update `redesign/kinetic` from main (`d1d6b3f`, pricing work) and re-run tsc/vitest/lint/build before any push.
3. After owner approval: push the branch (needs his go) → Vercel preview → check signed-in flows on the preview (production build; prefetch lesson) → owner approval → merge to main.
4. Fold the kinetic decisions into `UX_ROADMAP/MEDICON_REDESIGN_PRD.md` (areas 1–4) and continue the PRD areas 5–10 (key dates done in build; map/near-me/Atlas, CPD goal + study budget, Who's going, rename/domain move, build plan) one area at a time with mockups.
5. Owner to send font ideas (logo/wordmark currently Figtree "MC"/MediCon) and the reference websites with features to incorporate.
6. Playbook: owner was asked "set up the playbook now or after review?" — unanswered; do not re-ask unless he raises it.
7. Optional end-of-build Astra review mode (separately consented) — offered, not taken.
8. Backlog (outside this build): directory row "from £X for <grade>" (`src/lib/directory-source.ts` ~101) counts expired early birds; ICS PRODID `-//MedConf//EN` and storage keys/filenames change at the domain switch; Google consent screen shows the Supabase address until the custom domain.
- DONE 2026-12-21: kinetic build T1–T7 + fix waves F1–F6; "Your price" removed.

## Runtime / Environment
- Running: `next start -p 3005` (node, listening on :3005) serving `medconf-website/.next` from this worktree, started via the preview tool launch config `.claude/launch.json` → "medicon-kinetic" (git-excluded). If stopped, restart with: `cd medconf-website && npx next start -p 3005` (build exists; rebuild with `npx next build` after code changes).
- `medconf-website/.env.local` copied from the main checkout — variable NAMES only: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` (live project, public keys; gitignored). No service-role key anywhere in this worktree.
- `medconf-website/WEB_ARM_PROJECT.md` marker (git-excluded via `.git/info/exclude`) + its path appended to `~/claude-hq/run/web-arm-design-rule/markers.txt`.
- Git: branch `redesign/kinetic` HEAD `1d7126f`, clean tree, no stashes, not pushed. Planning branch `claude/medicon-redesign-planning-eb2b6a` holds only the planning commit `feea51e`.
- New npm deps on the branch (MIT, no cookies/storage/network): `motion`, `lenis`, `@number-flow/react`.

## Pointers  (links, never copies)
- Constitution: `CLAUDE.md` (this worktree root)
- Mission board (every ticket, review verdict, commit): `MISSION_BOARD_KINETIC.md`
- Build rules binding every ticket: `UX_ROADMAP/KINETIC_BUILD_RULES.md`
- Approved plan + page-by-page Before/After/Why: `UX_ROADMAP/KINETIC_PLAN.md`
- Tickets (verbatim, for blind reviewers): `UX_ROADMAP/kinetic-tickets/` (T1–T7, F1–F6)
- PRD + decisions log + baseline: `UX_ROADMAP/MEDICON_REDESIGN_PRD.md`
- Mockups: `UX_ROADMAP/mockups/kinetic-mockups.html` (approved direction), `area1-brand-board.html` and `area1-futuristic-directions.html` (rejected)
- Google sign-in setup: `UX_ROADMAP/SOCIAL_SIGNIN_SETUP.md`; domain move: `UX_ROADMAP/DOMAIN_SWITCH.md`
- Other memory: auto-memory `project_medicon_redesign.md`, `feedback_design_skills_frontend.md`, `project_brief_e.md`
