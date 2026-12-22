'use client'

// Dashboard card "Log your CPD": saved events (archived ones included) that ended in the last 60 days and are not
// logged or dismissed (max 5).

import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { formatDateRange } from '@/lib/format'
import { EventTitle } from '@/components/saved/AttendPrompts'
import { CountSuffix, DashSection } from './DashSection'
import type { AttendableEvent } from '@/lib/cpd/from-event'

export function LogYourCpd({
  events,
  busy,
  onAdd,
  onDismiss,
}: {
  events: AttendableEvent[]
  busy?: Set<number>
  onAdd?: (e: AttendableEvent) => void
  onDismiss?: (e: AttendableEvent) => void
}) {
  if (events.length === 0) return null
  return (
    <DashSection
      title="Log your CPD"
      suffix={<CountSuffix count={events.length} noun="to log" />}
      action={
        <Link href="/cpd" className="type-small font-medium text-brand-text hover-fine:hover:underline">
          Open CPD log
        </Link>
      }
    >
      <ul className="divide-y divide-border-subtle overflow-hidden rounded-lg border border-border bg-surface">
        {events.map((event) => {
          const working = busy?.has(event.id) ?? false
          return (
            <li key={event.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3" data-testid="log-cpd-row">
              <div className="min-w-0">
                <EventTitle event={event} />
                <p className="type-small text-fg-muted">{formatDateRange(event.startDate, event.endDate)}</p>
              </div>
              <div className="flex items-center gap-2">
                <Button type="button" size="sm" disabled={working} onClick={() => onAdd?.(event)}>
                  I attended
                </Button>
                <Button type="button" size="sm" variant="ghost" disabled={working} onClick={() => onDismiss?.(event)}>
                  Dismiss
                </Button>
              </div>
            </li>
          )
        })}
      </ul>
    </DashSection>
  )
}
