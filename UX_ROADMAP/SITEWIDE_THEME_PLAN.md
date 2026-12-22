# MediCon — making every page match the new homepage (plan, 21 Dec 2026)

Status: **APPROVED 21 Dec 2026** (answers in §7). Source of the look: homepage mockup E (`mockups/homepage/e-combined.html`) as built in ticket K-HOME. Owner: "make sure the rest of the website pages matches the same themes and fonts". Inventory: read-only audit of every route and shared component (21 Dec, file:line evidence in the session record). Design skills: frontend-design, taste-skill, ui-ux-pro-max, emil-design-eng, core-components, tailwind-patterns, react-ui-patterns, web-design-guidelines, impeccable.

## 1. What the audit found
- The site is already ~90 % token-driven (`bg-surface` 210 uses, `text-fg*`), so **Linen and the black dark theme reach every page automatically** once the tokens change (K-HOME does the light tokens; dark already matches: #131211 page, #191816 cards).
- **Fonts are the real work.** Today: Figtree for all headings via `--font-display` + a base rule `h1,h2,h3,h4 { font-family: var(--font-display) }`; 10 different heading styles across the site (`type-display`, `type-h1/h2/h3`, five hand-rolled sizes, legal-page CSS, mono-label headings). `type-h3` alone has 40 uses on card titles, dialog titles and month labels — making all of those uppercase condensed would hurt readability.
- Hard-coded colours are few: the homepage ink band CSS (to move onto tokens), the legal-page placeholder highlight (`#fde68a`, breaks in dark/Linen), two `bg-white` switch thumbs, `text-white` on danger buttons, an unused `CPDBadge` with emerald/slate colours, dead `.skeleton` CSS with slate gradients. Brand logos (Google/LinkedIn) and favicons stay as they are.
- Missing pieces: no themed 404, error or loading page (Next's unstyled defaults show), no share image (OG) for links.
- PDF/CSV/ICS exports have no theme coupling (PDF uses Noto) — no change needed.

## 2. One type system for the whole site (4 levels)
| Level | Font | Case | Used for |
|---|---|---|---|
| **Poster** | Barlow Condensed 700, tight leading | UPPERCASE, one accent phrase in teal | homepage hero and section titles; **fixed page titles** (DIRECTORY, SOCIETIES, CALENDAR, SAVED, CPD LOG, SETTINGS, NOTIFICATIONS, SUBMIT AN EVENT, SIGN IN, CREATE YOUR ACCOUNT); big section titles on dashboard and landing pages |
| **Title** | Barlow Condensed 700 | Sentence case (as written) | **data titles that can be long**: event names on the event page, specialty/society landing titles ("Oncology conferences, courses and CPD events 2026–27"), dialog titles |
| **Heading** | Inter 600 | Sentence case | card titles, row titles, month labels, form section titles (today's `type-h3` and the raw 15 px row titles) |
| **Label** | JetBrains Mono, small uppercase | — | metadata, counts, chips, bracketed status chips |
Body stays Inter; numbers stay mono/tabular. **Figtree is removed** (one less font to download) — the base `h1–h4` rule switches to Inter so nothing turns condensed by accident; Barlow appears only through the poster/title utilities. Why: taste-skill "max 2–3 families", ui-ux-pro-max readability (long all-caps titles are hard to read), frontend-design "structure is information" (poster = page identity, not every heading).

Implementation: `globals.css` gets `type-poster` (clamp scale, uppercase, tracking −0.01em, line-height 0.95), `type-title` (Barlow sentence case), `type-heading` (Inter 600) and keeps `type-mono-label`; `type-display/h1/h2/h3` are re-mapped onto them so every existing use moves at once; the five hand-rolled heading sizes (BigHeading, LandingView h1, DashSection, SetupCard, NextUpCard) and the legal-page CSS are collapsed onto the utilities. `PageHeading` and `AccountPageHeader` (two duplicates) merge into one `PageHeading` with the poster title + mono count suffix (as homepage section titles).

## 3. Shared chrome and components
| Piece | Change |
|---|---|
| Header (Navbar, menu, sheet) | Tokens follow Linen; logo tile unchanged; wordmark font: see owner question 2 |
| **Footer** | Becomes an **ink band** (black in both themes, like the homepage bands) with mono column labels — gives every page the homepage's closing note |
| Cards, inputs, popovers, tables, toasts | Already tokens → Linen/black automatically; verify toast colours; card borders use the Linen border tokens |
| Ink band | `ink-band.module.css` hex values → `--ink*` tokens so every page can use one ink band |
| Empty states, dialogs, EventRow/EventCardCompact titles | Move to `type-heading` / `type-title` |
| Switch thumbs, danger `text-white`, legal highlight | Tokenise (`--fg-onbrand`, warn tokens) |
| Cleanup | Delete unused `CPDBadge`, dead `.skeleton` CSS |
| New | Themed **404**, **error** and **loading** pages (poster title, EmptyState line art, ink footer); **share image** for links (poster headline on Linen with the MC tile) |
| Motion | Same vocabulary as the homepage (reveals visible by default, press, hover-fine:hover only, reduce motion); **no** globe/marquee/sticky demo elsewhere — one signature per page (frontend-design) |

## 4. Page by page
| Page | Change |
|---|---|
| **Sign in / sign up / forgot / reset / verify** | Linen page, card on `--surface`; poster title (SIGN IN etc.) and fix today's missing `h1` (accessibility); unchanged fields, flows, Google button |
| **Onboarding** | Poster step titles; progress bar teal; same steps |
| **Dashboard (personal home "/")** | Poster greeting line ("WELCOME BACK, RAI"); section titles poster + mono suffix (as homepage); Next-up / Set-up cards use `type-title`; tiles adopt the homepage tile look (dotted texture for the Follow-type card) |
| **Directory** | Poster "DIRECTORY" + live count suffix; row titles Inter 600; filter headings mono labels (as today) |
| **Event page** | Event name in `type-title` (sentence case, Barlow); section titles poster-small; key-dates timeline, rail, fee table unchanged; teaser (signed out) matches the homepage's locked panel style |
| **Specialty / society landing pages** (public) | Closest to the homepage: poster header band with the mono count suffix, sticky month labels on Linen, ink "sign in" band before the blurred rows, ink footer |
| **Societies list** | Poster title; A–Z rail and kind chips unchanged; card titles Inter 600 |
| **Calendar** | Poster title with month in mono suffix; month labels `type-heading`; panel title `type-title` |
| **Saved, CPD log, Notifications, Contributions** | Poster titles via the merged `PageHeading`; rows/cards Inter; CPD totals stay mono |
| **Settings** | Poster title; section titles `type-heading`; switch thumbs tokenised |
| **Submit an event** | Poster title; section accordions `type-heading` |
| **Admin pages** | Tokens + merged `PageHeading` only; tables stay dense (no poster inside tables) |
| **Legal pages (privacy, terms, cookies)** | Poster page title; prose headings `type-heading`; fix the placeholder highlight for dark/Linen; long-form readability first |
| **Email unsubscribe pages** | Poster title; otherwise unchanged |
| **/design** | Updated to show the new type system, Linen, ink band |

## 5. Guardrails (unchanged)
Front end only; no change to data, queries, sign-in gate, URLs or flows; signed-out pages never gain fees/CPD/exact deadlines/venues; WCAG AA on Linen and black (recheck every text token on the new surfaces); 44 px targets; reduce motion; legal docs only if a new cookie/storage/third party appears (none planned). Fonts self-hosted via next/font.

## 6. Build order (tickets, after approval)
1. **S1 Type + tokens:** type utilities, re-map type-*, base heading rule to Inter, remove Figtree, merge PageHeading, collapse hand-rolled headings, ink tokens, cleanups. (Biggest visual change; one blind review.)
2. **S2 Chrome:** ink footer, 404/error/loading pages, share image, logo wordmark per owner choice.
3. **S3 Public pages:** auth, landing pages, event page + teaser, legal, unsubscribe.
4. **S4 Signed-in pages:** dashboard, directory, calendar, saved, CPD, notifications, contributions, settings, submit, onboarding, admin.
Each: tests/lint/build green, blind Opus design review, light + dark screenshots at 1440 and 390 for the owner.

## 7. Questions for the owner
1. Long data titles (event names, landing titles): **Barlow sentence case** (recommended) or uppercase like the homepage?
2. Logo wordmark "MediCon" (today Figtree, which is being removed): Barlow Condensed 700, Inter 700, or wait for your font ideas (keeps Figtree loaded just for the logo)?
3. Footer as a black ink band on every page (recommended)?

**Owner answers (21 Dec 2026):** 1 = Barlow sentence case, first letter capital, punctuation as written; 2 = Barlow Condensed for the wordmark, placeholder until a later font change; 3 = yes, ink footer.
