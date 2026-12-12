'use client'

// /saved: past saved events with "Did you attend?" (Add / Dismiss) or "In your CPD log".

import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { AccountSection } from '@/components/account/AccountPageHeader'
import { formatDateRange } from '@/lib/format'
import type { DirectoryEvent } from '@/lib/directory'
import type { AttendStatus } from '@/lib/cpd/from-event'

export interface AttendPromptRow {
  event: DirectoryEvent
  status: AttendStatus
}

export function AttendPromptList({
  rows,
  busy,
  onAdd,
  onDismiss,
}: {
  rows: AttendPromptRow[]
  busy?: Set<number>
  onAdd?: (e: DirectoryEvent) => void
  onDismiss?: (e: DirectoryEvent) => void
}) {
  if (rows.length === 0) return null
  return (
    <AccountSection title="Past events" className="mb-8">
      <ul className="divide-y divide-border-subtle overflow-hidden rounded-lg border border-border bg-surface">
        {rows.map(({ event, status }) => {
          const working = busy?.has(event.id) ?? false
          return (
            <li key={event.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3" data-testid={`attend-${status}`}>
              <div className="min-w-0">
                <Link href={event.href} className="type-body font-medium text-fg-strong hover:text-brand-text">
                  {event.name}
                </Link>
                <p className="type-small text-fg-muted">{formatDateRange(event.startDate, event.endDate)}</p>
              </div>
              {status === 'logged' ? (
                <Link href="/cpd" className="inline-flex min-h-11 items-center type-small font-medium text-ok-text hover:underline lg:min-h-0">
                  In your CPD log
                </Link>
              ) : (
                <div className="flex items-center gap-2">
                  <span className="type-small text-fg-muted">Did you attend?</span>
                  <Button type="button" size="sm" disabled={working} onClick={() => onAdd?.(event)}>
                    Add
                  </Button>
                  <Button type="button" size="sm" variant="ghost" disabled={working} onClick={() => onDismiss?.(event)}>
                    Dismiss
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
