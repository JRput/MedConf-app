'use client'

import Link from 'next/link'
import { Sparkles, UserRound } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { forYouExplanation, forYouOrderNote, type ForYouSummary } from '@/lib/for-you'

export const FOR_YOU_SETTINGS_HREF = '/settings#interests'

/** One-line explanation above the For you list: "Based on Oncology and 2 followed societies · Edit". */
export function ForYouNotice({ summary }: { summary: ForYouSummary }) {
  const why = forYouExplanation(summary)
  const order = forYouOrderNote(summary)
  if (!why) return null
  return (
    <div className="mb-3 rounded-lg border border-border bg-surface px-4 py-3">
      <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-[0.875rem] text-fg">
        <Sparkles className="size-4 shrink-0 translate-y-0.5 text-brand-text" aria-hidden />
        <span>
          {why}
          {order ? <span className="text-fg-muted"> · {order}</span> : null}
        </span>
        <Link
          href={FOR_YOU_SETTINGS_HREF}
          className="inline-flex min-h-11 items-center font-medium text-brand-text underline-offset-2 hover:underline rounded-sm sm:min-h-0"
        >
          Edit<span className="sr-only"> your interests in Settings</span>
        </Link>
      </p>
      {!summary.hasPrimarySpecialty && (
        <p className="mt-1 text-[0.8125rem] text-fg-muted">
          Add more interests in{' '}
          <Link href={FOR_YOU_SETTINGS_HREF} className="text-brand-text underline underline-offset-2">
            Settings
          </Link>{' '}
          to fill this tab with more events picked for you.
        </p>
      )}
      <p className="mt-1 text-[0.75rem] text-fg-subtle">
        Upcoming events only. Filters narrow this list; the numbers beside them count all events.
        {summary.truncated ? ' This list is very long, so some events may be missing — add a filter to narrow it.' : ''}
      </p>
    </div>
  )
}

/** Nothing to base the tab on yet: no specialty, no followed society, no saved search. */
export function ForYouEmpty() {
  return (
    <div className="flex flex-col items-center gap-3 rounded-lg border border-border bg-surface px-6 py-16 text-center">
      <UserRound className="size-8 text-fg-subtle" aria-hidden />
      <p className="text-[0.9375rem] font-medium text-fg-strong">Tell us what you’re interested in</p>
      <p className="max-w-sm text-[0.8125rem] text-fg-muted">
        Add a specialty to your profile and we’ll pick out upcoming events for you. You can also follow societies and
        save searches.
      </p>
      <Button asChild size="sm">
        <Link href={FOR_YOU_SETTINGS_HREF}>Complete your profile</Link>
      </Button>
    </div>
  )
}

/** The tab's own label where the All tab shows the sort menu. */
export function ForYouSortLabel({ summary }: { summary: ForYouSummary | null }) {
  return (
    <p className="type-mono-label inline-flex h-11 items-center text-fg-subtle sm:h-8">
      {summary?.homeFirst ? 'Sorted: your area first, then date' : 'Sorted: soonest first'}
    </p>
  )
}
