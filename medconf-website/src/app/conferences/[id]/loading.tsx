// src/app/conferences/[id]/loading.tsx
//
// Calm placeholder for an event page opened by URL or a link outside the directory: the breadcrumb, header, body and
// sidebar as plain bars on --surface-muted, no pulse, no spinner. Like the directory placeholder (../loading.tsx) it only
// appears after ~300 ms (.loading-delay holds it at opacity 0 first), so a fast navigation never flashes it; reduced
// motion keeps the delay and drops the fade (globals.css).

const BAR = 'rounded-md bg-surface-muted'

export default function Loading() {
  return (
    <div className="loading-delay min-h-[calc(100vh-4rem)] bg-bg" role="status" aria-live="polite">
      <span className="sr-only">Loading…</span>
      <div aria-hidden className="mx-auto max-w-[1180px] px-4 py-6 sm:px-6 sm:py-8">
        <div className={`mb-5 h-5 w-48 ${BAR}`} />

        <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="min-w-0 space-y-8">
            <div className="space-y-3">
              <div className="flex gap-2">
                <div className={`h-5 w-24 ${BAR}`} />
                <div className={`h-5 w-20 ${BAR}`} />
              </div>
              <div className={`h-9 w-4/5 ${BAR}`} />
            </div>

            <div className="space-y-2">
              <div className={`h-4 w-full ${BAR}`} />
              <div className={`h-4 w-full ${BAR}`} />
              <div className={`h-4 w-3/4 ${BAR}`} />
            </div>

            <div className="space-y-3">
              <div className={`h-6 w-32 ${BAR}`} />
              <div className="h-40 w-full rounded-lg bg-surface-muted" />
            </div>
          </div>

          <div className="hidden h-80 w-full rounded-lg bg-surface-muted lg:block" />
        </div>
      </div>
    </div>
  )
}
