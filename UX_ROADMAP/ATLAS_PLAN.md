# Atlas and Near me: plan (PRD area 6)

Status: **PLAN v2, awaiting the owner's go. Nothing built.** Written 2026-12-23; revised the same day after the owner's answers and his atlas brief (§11 supersedes earlier sections where they differ).

Owner's brief (verbatim): "the feature will allow users to view what their closest events are and a globe feature where they can search and visualise conferences and events all around the world. the globe should be fluid, interactive and dynamic. users should be able to filter what they want to see, and be able to view the conference/event cards on the globe as a popup from the pins. the pins on the map/globe can be the MC logo which acts as a pin." Earlier PRD rows (2026-12-20): "events on a map, travel distance from the user's region" and "It should share ONE location engine with feature 3."

Skills used for this plan: ui-ux-pro-max (map/geographic guidance, mobile, accessibility), emil-design-eng (motion and interaction rules), HQ web-arm library (pick-ui-library, 3d-web-experience, components/interaction/motion rows), hq-foreman (tickets, reviews), 21st.dev component search.

---

## 1. What the user gets

**One place, two ways in.**

1. **Atlas**: a real 3D globe of every upcoming in-person event. Drag to spin it (it keeps a little momentum), scroll or pinch to zoom. As you zoom in, the globe smoothly flattens into a normal street map. Pins are the MC mark. Close cities merge into a numbered bubble and split apart as you zoom.
2. **Near me**: one button. It asks once for your location (or you type a town), flies the globe down to you, draws a ring around you and sorts everything by distance: "about 40 miles away".

Both live in the **directory**, as a third way to see the same results: **List · Map**. Every directory filter (specialty, dates, type, society, price, CPD, format, search text) works on the map too, because it is the same search. Change a filter and the pins update; switch back to List and the filters are still there.

**Clicking a pin** opens a card anchored to the pin:
- a city with one event shows that event's card;
- a city with many events (London has 267) shows "London · 267 events" with a scrollable list of compact event cards, sorted by date, each with Save, Add to calendar and Open.

**Results follow the map.** On a laptop a list beside the globe shows what is in view ("128 events in view"), updating as you move. Hover a row and its pin lights up; click a row and the globe flies to it. On a phone the globe fills the screen and the list is a sheet you pull up from the bottom.

**What is not on the map, and where it goes:**
- online events (595 today) have no place: a "Online events (595)" switch shows them in the list, marked Online;
- events with no city yet (about 80) appear in the list under "Place not announced".

## 2. Where it lives in the site

| Entry point | What happens |
|---|---|
| Directory: new **List · Map** switch above the results | Same filters, URL `/conferences?view=map&…` so a map view can be shared or bookmarked |
| Header menu: **Atlas** | Opens `/conferences?view=map` |
| Directory list: new sort **Nearest** | Same distance as Near me, shown on each row ("about 40 miles") |
| Dashboard: **Near you** card (later phase) | Your 3 nearest upcoming events |
| Homepage globe (signed out) | "Explore the Atlas" link → sign-in gate (see §9 decision 2) |

Signed-in only, like the directory, because event cards carry fees, CPD and exact dates (the anonymous guarantee). The optional public version (§9) would show only city bubbles with counts, which the homepage already shows.

## 3. How it looks and moves

**Style.** A custom map style built from MediCon's own colours, not a stock map:
- light: land in Linen card cream, sea a slightly deeper linen, hairline borders, sparse labels (countries when zoomed out, cities when zoomed in);
- dark: ink sea, near-black land, cream labels;
- teal pins in both, no glow, no atmosphere haze. There is just a thin rim, like the homepage globe, so it reads as the same object.

**The MC pin.** The logo mark inside a small teardrop, teal with a cream mark:
- 28 px, with a 44 px tap area;
- a count badge in mono type when a city has more than one event;
- a cluster bubble (numbers only) when cities merge.

**Motion** (emil-design-eng rules):

