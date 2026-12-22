# Homepage mockups — shared brief for tickets H1 and H2

WHAT: four self-contained HTML mockups of the PUBLIC (signed-out) MediCon homepage, so the owner can compare layouts in his browser before anything is built. These are planning artefacts in `UX_ROADMAP/mockups/homepage/` — NOT site code. Never touch `medconf-website/`.

READ FIRST, in full: `UX_ROADMAP/HOMEPAGE_HERO_PLAN.md` (the approved plan incl. §10 owner decisions — binding), `UX_ROADMAP/KINETIC_PLAN.md` §1 (colour C-B) and §4.3 (motion tokens), `UX_ROADMAP/mockups/kinetic-mockups.html` (the site's real colour tokens in CSS — copy them, light AND dark). Then every file in the ticket's `DESIGN SKILLS: read =` line, in full.

## Owner decisions (verbatim intent)
- Headline (all four): **"Every medical conference, just one click away."** Accent colour on "one click". Owner may want to edit later; keep it in one variable per file.
- **No search bar** in the hero (signed-out visitors cannot search). Hero CTAs: **"Create a free account"** (primary, teal) + **"Browse by specialty"** (secondary; scrolls to the specialty tiles). One label per intent, used everywhere on the page.
- How it works = **01 FIND · 02 TRACK · 03 LOG · 04 CONNECT**. 04 = **MediConnect** (badge "Coming soon"): mark Going / Interested, see who else is going (counts shown only at 3 or more), optional profiles visible only to signed-in members, send a connect request with a note. No chat. Never imply it exists today.
- Keep today's colours: deep teal brand `#0f766e` (dark `#0f7d74`, text `#67bdb2`), warm cream/grey neutrals, clay highlight `#A8461F` text / `#B4532A` fill (dark `#E58A5F` text) for highlights only — never deadlines. Deadlines: danger red / warn amber tokens as in the mockup CSS. No purple, no AI gradients, no glassmorphism, no aurora/glow blobs, no sparkles/particles-as-decoration, no gradient headline text.
- Fonts: body Inter, labels JetBrains Mono. Display font is a **toggle** in every file: (1) Figtree 800 tight (today), (2) Bebas Neue (condensed poster), (3) Barlow Condensed 700. Load from Google Fonts in the mockup (the real site self-hosts later).

## Page content (7 bands, concise; each mockup may reorder/reshape creatively but must tell visitors WHAT MediCon is and HOW it works fast)
1. Hero (fits the first viewport at 1440×900 and 390×844; max 4 text elements: headline, ≤20-word subline, CTAs, + corner meta chips). Subline: "1,857 conferences, courses and CPD events from 148 societies. Deadlines, reminders and your CPD log, in one place." (≤20 words — trim if needed). Corner meta chips: "● LIVE · 1,857 EVENTS", "UPDATED TODAY 02:17", "148 SOCIETIES"; a scroll cue.
2. Marquee band: CONGRESSES ▸ COURSES ▸ WORKSHOPS ▸ CPD ▸ ABSTRACT DEADLINES ▸ EARLY-BIRD PRICES (outline/solid alternating; pause button; static under Reduce motion).
3. How it works: 01 FIND (search 1,857 events by specialty, place, date, price) · 02 TRACK (save it; reminders for abstracts, early-bird and start dates; calendar feed) · 03 LOG (record CPD, reflections, PDF/CSV for appraisal) · 04 CONNECT (MediConnect, coming soon).
4. Feature teaser: exactly as many tiles as features (no blank cells): key-dates timeline, smart filters, reminders + calendar feed, CPD log + PDF export, follow societies & specialty alerts. Mini live UIs with **clearly labelled "Example" data** — never real fees/CPD points/exact deadlines (public-page guarantee).
5. Live now: stats (count up once), "Closing soon" rows using ONLY relative deadlines, e.g. "BASL Basic Science Retreat Meeting — British Association for the Study of the Liver — closes today"; "HCC-UK Annual Meeting — BASL — closes today"; "HUCAD Laparoscopic and Robotic Urology — European Association of Urology — closes in 10 days"; "This month 15 events" teaser with blurred rows + "Unlock the full list with a free account".
6. Browse: specialties (Anaesthetics & Critical Care 141, Medical Education & Exams 130, Oncology 127, General Practice 103, General & Minor Surgery 99, Obstetrics & Gynaecology 89, Radiology & Imaging 83, Paediatrics 67) and societies (RCGP 145, SCCM 90, ESMO 67, RSM 62, RCPsych 51, RCPath 49, RCP 44, RCPCH 43, RCSEng 35, BTS 34, AACR 32, ERS 31).
7. Closing CTA: "Your next congress is already here." + "Create a free account". Footer can be minimal.
Facts that may appear (true today): 1,857 clinical events; 148 societies; 30 specialties; 12 abstract deadlines in 14 days; 160 society feeds re-checked every morning; MediCon takes no bookings and links to the organiser to register; free account.
Example congress cities (for globe arcs / boards; public info): London, Salford, Edinburgh, Munich, Barcelona, Amsterdam, Gothenburg, Bucharest, Chicago, Singapore, Hong Kong, Beijing.

## Every mockup file must have
- A small fixed control bar (clearly "mockup chrome", visually separate): Theme Light/Dark · Display font 1/2/3 · Reduce motion On/Off. Default = the direction's intended theme.
- Today's MediCon header (logo tile "MC" white on teal + wordmark "MediCon"; signed-out links Directory · Societies · theme toggle · Sign in · Create a free account).
- Real working motion per emil-design-eng: custom easing tokens (`--ease-out: cubic-bezier(0.23,1,0.32,1)`, `--ease-in-out: cubic-bezier(0.77,0,0.175,1)`, `--ease-drawer: cubic-bezier(0.32,0.72,0,1)`); only transform/opacity (stroke-dashoffset / canvas allowed); press `scale(0.97)`; hover only under `@media (hover:hover) and (pointer:fine)`; one entrance stagger on load (≤600 ms total); animated things pause off-screen (IntersectionObserver) and when the tab is hidden; Reduce motion = movement off, fades kept, everything visible; content readable with JS off.
- WCAG AA contrast in both themes (check your pairs; report ratios for hero text, muted text, accent word, CTA); 44 px targets; visible focus; semantic headings; `lang="en-GB"`.
- Responsive: looks intentional at 1440, 1024, 390 wide. Hero ≤ 100dvh.
- Self-contained single file (inline CSS/JS; only external loads = Google Fonts). Any external script must carry SRI (`integrity` + `crossorigin`). No tracking, no storage.
- A one-line footer note: "MediCon homepage mockup <letter> · planning only · example data".
- Plain UK English, sentence case for body copy, no em dashes in new copy (humanizer), no exclamation marks.

## Process rules
- Never spawn subagents. Never commit or push. Never edit anything outside your WRITE SET. Never touch medconf-website/.
- Check your own work in a browser if you can (e.g. open the file with the Claude_Browser preview tools or a headless check); at minimum validate the HTML parses and JS has no console errors (e.g. `node --check` on extracted script).
- Report: status-first (DONE / DONE_WITH_CONCERNS / BLOCKED); what each mockup does (layout idea, signature moment, motion list); contrast ratios; one `SKILL APPLICATION: source = <path>; rule = "<exact short quotation copied exactly, including markdown>"; decision = <what it changed>; evidence = <file:line>` line per read skill; `NOT CHECKED: <list or none>`.
