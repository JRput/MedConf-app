'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { ArrowLeft, ChevronRight } from 'lucide-react'
import { atlasReturnHref } from '@/lib/atlas/return'

/**
 * "Directory › {specialty} › {title}" with a back link that returns to the
 * directory's filtered view the reader came from, not a bare `/conferences`
 * reset — checked via `document.referrer` so this only ever points back
 * into our own site, never a stranger's URL.
 */
export function Breadcrumb({
  specialty,
  title,
  anonymous = false,
  specialtyHref = null,
  fromAtlas = false,
}: {
  specialty: string | null
  title: string
  anonymous?: boolean
  /** Anonymous teaser: the public specialty page (UX Brief E §5) for this event's specialty, when one exists. */
  specialtyHref?: string | null
  /** Opened from the Atlas (?from=atlas): the back link returns to the Atlas view the reader left. */
  fromAtlas?: boolean
}) {
  const [backHref, setBackHref] = useState(fromAtlas ? '/atlas' : '/conferences')

  useEffect(() => {
    if (fromAtlas) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- reads the Atlas's in-memory address after hydration
      setBackHref(atlasReturnHref())
      return
    }
    // One-time read of a browser global (document.referrer) that isn't
    // available during SSR — there's no React state to derive this from,
    // so a mount-time effect is the correct tool here, not a smell.
    try {
      const ref = document.referrer
      if (ref && new URL(ref).origin === window.location.origin && new URL(ref).pathname.startsWith('/conferences') && !new URL(ref).pathname.match(/^\/conferences\/\d+/)) {
        setBackHref(ref.slice(window.location.origin.length))
      }
    } catch {
      // malformed/absent referrer — keep the /conferences fallback
    }
  }, [fromAtlas])

  return (
    <div className="mb-5 flex items-center justify-between gap-3">
      {/* Crumb links are mono labels; the last crumb is the event's own name, so it stays in its own case (Inter). */}
      <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-1.5 text-fg-muted sm:flex">
        <Link href={anonymous ? '/' : '/conferences'} className="inline-flex min-h-11 shrink-0 items-center rounded-sm type-mono-label outline-none focus-visible:ring-2 focus-visible:ring-ring hover-fine:hover:text-fg">
          {anonymous ? 'Home' : 'Directory'}
        </Link>
        {specialty && (
          <>
            <ChevronRight className="size-3.5 shrink-0 text-fg-subtle" aria-hidden />
            {anonymous ? (
              specialtyHref ? (
                <Link href={specialtyHref} className="inline-flex min-h-11 shrink-0 items-center rounded-sm type-mono-label outline-none focus-visible:ring-2 focus-visible:ring-ring hover-fine:hover:text-fg">
                  {specialty}
                </Link>
              ) : (
                <span className="shrink-0 type-mono-label">{specialty}</span>
              )
            ) : (
            <Link
              href={`/conferences?specialty=${encodeURIComponent(specialty)}`}
              className="inline-flex min-h-11 shrink-0 items-center rounded-sm type-mono-label outline-none focus-visible:ring-2 focus-visible:ring-ring hover-fine:hover:text-fg"
            >
              {specialty}
            </Link>
            )}
          </>
        )}
        <ChevronRight className="size-3.5 shrink-0 text-fg-subtle" aria-hidden />
        <span aria-current="page" className="min-w-0 truncate type-small font-sans normal-case text-fg-muted" title={title}>
          {title}
        </span>
      </nav>

      <Link
        href={anonymous ? '/' : backHref}
        className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-sm type-mono-label text-fg-muted outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring hover-fine:hover:text-brand-text sm:ml-auto"
      >
        <ArrowLeft className="size-4" strokeWidth={1.75} aria-hidden />
        {anonymous ? 'Back to home' : fromAtlas ? 'Back to Atlas' : 'Back to directory'}
      </Link>
    </div>
  )
}

/** The page-foot "← Back to Atlas" link: same in-memory return address as the breadcrumb's. */
export function AtlasReturnLink({ className }: { className?: string }) {
  const [href, setHref] = useState('/atlas')
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reads the Atlas's in-memory address after hydration
    setHref(atlasReturnHref())
  }, [])
  return (
    <Link href={href} className={className}>
      ← Back to Atlas
    </Link>
  )
}
