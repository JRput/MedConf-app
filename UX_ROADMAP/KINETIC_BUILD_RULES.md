# Kinetic build — rules every ticket obeys

Branch `redesign/kinetic` (worktree). Website root: `medconf-website/`. Spec: `UX_ROADMAP/KINETIC_PLAN.md` (page-by-page Before/After/Why tables + owner decisions §9) and the mockup `UX_ROADMAP/mockups/kinetic-mockups.html` (open it as a file and read its CSS/JS: it is the visual reference — tokens, spacing, motion values).

## Hard fence (a breach voids the ticket)
1. **Front end only.** Never touch `medconf-scraper/`, `supabase/`, `supabase_schema.sql`, `scripts/`, `.github/`, any SQL, migration, RPC or table definition. No new database reads/writes beyond what the site already does; no change to what a query returns.
2. **No change to behaviour or flows**: same routes/URLs, same sign-in gate (`src/middleware.ts`, `src/lib/auth/gate.ts` — do not edit), same steps to sign up / save / remind / log CPD / submit, same admin-only visibility (`is_admin`), same analytics rules (nothing personal to GA). Exception granted by the owner: signed-in users see their personal home at "/" (ticket T3 only).
3. **Anonymous HTML never gains** fees, CPD points, exact deadlines, venue or booking links (teaser guarantee: `TeaserRows`, `LandingView`, `EventTeaser`, `event_preview`).
4. **Same look.** Keep today's tokens in `src/app/globals.css` (warm neutrals, deep teal `#0f766e`, light + dark) except the owner-approved colour option **C-B** (ticket T1). Fonts unchanged (Figtree / Inter / JetBrains Mono). No AI-slop patterns: no aurora/glow backgrounds, no gradient text, no glassmorphism, no particles, no tilt cards.
5. **Never**: commit, push, deploy, change Vercel/Supabase/GitHub settings, add secrets, read or print `.env.local` values, sign in to the live site, spawn subagents, run `supabase` CLI, write outside your WRITE SET.
6. **Legal moves with the code**: a new cookie / localStorage key / third-party script → update `medconf-website/legal/cookies.md` or `privacy.md` in the same ticket (only if your WRITE SET names it; otherwise report it).

## Design rules (owner's standing order + HQ web-arm ruling)
- Read before building: `/Users/Sushil/.claude/skills/ui-ux-pro-max/SKILL.md` and `/Users/Sushil/.claude/skills/emil-design-eng/SKILL.md`, plus the web-arm skills your ticket's DESIGN SKILLS line names. Prove it with one `SKILL APPLICATION:` line per read skill (source, short exact quote, decision, file:line).
- Motion tokens (defined in T1, use them, never hard-code): `--ease-out: cubic-bezier(0.23,1,0.32,1)`, `--ease-in-out: cubic-bezier(0.77,0,0.175,1)`, `--ease-drawer: cubic-bezier(0.32,0.72,0,1)`.
- Animate only `transform` and `opacity` (and `filter: blur()` ≤ 4px on public headings). Never `transition: all`. UI ≤ 300 ms; press = `scale(0.97)` 160 ms; popovers 180 ms in / 120 ms out from their trigger; exits faster than entries.
- No animation on keyboard-initiated or high-frequency actions (search, ⌘K, filter toggles, list navigation): instant or a ≤150 ms fade only.
- Hover effects only under `@media (hover: hover) and (pointer: fine)` (Tailwind: a custom variant from T1).
- Reduced motion: movement off, opacity fades kept, smooth scroll off. Content is visible without JavaScript; reveal states apply only after hydration; anything already on screen at load is shown without animation.
- Accessibility: WCAG AA contrast both themes; tap targets ≥ 44 px; visible `:focus-visible`; real `button`/`a`; menus/sheets trap focus, close on Esc and return focus.
- Copy: plain UK English, sentence case, no exclamation marks.
- Reuse existing shadcn/Radix primitives in `src/components/ui/`; no second primitive or icon library (icons: `lucide-react`).

## Quality bar
- Must stay green: `npx tsc --noEmit`, `npx vitest run` (baseline 107 files / 1,657 tests), `npm run lint` (0 errors). Add tests for new pure logic (helpers, mode selection, formatting). Do not delete or weaken a test unless the behaviour it codifies was intentionally changed by your ticket — then say which and why.
- Server components stay server components unless interactivity requires a client boundary; keep client islands small.
- Report status-first (`DONE` / `DONE_WITH_CONCERNS` / `NEEDS_CONTEXT` / `BLOCKED`), list files changed, the verify commands' tail output, SKILL APPLICATION lines, `NOT CHECKED: <list or none>`.
