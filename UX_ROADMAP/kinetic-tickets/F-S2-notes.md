Review R-S2 (blind Opus, PASS_WITH_NOTES, target 0f3e592). Notes to fix in the next fix wave (batched with S3 review notes):
- M1 globals.css ~717-719 `.loading-delay`: the global reduced-motion block (~648-654, `animation-delay: 0ms !important` on `*`) cancels the 300 ms delay, so reduced-motion users get an instant flash. Add in the reduced-motion block `.loading-delay { animation-delay: 300ms !important; animation-duration: 1ms !important; }` + test.
- M2 global-error.tsx ~13,26: dark mode relies on an inline script that React 19 does not run when global-error mounts client-side. Add a `useLayoutEffect` toggling `.dark` from `prefers-color-scheme` (keep the script for server render) or a `<style>` with a `@media (prefers-color-scheme: dark)` token block.
- L1 app/conferences/[id]/loading.tsx: pulsing Skeleton with no delay (event pages flash). Align to `.loading-delay`, no pulse; fix the comment in conferences/loading.tsx:3.
- L2 /specialties/[slug] and /societies/[code] metadata override openGraph/twitter without images (`card: 'summary'`). Add the site share image (`summary_large_image`).
- L3 opengraph-image.tsx:9,75 hard-codes "MediCon" → use SITE_NAME.
- L5 move StatusPage/NotFoundActions out of app/not-found.tsx into components/status/StatusPage.tsx.
- L7 app/not-found.tsx: export metadata title "Page not found".
- L8 conferences/loading.tsx:13 screen-reader text "Loading…" (ellipsis).
- Not fixing: L4 footer hairline on Linen (accept hard edge, update comment), L6 Tailwind `font-display` utility still emitted (0 users; type-system guard covers className).
