'use client'

import Link from 'next/link'
import { cn } from '@/lib/utils'
import { locationLine, type DirectoryEvent } from '@/lib/directory'
import { isNewEvent, type WithCreatedAt } from '@/lib/directory-display'
import { isOngoing } from '@/lib/format'
import { undatedLabel } from '@/lib/courses/schedule'
import { Badge } from '@/components/ui/badge'
import { DateBlock } from './DateBlock'
import { EventTypeBadge } from './EventTypeBadge'
import { FormatBadge } from './FormatBadge'
import { EventPrice } from './EventPrice'
import { CpdLabel } from './CpdLabel'
import { SocietyChip } from './SocietyChip'
import { EventStatus } from './EventStatus'
import { SaveToggle } from './SaveToggle'
import { FlagIcon } from '@/components/admin/FlagIcon'
import { EarlyBirdLabel } from './EarlyBirdLabel'
import { HeadlineLine } from './HeadlineLine'
import { MayBeCancelledTag } from './MayBeCancelledTag'

/**
 * The one dense row, used by the directory, the dashboard lists, /saved and the calendar agenda. Same three lines
 * everywhere (EventCardCompact is the same hierarchy for narrow containers):
 *
 *   date block | 1. title (two lines, then clamp)                       | Save
 *              | 2. society · specialty · place (wraps, never cut)      | price
 *              | 3. chips: type, New, may be cancelled, format, CPD,
 *              |          early bird, status       (+ headline prices)
 *
 * Society never truncates (SocietyChip is `shrink-0`); line 2 wraps instead of ending in "…". Every fact the old
 * two-layout row showed is still here: the CPD / early-bird / status cells that used to live in the right-hand
 * column on wide screens now sit in chip line 3, so the right column is only Save and price.
 *
 * Hover (mouse only): background tint and a 2 px brand bar that grows in with transform: scaleY. Press: the whole
 * row scales to 0.995 (not while the Save button or a nested control is the thing being pressed).
 */
export function EventRow({
  event,
  saved = false,
  onToggleSave,
  societyCount,
  className,
}: {
  event: DirectoryEvent & WithCreatedAt
  saved?: boolean
  onToggleSave?: (next: boolean) => void
  /** Upcoming-event count for event.society, when the caller has it (see SocietyChip). */
  societyCount?: number
  className?: string
}) {
  const place = locationLine(event)
  // On-demand rows reuse start_date as an access deadline, not a real start —
  // "ongoing" only applies to genuine start/end spans.
  const ongoing = !event.isOnDemand && !undatedLabel(event.scheduleType) && isOngoing(event.startDate, event.endDate)
  const isNew = isNewEvent(event.createdAt)
  const hasMeta = !!(event.society || event.specialty || place)

  return (
    <div
      className={cn(
        'group relative border-b border-border-subtle px-3 py-3.5 last:border-b-0',
        'transition-[transform,background-color] duration-[160ms] ease-(--ease-out) motion-reduce:transition-none',
        'hover-fine:hover:bg-surface-hover',
        'has-[a:focus-visible]:bg-surface-hover',
        // whole-row press, unless the Save button is what is being pressed
        '[&:active:not(:has(button:active))]:scale-[0.995] motion-reduce:[&:active:not(:has(button:active))]:scale-100',
        className
      )}
    >
      {/* 2 px brand bar, mouse only; transform-only so it never reflows the row */}
      <span
        aria-hidden
        className={cn(
          'pointer-events-none absolute top-2.5 bottom-2.5 left-0 w-0.5 origin-center scale-y-0 rounded-full bg-brand',
          'transition-transform duration-200 ease-(--ease-out) motion-reduce:transition-none',
          'hover-fine:group-hover:scale-y-100'
        )}
      />

      <div className="flex items-start gap-3">
        <DateBlock startDate={event.startDate} endDate={event.endDate} ongoing={ongoing} scheduleType={event.scheduleType} />

        <div className="min-w-0 flex-1">
          {/* 1 — title */}
          <h3
            className={cn(
              'line-clamp-2 text-[0.9375rem] font-medium leading-snug text-fg-strong',
              'transition-colors duration-150 hover-fine:group-hover:text-brand-text',
              event.isSoldOut && 'text-fg-muted'
            )}
          >
            {event.name}
          </h3>

          {/* 2 — society · specialty · place. Society is the trust signal and never truncates. */}
          {hasMeta && (
            <div className="mt-1 flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[0.8125rem] text-fg-muted">
              {event.society && <SocietyChip name={event.society} count={societyCount} />}
              {event.specialty && (
                <>
                  {event.society && <Dot />}
                  <span className="min-w-0">{event.specialty}</span>
                </>
              )}
              {place && (
                <>
                  {(event.society || event.specialty) && <Dot />}
                  <span className="min-w-0">{place}</span>
                </>
              )}
            </div>
          )}

          {/* 3 — chips */}
          <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1.5 text-[0.8125rem] text-fg-muted">
            <EventTypeBadge type={event.eventType} isFlagship={event.isFlagship} isOnDemand={event.isOnDemand} />
            {isNew && <Badge variant="clay">New</Badge>}
            <MayBeCancelledTag show={event.mayBeCancelled} />
            {event.format && <FormatBadge format={event.format} />}
            <CpdLabel accredited={event.cpdAccredited} points={event.cpdPoints} />
            <EarlyBirdLabel deadline={event.nextEarlyBirdDeadline} />
            <EventStatus event={event} />
          </div>
          <HeadlineLine items={event.headline} className="mt-1.5" />
        </div>

        {/* Save on top, price below */}
        <div className="flex w-32 shrink-0 flex-col items-end gap-1">
          <div className="-mt-1 -mr-1 flex items-center">
            {/* Admin-only (renders nothing for everyone else) */}
            <FlagIcon kind="event" conferenceId={event.id} name={event.name} />
            <SaveToggle saved={saved} onToggle={onToggleSave} label={event.name} />
          </div>
          <EventPrice event={event} className="justify-end text-right" />
        </div>
      </div>

      <Link
        href={event.href}
        className="absolute inset-0 outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
      >
        <span className="sr-only">{event.name}</span>
      </Link>
    </div>
  )
}

function Dot() {
  return (
    <span aria-hidden className="shrink-0 text-fg-subtle">
      ·
    </span>
  )
}
