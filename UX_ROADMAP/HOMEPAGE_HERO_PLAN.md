# MediCon public homepage — plan for the mockups (draft, 2026-12-21)

Status: **plan for the owner's review**. No site code changes until the owner approves a mockup.
Brief (owner, 21 Dec): make the public landing page / hero "more engaging, punchy and eye-catching", keep the techno/futuristic feel, and make the homepage say what MediCon is and how it works, teasing the features "in an efficient, concise, succinct way". References: eydev.it, designwithblack.com, 21st.dev components. All web-arm design skills.

## 1. Design read (taste-skill §0) and dials
Design read: *public front door of a clinical directory; must feel like a precision instrument, punchy and modern, but trustworthy enough for consultants and the NHS.*
Dials: DESIGN_VARIANCE 8 · MOTION_INTENSITY 6 · VISUAL_DENSITY 4 (landing preset, +1 variance for "drastically improve"; motion held at 6 because the audience is clinical and many use NHS PCs).
Anti-default check (taste-skill 0.D; frontend-design): no purple gradients, no centred hero over a mesh, no three equal cards, no glass everywhere, no loop animations everywhere. The earlier aurora/glass board was rejected as slop; this plan keeps today's teal + clay palette and builds punch from **type scale, layout and live product motion**, not decoration.

## 2. What we take from each reference (reviewed live, 21 Dec)

| Reference | What it does | Take | Leave |
|---|---|---|---|
| **eydev.it** | Edge-to-edge uppercase Geist headline (~158 px) over a full-bleed photo; two buttons only; fixed bottom-left **live status chips** ("BOZEN 12:55", "SCHLERN −5° HEITER"); headline words stacked with a photo slotted between ("EIN / TAG … AM / BERG"); process statement bent along a **curved marquee**; light ↔ dark section flips; Lenis | Oversized uppercase headline scale; **live status chips** → "LIVE · 1,857 EVENTS · UPDATED 02:17"; stacked-word section titles; one curved marquee for "how it works"; strict 2-button hero | Landscape photo hero (tourism, not medicine); serif accents |
| **designwithblack.com** | Near-black canvas; huge condensed display type (Coign/Bebas) **layered**: 800 px "DAMN" behind tracked "GOOD WEBSITES"; mono labels in brackets "( WEB DESIGN — GRAND RAPIDS )"; **corner meta** (scroll cue bottom-left, coordinates bottom-right, one-line studio blurb bottom-centre); constellation line network; outlined/solid alternating **marquee band**; numbered services as **full-width rows** (number · big condensed title · description right); one accent word per headline in colour; side dot-nav progress; centred closing CTA | Layered hero type; **corner meta placement**; bracketed mono eyebrows (our mono labels already fit); outline/solid marquee band; **numbered rows** for the 3-step how-it-works (a real sequence, so numbering is honest); one accent word per headline (teal or clay); constellation lines reinterpreted as **flight-style route arcs** on a globe; centred closing CTA; scroll-progress rail | 3D pink object, custom cursor follower, "swagger/moxie" tone, 800 px type on phones |
| **21st.dev** (browsed Heroes 1,152 · Texts 663 · Hooks 51 · Backgrounds · Grids & Bento · Globes) | Marketplace of community components; licence per item | **Route Globe** (ham7a311, **MIT** verified): dotted canvas globe with arcs from a hub to destinations + comets, drag to spin → hero visual: arcs from the UK to this month's congress cities. **Text Decode** (scramble) → rotating key word. **Scroll Fill Headline / Blur Reveal** → section titles. **Marquee** (Magic UI, MIT). **Numbers / Stats grids** → live stats. Hooks: **useMousePositionRef** (spotlight on bento, mouse only), **useScreenSize**, **Reading Progress** (scroll rail), loop-animation hook (pausable) | Anything `unknown`/`no-license`; WebGL shader/aurora heroes; neon RGB text; vapour text |
Licence rule (unchanged): take code only from MIT/Apache items, upstream source preferred, each vetted against the checklist in KINETIC_PLAN §6 at build time.