| Moment | Motion | Why |
|---|---|---|
| Globe at rest | very slow spin, stops the moment you touch it, never under reduced motion | shows it is alive without demanding attention |
| Drag | follows the finger, keeps momentum, eases to a stop (built into the engine) | feels physical |
| Search a place / Near me / click a list row | fly to it, about 1 s, strong ease-in-out curve | on-screen movement; keeps your sense of where you are |
| Click a cluster | zoom in to split it, 450 ms | shows what it contained |
| Card opens from a pin | 180 ms ease-out, scales from the pin (0.96 → 1) with a fade; closes faster (120 ms) | origin-aware popover, exit faster than enter |
| Hover a pin (mouse only) | scale 1.08 | feedback, never on touch |
| Selected pin | one ring pulse, then still | shows the choice, no endless animation |
| Keyboard actions | instant, no animation | Emil: never animate keyboard-initiated actions |
| Reduced motion | no spin, jumps instead of flights, fades only | motion sickness |

**Phone.** The map takes the full screen under the header, and controls sit in thumb reach at the bottom:
- the results sheet has three positions (peek "128 events in view", half, full) and can be dragged with momentum;
- a pin's card opens in that same sheet instead of a floating popup, so it is never cut off;
- 44 px targets throughout.

## 4. Near me in detail

1. Tap **Near me**. A small card says: "Use your location to sort events by distance. It is used on this device only and is never stored or sent to MediCon." with **Use my location** / **Choose a town**.
2. Only then does the browser ask permission (never on page load).
3. With permission: the globe flies to you, a ring shows the radius, and the list sorts by distance. Radius chips: 25 · 50 · 100 · 250 miles · Anywhere.
4. Refused, or no GPS: **Choose a town**, typing ahead over our own list of places (every city that has events, plus UK towns). No outside lookup service.
5. Distance: miles by default, with a km switch. It is measured to the event's city centre (venues are not mapped precisely; see §5), so it reads "about".

Your location is kept only in the page while it is open. Nothing is saved and nothing goes to our server, so there is no new personal data to store.

## 5. Data: where the pins' positions come from

The database has no coordinates today. What exists, measured on the live database on 2026-12-23:
- in person: 1,184 events, 1,080 with a city;
- hybrid: 81 events, 72 with a city;
- online: 595 events;
- format unknown: 19 events;
- 276 distinct city + country pairs, 36 rows with a city but no country;
- venue name on 883 rows, venue address on only 168, so venue-level pins are not reliable: **pins are city-level**;
- course sessions: 1,287 upcoming, 1,258 with a city, in 123 towns. Courses can pin every upcoming session (a course in 5 cities shows in 5 places);
- local-centre courses: 627 centres in 91 towns, in a private table. These come in a later phase, through a safe database function.

**Plan:** load the free **GeoNames** place list (CC BY 4.0, credit required) into a table in our database, about 130,000 towns with 1,000+ people. A database view then looks up each event's city and country automatically, so new cities the scraper adds tomorrow get a position with no extra work, and the scraper is not touched.
- Same-name towns (Richmond, Perth, Cambridge) resolve by country first, then the largest town; doubtful matches are listed on the admin Sources page.
- The directory's data gains two columns, latitude and longitude.
- A new lightweight signed-in endpoint returns every matching event's map fields in one go, under about 100 KB.

## 6. Technology

