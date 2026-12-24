'use client'

import * as React from 'react'
import Link from 'next/link'
import { cn } from '@/lib/utils'
import { formatDateRange, isOngoing } from '@/lib/format'
import { undatedLabel } from '@/lib/courses/schedule'
import { locationLine, type DirectoryEvent } from '@/lib/directory'
import { isNewEvent } from '@/lib/directory-display'
import { Badge } from '@/components/ui/badge'
import { EventTypeBadge } from './EventTypeBadge'
import { FormatBadge } from './FormatBadge'
import { EventPrice } from './EventPrice'
import { CpdLabel } from './CpdLabel'
import { SocietyChip } from './SocietyChip'
import { EventStatus } from './EventStatus'
import { SaveToggle } from './SaveToggle'
import { FlagIcon } from '@/components/admin/FlagIcon'
import { NotScrapableIcon } from '@/components/admin/NotScrapableIcon'
import { EarlyBirdLabel } from './EarlyBirdLabel'
import { HeadlineLine } from './HeadlineLine'
import { MayBeCancelledTag } from './MayBeCancelledTag'
import { ExpandChevron, ExpandPanel, expandPanelIds, useRowExpand, type RowExpandable } from './EventRow'

/**
 * The narrow-container form of EventRow — the same three-line hierarchy and the same chips, restacked for a 390 px
 * phone: the date becomes a mono line above the title (a 56 px block beside a two-line title wastes a third of the
 * width), line 2 is society · specialty · place, line 3 the chips (type, New, may be cancelled, format, CPD, early
 * bird, status), and the price sits in a footer. Save stays top right. Same tokens and press feel as the row.
 *
 * `expandable` (directory only, kinetic D2): same contract as EventRow's. The title becomes the link, a tap anywhere
 * else on the card opens the summary inside the card's own border, and the chevron sits after Save.
 */
