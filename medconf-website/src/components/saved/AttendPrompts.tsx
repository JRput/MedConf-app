'use client'

// /saved: past saved events with "Did you attend?" (Add / Dismiss) or "In your CPD log". Archived events are listed
// too (they come from my_attendable_events); their title is plain text because the event page no longer opens.

import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { AccountSection } from '@/components/account/AccountPageHeader'
import { formatDateRange } from '@/lib/format'
import type { AttendableEvent, AttendStatus } from '@/lib/cpd/from-event'

export interface AttendPromptRow {
  event: AttendableEvent
  status: AttendStatus
}

/** The event name, linked to its page while the event is live. */
export function EventTitle({ event }: { event: Pick<AttendableEvent, 'name' | 'href'> }) {
  return event.href ? (
    <Link href={event.href} className="type-body font-medium text-fg-strong hover-fine:hover:text-brand-text">
      {event.name}
    </Link>
  ) : (
    <span className="type-body font-medium text-fg-strong">{event.name}</span>
  )
}

export function AttendPromptList({
  rows,
  busy,
  onAdd,
  onDismiss,
}: {
  rows: AttendPromptRow[]
  busy?: Set<number>
  onAdd?: (e: AttendableEvent) => void
  onDismiss?: (e: AttendableEvent) => void
}) {
  if (rows.length === 0) return null
  return (
    <AccountSection title="Past events" className="mb-8">
      <ul className="divide-y divide-border-subtle overflow-hidden rounded-lg border border-border bg-surface-muted">
        {rows.map(({ event, status }) => {
          const working = busy?.has(event.id) ?? false
          return (
            <li key={event.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3 animate-in fade-in-0 duration-200" data-testid={`attend-${status}`}>
              <div className="min-w-0">
                <EventTitle event={event} />
                <p className="type-small text-fg-muted">{formatDateRange(event.startDate, event.endDate)}</p>
              </div>
              {status === 'logged' ? (
                <Link href="/cpd" className="inline-flex min-h-11 items-center type-small font-medium text-ok-text hover-fine:hover:underline lg:min-h-0">
                  In your CPD log
                </Link>
              ) : (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="type-small text-fg-muted">Did you attend?</span>
                  <Button type="button" size="sm" className="press max-lg:h-11" disabled={working} onClick={() => onAdd?.(event)}>
                    Yes, add to log
                  </Button>
                  <Button type="button" size="sm" variant="ghost" className="press max-lg:h-11" disabled={working} onClick={() => onDismiss?.(event)}>
                    No, dismiss
                  </Button>
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </AccountSection>
  )
}
