'use client'

// The compact Atlas event card (approved mockup: date block, name, dates · specialty, type, abstract status in words,
// format), with REAL actions: Save through the site's one save hook (useSaved, called ONCE by the page and passed
// down here through context, so a list of 267 cards does not start 267 fetches), Add to calendar through the shared
// CalendarMenu (+ googleCalendarUrlForEvent / downloadIcsFeed, exactly as the directory card), Open = the event page
// (never prefetched, no Referer).

import * as React from 'react'
import Link from 'next/link'
import { ArrowRight, Bookmark } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { DateBlock } from '@/components/domain/DateBlock'
import { EventTypeBadge } from '@/components/domain/EventTypeBadge'
import { FormatBadge } from '@/components/domain/FormatBadge'
import { MayBeCancelledTag } from '@/components/domain/MayBeCancelledTag'
import { CalendarMenu } from '@/components/event/AddToCalendarMenu'
import { googleCalendarUrlForEvent } from '@/lib/calendar-links'
import { downloadIcsFeed, icsFeedCount } from '@/lib/ics'
import { undatedLabel } from '@/lib/courses/schedule'
import type { AtlasData } from '@/lib/atlas/data'
import { abstractBadge, cardDates, dateLine, eventHref, icsFileName, toDirectoryEvent } from '@/lib/atlas/cards'
import { distanceWords, type Units } from '@/lib/atlas/distance'
import type { EventType } from '@/lib/types'

export interface AtlasCardContextValue {
  data: AtlasData
  today: string
  units: Units
  isSaved: (id: number) => boolean
  toggleSave: (id: number) => void
}

export const AtlasCardContext = React.createContext<AtlasCardContextValue | null>(null)

const DOT: Record<string, string> = {
  closing: 'bg-[var(--atlas-closing)]',
  open: 'bg-[var(--atlas-open)]',
  none: 'border border-fg-subtle',
  closed: 'bg-[var(--atlas-closed)]',
}

const ACTION =
  'press inline-flex h-11 items-center gap-1.5 rounded-md px-2 text-[0.8125rem] font-medium outline-none pointer-fine:h-9 ' +
  'transition-colors duration-150 hover-fine:hover:bg-surface-hover focus-visible:ring-2 focus-visible:ring-ring'

export function AtlasEventCard({
  eventIdx,
  placeKey = null,
  miles = null,
  showCity = false,
  compact = false,
  flash = false,
}: {
  eventIdx: number
  /** the city this card is listed under (a course then shows its next session there) */
  placeKey?: string | null
  /** distance from the Near me point to that city, when Near me is on */
  miles?: number | null
  /** add the city to the meta line (lists that mix cities) */
  showCity?: boolean
  /** popup: two-line title, specialty on the date line */
  compact?: boolean
  /** briefly highlighted (opened from search or a shared link) */
  flash?: boolean
}) {
  const ctx = React.useContext(AtlasCardContext)
  if (!ctx) throw new Error('AtlasEventCard needs AtlasCardContext')
  return AtlasEventCardView({ ...ctx, eventIdx, placeKey, miles, showCity, compact, flash })
}

/** The card itself: a plain function of its inputs (no hooks), so the action wiring is testable without a DOM. */
export function AtlasEventCardView({
  data,
  today,
  units,
  isSaved,
  toggleSave,
  eventIdx,
  placeKey = null,
  miles = null,
  showCity = false,
  compact = false,
  flash = false,
}: AtlasCardContextValue & {
  eventIdx: number
  placeKey?: string | null
  miles?: number | null
  showCity?: boolean
  compact?: boolean
  flash?: boolean
}) {
  const e = data.events[eventIdx]
  const dates = cardDates(e, data, placeKey)
  const abs = abstractBadge(e, today)
  const saved = isSaved(e.id)
  const dirEvent = toDirectoryEvent(e, data)
  const canExport = !undatedLabel(dirEvent.scheduleType) && icsFeedCount([dirEvent]) > 0
  const city = showCity ? (placeKey ? data.places.find((p) => p.key === placeKey)?.city : e.place !== null ? data.places[e.place]?.city : null) : null
  const specialty = e.specialty ?? 'General'
  const titleId = `atlas-ev-${e.id}-${placeKey ?? 'x'}`

  return (
    <article
      aria-labelledby={titleId}
      data-event-id={e.id}
      data-place-key={placeKey ?? undefined}
      data-flash={flash ? '' : undefined}
      className={cn('atlas-card grid grid-cols-[auto_1fr] gap-3 border-t border-border py-3 first:border-t-0', compact && 'py-2.5')}
    >
      <DateBlock startDate={dates.start} endDate={dates.end} size={compact ? 'sm' : 'md'} scheduleType={dirEvent.scheduleType} />
      <div className="min-w-0">
        <h3 id={titleId} className={cn('text-[0.875rem] leading-snug font-semibold text-pretty text-fg', compact ? 'line-clamp-2' : 'line-clamp-3')}>
          {e.name}
        </h3>
        <p className="mt-0.5 text-[0.8125rem] text-fg-muted">
          {dateLine(dates)}
          {compact && <> · {specialty}</>}
          {city && <> · {city}</>}
          {miles != null && (
            <>
              {' · '}
              <span className="font-medium text-fg">{distanceWords(miles, units)}</span>
            </>
          )}
        </p>
        {!compact && <p className="mt-0.5 text-[0.8125rem] text-fg-muted">{specialty}</p>}
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          <EventTypeBadge type={(e.type ?? 'conference') as EventType} isFlagship={e.flagship} isOnDemand={e.onDemand} />
          <Badge variant={abs.tone} caps={false} className="h-auto min-h-5 max-w-full whitespace-normal text-left">
            <i aria-hidden className={cn('size-1.5 rounded-full', DOT[abs.status])} />
            {abs.text}
          </Badge>
          <FormatBadge format={dirEvent.format} />
          <MayBeCancelledTag show={e.mayBeCancelled} />
        </div>
        <div className={cn('mt-1.5 flex flex-wrap items-center', compact ? '-ml-1.5 [&>*]:px-1.5' : '-ml-2 gap-0.5')}>
          <button
            type="button"
            aria-pressed={saved}
            aria-label={`${saved ? 'Remove' : 'Save'} ${e.name}`}
            onClick={() => toggleSave(e.id)}
            className={cn(ACTION, saved ? 'text-brand-text' : 'text-fg')}
          >
            <Bookmark className={cn('size-4 transition-[fill] duration-150', saved ? 'fill-current' : 'fill-transparent')} strokeWidth={1.75} aria-hidden />
            {saved ? 'Saved' : 'Save'}
          </button>
          {canExport && (
            <CalendarMenu
              google={googleCalendarUrlForEvent(dirEvent)}
              onDownload={() => downloadIcsFeed([dirEvent], icsFileName(e.name))}
              triggerClassName="h-11 gap-1.5 border-transparent bg-transparent px-2 text-[0.8125rem] font-medium shadow-none pointer-fine:h-9 xl:h-9 [&_svg:last-child]:hidden"
            />
          )}
          {/* Never prefetched, no Referer (F-A8 H1, as the directory's Nearest rows): the cards listed nearest-first in
              Near me, or in view of the visitor's area, would otherwise tell the server which events are near them. */}
          <Link href={eventHref(e)} prefetch={false} referrerPolicy="no-referrer" className={cn(ACTION, 'ml-auto text-brand-text')}>
            Open
            <ArrowRight className="size-4" aria-hidden />
            <span className="sr-only">{e.name}</span>
          </Link>
        </div>
      </div>
    </article>
  )
}
