// src/components/event/AbstractDates.tsx
//
// The public event page's abstract dates (owner, 30 Dec 2026): when submissions open and close, and nothing else. How
// to submit, the organiser's notes and the links stay behind the free account. Server component.

import Link from 'next/link'
import { Bell } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { signUpHref } from '@/lib/auth/urls'
import { formatDateRange } from '@/lib/format'
import type { PublicEventFields } from '@/lib/event-public'

type Dates = Pick<PublicEventFields, 'abstract_deadline' | 'abstract_opens' | 'abstract_opens_text'>

export interface AbstractDateRow {
  label: string
  value: string
}

/** The rows to show and what a reminder would be for; null when no date is known. `today` is YYYY-MM-DD. */
export function abstractDateRows(d: Dates, today: string): { rows: AbstractDateRow[]; remind: 'closes' | 'opens' | null } | null {
  const closes = d.abstract_deadline
  if (closes && closes < today) return { rows: [{ label: 'Closed', value: formatDateRange(closes, null) }], remind: null }

  const words = d.abstract_opens_text?.trim()
  const opens = d.abstract_opens
    ? { label: d.abstract_opens <= today ? 'Opened' : 'Opens', value: formatDateRange(d.abstract_opens, null) }
    : words
      ? { label: 'Opens', value: /^later$/i.test(words) ? 'To be announced' : words.replace(/^in /i, '').replace(/^./, (l) => l.toUpperCase()) }
      : null

  if (closes) return { rows: [...(opens ? [opens] : []), { label: 'Closes', value: formatDateRange(closes, null) }], remind: 'closes' }
  // An opening day already behind us with no closing date says nothing useful about whether the call is still open.
  if (!opens || opens.label === 'Opened') return null
  return { rows: [opens], remind: d.abstract_opens ? 'opens' : null }
}

export function AbstractDates({ event, today }: { event: Dates & { id: number }; today: string }) {
  const dates = abstractDateRows(event, today)
  if (!dates) return null
  return (
    <section aria-labelledby="abstract-dates" className="rounded-2xl border border-border bg-surface p-5 sm:p-6">
      <h2 id="abstract-dates" className="type-poster-xs text-fg-strong">
        Abstract deadline
      </h2>
      <div className="mt-3 flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <dl className="flex flex-wrap gap-x-10 gap-y-3">
          {dates.rows.map((r) => (
            <div key={r.label}>
              <dt className="text-[0.8125rem] text-fg-muted">{r.label}</dt>
              <dd className="type-heading text-fg-strong">{r.value}</dd>
            </div>
          ))}
        </dl>
        {dates.remind && (
          <Button asChild size="lg">
            <Link href={signUpHref(`/conferences/${event.id}`)}>
              <Bell className="size-4" aria-hidden />
              Remind me before this {dates.remind}
            </Link>
          </Button>
        )}
      </div>
      {dates.remind && <p className="mt-3 text-[0.8125rem] text-fg-muted">Reminders need a free account.</p>}
    </section>
  )
}