| Need | Choice | Why (and what was rejected) |
|---|---|---|
| Globe + map engine | **MapLibre GL JS 6.x** (open source, free) | One engine does the 3D globe AND the flat map, with a smooth hand-over as you zoom: the PRD's "one location engine". It has built-in clustering, popups, inertia and fly-to. **Rejected:** cobe (the HQ library's usual globe pick, 5 KB, lovely, but no zoom-in map, no clustering, no click popups); globe.gl / three.js (heavy, separate flat map needed); deck.gl (heavy for this). |
| React wrapper | Our own thin wrapper, patterns borrowed from **mapcn** (MIT, shadcn-style MapLibre components on 21st.dev: MapPopup, MapClusterLayer, markers) | Fewer dependencies. mapcn's default basemap (CARTO) needs a paid licence for commercial use, so we take its patterns, not its tiles. |
| Map tiles | **OpenFreeMap** (free, no key, no limits stated, EU processor, 7-day logs) to start, with a **self-hosted Protomaps file** as plan B | No account or key. OpenFreeMap has no uptime promise, so the code keeps the tile source in one setting and plan B is ready. MapTiler's free tier is non-commercial → rejected. |
| Place positions | GeoNames table in our database | Free, self-maintaining, credited |
| Loading | The map code loads only when someone opens the Map view (and is prefetched when they hover the switch) | Keeps every other page as fast as today. Map bundle roughly 250 KB compressed, to be measured. |
| No WebGL | Falls back to the list with a short note | Old devices still work |

21st.dev components reviewed:
- **3D Globe** (three.js);
- **Interactive Globe Explorer** (react-globe.gl, clickable pins with popovers);
- **COBE Globe / Globe Flights**;
- **World Map** (dotted SVG);
- **Location Map**;
- **mapcn** Map, MapPopup, MapClusterLayer and Marker components.

mapcn is the useful one: it is built on the same engine. We copy its patterns, and the visual design stays MediCon's.

## 7. Accessibility and quality

