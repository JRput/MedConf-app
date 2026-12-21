# Directory page: expanding event rows + tidier filter panel (plan, 21 Dec 2026)

Status: **APPROVED 21 Dec 2026: filter option A; expanding rows option 1 (row data only, no new route — supersedes the fetch design in §3), fee summary as agreed; build D1 + D2.** Owner asks (21 Dec, with screenshots): (1) clicking an event should expand the row downwards to show more, instead of opening a new page; (2) the filter panel is too long (its bottom is only reachable at the end of the page) and the Location buttons overlap; look at 21st.dev for ideas, use the HQ web design skills and ui-ux-pro-max, report back before changing anything.

Sources: code read 21 Dec (`components/directory/FilterSidebar.tsx`, `FilterControls.tsx`, `ResultsList.tsx`, `components/domain/EventRow.tsx`, `app/conferences/[id]/page.tsx`); 21st.dev browsed live (Filter: 99+ components; Accordion: 234+) as a pattern source only (per-item licences, no code copied); skills: ui-ux-pro-max (touch targets, contrast, reduced motion, sticky nav), emil-design-eng (height animation, easing, no animation on keyboard repeats), taste-skill (one radius scale, mobile collapse explicit), frontend-design (one bold thing per page), web-design-guidelines (aria-expanded/controls, focus).

## 1. Why the panel misbehaves today
- The panel is `sticky` but taller than the window (8 sections: Date, Format, Type, Specialty, Location, Price, Society, Other) and has no scroll of its own on purpose: an earlier version scrolled inside and the search lists jumped (noted in FilterSidebar.tsx). So the lower filters are only reachable after scrolling the whole results list.
- Location overlap: the four Location buttons are forced into one row of equal widths (`flex-1 px-2`); after the font change to mono 12 px, "International 611" and "Online 585" no longer fit, so the labels run into each other.

## 2. Filter panel: three options

| | A. Collapsible sections (recommended) | B. Filter bar above results | C. Top bar + "More filters" drawer |
|---|---|---|---|
| Looks like | 21st "Filters / Clear all / chips / ▸ Stage · 1 filter" panel | Linear-style "Specialty is Oncology ×  + Add filter" | Shop-style row of dropdown buttons (Date, Specialty, Format, Location) + a drawer for the rest |
| Layout | Same left panel, much shorter | No left panel; results full width | No left panel; results full width |
| How it fixes length | Each section folds to one line showing its current choice ("Date · Next 3 months", "Specialty · 2 selected"); Date, Type and Specialty open by default; panel gets its own scroll so the bottom is always reachable | Filters live in a pop-up menu | Main filters in dropdowns, rest in a drawer |
| Discoverability for clinicians | High: everything visible by name | Lower: filters hidden behind "+ Add filter" | Medium |
| Effort / risk | Small; same filter logic | Large; new interaction | Medium |

**Recommendation: A.** It keeps what works (everything visible by name, the counts), fixes both complaints, and matches the homepage's mono labels. Details:
- Top of panel: "FILTERS [ 3 ]" + "Clear all", then the active choices as removable chips (already exist as ActiveFilterChips) so you can see and undo everything without opening sections.
- Each section header = mono label + current choice on the right + chevron; open/close remembered for the session; a section with an active filter shows a small teal dot.
- Panel height: fits the window below the header (`max-height: 100vh − header`) with its own quiet scroll. The old jumping bug came from the search lists inside a scrolling panel; fix by stopping those lists from scrolling their parent (`scrollIntoView` block "nearest" / `data-lenis-prevent`) and test it specifically.
- Location: a 2 × 2 grid (All, UK / International, Online) with the count on a second line or right-aligned, so labels never collide at any width; same treatment for Price (2 columns) and Format.
- Phones: unchanged route (the existing bottom sheet), but it reuses the same collapsible sections.

## 3. Expanding event rows

**Behaviour**
- Click anywhere on a row (except the Save button and links) → the row expands downwards in place; click again or press Escape → it closes. Only one row open at a time (keeps the list scannable). A chevron at the right shows the state.
- The event title stays a real link to the full event page, and the expanded area has an **"Open full page"** button, so nothing is lost; Cmd/Ctrl-click and middle-click still open the page in a new tab.
- The open row is kept in the address (`?open=<id>`), so Back, refresh and shared links keep it open.
- Keyboard and screen readers: the row header is a button with `aria-expanded`; focus moves into the panel only when asked; Escape closes and returns focus.
- Motion: height opens with the grid-rows technique, ~220 ms strong ease-out, content fades in 60 ms later; closing is faster (~160 ms); reduced motion = instant, no movement. The page does not jump: if the opened row would push below the fold, it scrolls gently into view.

**What the expanded card shows** (only what a signed-in user already sees on the event page)
- Left: a 3-line summary of the event (with "Read more" → full page); key dates as a short horizontal strip: abstract deadline, early-bird end, registration closes, event dates (only the ones that exist).
- Right: fees: up to 3 headline prices for today's booking phase + "N more prices on the full page"; CPD points; venue and city, or for courses the next 3 sessions with places ("+ 12 more dates").
- Footer actions: Open full page · Organiser site ↗ · Add to calendar · Save.
- Loading: the card opens instantly with a skeleton shaped like the content (no spinner), fills in when the details arrive (typically < 300 ms); details are cached so reopening is instant; an error shows "Couldn't load details · Open full page".

**How the details are fetched (one new read-only route, signed-in only)**
The directory list only carries the row facts (title, dates, place, lowest price, CPD, deadline). The extra details come from a new `GET /api/directory/event/<id>` that returns a small summary built with the same server code as the event page (same community overlay and fee rules), answers 401 when signed out (like `/api/directory`), and is never cached publicly. No database change, no scraper or pricing-logic change; prices are displayed with the existing display helpers.

**Where it applies:** the directory only. Dashboard, Saved and Calendar keep their current click-to-open behaviour (they are short lists with their own panels); can be extended later.

## 4. Build plan (after approval)
- **D1 Filter panel (option A)** — Sonnet worker, blind Opus design review. Files: directory/FilterSidebar, FilterControls, FilterSheet, ActiveFilterChips, tests.
- **D2 Expanding rows** — Opus worker (new route + accessibility + motion), blind Opus design review + a security-minded check of the new route (signed-out must get 401, nothing extra exposed). Files: directory/ResultsList, a new directory/EventExpand component, EventRow (opt-in `expandable` prop), new `app/api/directory/event/[id]/route.ts`, tests.
- Both run on the redesign branch, checked on your local site (port 3005) before anything else. D1 and D2 touch different files and can be built one after the other in about the same session.

## 5. Questions for the owner
1. Filter panel: option **A** (collapsible sections, recommended), B or C?
2. Expanded rows: **one open at a time** (recommended) or several?
3. Keep the event title as a link to the full page (recommended), or make the whole row only expand?
