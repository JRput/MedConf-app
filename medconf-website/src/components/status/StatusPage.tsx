// src/components/status/StatusPage.tsx
//
// The status block shared by the root 404 (app/not-found.tsx), the event 404 (app/conferences/[id]/not-found.tsx) and
// the error boundary (app/error.tsx): poster title on Linen, one plain sentence and the actions. The global error page
// draws the same layout inline because it replaces the root layout. NotFoundActions = Home + the public specialty tiles,
// so a signed-out visitor is never sent into a gated page from a 404.

import Link from 'next/link'
import { Button } from '@/components/ui/button'

export function StatusPage({
  label,
  title,
  children,
  actions,
}: {
  /** Mono caption above the title, e.g. "Error 404". */
  label: string
  title: string
  children: React.ReactNode
  actions: React.ReactNode
}) {
  return (
    <section className="mx-auto w-full max-w-[1320px] px-4 py-16 sm:px-6 sm:py-24">
      <p className="type-mono-label text-fg-subtle">{label}</p>
      <h1 className="type-poster mt-4 max-w-[14ch] text-fg-strong">{title}</h1>
      <p className="type-body mt-5 max-w-[52ch] text-fg-muted">{children}</p>
      <div className="mt-8 flex flex-wrap gap-3">{actions}</div>
    </section>
  )
}

/** Home + Browse by specialty, shared by both not-found pages. */
export function NotFoundActions() {
  return (
    <>
      <Button asChild size="lg">
        <Link href="/">Home</Link>
      </Button>
      <Button asChild size="lg" variant="outline">
        <Link href="/#specialties">Browse by specialty</Link>
      </Button>
    </>
  )
}
