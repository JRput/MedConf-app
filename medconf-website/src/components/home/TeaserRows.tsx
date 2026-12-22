// src/components/home/TeaserRows.tsx
//
// Anonymous-safe event rows for the homepage. Deliberately NOT EventRow: that
// primitive carries fee, CPD and exact-deadline strings. These rows take only
// plain strings built on the server (name, society, a date line or a relative
// deadline), so nothing else can reach the anonymous HTML or RSC payload.
// Server component; the detail page they link to is a public teaser.

import Link from 'next/link'
import { ChevronRight } from 'lucide-react'
import { Reveal } from '@/components/motion/Reveal'

export interface TeaserRow {
  id: number
  name: string
  /** Full society name (already resolved), or null. */
  society: string | null
  /** "13–15 Nov 2026" or "closes in 5 days". Never a fee, CPD or exact deadline. */
  meta: string
}

const HOVER = 'hover-fine:hover:bg-surface-hover'
// The arrow nudges 4 px on mouse hover only (touch fires false hovers); transform only, --ease-out.
const ARROW =
  'size-4 shrink-0 text-fg-subtle transition-transform duration-200 ease-[var(--ease-out)] hover-fine:group-hover:translate-x-1'

const LIST = 'overflow-hidden rounded-lg border border-border bg-surface'
const ITEM = 'border-b border-border-subtle last:border-b-0'
const ROW = 'group flex min-h-[4rem] items-center justify-between gap-4 px-4 py-3'
const NAME = 'block text-[0.9375rem] leading-snug font-medium text-fg-strong'
const META = 'mt-0.5 flex flex-wrap gap-x-2 text-[0.8125rem] text-fg-muted'

export function TeaserRows({ rows, stagger = false }: { rows: TeaserRow[]; stagger?: boolean }) {
  if (!rows.length) return null
  const items = rows.map((row) => (
    <li key={row.id} className={ITEM}>
      <Link
        href={`/conferences/${row.id}`}
        className={`${ROW} transition-colors duration-150 outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset ${HOVER}`}
      >
        <span className="min-w-0">
          <span className={NAME}>{row.name}</span>
          <span className={META}>
            {row.society && <span>{row.society}</span>}
            {row.society && <span aria-hidden>·</span>}
            <span className="type-numeric">{row.meta}</span>
          </span>
        </span>
        <ChevronRight className={ARROW} aria-hidden />
      </Link>
    </li>
  ))
  // `stagger`: rows rise in 40 ms apart the first time the list is scrolled into view (public homepage only).
  return stagger ? (
    <Reveal as="ul" stagger className={LIST}>
      {items}
    </Reveal>
  ) : (
    <ul className={LIST}>{items}</ul>
  )
}

/**
 * Stand-in rows with the exact look of TeaserRows, for a blurred "more behind sign-in" band where the real rows
 * must not be in the HTML at all (public landing pages, ticket R-T4). Generic text only, no links (nothing to
 * prefetch, nothing to follow), and the caller hides them from assistive tech (TeaserBlur / BlurOverlay).
 */
export function PlaceholderRows({ rows }: { rows: ReadonlyArray<{ name: string; meta: string }> }) {
  if (!rows.length) return null
  return (
    <ul className={LIST} data-testid="placeholder-rows">
      {rows.map((row, i) => (
        <li key={i} className={ITEM}>
          <div className={ROW}>
            <span className="min-w-0">
              <span className={NAME}>{row.name}</span>
              <span className={META}>
                <span className="type-numeric">{row.meta}</span>
              </span>
            </span>
            <ChevronRight className="size-4 shrink-0 text-fg-subtle" aria-hidden />
          </div>
        </li>
      ))}
    </ul>
  )
}
