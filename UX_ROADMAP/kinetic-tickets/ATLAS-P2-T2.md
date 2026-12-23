# Ticket ATLAS-P2-T2 — directory "Map" button, "Nearest" sort, Atlas "List" link

TASK: Connect the directory and the Atlas both ways, and add a "Nearest" sort to the directory that works entirely on the visitor's device. Binding background: UX_ROADMAP/ATLAS_PLAN.md (§2, §4, §11–§12) and tickets ATLAS-B1.md, ATLAS-B2.md, F-ATLAS.md in this folder (read them first; every privacy rule there stays binding, especially: a location is never stored, never sent to MediCon and never in the URL).

REQUIREMENTS
1. Directory → Atlas: a "Map" button in the directory's results header (beside the sort menu, src/components/directory/DirectoryClient.tsx) that opens /atlas with the same filters. The Atlas already reads the directory's filter parameters (src/lib/atlas/url.ts header comment: one link format). Carry filters, drop sort/page/pageSize/region. Signed-in only (the directory is signed-in only anyway).
2. Atlas → directory: a "List" link in the Atlas top bar (src/components/atlas/AtlasTopBar.tsx; pass what it needs from AtlasApp.tsx) that opens /conferences with the Atlas's current filters (no month/city/event/at). The existing "List the events in view" side panel button stays as it is.
3. Nearest sort (client only):
   - SortMenu gains "Nearest". The URL may say sort=nearest, but the server never sorts by distance and never receives a location: /api/directory and the server page treat sort=nearest exactly like 'date'.
   - Choosing it asks for a place first, with the same card and wording as the Atlas's Near me (src/components/atlas/AtlasNearMe.tsx, the owner's wording: "Use your location to sort events by distance. It's used on this device only and never stored or sent to MediCon." Leave out the map-service sentence, since no map loads here): Use my location / Choose a town (the same town picker over the Atlas's own place list; no outside lookup). The browser permission prompt appears only after "Use my location".
   - Permissions-Policy: today geolocation is allowed on /atlas only (next.config.ts) and the Atlas handles "page loaded elsewhere" with src/lib/atlas/policy.ts (policyAllowsLocation, shouldReloadForLocation). Allow it on /conferences too (exactly that path, nothing else) and reuse the same helpers, with the same clear "Choose a town" fallback message when location is blocked.
   - With a place: fetch /api/atlas once (signed-in, already built), decode it (src/lib/atlas/data.ts), select events with the CURRENT directory filters through the Atlas's own filter code (src/lib/atlas/filters.ts selectAtlas: it takes the directory filter shape), and give each event its distance to its nearest pin (src/lib/atlas/distance.ts; courses: the nearest upcoming session town). Sort ascending, page through it client-side with the directory's page size, and render the rows with the existing row component plus a distance line ("about 40 miles away", miles by default with a km switch, the Atlas's units words).
   - Online events and events without a place are not in Nearest. Say so in one line with their counts and a way back to Date.
   - Keep the location in memory only (component state, or a module variable like src/lib/atlas/return.ts). Never put it in the URL, storage, a cookie, a request or analytics. Changing filters re-sorts on the device.
   - Put new pure logic in src/lib/atlas/nearest.ts with unit tests (distance sort, ties by date then name, online/unplaced split, units).
4. Legal (same change, §5a): legal/privacy.md's Near me bullet also covers the directory's Nearest sort (same promise). Take a backup to /private/tmp/claude-501/s/775843319550/scratchpad/legal-backup-p2/ first, bump last_updated to 24 December 2026, and show a diff that contains only those changes. cookies.md changes only if something new is stored (it shouldn't be).

EXPECTED OUTCOME: cd medconf-website && npx tsc --noEmit -p . && npx vitest run && npx eslint . is green (0 errors; another ticket is editing src/components/atlas/AtlasTeaser* and src/lib/atlas/teaser* at the same time, so report but ignore errors that sit only in those files). A production build of a SCRATCH COPY (rsync the tracked files to /private/tmp/claude-501/s/775843319550/scratchpad/p2t2-copy/, cp -c -R node_modules, copy .env.local, next build, next start on port 3012) answers: /conferences → Permissions-Policy geolocation=(self); / and /saved → geolocation=(); /api/directory?sort=nearest from a signed-out curl → 401 (unchanged). Unit tests prove sort=nearest never reaches the server query as a distance and that no coordinate is ever written to the URL.

CONSTRAINTS: Next 16 App Router, React 19, Tailwind v4, existing tokens/components only (the distance line uses the row's existing meta style). No new dependencies. The Atlas engine (maplibre) must NOT load on /conferences: Nearest uses only the data and distance code.

MUST DO: the verify command; the header checks; SKILL APPLICATION lines.
MUST NOT: never edit src/components/atlas/** other than AtlasApp.tsx and AtlasTopBar.tsx; never edit src/lib/auth/**, src/lib/nav/**, src/components/layout/**, src/components/home/**, src/app/atlas/** (another ticket owns them); never change the database, the scraper or pricing code; never run next build in the repo folder; never use ports 3005/3006; never commit; never spawn subagents; no glow, gradients, glass or sparkles.

DECISION AUTHORITY: Level 1: layout, naming, tests. Level 2 (record): where the Map button sits, Nearest pagination details, how the server ignores sort=nearest. Level 3 (stop and report): anything outside the write set, anything that would send or store a location.

OUTPUT FORMAT: status first (DONE / DONE_WITH_CONCERNS / NEEDS_CONTEXT / BLOCKED); files; Level 2 decisions; test + build output; header checks; legal diff; `NOT CHECKED: <list or none>`.

WRITE SET: medconf-website/src/components/directory/**, medconf-website/src/lib/directory-query.ts, medconf-website/src/lib/directory-url.ts, medconf-website/src/app/conferences/page.tsx, medconf-website/src/app/api/directory/route.ts, medconf-website/src/components/atlas/AtlasApp.tsx, medconf-website/src/components/atlas/AtlasTopBar.tsx, medconf-website/src/lib/atlas/nearest.ts (new), medconf-website/next.config.ts, medconf-website/legal/privacy.md (+ backup), tests for these under medconf-website/src/**/__tests__/
PROJECT ROOT: /Users/Sushil/Documents/Documents/IMT2/Side hustle/myTalk_conference app/.claude/worktrees/medicon-redesign-planning-eb2b6a/medconf-website
DESIGN SCOPE: components, interaction, accessibility, copy-on-page
DESIGN SKILLS: read = /Users/Sushil/.claude/skills/ui-ux-pro-max/SKILL.md, /Users/Sushil/.claude/skills/emil-design-eng/SKILL.md; review = /Users/Sushil/.claude/skills/ui-ux-pro-max/SKILL.md, /Users/Sushil/.claude/skills/emil-design-eng/SKILL.md

Report one line per read skill:
SKILL APPLICATION: source = <path>; rule = "<short exact quotation>"; decision = <what it changed>; evidence = <file:line>
