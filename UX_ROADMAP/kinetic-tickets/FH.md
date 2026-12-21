# Fix wave FH — design review findings on homepage mockups (review verdict FAIL: 2 HIGH)

Shared: read `UX_ROADMAP/kinetic-tickets/H-common.md` (binding) and your original ticket (H1.md or H2.md). Change ONLY what is listed for your files; keep everything else identical. Validate after: headless render at 1440×900, 1024×768, 390×844 (light+dark, fonts 1/2/3, reduce motion on/off) — no console errors, no horizontal overflow, hero CTAs inside the first viewport; `node --check` on scripts. Report a table "Finding | Fix | Evidence (file:line)", verify output, one SKILL APPLICATION line per read skill (exact quotes copied exactly incl. markdown) — read = /Users/Sushil/.claude/skills/emil-design-eng/SKILL.md, /Users/Sushil/claude-hq/skills/web-arm/web-design-guidelines/SKILL.md, /Users/Sushil/claude-hq/tools/impeccable/.claude/skills/impeccable/SKILL.md — and `NOT CHECKED:`. Never spawn subagents; never commit/push; never touch medconf-website/ or the other worker's files.

## FH1 — a-signal.html, b-poster.html (WRITE SET: those two files only)
A:
- HIGH (WCAG 2.2.2) a-signal.html ~449-453, 845-861, 939: add a visible bracketed "( PAUSE )" / "( PLAY )" control (≥44 px, aria-pressed) in the hero corner meta that stops the globe rAF + comets, the scroll-cue drip and the live-dot pulse. Alternatively the drip/pulse may stop after one cycle; the globe must have the control.
- LOW: dark theme band contrast — make the "paper" band in dark mode visibly different from ink (#0a0908 vs #131211 is invisible), e.g. a lighter warm-grey band or one light band; keep AA.
- LOW: globe underpowered in dark mode — raise front-dot alpha/size so it reads as the signature visual (no glow).
- LOW: MediConnect demo label "Preview" → "Example".
- LOW: add `@media (prefers-reduced-motion: reduce)` CSS fallback so marquee/drip/pulse stop with JS off + OS reduce motion.
- LOW: JS off: globe area empty — let the hero copy span or show a simple static (CSS) placeholder.
B:
- HIGH (WCAG 2.2.2) b-poster.html ~422, 915-925, 989-997: one visible pause control (≥44 px, aria-pressed) that stops the headline-window globe, the example-card cycle and the status-chip pulse; the card cycle also pauses on hover and focus-within; the pulse stops when the tab is hidden.
- MEDIUM: curved marquee updates SVG `startOffset` every frame (not transform/opacity). Rework to transform-based motion (e.g. rotate a group around the arc / translate pre-rendered text along a fixed path via transform) or, if impossible, throttle to a CSS animation and record the justification.
- MEDIUM: fixed "LIVE 1,857 EVENTS" chip covers content — hide the chips once the hero leaves view.
- MEDIUM: with display font 1 the poster headline fills ~75% width — let `fit()` scale UP to the available width (with a sensible max) as well as down.
- MEDIUM: dark theme headline window nearly invisible (#22201c on #131211) — give it a surface/hairline ≥3:1 against the page (teal hairline allowed).
- LOW: MediConnect "Preview" → "Example"; card crossfade ≤300 ms and drop the blur filter animation (opacity/transform only); JS off: headline window shows a static label instead of a blank pill.

## FH2 — c-departures.html, d-live-demo.html, index.html (WRITE SET: those three files only)
C and D:
- MEDIUM: mockup controls panel only collapses if loaded ≤820 px — add a `matchMedia('(max-width:820px)')` change listener so it collapses when the viewport shrinks (viewer Phone mode).
C:
- MEDIUM: board text ~10 px on 390 px phones — on phones show 3 rows, drop/merge the CITY column, keep ≥12 px.
- LOW: route progress rAF polls getBoundingClientRect every frame — replace with IntersectionObserver thresholds (or `animation-timeline: view()` with IO fallback); keep element-anchored behaviour.
- LOW: implausible example "IN 5 DAYS · ONCOLOGY CONGRESS · ABSTRACTS CLOSE IN 3 DAYS" → make WHEN months away (e.g. "IN 4 MTHS").
- LOW: lede "Four stops, from finding an event to logging it" → include connecting (e.g. "Four stops: find, track, log, connect.").
- LOW: separate clay statuses from amber early-bird-ending visually (e.g. clay as outline badge vs amber filled), text still carries meaning.
D:
- MEDIUM: drop the faux browser chrome (traffic-light dots, address pill) — show the demo UI as a bare panel on the page grid; replace the synthetic cursor with press/active states on the elements being "used"; raise the headline scale so the hero reads less template.
- MEDIUM: "COURSE" badge uses today's real purple event-type token — KEEP it (it is the live site's token, owner said keep today's colours) but make sure no other purple is introduced.
- LOW: invalid `<span class="fill">` directly inside `<ol>` — move into a wrapper or pseudo-element.
- LOW: hero step button "04 Connect" gets a small "Soon" marker.
Viewer index.html:
- LOW: bar wraps to 2–3 rows at 1024/390 — make it one row (compact labels "A","B","C","D" with full names as titles below a width, scrollable row if needed).