## 3. Page structure (both mockups share it; concise: 7 bands)
1. **Hero — "the switchboard"** (fits the first viewport; max 4 text elements; taste-skill 4.7)
   - Left: 2-line display headline, one accent word, rotating key word that decodes every ~3 s.
   - ≤20-word subline. Primary CTA = **the search bar** (marketplace pattern: "the search bar is the CTA"), secondary = "Create a free account". One label per intent.
   - Right: **route globe** in teal on ink — arcs from London to the cities of this month's in-person events (from data the page already has: city names only), slow spin, drag to rotate.
   - Corner meta (Black-style): bottom-left live chips "● LIVE 1,857 EVENTS", "UPDATED TODAY 02:17", "148 SOCIETIES"; bottom-right "SCROLL ↓".
2. **Marquee band** — outlined/solid alternating condensed words: CONGRESSES ▸ COURSES ▸ WORKSHOPS ▸ CPD ▸ ABSTRACT DEADLINES ▸ EARLY-BIRD PRICES (CSS only, pause control, static under Reduce motion).
3. **How it works — 3 numbered rows** (01 FIND · 02 TRACK · 03 LOG): big condensed title left, one sentence right; hovering/scrolling a row reveals a tiny live demo (filter chips snapping, reminder bell, CPD total counting). Replaces today's 4-step thread (3 steps is tighter; the thread line becomes the row divider that draws on scroll).
4. **Feature teaser bento — exactly 5 cells** (taste-skill bento rule): Key-dates timeline (animated line) · Smart filters · Reminders + calendar feed · CPD log + PDF export · Follow societies & specialty alerts. Each cell is a **mini live UI with illustrative sample data** (never real fees/CPD/deadlines — anonymous guarantee), mouse spotlight border on fine pointers.
5. **Live now** — count-up stats strip + "Closing soon" ink band (real relative deadlines only, as today) + "This month" teaser with the existing sign-in blur.
6. **Browse** — specialty and society tiles (existing data), denser, with hover lift.
7. **Closing CTA** — centred, huge condensed: "YOUR NEXT CONGRESS IS ALREADY HERE." + one "Create a free account" button.

## 4. Two mockup directions (one HTML file, switchable)
- **A · "Signal" (recommended)** — dark ink hero (today's dark tokens), condensed display headline layered over a faint oversized "CPD" word, globe right, corner meta, Black-style rows; rest of page alternates ink/cream bands. Most punchy and futuristic.
- **B · "Poster"** — cream hero, eydev-scale uppercase headline spanning the full width with the globe sitting *inside* the headline (stacked-word layout), status chips bottom-left, curved marquee for the 3 steps. Lighter, more editorial, still bold.
- Both: light/dark toggle, Reduce-motion toggle, desktop + 390 px phone frame, today's colours (teal brand, clay highlight), today's tokens.

## 5. Type (owner reserved fonts — offered as a toggle, not a decision)
Display options in the mockup: (1) today's Figtree 800 tight (baseline), (2) **Bebas Neue**-style condensed (Black's look; ui-ux-pro-max "kinetic/poster"), (3) Barlow Condensed 700 (more readable condensed). Body stays Inter, labels JetBrains Mono. All free/OFL, self-hosted at build. Owner picks after seeing them.

