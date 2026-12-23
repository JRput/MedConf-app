# Ticket F-ATLAS — fixes from blind review R-ATLAS (FAIL) + automated security review, one batch

TASK: Fix every finding below in the Atlas (tickets ATLAS-B1.md, ATLAS-B2.md in this folder stay binding; read them first). The owner's privacy promise on the Near me card: "It's used on this device only and never stored or sent to MediCon." Ticket B2 §6/§7: location "never stored, never sent, never in the URL". Reviewed commit: 7c5e756.

FINDINGS:
1. (HIGH) Near me location reaches the URL. Reproduced: Near me → Use my location → "List the events in view" wrote `?at=-2.24,53.48,7.52` (`AtlasApp.tsx:299-306`, `:214-225`, `:422-437`: toggleList calls exitNear(false), applyPadding(true) eases the camera, moveend writes the camera ~400 ms later with nearRef already false). Second path: `handle.resetView()` keeps `m.getCenter().lng` (`AtlasMap.tsx:718-721`) → Esc wrote `?at=-2.4,33,2.15`. Fix: a "camera tainted by Near me" state set on entering Near me; while tainted NO `at` is written and cameraRef is not updated from moveend; clear it only on a moveend caused by a deliberate user pan/zoom that starts after Near me closed, or a fly to a public target (city, country, home/reset); every Near me exit path (×, Esc, list toggle, reset, theme toggle, filter change) either flies home (HOME_CENTER incl. its longitude) or stays tainted; resetView uses HOME_CENTER's longitude. Behaviour tests for: Near me → list in view, Near me → ×, Near me → Esc, Near me → reset, Near me → padding-only move, asserting no `at` derived from the near point is ever written (pure URL writer + a state-machine test of the tainting rules).
2. (MEDIUM) While Near me is active (and while the camera is tainted), do not write `city`/`event` to the URL (they name the visitor's own town). Test it.
3. (MEDIUM, security review) Tile requests reveal the visitor's area to the map host. Centre the Near me camera on the location ROUNDED to a 0.25° grid (≈ 25 km), cap the Near me zoom at 9; the "You" dot, ring and distances still use the true point (drawn on the device only). Add one sentence to the Near me card after the owner's wording: "The map service loads the general area shown, as with any online map." and say the same in `legal/privacy.md`'s Near me bullet (backup first; diff shows only that change). Tests: camera target is on the 0.25° grid and zoom ≤ 9.
4. (LOW) `next.config.ts`: scope `geolocation=(self)` to `/atlas` only; every other path keeps `geolocation=()`. Make sure two header entries don't both apply to /atlas with conflicting values (use a source pattern that excludes /atlas for the default, or one ordered rule set) and test the resolved headers for `/`, `/conferences` and `/atlas`.
5. (LOW) Idle-spin rAF (`AtlasMap.tsx:493-502`) runs every frame for the page's life: stop the loop when spin is not allowed and restart it on idle/allowed.
6. (LOW) Phone sheet fling velocity (`AtlasPanel.tsx:144`) is averaged over the whole drag: measure over the last ~100 ms of pointer samples.
7. (LOW) The production build copies every file in `maplibre-gl/dist` (~5 MB) into static/media because of the worker URL. Narrow it so only the minified worker is emitted (e.g. a more specific import form Turbopack supports, or copying just that file into `public/`/a dedicated module). Level 2: record the approach; if nothing clean works, leave it and say so.

OUT OF SCOPE (foreman handles): database grant tidy-up on geo tables.

EXPECTED OUTCOME: all seven fixed (or #7 explained), tests added, `cd medconf-website && npx tsc --noEmit -p . && npx vitest run && npx eslint .` green (0 lint errors). Re-run the reviewer's leak reproduction in an isolated copy (fake geolocation, production build of the copy on a port other than 3005/3006) for every exit path and paste the resulting URLs.

MUST NOT: never run `next build` in the repo folder itself (a scratch copy is fine), never use ports 3005/3006, never commit, never spawn subagents, no database/scraper/pricing changes, no new dependencies.

DECISION AUTHORITY: Level 1 — code layout, tests. Level 2 (record) — taint-clearing rule details, #7 approach. Level 3 (stop) — anything outside the write set.

OUTPUT FORMAT: status first; per finding: change + file:line + test; leak re-test URLs; `NOT CHECKED: <list or none>`.

WRITE SET: medconf-website/src/components/atlas/**, medconf-website/src/lib/atlas/**, medconf-website/next.config.ts, medconf-website/legal/privacy.md (+ backup in /private/tmp/claude-501/s/775843319550/scratchpad/legal-backup/), tests under medconf-website/src/**/__tests__/ for these files
PROJECT ROOT: /Users/Sushil/Documents/Documents/IMT2/Side hustle/myTalk_conference app/.claude/worktrees/medicon-redesign-planning-eb2b6a/medconf-website
DESIGN SCOPE: interaction, accessibility, performance, copy-on-page
DESIGN SKILLS: read = /Users/Sushil/.claude/skills/emil-design-eng/SKILL.md, /Users/Sushil/.claude/skills/ui-ux-pro-max/SKILL.md; review = /Users/Sushil/.claude/skills/emil-design-eng/SKILL.md, /Users/Sushil/.claude/skills/ui-ux-pro-max/SKILL.md

Report one line per read skill:
SKILL APPLICATION: source = <path>; rule = "<short exact quotation>"; decision = <what it changed>; evidence = <file:line>