export function EventCardCompact({
  event,
  saved = false,
  onToggleSave,
  societyCount,
  expandable,
  privateLink = false,
  className,
}: {
  event: DirectoryEvent
  saved?: boolean
  onToggleSave?: (next: boolean) => void
  /** Upcoming-event count for event.society, when the caller has it (see SocietyChip). */
  societyCount?: number
  expandable?: RowExpandable
  /** As EventRow's: never prefetched, no Referer (the Nearest sort, F-ATLAS-P2 #1). Absent = exactly as before. */
  privateLink?: boolean
  className?: string
}) {
  const linkProps = privateLink ? ({ prefetch: false, referrerPolicy: 'no-referrer' } as const) : {}
  const place = locationLine(event)
  const undated = undatedLabel(event.scheduleType)
  const ongoing = !undated && !event.isOnDemand && isOngoing(event.startDate, event.endDate)
  const isNew = isNewEvent(event.createdAt)
  const rootRef = React.useRef<HTMLElement | null>(null)
  const chevronRef = React.useRef<HTMLButtonElement | null>(null)
  const expand = useRowExpand(expandable, event.href, rootRef, chevronRef, privateLink)
  const open = !!expandable?.open
  const titleId = `ev-card-title-${event.id}`
  const panelId = expandPanelIds(event.id)[1]

  return (
    <article
      ref={rootRef}
      data-expanded={(expand && open) || undefined}
      onClick={expand?.onSurfaceClick}
      onAuxClick={expand?.onSurfaceAuxClick}
      onKeyDown={expand?.onKeyDown}
      className={cn(
        // expandable: no bottom padding on the card itself (the footer carries it), so the summary can run edge to edge
        'group relative rounded-lg border border-border bg-surface',
        expand ? 'px-3 pt-3' : 'p-3',
        'transition-[transform,background-color] duration-[160ms] ease-(--ease-out) motion-reduce:transition-none',
        expand
          ? cn(
              'cursor-pointer',
              // a tap on the open summary is not a press of the card
              !open && 'active:bg-surface-hover [&:active:not(:has(button:active,a:active))]:scale-[0.99] motion-reduce:[&:active:not(:has(button:active,a:active))]:scale-100'
            )
          : 'active:bg-surface-hover [&:active:not(:has(button:active))]:scale-[0.99] motion-reduce:[&:active:not(:has(button:active))]:scale-100',
        // expandable: the title link and the chevron carry their own focus rings
        !expand && 'has-[a:focus-visible]:ring-2 has-[a:focus-visible]:ring-ring has-[a:focus-visible]:ring-offset-2 has-[a:focus-visible]:ring-offset-bg',
        className
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex flex-col gap-0.5">
          <span className={cn('type-mono-label', ongoing ? 'text-warn-text' : 'text-fg-muted')}>
            {undated ?? (ongoing ? `Until ${formatDateRange(event.endDate, null)}` : formatDateRange(event.startDate, event.endDate))}
          </span>
          {/* The full span stays visible underneath once we've swapped the
              headline to "Until <end>" — otherwise the start date disappears
              entirely instead of just losing top billing. */}
          {ongoing && <span className="type-mono-label text-[0.6875rem] text-fg-subtle">{formatDateRange(event.startDate, event.endDate)}</span>}
        </div>
        <div className={cn('-mt-1.5 -mr-1.5 flex shrink-0 items-center', expand && 'gap-3')}>
          {/* Admin-only (renders nothing for everyone else) */}
          <NotScrapableIcon sourceId={event.sourceId} conferenceId={event.id} />
          <FlagIcon kind="event" conferenceId={event.id} name={event.name} />
          <SaveToggle saved={saved} onToggle={onToggleSave} label={event.name} />
          {expand && (
            <ExpandChevron
              open={open}
              instant={expandable?.instant}
              controls={panelId}
              name={event.name}
              onClick={expand.onChevronClick}
              buttonRef={chevronRef}
            />
          )}
        </div>
      </div>

      <h3
        id={expand ? titleId : undefined}
        className={cn(
          'mt-1.5 line-clamp-2 text-[0.9375rem] font-semibold leading-snug text-fg-strong',
          event.isSoldOut && 'text-fg-muted'
        )}
      >
        {expand ? (
          <Link
            href={event.href}
            {...linkProps}
            className="rounded-sm outline-none underline-offset-4 hover-fine:hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
          >
            {event.name}
          </Link>
        ) : (
          event.name
        )}
      </h3>

      {/* Society leads this line — the row's trust signal — and never truncates. */}
      {(event.society || event.specialty || place) && (
        <div className="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[0.8125rem] text-fg-muted">
          {/* At 360 px a long society name is wider than the card: it may truncate there (full name in its title). */}
          {event.society && <SocietyChip name={event.society} count={societyCount} className="max-w-full truncate" />}
          {event.specialty && (
            <>
              {event.society && <span aria-hidden className="text-fg-subtle">·</span>}
              <span>{event.specialty}</span>
            </>
          )}
          {place && (
            <>
              {(event.society || event.specialty) && <span aria-hidden className="text-fg-subtle">·</span>}
              <span>{place}</span>
            </>
          )}
        </div>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1.5 text-[0.8125rem] text-fg-muted">
        <EventTypeBadge type={event.eventType} isFlagship={event.isFlagship} isOnDemand={event.isOnDemand} />
        {isNew && <Badge variant="clay">New</Badge>}
        <MayBeCancelledTag show={event.mayBeCancelled} />
        {event.format && <FormatBadge format={event.format} />}
        <CpdLabel accredited={event.cpdAccredited} points={event.cpdPoints} />
        <EarlyBirdLabel deadline={event.nextEarlyBirdDeadline} />
        <EventStatus event={event} />
      </div>

      <HeadlineLine items={event.headline} className="mt-2" />

      <div className={cn('mt-3 flex items-center justify-between gap-2 border-t border-border-subtle pt-2.5', expand && 'pb-3')}>
        <EventPrice event={event} size="md" />
      </div>

      {expand && expandable ? (
        // Inside the card's own border: -mx cancels the side padding so the summary's tinted step runs edge to edge,
        // and its bottom corners follow the card's (radius minus the 1 px border).
        <ExpandPanel
          id={panelId}
          open={open}
          instant={expandable.instant}
          labelledBy={titleId}
          className="-mx-3 overflow-hidden rounded-b-[calc(var(--radius-lg)-1px)]"
        >
          {expandable.summary}
        </ExpandPanel>
      ) : (
        <Link
          href={event.href}
          {...linkProps}
          className="absolute inset-0 rounded-lg outline-none"
        >
          <span className="sr-only">{event.name}</span>
        </Link>
      )}
    </article>
  )
}
