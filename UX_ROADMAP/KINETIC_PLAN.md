# MediCon — "Kinetic" plan: same look, more life

Status: **approved in principle by the owner (20 Dec 2026)** — decisions: colour C-B; signed-in "/" = personal home; smooth scroll full on public pages, mild elsewhere. Once approved, its decisions move into `MEDICON_REDESIGN_PRD.md` (areas 1–4).
Mockups: `UX_ROADMAP/mockups/kinetic-mockups.html` (before/after for every layout change; built from the site's real colours and fonts).
Method: every proposal was checked with the `ui-ux-pro-max` skill (UX rules, style and colour searches) and reviewed with `emil-design-eng` (Before / After / Why tables, motion rules). References studied live on 20 Dec: kovalseo.com, nitehawk.co, dakshgajjar.com. Components checked: github.com/serafimcloud/21st (21st.dev).

## 0. Ground rules (binding for the build)

1. **Front end only.** No change to the scraper, remediator, pricing code, database tables, data, sign-in gate, URLs or what each page does. Same links, same steps to sign up, save, remind, log CPD.
2. **Same look.** Today's deep teal, warm cream/grey neutrals, light and dark modes, Figtree + Inter + JetBrains Mono (fonts revisited when the owner sends ideas). No re-skin, no "AI-slop" patterns (aurora glows, gradient headline text, glass bento grids, particle heroes).
3. **Motion has a job.** Each animation is feedback, explains something, or prevents a jarring change (emil-design-eng). Things used many times a day (search, filters, menus opened by keyboard) get little or no animation.
4. **Never hide content behind animation.** Text is visible even if JavaScript fails; animations only start after the page is ready.
5. **"Reduce motion" setting:** smooth scrolling off, movement off, gentle fades kept.
6. **Speed budget:** no slower first paint; at most ~45 kB of extra JavaScript on public pages, ~25 kB on working pages; no layout shift from animation; interactions respond in under 100 ms.
7. **Privacy:** none of the proposed libraries sets cookies or browser storage, and none calls a third party. If a build step adds any, `legal/privacy.md` / `cookies.md` change in the same commit.

---

## 1. Colour — what we have and how to make it more complementary

### 1.1 Today's palette (measured from `globals.css`)

| Role | Light | Dark | Notes |
|---|---|---|---|
| Brand (buttons, links, selected) | `#0f766e` deep teal | `#0f7d74`, text `#67bdb2` | white on teal 5.5:1 ✓ |
| Background / cards | `#fcfbf8` cream, cards `#ffffff` | `#131211` / `#191816` | warm, slightly yellow neutrals |
| Text | `#1f1d19`, muted `#5f5a50` | `#efece5`, muted `#a8a294` | |
| Success | `#146c43` green-teal | `#6fc494` | |
| Warning (soon) | `#94620a` amber | `#d9a851` | |
| Danger (urgent) | `#b42318` red | `#ec8b81` | |
| Info | `#1d4ed8` blue | `#92aeee` | |
| Event types | conference navy `#1f3d63`, course purple `#5b3f91`, workshop amber-brown `#8a5312`, degree teal `#1d6b5e` | lighter versions | |
| Formats | online blue `#1a41b0`, in-person grey, hybrid teal `#0c5e58` | | |
| Unused extra | an "ink blue" brand switch (`data-accent="ink"`, localStorage `medconf-accent`) | | remove |

### 1.2 What's wrong with it
- **Teal means four things**: brand, success (hue 152°), degree badge (170°), hybrid badge (176°, identical to link colour). A teal chip could be a button, a success or a badge, so teal loses meaning.
- **Three blues compete**: info, online and conference navy.
- **No complementary colour.** Everything is teal + beige, which is why pages feel flat and static. Teal's opposite on the colour wheel is a warm red-orange. Our cream neutrals already lean warm, so a small amount of a warm "clay" completes a classic teal + clay + sand trio. The ui-ux-pro-max colour library recommends exactly this pairing ("caring teal + warm orange").

### 1.3 Options
| Option | What changes | Recommendation |
|---|---|---|
| **C-A Keep as is** | Only remove the unused ink switch | Safe, but stays flat |
| **C-B Tune + one warm accent ★** | (1) Teal = brand only. Success → clear leaf green `#1E7A36`; degree badge → plum `#7B3F78`; hybrid badge → neutral with a split icon. (2) Add **Clay** `#A8461F` text / `#B4532A` fill (dark mode `#E58A5F`), used sparingly (≤ 5 % of a screen) for "New", "Popular", the "today" marker on timelines and the active-section marker. Never used for deadlines, so it can't be confused with red. | **Recommended**: keeps the look; adds warmth and meaning |
| **C-C Tune only** | Part (1) of C-B, no clay | Cleaner, still a bit flat |

All pairs in C-B pass WCAG AA (clay text 5.7:1 on cream, 7.3:1 on dark; leaf green 5.2:1; plum 7.2:1; white on clay fill 5.0:1). The live check is in the mockup.

---

## 2. "Page structure" — what it means and whether to change it

**Page structure** = which sections a page has, their order, and how they're arranged (one column, a sidebar, bands, a sticky index). It is different from the look (colours, fonts).
**Yes, it can improve.** The references help most on the long, story-like pages: the public homepage, the event page and the specialty/society pages. The working pages (directory, CPD log, settings, calendar) keep their structure and get smaller layout fixes. Every structural change is drawn in the mockups:
- Homepage (signed out): new order and rhythm (mockup B)
- Directory row: 3-line row instead of 10 squeezed facts (mockup C)
- Event page: key-dates timeline on top, sticky section index, collapsed fee table (mockup D)
- Dashboard: "next up" first, guided empty state (mockup E)

---

## 3. What we borrow from each reference (and what we don't)

| Site | What it does (observed 20 Dec) | Borrow for MediCon | Don't borrow |
|---|---|---|---|
| **kovalseo.com** (scroll feel) | Lenis "inertia" smooth scrolling; right-edge rail with section ticks; big bold heading + small mono suffix ("What your audit GIVES YOU."); mono tags "/ label"; dotted (halftone) large type; diagram lines | Lenis on **public pages only**; the **big-heading + mono-suffix** heading style (our mono labels already fit); a **section progress rail** on long pages; "/ label" tags | Halftone type everywhere (gimmick); smooth scroll in the working pages |
| **nitehawk.co** (scroll effects) | Headings go from blurred to sharp as they enter; sticky left index (Monitor / Dispute / …) with an active bar; numbers count up; logo marquee; one accent colour | **Blur-to-sharp** reveal on public section headings (once); **sticky section index** on the event page and settings; **count-up** stats; a **society marquee** strip | The canvas particle hawk (heavy, decorative); dark-only theme |
| **dakshgajjar.com** (layout, engagement, font) | Signature draws itself; a single red line "threads" through every section as you scroll, connecting the story; alternating cream / near-black bands; huge tight uppercase headings (Archivo 800); mono body/captions ("01 / PROPERTY MANAGEMENT"); line-art illustrations | **"The thread"**: one teal line drawn on scroll that tells our story (01 Find → 02 Save → 03 Get reminded → 04 Log CPD) on the homepage, and becomes the **key-dates timeline** on event pages; **cream / ink bands** (our neutrals already match his exactly); numbered mono captions; simple line-art empty states | 200 px headings on working pages; the intro animation (slows people who came to search) |

Font note for later: Daksh pairs **Archivo** (variable, open licence) with **IBM Plex Mono**; Koval uses **Instrument Sans** + **IBM Plex Mono**. Worth considering when you send font ideas.

---

## 4. Site-wide changes

### 4.1 Header → pop-out menu (approved idea)
- **Desktop (signed in):** `[MC] MediCon` · Directory · ─ · Search pill (⌘K) · bell · **menu button** (your initials + ☰).
- **Pop-out menu** (opens from the menu button, grows from that corner in 180 ms, closes in 120 ms):
  - Top row: your name and grade; light/dark switch.
  - **Explore:** Directory, Societies, Calendar.
  - **Yours:** Dashboard, Saved (count), CPD log, Notifications (count).
  - **Contribute:** Submit an event.
  - **Admin** (admins only; same `is_admin` check as today): Moderation (badge), Source health, Flags.
  - Footer row: Settings, Sign out.
- **Signed out:** `[MC] MediCon` · Directory · Societies · Sign in · Create a free account (no menu needed on desktop).
- **Phone:** the menu slides in from the right as a full-height panel (iOS drawer curve, 300 ms) and includes the bell and the theme switch (missing from today's phone menu). Tap targets ≥ 44 px.
- **Keyboard:** Esc closes, focus stays inside while open and returns to the button on close; arrow keys move between items. Opening by keyboard is instant (no animation).
- Built on the Radix Dropdown/Sheet already in the code, so no new library. The links and their destinations are unchanged.

### 4.2 Logo (owner's instruction)
"MC" in white (Figtree 700) on today's teal rounded square, next to the wordmark "MediCon" in Figtree 600. The same mark becomes the favicon and app icon. Fonts are revisited when the owner sends ideas.

### 4.3 Motion system (tokens every component uses)
| Token | Value | Used for |
|---|---|---|
| `--ease-out` | `cubic-bezier(0.23, 1, 0.32, 1)` | entering things, press release |
| `--ease-in-out` | `cubic-bezier(0.77, 0, 0.175, 1)` | things moving on screen (tab indicator) |
| `--ease-drawer` | `cubic-bezier(0.32, 0.72, 0, 1)` | phone menu, filter sheet |
| press | `scale(0.97)`, 160 ms | every button, chip, card, row |
| popover | 180 ms in / 120 ms out, from the trigger | menus, date pickers, tooltips |
| reveal | opacity + 8 px rise (+ 4 px blur on public headings), 300 ms, once | sections entering view |
| stagger | 40 ms between items, first view only, max 6 items | lists of rows |
| hover | only on mouse/trackpad (`hover: hover`) | row tint, arrow nudge 4 px |

### 4.4 Shared pieces
- **Numbers that count** (NumberFlow): homepage stats, result counts, CPD totals, saved counts. They animate only when the number changes, and screen readers read the final number.
- **Empty states:** today they're plain text boxes. They become a small teal line drawing + one sentence + one button, all in the house style (mono caption "00 / NOTHING SAVED YET").
- **Skeletons → content:** 150 ms cross-fade instead of a hard swap.
- **Toasts** (already Sonner): consistent direction (bottom right on desktop, bottom on phone), with an Undo on reversible actions (unsave, dismiss).
- **Focus rings:** keep today's 2 px teal ring.

---

## 5. Page-by-page review (emil-design-eng format)

### 5.1 Home, signed out (layout change → mockup B)
| Before | After | Why |
| --- | --- | --- |
| Native scroll | Lenis smooth scroll (off with Reduce motion) | The kovalseo feel; public page only |
| Small mono label "CLOSING SOON" + list | Big heading + mono suffix: "Closing soon — 12 DEADLINES IN 14 DAYS" | Clear hierarchy (Koval) |
| Every section looks the same, with large empty gaps | Rhythm: cream band → near-black "ink" band for Closing soon → cream | Our neutrals already match Daksh's bands; breaks monotony |
| "How it works" = 3 static text blocks at the bottom | "The thread": a teal line draws as you scroll, linking 01 Find → 02 Save → 03 Get reminded → 04 Log CPD; moved up after the hero | Motion that explains the product (a valid purpose) |
| Stats are static numbers | Count up once when they come into view (~800 ms) | A rare moment, so delight is fine |
| Society tiles only | Add a slow society-name marquee (pauses on hover, still with Reduce motion) | Shows breadth |
| Rows appear all at once | Rise in with a 40 ms stagger, first view only; hover tints the row and nudges its arrow | Life without slowing anything |
| Search box | Unchanged (still opens sign-in) | No flow change |

### 5.2 Directory (layout change to the row → mockup C)
| Before | After | Why |
| --- | --- | --- |
| ~10 facts squeezed into one line, cut off with "…" | 3-line row: **title** (up to 2 lines) / society · place · format / date chips + CPD + price on the right | Readable; nothing cut off |
| Filter change swaps the list with no feedback | Result count ticks to the new number; list cross-fades 150 ms; no per-row motion | Filters are frequent, so only minimal motion |
| All / For you tabs with static underline | Indicator slides to the active tab (200 ms) | Shows the state change |
| Save bookmark flips instantly | Press 0.97, icon fills, toast "Saved · reminders set" with Undo | Feedback that it worked |
| No hover cue | Row tint + 2 px teal bar on the left (mouse only) | Shows what's clickable |
| Phone filters sheet | Drawer curve, drag down to close | Feels native |
| Normal scroll | Normal scroll (no Lenis) | Long working list; precision wins |

### 5.3 Event page (layout change → mockup D)
| Before | After | Why |
| --- | --- | --- |
| Key dates spread across blocks | **Key-dates timeline** under the title: Today (clay dot) → Abstracts close → Early bird ends → Starts, each with "in N days"; the line draws once on load; "Add all to calendar" | Fixes weak spot 5; the "thread" again |
| Fee table can run to 40+ rows | "Your grade" row first and highlighted, then the 6 most relevant; "Show all 48 prices" expands smoothly (250 ms) | Scannable; display only (no pricing code touched) |
| Long page, no wayfinding | Sticky section index on the left (Overview, Key dates, Fees, Sessions, Abstracts, Organiser) with an active bar that follows the scroll; on phones, a sticky row of chips | Nitehawk/Koval rail; easy jumping |
| Sidebar scrolls away | Sidebar sticks (Book, Save, Export, Share) | Primary actions always visible |
| Sections pop in flat | Section headings fade + rise once | Polish, no delay |
| Signed-out teaser: static locked list | Locked panel shimmers once; lock icon nudges on hover; same "Create a free account" call | More inviting; same gate |

### 5.4 Societies list
| Before | After | Why |
| --- | --- | --- |
| Grid of identical cards | Sticky A–Z letter index; cards lift 2 px on hover (mouse only) | Faster finding; tactile |
| "+ Follow" flips instantly | Morphs to "✓ Following" with a 2 px blur cross-fade; follower count ticks | Clear state change |
| No filter | Kind chips (Royal colleges / Specialist / International) with a sliding selection | Quick narrowing (uses existing taxonomy) |

### 5.5 Specialty and society pages (public)
| Before | After | Why |
| --- | --- | --- |
| Small heading, plain list | Big heading + mono suffix ("Oncology — 127 EVENTS IN 12 MONTHS"); count up | Same style as home |
| Month groups scroll away | Month labels stick while their events scroll | Orientation |
| Blurred rows + sign-up card | Same gate; rows reveal with stagger; Lenis smooth scroll | Consistent public feel |

### 5.6 Dashboard (layout change → mockup E)
| Before | After | Why |
| --- | --- | --- |
| Empty "Nothing saved yet" box takes the top spot | When empty: a 3-step "Get set up" card (save an event, set your specialty, subscribe your calendar) with a progress line; when not empty: **Next up** card with a live countdown to your next deadline | The first thing you see is useful |
| Long stack of same-looking lists | Sections get the big-heading + mono-suffix style; skeleton cross-fades to content | Hierarchy, smoother loading |
| Early-bird list | Clay "ends in 5 days" marker; row hover like the directory | Consistent |

### 5.7 Calendar
| Before | After | Why |
| --- | --- | --- |
| Month change swaps instantly | Slides 12 px in the direction you moved + fades (200 ms) | Spatial sense of next/previous |
| Today not emphasised | Clay ring on today | Orientation |
| Plain empty box | Line-art empty state + the two existing buttons | Weak spot 7 |
| Subscribe panel | Copy button morphs to "Copied ✓" | Feedback |

### 5.8 Saved
| Before | After | Why |
| --- | --- | --- |
| Unsave removes the row instantly | Row collapses (opacity + height, 200 ms) + toast with Undo | Nothing lost by accident |
| "Did you attend?" inline text | A compact card with Yes / No buttons (press feedback) | Clearer prompt |
| Plain empty box | Line-art empty state | Weak spot 7 |

### 5.9 CPD log
| Before | After | Why |
| --- | --- | --- |
| Totals as static zeros | Totals count up when they change | Progress feels earned |
| Add an event | Dialog grows from its button; autosave shows "Saving… → Saved ✓" | Confidence |
| Export PDF/CSV | Button shows a loading state, then "Downloaded ✓" | Feedback for a slow action |
| Plain empty state | Line-art + "Log your first event" | Weak spot 7 |

### 5.10 Settings
| Before | After | Why |
| --- | --- | --- |
| One long page | Sticky section index (Profile, Interests, Notifications, Calendar, Account) | Same rail pattern as the event page |
| "Save changes" | Saving… → Saved ✓ morph | Feedback |
| Switches | Thumb glides 160 ms | Tactile |

### 5.11 Notifications and bell
| Before | After | Why |
| --- | --- | --- |
| Bell badge appears | Badge pops in (scale 0.9 → 1, 160 ms) when a new one arrives | Noticeable, not noisy |
| Mark all as read | Unread dots fade out with a 30 ms stagger | Shows what happened |

### 5.12 Submit an event
| Before | After | Why |
| --- | --- | --- |
| Progress list on the right | Each section's tick draws when it's complete | Rewarding progress |
| Sections open/close instantly | Height + opacity 220 ms | Less jarring |

### 5.13 Sign in, sign up, onboarding
| Before | After | Why |
| --- | --- | --- |
| Onboarding steps swap | Slide 16 px in the direction of travel + fade (250 ms); progress bar fills | Sense of moving forward |
| Submit buttons | Loading state inside the button (no layout jump) | Feedback |
| Same flows, same steps | Unchanged | Ground rule 1 |

### 5.14 Admin pages
Only the header placement changes (links move into the menu's Admin group, still admin-only). No other changes.

---

## 6. Components (21st.dev check)

**What 21st is:** a marketplace of community shadcn/Tailwind components. The repo itself is MIT, but **each component has its own licence**. Many say `unknown` or `no-license` (no right to use). Its terms forbid scraping and AI training on the marketplace. **So: treat it as a pattern source; take code only from MIT items, preferably from the original upstream project.**

| Need | Pick (licence) | How |
|---|---|---|
| Animated numbers | **Number Flow** by Maxwell Barvian (`@number-flow/react`, MIT) | npm package |
| Society marquee | Magic UI **Marquee** (MIT, pure CSS) | copy from upstream Magic UI, add pause + reduced motion |
| Avatar stack (later, "Who's going") | Magic UI **Avatar Circles** (MIT) | copy from upstream |
| Sliding tab / chip indicator | pattern from "Sliding tabs" / "Animated tabs" (MIT) | write our own with `motion` |
| Header sheet menu | "Classic Header with Sheet Menu" (MIT) as reference | build on our Radix Sheet |
| Command palette | cmdk menus (MIT) as reference | we already use cmdk |
| Calendar restyle | Origin UI date-picker (MIT) as reference | same react-day-picker we use |
| Scroll reveal, thread line, section rail, progress ring, press states | — | write our own (each ~15–40 lines; better than importing) |
| **Avoid** | Liquid-glass navbars/tabs, glow "tubelight", spotlight cursor, aurora/WebGL heroes, macOS dock, anything `unknown`/`no-license` | slop or no licence |

**New libraries proposed** (all MIT, no cookies, no storage, no network calls): `motion` (loaded lazily, ~18 kB with LazyMotion), `lenis` (~4 kB, public pages only), `@number-flow/react` (~6 kB). Vetting checklist for any component: licence, upstream origin, code read in full, transform/opacity only, reduced-motion support, keyboard/focus, re-themed to our tokens in light and dark, bundle size recorded, presentational only.

---

## 7. What does NOT change
Scraper, remediator, pricing extraction, database, Supabase functions, the sign-in gate and what's locked for signed-out visitors, all URLs, all page purposes and steps, analytics rules, admin-only visibility of Flags / Moderation / Source health.

## 8. Build outline (for later, after approval)
- **K1:** motion tokens, press feedback, reveal helper, NumberFlow, logo "MC"/MediCon, colour tune (if C-B/C-C).
- **K2:** header + pop-out menu (desktop + phone + keyboard).
- **K3:** homepage (thread, bands, marquee, count-up, Lenis on public pages).
- **K4:** directory row + tabs + filter feedback.
- **K5:** event page (key-dates timeline, section rail, fee table collapse, sticky sidebar).
- **K6:** dashboard, saved, calendar, CPD log, settings, notifications, submit, onboarding, empty states.

Each phase runs on localhost against a separate test database, with light/dark + 390 px screenshots, a Reduce-motion pass, a speed check (Lighthouse) and the owner's review before anything goes to GitHub.

## 9. Owner decisions (20 Dec 2026)
1. Colour: **C-B** ("yes c-b").
2. Signed-in "/" shows the personal home ("yes").
3. Smooth scroll: full on public pages (Lenis lerp ≈ 0.09); mild on signed-in pages (lerp ≈ 0.2, never inside menus, sheets, tables or the filter panel); off with Reduce motion ("public pages and maybe mildly on other pages, not as strong").

## 9a. Original questions
1. Colour: **C-B** (tune + a little clay), C-C (tune only) or C-A (keep exactly)?
2. Signed-in users still land on the marketing homepage at "/". Should "/" show their personal home when signed in? (This changes what a page shows, so it needs your yes; it's planned in PRD area 4.)
3. Smooth scroll on the signed-in event page too, or public pages only (my recommendation: public only)?
