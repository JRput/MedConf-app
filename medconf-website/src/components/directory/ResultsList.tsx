'use client'

import * as React from 'react'
import Link from 'next/link'
import { AlertTriangle, SearchX } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { EventRow } from '@/components/domain/EventRow'
import { EventCardCompact } from '@/components/domain/EventCardCompact'
import { visibleExpandPanel, type RowExpandable } from '@/components/domain/EventRow'
import { stopSmoothScroll } from '@/components/motion/SmoothScroll'
import { EventSummaryCard } from './EventSummaryCard'
import type { DirectoryEvent } from '@/lib/directory'
import type { DirectoryFacets } from '@/lib/directory-query'

const SCOPE_NOUN = { uk: 'UK', international: 'international', online: 'online' } as const

/**
 * Kinetic D2, one row open at a time: opening a row replaces whatever was open; closing a row clears it only if it is
 * the open one (a late close from a row that is no longer open never closes the new one).
 */
export function nextOpenId(current: number | null, id: number, open: boolean): number | null {
  if (open) return id
  return current === id ? null : current
}

/**
 * Kinetic F-D (H2): how the row that was open closes when another opens. When it sits ABOVE the clicked row its
 * collapse would pull the clicked row up by the summary's height, out from under the pointer. If the page can scroll
 * back that far, the old row closes instantly and the page scrolls up by the same amount in the same frame
 * ('keep-place': nothing on screen moves except the new row opening). Otherwise (old row below, or too close to the
 * top of the page to scroll back the whole height) it keeps the animated close.
 */
export function closePlan(
  old: { top: number; height: number } | null,
  clicked: { top: number } | null,
  scrollY: number
): 'keep-place' | 'animate' {
  if (!old || !clicked || old.height <= 0) return 'animate'
  return old.top < clicked.top && scrollY + 1 >= old.height ? 'keep-place' : 'animate'
}

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches === true
}

