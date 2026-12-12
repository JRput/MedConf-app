'use client'

// Dashboard card "Log your CPD": saved events that ended in the last 60 days and are not logged or dismissed (max 5).

import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { AccountSection } from '@/components/account/AccountPageHeader'
import { formatDateRange } from '@/lib/format'
import type { DirectoryEvent } from '@/lib/directory'

export function LogYourCpd({
  events,
  busy,
  onAdd,
  onDismiss,
}: {
  events: DirectoryEvent[]
  busy?: Set<number>
  onAdd?: (e: DirectoryEvent) => void
  onDismiss?: (e: DirectoryEvent) => void
}) {
  if (events.length === 0) return null
  return (
    <AccountSection
      title="Log your CPD"
      action={
        <Link href="/cpd" className="type-small font-medium text-brand-text hover:underline">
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
                <Link href={event.href} className="type-body font-medium text-fg-strong hover:text-brand-text">
                  {event.name}
                </Link>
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
    </AccountSection>
  )
}
