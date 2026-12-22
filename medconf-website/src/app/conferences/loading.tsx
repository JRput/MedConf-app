// src/app/conferences/loading.tsx
//
// Calm placeholder shown while the directory streams in: a page-title bar and a few row bars on --surface-muted, no
// spinner, no shimmer. An event page has its own placeholder in [id]/loading.tsx with the same rules. It only appears
// after ~300 ms (the .loading-delay animation holds it at opacity 0 first), so fast navigations never flash it. Reduced
// motion keeps the delay and drops the fade (globals.css).
//
// Scoped to /conferences on purpose, not the app root: a root loading.tsx wraps every page in a streaming boundary, and the
// statically generated /specialties/[slug] and /societies/[code] then answered an unknown slug with 200 instead of 404.

export default function Loading() {
  return (
    <div className="loading-delay mx-auto w-full max-w-[1320px] px-4 py-10 sm:px-6" role="status" aria-live="polite">
      <span className="sr-only">Loading…</span>
      <div aria-hidden>
        <div className="h-10 w-2/3 max-w-sm rounded-md bg-surface-muted" />
        <div className="mt-3 h-4 w-1/2 max-w-md rounded bg-surface-muted" />
        <div className="mt-10 space-y-3">
          {[0, 1, 2, 3, 4].map((i) => (
            <div key={i} className="h-16 rounded-lg bg-surface-muted" />
          ))}
        </div>
      </div>
    </div>
  )
}
