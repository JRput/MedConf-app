'use client'

import Link from 'next/link'
import { cn } from '@/lib/utils'
import { formatDateRange, isOngoing } from '@/lib/format'
import { undatedLabel } from '@/lib/courses/schedule'
import { locationLine, type DirectoryEvent } from '@/lib/directory'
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
 * The mobile unit. Same five facts as EventRow, restacked for a 390px viewport:
 * the date becomes a mono line rather than a leaf block (a 56px square next to
 * a two-line title wastes a third of the width), and the title is allowed two
 * lines because truncating to one at this width loses the specialty cue that
 * usually sits at the end of a long conference name.
 */
export function EventCardCompact({
  event,
  saved = false,
  onToggleSave,
  societyCount,
  className,
}: {
  event: DirectoryEvent
  saved?: boolean
  onToggleSave?: (next: boolean) => void
  /** Upcoming-event count for event.society, when the caller has it (see SocietyChip). */
  societyCount?: number
  className?: string
}) {
  const place = locationLine(event)
  const undated = undatedLabel(event.scheduleType)
  const ongoing = !undated && !event.isOnDemand && isOngoing(event.startDate, event.endDate)

  return (
    <article
      className={cn(
        'group relative rounded-lg border border-border bg-surface p-3',
        'transition-colors duration-150',
        'active:bg-surface-hover',
        'has-[a:focus-visible]:ring-2 has-[a:focus-visible]:ring-ring has-[a:focus-visible]:ring-offset-2 has-[a:focus-visible]:ring-offset-bg',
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
        <div className="-mt-1.5 -mr-1.5 flex shrink-0 items-center">
          {/* Admin-only (renders nothing for everyone else) */}
          <FlagIcon kind="event" conferenceId={event.id} name={event.name} />
          <SaveToggle saved={saved} onToggle={onToggleSave} label={event.name} />
        </div>
      </div>

      <h3
        className={cn(
          'mt-1.5 line-clamp-2 text-[0.9375rem] font-medium leading-snug text-fg-strong',
          event.isSoldOut && 'text-fg-muted'
        )}
      >
        {event.name}
      </h3>

      {/* Society leads this line — the row's trust signal, strongest element
          here — before specialty (see SocietyChip's doc comment). */}
      {(event.society || event.specialty) && (
        <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.8125rem] text-fg-muted">
          {event.society && <SocietyChip name={event.society} count={societyCount} />}
          {event.specialty && (
            <>
              {event.society && <span aria-hidden className="text-fg-subtle">·</span>}
              <span className="truncate">{event.specialty}</span>
            </>
          )}
        </div>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1.5 text-[0.8125rem] text-fg-muted">
        <EventTypeBadge type={event.eventType} isFlagship={event.isFlagship} isOnDemand={event.isOnDemand} />
        <MayBeCancelledTag show={event.mayBeCancelled} />
        {event.format && <FormatBadge format={event.format} />}
        {place && <span className="truncate">{place}</span>}
        <CpdLabel accredited={event.cpdAccredited} points={event.cpdPoints} />
        <EarlyBirdLabel deadline={event.nextEarlyBirdDeadline} />
      </div>

      <HeadlineLine items={event.headline} className="mt-2" />

      <div className="mt-3 flex items-center justify-between gap-2 border-t border-border-subtle pt-2.5">
        <EventPrice event={event} size="md" />
        <EventStatus event={event} />
      </div>

      <Link href={event.href} className="absolute inset-0 rounded-lg outline-none">
        <span className="sr-only">{event.name}</span>
      </Link>
    </article>
  )
}