export function ResultsList({
  rows,
  loading,
  error,
  facets,
  savedIds,
  onToggleSave,
  onClearAll,
  onBroadenDate,
  hasDateFilter,
  scope = null,
  onRetry,
  emptyTitle,
  emptyHint,
  openId = null,
  onOpenChange,
  rowNote,
  privateLinks = false,
}: {
  rows: DirectoryEvent[]
  loading: boolean
  error: string | null
  facets: DirectoryFacets | null
  savedIds: Set<number>
  onToggleSave?: (id: number, next: boolean) => void
  onClearAll: () => void
  onBroadenDate: () => void
  hasDateFilter: boolean
  scope?: 'uk' | 'international' | 'online' | null
  onRetry: () => void
  /** Overrides the "No events match your filters" copy (the For you tab). */
  emptyTitle?: string
  emptyHint?: string
  /**
   * Kinetic D2 (directory only): the row expanded in place, and the setter. Without `onOpenChange` the rows keep their
   * whole-row link to the event page, as on every other list.
   */
  openId?: number | null
  onOpenChange?: (id: number | null) => void
  /**
   * A line above each row (the Nearest sort's "About 40 miles away", ATLAS-P2-T2), in the row's own meta style and
   * aligned with the title. Absent = the rows render exactly as before.
   */
  rowNote?: (event: DirectoryEvent) => React.ReactNode
  /**
   * The list's order reveals the visitor's area (the Nearest sort, F-ATLAS-P2 #1): every link to an event page is
   * never prefetched and carries no Referer. Absent = the links are exactly as before.
   */
  privateLinks?: boolean
}) {
  // How the last toggle was asked for: from the keyboard (or with reduced motion on) every row moves instantly,
  // including the one that closes because another opened.
  const [instant, setInstant] = React.useState(false)
  // The previously open row that must close with no transition so the clicked row keeps its place (closePlan).
  const [instantCloseId, setInstantCloseId] = React.useState<number | null>(null)
  // Where the clicked row's summary panel sat (viewport top) before the change; corrected in the commit that opens it.
  const keepPlace = React.useRef<{ id: number; top: number } | null>(null)

  // Same commit as the old row's instant collapse, before paint: scroll by however far the clicked row moved, so it
  // stays under the pointer. Lenis (smooth scroll) is stopped first so a glide in progress cannot fight the jump; it
  // re-syncs from the native scroll event.
  React.useLayoutEffect(() => {
    const keep = keepPlace.current
    keepPlace.current = null
    if (!keep || openId !== keep.id) return
    const panel = visibleExpandPanel(keep.id)
    if (!panel) return
    const shift = panel.getBoundingClientRect().top - keep.top
    if (Math.abs(shift) < 0.5) return
    stopSmoothScroll()
    window.scrollBy({ top: shift, behavior: 'instant' })
  }, [openId])

  const expandableFor = (event: DirectoryEvent): RowExpandable | undefined =>
    onOpenChange
      ? {
          open: openId === event.id,
          instant: instant || instantCloseId === event.id,
          onToggle: (next, how) => {
            let closeInstantly: number | null = null
            keepPlace.current = null
            if (next && openId !== null && openId !== event.id) {
              const oldPanel = visibleExpandPanel(openId)
              const newPanel = visibleExpandPanel(event.id)
              const o = oldPanel?.getBoundingClientRect() ?? null
              const n = newPanel?.getBoundingClientRect() ?? null
              if (closePlan(o, n, window.scrollY) === 'keep-place' && n) {
                closeInstantly = openId
                keepPlace.current = { id: event.id, top: n.top }
              }
            }
            setInstantCloseId(closeInstantly)
            setInstant(how.instant || prefersReducedMotion())
            onOpenChange(nextOpenId(openId, event.id, next))
          },
          summary: (
            <EventSummaryCard
              event={event}
              saved={savedIds.has(event.id)}
              onToggleSave={onToggleSave ? (n) => onToggleSave(event.id, n) : undefined}
              privateLinks={privateLinks}
            />
          ),
        }
      : undefined

  if (error) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-lg border border-danger-border bg-danger-subtle px-6 py-16 text-center">
        <AlertTriangle className="size-8 text-danger-text" aria-hidden />
        <p className="text-[0.9375rem] font-medium text-fg-strong">Couldn&apos;t load the directory</p>
        <p className="max-w-sm text-[0.8125rem] text-fg-muted">{error}</p>
        <Button variant="outline" size="sm" onClick={onRetry}>
          Try again
        </Button>
      </div>
    )
  }

  if (loading && rows.length === 0) {
    return <SkeletonRows />
  }

  if (!loading && rows.length === 0) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-lg border border-border bg-surface px-6 py-16 text-center">
        <SearchX className="size-8 text-fg-subtle" aria-hidden />
        <p className="text-[0.9375rem] font-medium text-fg-strong">
          {emptyTitle ?? (scope ? `No ${SCOPE_NOUN[scope]} events match your filters` : 'No events match your filters')}
        </p>
        <p className="max-w-sm text-[0.8125rem] text-fg-muted">
          {emptyHint ?? (scope ? 'Try a different location, clear a filter, or widen the date range.' : 'Try clearing a filter, or widen the date range.')}
        </p>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={onClearAll}>
            Clear all filters
          </Button>
          {hasDateFilter && (
            <Button variant="outline" size="sm" onClick={onBroadenDate}>
              Broaden dates
            </Button>
          )}
        </div>
        <Button asChild variant="ghost" size="sm">
          <Link href="/submit">Can&apos;t find it? Submit an event</Link>
        </Button>
      </div>
    )
  }

  return (
    // `@container`: EventRow/EventCardCompact must respond to the width of
    // THIS column, not the viewport — a narrow dashboard card at a wide
    // viewport needs the same compact treatment a phone gets (see EventRow's
    // doc comment + the container-query tokens in globals.css).
    // Filter / sort / page changes only dim and restore the list (150 ms opacity cross-fade). No per-row movement or
    // stagger: this is the highest-frequency action on the page.
    <div
      aria-busy={loading || undefined}
      className={cn('@container transition-opacity duration-150 ease-out', loading ? 'opacity-50' : 'opacity-100')}
    >
      <div className="hidden overflow-hidden rounded-lg border border-border bg-surface @row-sm:block">
        {rows.map((event) => {
          const row = (
            <EventRow
              key={event.id}
              event={event}
              saved={savedIds.has(event.id)}
              societyCount={event.society ? facets?.society[event.society] : undefined}
              onToggleSave={onToggleSave ? (next) => onToggleSave(event.id, next) : undefined}
              expandable={expandableFor(event)}
              privateLink={privateLinks}
              // with a note the wrapper carries the divider, so the note and its row read as one item
              className={rowNote ? 'border-b-0' : undefined}
            />
          )
          if (!rowNote) return row
          return (
            <div key={event.id} className="border-b border-border-subtle last:border-b-0">
              {/* aligned with the title: row padding (12 px) + date block (56 px) + gap (12 px) */}
              <p className="-mb-2 pt-3 pr-3 pl-20 text-[0.8125rem] text-fg-muted">{rowNote(event)}</p>
              {row}
            </div>
          )
        })}
      </div>
      <div className="space-y-2.5 @row-sm:hidden">
        {rows.map((event) => {
          const card = (
            <EventCardCompact
              key={event.id}
              event={event}
              saved={savedIds.has(event.id)}
              societyCount={event.society ? facets?.society[event.society] : undefined}
              onToggleSave={onToggleSave ? (next) => onToggleSave(event.id, next) : undefined}
              expandable={expandableFor(event)}
              privateLink={privateLinks}
            />
          )
          if (!rowNote) return card
          return (
            <div key={event.id} className="space-y-1">
              <p className="px-1 text-[0.8125rem] text-fg-muted">{rowNote(event)}</p>
              {card}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function SkeletonRows() {
  return (
    <div className="space-y-2.5">
      {Array.from({ length: 6 }).map((_, i) => (
        <div key={i} className="flex items-center gap-4 rounded-lg border border-border bg-surface p-3">
          <Skeleton className="size-14 shrink-0 rounded-md" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-3.5 w-3/5" />
            <Skeleton className="h-3 w-2/5" />
          </div>
          <Skeleton className="h-3.5 w-14 shrink-0" />
        </div>
      ))}
    </div>
  )
}
