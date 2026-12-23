# Ticket CAL — "Add to calendar" menu on the event page (Google Calendar, Apple Calendar, Download .ics)

TASK: Replace the event page's single "Export .ics" button (src/components/event/EventSidebar.tsx, `CalendarButton`, ~line 220) with an "Add to calendar" menu offering exactly three items, in this order and with these exact labels: "Google Calendar", "Apple Calendar", "Download .ics". Owner's words: "Add calendar buttons too" (Google and Apple calendar buttons on the event page).

EXPECTED OUTCOME:
- Trigger button label "Add to calendar" (Calendar icon + ChevronDown), same size/variant rules as today's button (`h-11 xl:h-9`, outline). It appears in exactly the cases the old button did (start_date or abstract_deadline present).
- "Google Calendar" opens Google's event template in a new tab (`https://calendar.google.com/calendar/render?action=TEMPLATE&...`, `target="_blank" rel="noopener noreferrer"`): `text` = event name; all-day `dates=YYYYMMDD/YYYYMMDD` where the end is EXCLUSIVE (last day + 1); `location` = the same place text the .ics uses (venue, city — the full page is signed-in only); `details` = a short line with the event page URL built from SITE_URL (`src/lib/site.ts`) and nothing personal. Course hubs use the same session choice the .ics uses (`nextCourseSession` in src/lib/ics.ts). If the event has no start_date (abstract-deadline-only), the Google item is not shown (the .ics still carries the deadline). Encode with URLSearchParams.
- "Apple Calendar" and "Download .ics" both call the existing `downloadIcs(conference, sessions)` (Apple Calendar opens .ics files; that is the standard route). Do not change what the .ics contains.
- New pure helper `src/lib/calendar-links.ts` exporting `googleCalendarUrl(conference, sessions?, siteUrl?) : string | null`, unit-tested (dates + exclusive end, single-day, multi-day, month/year rollover, course next session, encoding of &/#/accents, null with no start_date, no user data).
- Component test: the menu renders the three labels; the Google item is a link with target _blank and the right host; Google item absent without start_date.

CONTEXT: read src/components/event/EventSidebar.tsx, src/lib/ics.ts (fromConference, nextCourseSession, place text), src/components/ui/dropdown-menu.tsx (Radix; reuse it), src/lib/site.ts, UX_ROADMAP/KINETIC_BUILD_RULES.md (binding). The full event page is signed-in only (src/app/conferences/[id]/page.tsx returns the teaser for signed-out visitors before EventSidebar renders) — keep it that way.

CONSTRAINTS: Next.js 16, React 19, Tailwind v4, lucide-react icons, shadcn/Radix dropdown. Hover styles only as `hover-fine:hover:` (guard test enforces). 44 px tap targets on coarse pointers. Menu: keyboard operable (Radix), no animation on keyboard open beyond the existing dropdown defaults; origin-aware transform per Radix var. No new npm dependency. No third-party script; the Google item is a plain outbound link (no tracking params).

MUST DO: run `cd medconf-website && npx tsc --noEmit -p . && npx vitest run && npx eslint .` — all green (lint 0 errors). Report SKILL APPLICATION lines.

MUST NOT: never run `next build` (another worker shares this folder); never edit files outside the WRITE SET; never touch medconf-scraper/, supabase/, pricing code, src/components/home/**, src/lib/home/**, src/app/page.tsx; never commit or push; never spawn subagents.

DECISION AUTHORITY: Level 1 — file layout inside the write set, naming, test cases. Level 2 (decide + record in report) — whether Apple/ .ics share a helper, exact details text. Level 3 (stop, report) — anything needing a change outside the write set, or to the .ics content.

OUTPUT FORMAT: status first (DONE / DONE_WITH_CONCERNS / NEEDS_CONTEXT / BLOCKED), files changed, test results, decisions, then `NOT CHECKED: <list or none>`.

WRITE SET: medconf-website/src/components/event/EventSidebar.tsx, medconf-website/src/components/event/AddToCalendarMenu.tsx (new), medconf-website/src/lib/calendar-links.ts (new), medconf-website/src/lib/__tests__/calendar-links.test.ts (new), medconf-website/src/components/__tests__/add-to-calendar-menu.test.tsx (new)
PROJECT ROOT: /Users/Sushil/Documents/Documents/IMT2/Side hustle/myTalk_conference app/.claude/worktrees/medicon-redesign-planning-eb2b6a/medconf-website
DESIGN SCOPE: components, interaction, accessibility, motion
DESIGN SKILLS: read = /Users/Sushil/.claude/skills/emil-design-eng/SKILL.md, /Users/Sushil/.claude/skills/ui-ux-pro-max/SKILL.md; review = /Users/Sushil/.claude/skills/emil-design-eng/SKILL.md, /Users/Sushil/.claude/skills/ui-ux-pro-max/SKILL.md

Report one line per read skill:
SKILL APPLICATION: source = <path>; rule = "<short exact quotation>"; decision = <what it changed>; evidence = <file:line>
