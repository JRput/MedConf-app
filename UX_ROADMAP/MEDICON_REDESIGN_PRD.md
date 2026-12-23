# MediCon redesign — PRD

Status: **planning, in progress** (started 2026-12-20). Owner: Rai. Written with Claude Code as design consultant.
Branch: `claude/medicon-redesign-planning-eb2b6a` (never main until the owner approves).

This document is built one area at a time. An area is written here only after the owner approves it in chat. A later Claude Code session builds the new site from this file, phase by phase (see "Order of build").

**Ground rules for the build (binding):**
- Demo on localhost first, against a SEPARATE test Supabase project or branch — never the live database.
- Nothing reaches GitHub `main`, Vercel production or the live database until the owner approves.
- The scraper, remediator and all pricing code (`medconf-scraper/`, pricing maps, the Haiku pricing step) are out of scope. Only how prices are DISPLAYED may change.
- Every new piece of personal data, supplier, cookie, localStorage key or third-party script updates `medconf-website/legal/privacy.md` and/or `cookies.md` in the same change (CLAUDE.md §5a).
- The UX_ROADMAP standing checklist (`UX_ROADMAP/README.md`) applies to every build phase.

---

## Decisions log

| Date | Decision | Owner's words |
|---|---|---|
| 2026-12-20 | Site name is "MediCon" (capital C). | "Name: "MediCon" with a capital C." |
| 2026-12-20 | Domain medi-con.co.uk (owner is buying it); switch plan `UX_ROADMAP/DOMAIN_SWITCH.md`. | "Domain: medi-con.co.uk (I'm buying it)." |
| 2026-12-20 | New feature 1: key-dates strip on every event, one click to add all dates to the calendar. | "Key-dates strip on every event: abstracts close, early bird ends and the event starts in one line, with one click to add them all to the calendar." |
| 2026-12-20 | New feature 3: map view and "near me". | "Map view and "near me": events on a map, travel distance from the user's region." |
| 2026-12-20 | New feature 4: CPD goal tracker. | "CPD goal tracker: a yearly target with a progress ring on the home page." |
| 2026-12-20 | New feature 5: study leave and budget planner. | "Study leave and budget planner: study budget spent and left, with each event's cost." |
| 2026-12-20 | New feature: Atlas globe sharing ONE location engine with the map. | "Atlas globe (new, needs deep planning) … It should share ONE location engine with feature 3." |
| 2026-12-20 | New feature 10: "Who's going" networking (full spec in §8). | See §8 — owner's spec recorded verbatim there. |
| 2026-12-20 | Not planned now: compare events, abstract deadline board, training course finder, plain-English AI search, attendee ratings, organiser self-service. | "Not chosen (do not plan now)" |
| 2026-12-20 | In-app chat and a "verified clinician" badge come LATER, not in this build. | "In-app chat is NOT now" / "A "verified clinician" badge … comes LATER." |
| 2026-12-20 | Theme is innovative and futuristic. All frontend design, feature-look and style work uses the `ui-ux-pro-max` and `emil-design-eng` skills (every build ticket names them). First brand proposal (calendar logo, navy + mint, Plus Jakarta Sans) rejected. | "for website designs, features, styles etc. all frontend matters you must use the /ui-ux-pro-max /emil-design-eng design skills" / "the theme i am going for is innovative and futuristic." |
| 2026-12-20 | Futuristic re-skin proposal (`mockups/area1-futuristic-directions.html`) rejected. Approach is now EVOLVE, not replace: keep the current theme and colours, make every page feel more dynamic, kinetic, interactive and engaging; no "AI slop" layouts; every layout change shown in a mockup first. | "no this mockup is not good it looks like ai slop" / "make sure the current way the website looks is maintained i.e. the theme, colours. do not apply ai slop layouts. any changes to layouts produce it in the plan/mockup for me to view." |
| 2026-12-20 | Header: the many tabs move into a pop-out menu behind a menu icon. | "can this be neatened into a pop-out menu icon?" |
| 2026-12-20 | References: kovalseo.com (scroll feel), nitehawk.co (scroll animations/effects), dakshgajjar.com (page layout, engagement, font); components from github.com/serafimcloud/21st. | owner's list, 20 Dec |
| 2026-12-20 | Logo for now: wordmark "MediCon"; mark = "MC" in white text (on today's brand square). Fonts: owner will give ideas later. | "for the logo, just change the text to MediCon and the logo to MC in white text for now and i will give you font ideas later." |
| 2026-12-20 | Kinetic plan (`UX_ROADMAP/KINETIC_PLAN.md`, mockups `mockups/kinetic-mockups.html`) approved in principle ("this is good"). | "this is good." |
| 2026-12-20 | Colour option C-B: teal = brand only; success → leaf green `#1E7A36`, degree → plum `#7B3F78`, hybrid → neutral; add Clay accent (`#A8461F` text / `#B4532A` fill, dark `#E58A5F`) for highlights only, never deadlines. | "yes c-b" |
| 2026-12-20 | Signed-in users see their personal home at "/" (instead of the marketing page). | "yes" |
| 2026-12-20 | Smooth scroll: full strength on public pages; a milder version on other pages; off with Reduce motion. | "public pages and maybe mildly on other pages, not as strong?" |
| 2026-12-20 | Kinetic build runs on a separate branch (`redesign/kinetic`), on localhost, against the LIVE database using only the website's public keys (owner overrides the earlier "never the live database" rule for this test). Nothing may touch scrape collection; no migrations; no push or deploy until the owner reviews. | "run the new test site on the live database that exists … must not interfere with the actual scrape collection. just build it out in full on the separate branch and i can then review the site." |
| 2026-12-21 | Public homepage: no search bar in the signed-out hero (search needs an account); "How it works" gains 04 CONNECT teasing the upcoming networking feature, now named **MediConnect** (the "Who's going" feature); headline "Every medical conference, just one click away."; four homepage mockups (A Signal, B Poster + two new layouts), switchable, before any build. Plan: `UX_ROADMAP/HOMEPAGE_HERO_PLAN.md`. | "i dont think there is any point having the search bar if the user wont be able to search until they sign up?" / "also add 04 CONNECT (for an upcoming feature MediConnect …)" / "what about 'Every medical conference, just one click away...'" / "make 4 and test different layouts, see what works best and be creative." |
| 2026-12-21 | Homepage = mockup E (`mockups/homepage/e-combined.html`): globe hero with graticule backdrop; light background **Linen** (#F6F1E7 page, #FBF8F2 cards) site-wide; display font **Barlow Condensed 700** (option 3) site-wide; dark = black (#131211 page, #0a0908 ink bands, #191816 cards). Then the rest of the site must match the same themes and fonts — audit + plan first. | "this is good we can proceed with mockup E for the new homepage" / "hero backdrop go with graticule and use the globe" / "light background option go with linen" / "use display font 3" / "make sure the rest of the website pages matches the same themes and fonts. so review every page and feature … plan thoroughly … report back." |
| 2026-12-21 | Site-wide theme plan (`UX_ROADMAP/SITEWIDE_THEME_PLAN.md`) approved: 4-level type system; long data titles (event names, landing titles, dialog titles) in **Barlow sentence case** (as written, first letter capital, never forced upper/lower); logo wordmark **Barlow Condensed** as a placeholder (font to change later); **black ink footer** on every page. Build S1–S4 under hq-foreman with HQ web design skills. | "1. normal case, obviously with correct punctuation i.e. start with capital letter" / "2. switch to Barlow - we need to change the font later on so this can be a placeholder" / "3. yes" |
| 2026-12-21 | Directory: filter panel = **option A** (collapsible sections, active chips on top, panel fits the window with its own scroll, Location/Price as grids). Event rows **expand in place** (option 1: card built from the row's own data, no new route): key dates, fee summary (your grade price, up to 3 headline prices, range, "See all N prices" → event page Fees), CPD, venue/locations, actions Open full page / Organiser site / Add to calendar / Save; one open at a time; title still links to the full page. Plan: `UX_ROADMAP/DIRECTORY_PLAN.md`. | "i agree with the filter panel option A" / "so it would be an expandable card with basic summary of eveything, and if you want to see more details a separate page for the event" / "Build both" |
| 2026-12-20 | Owner will supply reference websites whose features should be folded into MediCon. | "i will provide you with other websites that have features i want you to incorporate into medicon in due course." |

---

## 0. Current site and journey (baseline, 20 Dec 2026)

Checked 20 Dec 2026 against the code on this branch (base `836b71f`) and the live site (signed in, admin, and signed out).

**Product:** ~1,859 clinical events (+217 non-clinical hidden by default) from 148 societies, read nightly from ~160 organiser sites. No bookings; every event links out.

**Journey today**
- Signed out: marketing homepage (search box opens the sign-in gate, counts, "Closing soon", 6 visible + blurred "This month" rows, specialty/society tiles) → event teaser (name, date, city, description; fees, CPD, deadlines, venue, links locked) → public `/specialties/<slug>` and `/societies/<code>` (10 events + blurred rest) → sign up.
- Signed in: the SAME marketing homepage, then a separate Dashboard; Directory with All / For you tabs, filter sidebar, sort, saved searches; full event page (sidebar with dates/venue/Book/Save/.ics/Share, fees with "Your grade" badge, sessions, abstracts, organiser, reminders, Attended, Follow society, related events, community notes); Societies list with Follow; Calendar (month/week/agenda + private subscribe feed); Saved; CPD log (PDF/CSV); Notifications; Settings; Submit an event; onboarding (name, specialty, grade, optional home region).
- Admin: Moderation (badge), Source health, Flags (`user_profiles.is_admin`; middleware blocks `/admin` for others).

**Code facts the redesign builds on**
- Next.js 16 / React 19 / Tailwind v4, shadcn/Radix UI kit, lucide icons, next-themes (light/dark). No map, globe, chart or animation library yet.
- Fonts today: Figtree (headings), Inter (body), JetBrains Mono (all-caps labels, dates, prices). Colours: warm-grey neutrals + deep teal `#0f766e`, plus an unused "ink blue" accent switch (stored in localStorage `medconf-accent`) — to be removed.
- Event display: ~10 separate row/card treatments (`domain/EventRow`, `domain/EventCardCompact`, `home/TeaserRows`, `landing/LandingView`, `event/EventTeaser` locked rows, calendar chips/panels, related events…). The teaser and landing rows exist on purpose: they never put fees, CPD or exact deadlines in anonymous HTML. The new single row/card must keep that guarantee (a "public" variant fed only public fields).
- Header: up to 8 links + bell + Sign out inline; collapses to a hamburger below 1,280 px; theme toggle and bell are missing from the phone menu; no account menu, no bottom tab bar. Source health / Flags only in the phone menu.
- Data: `directory_events` view (no latitude/longitude — maps need new data), anonymous data only via `home_preview`, `event_preview`, `landing_events`, `sitemap_events`. Grade-aware price already exists (`lib/grade-pricing.ts`, display only).
- Brand strings: "MedConf" on 63 lines in 46 files; `SITE_NAME` used only by the Footer. The "M" square is drawn in 3 places. Only a `favicon.ico` exists — no app icons, share images or web manifest. Old-brand storage keys: `medconf-theme`, `medconf-accent`, `medconf:recent-searches`, `medconf:name-prompt-dismissed`; cookies `mc_consent`, `mc_next`; feed file `medconf.ics`.
- Legal: cookies.md promises "we don't embed these services [maps] in our pages" — any embedded map or tile service changes that promise (Area 6).

**Weak spots (owner review, 20 Dec):** 1 crowded header / hamburger on laptops; 2 signed-in users get the marketing homepage; 3 directory rows cram ~10 facts and truncate; 4 four+ row designs; 5 key dates scattered on the event page; 6 dashboard is a long stack with an empty box on top; 7 plain-text empty states; 8 no visual identity, developer-style mono labels; 9 "MedConf" hard-coded, Gmail contact address.

---

## 1. Brand — logo, colour, fonts, tone of voice
_Pending owner approval._

## 2. Design system
_Not started._

## 3. Navigation and page structure
_Not started._

## 4. Page-by-page layouts (with mockups)
_Not started._

## 5. Key-dates strip
_Not started._

## 6. Map, near me and the Atlas globe
_Planned 2026-12-23: `UX_ROADMAP/ATLAS_PLAN.md` (awaiting the owner's decisions in its §9; nothing built)._

## 7. CPD goal tracker and study budget planner
_Not started._

## 8. Who's going (networking)
_Not started._

## 9. Rename to MediCon and move to medi-con.co.uk
_Not started._

## 10. Build plan
_Not started._

## Order of build
_Written at area 10._
