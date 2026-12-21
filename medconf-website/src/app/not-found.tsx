// src/app/not-found.tsx
//
// Root 404: poster title on Linen, one plain sentence and two actions. Home is the primary action and the second one
// goes to the public specialty tiles on the homepage, so a signed-out visitor is never sent into a gated page from
// here. Next marks a 404 response noindex by default. The same block (StatusPage) is used by the event not-found,
// the error boundary and the global error page.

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

export default function NotFound() {
  return (
    <StatusPage label="Error 404" title="Page not found" actions={<NotFoundActions />}>
      The link may be out of date, or the page has moved. Start from the homepage or browse by specialty.
    </StatusPage>
  )
}