- The map never stands alone. The synced list is the accessible way through: every pin's events are reachable as list rows, and "128 events in view" is announced politely as the map moves.
- Popup and sheet: focus moves in, Esc closes, focus returns to the pin or row; buttons have labels; contrast is checked in both themes.
- Keyboard: arrow keys pan, +/- zoom and Tab reaches the controls (the engine's built-ins).
- Performance budget:
  - opening the Map view adds no cost to other pages;
  - first pins visible within about 1.5 s on a laptop;
  - smooth 60 fps dragging with all pins on a mid-range phone;
  - the data request is under about 100 KB.
- Tests:
  - place matching (same-name towns);
  - distance maths;
  - city grouping;
  - URL state (`view=map`, map position);
  - the anonymous guarantee: the map endpoint refuses signed-out requests;
  - a guard that the tile source is the single configured one.

## 8. Legal and privacy (same change, per §5a)

- **privacy.md:**
  - map tiles are loaded from OpenFreeMap through Cloudflare, which see your IP address and the map area you view, kept 7 days;
  - your location for Near me is used on your device only and never stored or sent.
- **cookies.md:** today it promises "we don't embed these services [maps] in our pages". This must change, to say a map is embedded on the Map view and sets no cookies. It also lists any new session storage, such as the last map position.
- **Credits on the map:** "© OpenStreetMap contributors, OpenMapTiles, OpenFreeMap". A GeoNames credit goes in the footer or on a credits line.
- Solicitor review is not needed for this (no new personal data is stored), but the legal pages are updated and dated.

## 9. Decisions for the owner (batched)

1. **Map tiles:** start on OpenFreeMap (free, no key; recommended) or self-host from day one (no third party sees visitors; more set-up)?
2. **Signed-out visitors:** add a public Atlas teaser showing city bubbles with counts only, with sign-in to open cards, or keep the Atlas signed-in only? Recommended: teaser, since it is a strong reason to sign up and shows nothing the homepage doesn't already show.
3. **Distance unit:** miles by default with a km switch (recommended for UK clinicians), or km?
4. **Place data:** OK to download the GeoNames town list (free, CC BY 4.0, about 130,000 rows) into the live database, with its credit on the site?
5. **Database changes:** OK to add the place table, the two columns in the directory view and the map endpoint's database function (dry run + undo script each time, as with the globe)?

## 10. Build plan (hq-foreman)

Every ticket follows the process used so far:
- a written ticket with its exact files;
- design skills named (ui-ux-pro-max, emil-design-eng, HQ web-arm components / interaction / motion / 3d-web-experience);
- the type check, tests, code-style check and build;
- a blind Opus design review, with fixes batched into one wave;
- your review on localhost 3005 before anything is pushed.

| Step | What | Depends on | Size |
|---|---|---|---|
| **A0 Mockup** | A clickable prototype on localhost, with the real engine, real tiles and today's real cities (no event details): globe, flatten-on-zoom, MC pins, clusters, a sample card, the phone sheet. You approve the look and feel before the build. | decision 1 | small |
| **A1 Place data** | GeoNames table, city matching in the database, latitude/longitude in the directory view, the map endpoint (signed-in only), "missing map positions" list for admins | decisions 4, 5 | medium |
| **A2 Map shell** | List · Map switch, lazy-loaded engine, MediCon light/dark map styles, credits, no-WebGL fallback, URL state | A0 approved | medium |
| **A3 Pins and cards** | MC pin, count badges, clusters, popup card / phone sheet with compact event cards (Save, Add to calendar, Open) | A1, A2 | medium |
| **A4 Synced list + filters** | List-in-view, hover/click sync, all directory filters on the map, online and no-place sections, courses pinned per session | A3 | medium |
| **A5 Near me** | Location card, permission flow, town picker, radius, distance sort, Nearest sort in the list, miles/km | A4 | medium |
| **A6 Motion and polish** | Idle spin, fly-to, cluster zoom, reduced motion, keyboard, performance pass on a phone | A5 | small |
| **A7 Entry points + legal** | Header "Atlas", homepage "Explore the Atlas", public teaser if chosen, privacy/cookies/credits | A6 | small |
| **A8 Final review** | Independent review of the whole feature (design, accessibility, privacy, performance), then push on your go | all | small |

A1 (database) and A2 (map shell) touch different files, so they can run side by side. The rest run in order. A later phase can add the dashboard "Near you" card, pins for local-centre courses and an event-page mini map.

---

## 11. Revision v2 (2026-12-23): owner's answers + the atlas brief

**Owner's answers to §9** (verbatim): "1. openfreemap is fine, but what about openstreetmap? 2. recommended 3. recommended 4. yes 5. yes". So: OpenFreeMap tiles; public Atlas teaser (city bubbles + counts, sign in to open cards); miles by default with a km switch; GeoNames town list approved; database changes approved (dry run + undo script each).

**OpenStreetMap vs OpenFreeMap.** OpenFreeMap IS OpenStreetMap data, packaged as free vector tiles we can restyle in MediCon colours. OpenStreetMap's own tile server (tile.openstreetmap.org) serves fixed-look picture tiles under a usage policy meant for light use, not for powering a product's map, and they cannot be restyled. The map credit reads "© OpenStreetMap contributors" either way.

**Brief reviewed:** `~/Downloads/conference-atlas-brief.md` (a write-up of another site's atlas; pattern only, none of its code, wording, assets or data is used). Ideas adopted, ideas improved, ideas rejected:

| Brief idea | In our plan now | Note |
|---|---|---|
| Full-screen globe page | **YES: own page `/atlas`** (was: a view inside the directory) | The globe needs the whole screen to feel fluid. The directory's "Map" switch opens `/atlas` with the same filters (shared URL format), and `/atlas` has a "List" button back. |
| Pin colour = abstract status (closing soon ≤ 14 days / open / none / closed) | **YES**, using our existing abstract rule (`lib/event/abstract-status.ts`) so map, cards and event page always agree | The MC pin is drawn as a recolourable icon, so it keeps the logo shape AND shows status. Status always also in words (tooltip, cards, legend): never colour alone. |
| Legend incl. "no abstract information" | YES | |
| Number on pin = events, merged pins add up | YES (cluster totals summed per status, not "number of cities") | |
| Merge crowded pins (the reference doesn't) | YES (already planned) | London + western Europe readable at start zoom = acceptance check |
| Group by city + country, never 0,0, unmatched flagged | YES (already planned) | |
| Hover tooltip: first event, city, "+N more", status in words | YES (mouse only; tap on phones) | |
| Click: fly in, pin lands beside the panel, chosen pin ringed, others fade | **YES, combined with the owner's "popup from the pin"**: a city with 1–3 events opens a card popup at the pin; a city with more opens a side panel (bottom sheet on phones) with the full list, camera padded so the pin stays visible beside it | |
| Event details pop-up over the map | YES: our existing summary card (dates, place, abstract status, fee summary, Save, Add to calendar, Open full page) | No new data shape: same card as the directory's expanded row |
| Filters: specialty (with counts), abstracts open, instant, camera stays | YES: specialty, **month**, abstracts open on the top bar; "More filters" opens the full directory set (type, format, society, price, CPD, search) | Counts already respect the other filters (directory facets) |
| Month timeline with count bars, 12 rolling months + "All" | **YES, new** | A conference belongs to every month it touches |
| Play the year (steps month by month, camera drifts) | YES, phase 3, off under reduced motion, camera kept between 20–35°N | |
| Totals readout ("1,152 events · 276 cities · 40 countries") + "+595 online →" | YES | Online link opens the list filtered to online |
| Zoom, reset, fullscreen, list buttons | YES | |
| Shareable URL (filters, month, city, event, camera) | YES (the reference can't) | |
| Escape closes the top-most layer; keyboard for everything | YES | |
| Spin: time-based, pauses on drag (resumes ~5 s idle), on hover, when a city is selected, while playing, above zoom 3.2; none under reduced motion | YES (refines §3) | Speed tuned slower than 3°/s if it feels busy |
| Map style "Positron" from OpenFreeMap, URL in one setting | YES, restyled in MediCon Linen / ink | Pin numbers must use a font the style provides (Noto Sans) |
| Soft glow halo + edge glow (sky) | **NO**: owner rule, no glow; a hairline rim instead, like the homepage globe | |
| Load map library only on the atlas page; loading placeholder; error screen; graphics-context-lost recovery; list fallback without WebGL | YES | |
| Send only map fields; details on demand | YES (already planned) | |
| Live database updates / "who is attending" | NO for now (MediConnect later) | |

**Filtering answer:** yes — month (timeline + any date range), specialty, abstracts open, plus everything the directory filters today (type, format, society, price, CPD, search).

**Near me on the Atlas:** a button on the Atlas (and a "Nearest" sort in the directory), as in §4.

**Acceptance checks added** (from the brief's "Done when", adapted): pin numbers add up to the in-person + hybrid total on screen for every filter combination; that total equals the list view with the same filters; London and western Europe readable at start zoom; a selected pin is never behind the panel; a copied URL restores the same view; Escape closes the top-most layer; nothing spins or flies under reduced motion; the map library loads only on /atlas; works on a real phone; unmatched cities and online events are counted and visible.

**Revised build order:**
- **A0 Mockup**: clickable /atlas prototype on localhost (real engine + tiles + today's real cities, status colours, merged pins, sample popup and panel, month bar), for the owner's look-and-feel approval.
- **Phase 1 (A1–A5)**: place data + map endpoint; /atlas page + styles + loading/fallback; MC status pins + merging + legend + tooltip; popup / side panel / phone sheet with cards; filters (specialty, month timeline, abstracts open, More filters) + totals + online link + reset/zoom/list; shareable URL; Near me.
- **Phase 2 (A6)**: spin rules, fly-to polish, keyboard, performance on a real phone, public teaser, header "Atlas" + homepage "Explore the Atlas", legal pages.
- **Phase 3 (A7)**: Play the year, fullscreen.
- **A8**: final independent review against the acceptance checks; push on the owner's go.

## 12. Owner's follow-up (2026-12-23)

- "i dont need a play the year button" → **Play the year removed** (Phase 3 is now fullscreen only).
- Near me is **part of the Atlas**: one map, one engine. The Atlas opens as the globe; the **Near me** button flies down to the user's area, where the globe has flattened into a local map with a radius ring, and the side list sorts by distance. The directory gets only a **"Nearest" sort** (distance on each row) and a **"Map"** button that opens the Atlas with the same filters. There is no separate near-me page.
- A clickable mockup of both states (globe and Near me) comes before any build.
