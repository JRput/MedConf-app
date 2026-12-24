# Ticket F-ATLAS-P2 — fixes from blind review R-P2 (PASS_WITH_NOTES) + automated security review, one batch

TASK: Fix every item below. Tickets ATLAS-P2-T1.md and ATLAS-P2-T2.md in this folder (and B1, B2, F-ATLAS) stay binding; read them first. Reviewed commit: 9a34555. Full review: /private/tmp/claude-501/s/775843319550/scratchpad/rv-p2/REPORT.md (read it; it has file:line for each item).

FINDINGS
1. SEC-1 (MEDIUM, security review): the Nearest list's row links prefetch /conferences/<id> for the visitor's nearest events, which lets the server infer the visitor's area. Add a prefetch control through ResultsList → EventRow / EventCardCompact / EventSummaryCard (whichever render the event <Link>) and set prefetch={false} on every event link rendered from NearestResults. Make sure that expanding a row there never calls router.prefetch. Also (review L9) give those Nearest links referrerPolicy="no-referrer" so the event page request doesn't carry ?sort=nearest. Guard tests: links under Nearest have prefetch false + no-referrer; links in the normal Date list are unchanged.
2. M1 (MEDIUM): the signed-out /atlas runs atlas_preview() (about 0.5 s) on every request, uncached. Cache the anon payload on the server for 10 minutes (unstable_cache or 'use cache' with revalidate 600) using a cookie-less anon Supabase client, so crawlers and repeat visitors don't hit the database each time. The signed-in branch stays dynamic and unchanged. Errors are not cached, so the unavailable state can recover. Test what you can (the cache wrapper is called with the cookie-less client).
3. M2 (MEDIUM): give keyboard and screen-reader visitors a route to the teaser's places, e.g. a "Places" list button in the teaser (or a visually-hidden-until-focused list) where each place is a button "<City>, <Country>, <n> upcoming events" that opens its card instantly (no motion, keyboard rule). Same visual language as the signed-in Atlas's panel or list. Focus goes into the card, and Escape returns focus to the button that opened it.
4. M3 (MEDIUM): a Nearest course row must show the date of the session it names. Use the Atlas's own cardDates(e, data, placeKey) (src/lib/atlas/cards.ts) or the item's session date for the row's dates. Test: a course in London (5 Jan) and Leeds (12 Mar) with the visitor near Leeds shows 12 Mar.
5. L1: choosing or changing the Nearest place resets to page 1.
6. L2: after a place is chosen, move focus to the Nearest summary line (tabIndex -1) so screen readers announce it, or use a live region that already exists before the text changes.
7. L3: while Nearest is on, the results header shows the Nearest total (the events actually listed), not the server's total.
8. L4: Nearest rows must not show different facts from the Date list. If the Atlas data has no sold-out or abstract note, drop those lines rather than show defaults that contradict the event page (Level 2: decide + record; sold-out must never be shown as available when the Date list shows sold out). If that's not possible from the payload, record it as a known gap with the exact fields missing.
9. L5: the Atlas top bar has "← Directory" and the new "List" going to the same address on desktop. Keep ONE: the existing "← Directory" link, which must carry the current filters (as the new List link does). Remove "List".
10. L6: at 350 px and below, the teaser header's "Create account" overflows. Make it fit down to 320 px, e.g. a shorter label or "Sign in" only below 360 px with Create account in the card (Level 1).
11. L7: the teaser tooltip "Click for details" → copy that matches what happens (e.g. "Sign in to see them" or "Click to see more"). Plain English, no exclamation marks.
12. L8: no change, but legal/privacy.md's Nearest sentence is now true because #1 lands in the same change. Don't edit legal pages.

EXPECTED OUTCOME: all items fixed (or #8 recorded), tests added, and cd medconf-website && npx tsc --noEmit -p . && npx vitest run && npx eslint . green (0 errors). In a scratch copy production build (/private/tmp/claude-501/s/775843319550/scratchpad/fp2-copy/, port 3031): a second signed-out /atlas request is served from the cache (time it), and the teaser Places list works by keyboard (describe the steps you ran). Screenshot the teaser at 320 px.

MUST NOT: never change the database, scraper or pricing code; never edit legal pages; never run next build in the repo folder; never use ports 3005/3006; never commit; never spawn subagents; no new dependencies; no glow, gradients, glass or sparkles. The signed-in Atlas must behave exactly as before, except for the top bar change in #9.

DECISION AUTHORITY: Level 1: code layout, tests, copy within the rules. Level 2 (record): #2 cache mechanism, #3 list placement, #8 approach. Level 3 (stop): anything outside the write set.

OUTPUT FORMAT: status first; per item: change + file:line + test; timings; keyboard steps; screenshot path; SKILL APPLICATION lines; `NOT CHECKED: <list or none>`.

WRITE SET: medconf-website/src/app/atlas/page.tsx, medconf-website/src/components/atlas/** , medconf-website/src/lib/atlas/** , medconf-website/src/components/directory/** , medconf-website/src/lib/atlas-preview-cache.ts (new, optional), tests for these under medconf-website/src/**/__tests__/
PROJECT ROOT: /Users/Sushil/Documents/Documents/IMT2/Side hustle/myTalk_conference app/.claude/worktrees/medicon-redesign-planning-eb2b6a/medconf-website
DESIGN SCOPE: interaction, accessibility, performance, copy-on-page, layout
DESIGN SKILLS: read = /Users/Sushil/.claude/skills/emil-design-eng/SKILL.md, /Users/Sushil/.claude/skills/ui-ux-pro-max/SKILL.md; review = /Users/Sushil/.claude/skills/emil-design-eng/SKILL.md, /Users/Sushil/.claude/skills/ui-ux-pro-max/SKILL.md

Report one line per read skill:
SKILL APPLICATION: source = <path>; rule = "<short exact quotation>"; decision = <what it changed>; evidence = <file:line>