## 6. Motion (emil-design-eng; review-animations)
Rare, purposeful moments only: hero entrance stagger once (≤600 ms total, ease-out token); key word decode every 3 s (pauses when hidden, static under Reduce motion, `aria-live="off"` with the full phrase in the accessible name); globe spin + arc comets (canvas, pauses off-screen and on tab hide, static under Reduce motion, lazy after first paint); marquee CSS linear; section titles fill on scroll once; row divider line draws on scroll (element-anchored per LESSONS #36); bento spotlight on fine pointers only. **No** cursor follower, no 3D object, no parallax on body text, nothing animated on the search box.

## 7. Guardrails
Anonymous guarantee (no fees/CPD/exact deadlines/venues/booking links in public HTML; bento uses sample data labelled "Example"); hero fits 100dvh, CTA visible without scroll; WCAG AA both themes; 44 px targets; LCP under today's; globe ≤ ~10 kB canvas code, no WebGL; no new cookies/storage (legal pages unchanged); copy in plain UK English, no em dashes in new copy (humanizer).

## 8. Headline copy options (owner chooses)
1. **EVERY MEDICAL CONFERENCE. / ONE [SEARCH · DEADLINE · CPD LOG] AWAY.**
2. **FIND IT. TRACK IT. / LOG THE CPD.**
3. **THE CONGRESS CALENDAR / FOR [ONCOLOGY · SURGERY · GP …].** (decodes through specialties)
Subline (≤20 words): "1,857 conferences, courses and CPD events from 148 societies. Deadlines, reminders and your CPD log in one place."

## 9. Process
Mockup = a ticket on the web lane: built by a worker with the DESIGN SKILLS read list (frontend-design, taste-skill, ui-ux-pro-max, emil-design-eng, animate, scroll-experience, core-components, humanizer), then a blind Opus design review (impeccable, web-design-guidelines, review-animations) before the owner sees it. Owner picks A or B, font and headline → then a build ticket on branch `redesign/kinetic`.

## 10. Owner decisions (21 Dec)
- No search bar in the signed-out hero. Hero CTAs: "Create a free account" (primary) + "Browse by specialty" (secondary, public pages).
- How it works = 01 FIND · 02 TRACK · 03 LOG · **04 CONNECT** — MediConnect (coming soon): mark Going/Interested, see who else is going (counts only at 3+), optional profiles visible only to signed-in members, connect requests with a note; no chat yet.
- Headline: "Every medical conference, just one click away." (accent on "one click").
- Four mockups, switchable in one viewer: A Signal, B Poster, C Departures (split-flap board of upcoming congresses), D Live demo (product window auto-playing find → track → log → connect).

## 11. Mockup E — the combination (plan, 21 Dec, for the owner's review)
Owner liked: A's globe, A's moving banner and A's last bento tile (the dotted "Follow societies" tile — assumption, to confirm); C's banner and C's "How it works" route line; D's live demo, banner and How it works. Dislikes A's warm grey (#242220); likes C/D black; light theme white is too white.
- **Signature roles (frontend-design: "Spend your boldness in one place"):** each section gets ONE moving centrepiece — hero = globe; How it works = line + demo; everything else quiet.
- **Hero:** A's split hero (headline left, teal dotted route globe right: "This month's congresses" arcs from London), status chips, one pause control for all motion. Mockup toggle "Hero: Globe / Demo" so the owner can also feel D's demo in the hero.
- **Banner:** A's outline/solid marquee on an ink band, with pause.
- **How it works = C's route line driving D's demo:** the 4-stop line (FIND → TRACK → LOG → CONNECT, Connect dashed "Coming soon") sits above a single demo panel. Desktop: the section is a sticky stage (scroll-experience "Sticky text with changing visuals"); as each station passes the reading line it lights and the panel plays that step (element-anchored, LESSONS #36; no scroll-jacking: normal scroll speed, no horizontal hijack). Stations are clickable and keyboard-focusable; autoplay only while in view; pause control; Reduce motion → static step frames, stations switch instantly. Phone: no sticky; each station is followed by its own static demo frame.
- **Also with a free account:** 3 tiles only (the demo already shows filters, saving, key dates, CPD log, MediConnect): calendar feed, PDF/CSV export for appraisal, and A's dotted "Follow societies and specialties" tile as the lead (bento rule: 3 items → 3 cells).
- **Live now:** stats count-up, A's ink "Closing soon" band (relative deadlines only), blurred "This month" teaser.
- **Browse** tiles, then the centred closing CTA.
- **Colours:** dark = C/D black (page #131211, ink bands #0a0908, cards #191816); A's #242220 dropped. Light = **Linen**: page #F6F1E7, cards #FBF8F2 (text 14.9:1, muted 6.1:1, teal link 6.8:1, teal button with white text 5.5:1, clay 5.2:1, danger 5.8:1, warn 4.7:1 — all AA). Mockup toggle to compare Today #FCFBF8 / Linen / Parchment #F2ECE0 (Parchment needs a darker warn text). If adopted on the site it is a site-wide light-theme token change.
- Fonts stay a toggle (owner to choose). Same guardrails as H-common.

- Owner 21 Dec: "good, proceed with building mockup E" + calendar note: event dates downloadable for Google Calendar and Apple Calendar (.ics) as well as the subscribable feed — shown in demo step 02 and the Calendar tile.
