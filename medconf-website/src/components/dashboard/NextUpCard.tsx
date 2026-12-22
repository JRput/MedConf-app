'use client'

// src/components/dashboard/NextUpCard.tsx
//
// "Next up": the nearest upcoming date among the user's saved events (an abstract deadline, an early-bird end or a
// start, picked by lib/profile/dashboard-home pickNextUp) with a live countdown. Days and hours in mono numerals;
// the urgent colour appears only inside 7 days. S4 (Level 2 choice): this card is the dashboard's ONE ink accent
// (`band-ink`, the same near-black as the homepage bands; tokens inside switch to the dark set), everything else on the
// page stays on Linen / black tiles. In dark mode the ink sits close to the page, so the card takes the brand hairline
// (`dark:border-brand-border`, the same edge as the public InkGate) to stand out in both themes. The countdown re-reads the clock once a minute (no per-second tick:
// nothing here needs second precision) and is not announced by screen readers on every change (no live region).

import * as React from 'react'
import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { advanceNextUp, countdownBetween, countdownTarget, localIsoDay, type NextUp, type NextUpEvent } from '@/lib/profile/dashboard-home'

/** The ink card's dark-mode edge; the dashboard's loading placeholder for this slot uses the same frame. */
// `!`: the unlayered `.dark .band-ink` band hairline (globals.css, meant for full-bleed bands) would otherwise win on the
// top and bottom edges.
export const NEXT_UP_EDGE = 'dark:border-brand-border!'

const CAPTION: Record<NextUp['kind'], string> = {
  abstract: 'left to submit',
  'early-bird': 'left at this price',
  start: 'until it starts',
}

/** "Fri 23 Jan" for an ISO day, read as a calendar date (never shifted by the time zone). */
export function formatNextUpDate(isoDay: string): string {
  const [y, m, d] = isoDay.split('-').map(Number)
  return new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1, d)))
}

function useMinuteClock(): Date {
  const [now, setNow] = React.useState(() => new Date())
  React.useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 60_000)
    return () => window.clearInterval(id)
  }, [])
  return now
}

export function NextUpCard({ next: picked, events }: { next: NextUp; /** The saved list the pick came from: lets the card move on to the next date once this one has passed. */ events?: NextUpEvent[] }) {
  const now = useMinuteClock()
  const next = React.useMemo(() => (events ? advanceNextUp(picked, events, now) : picked), [picked, events, now])
  const target = React.useMemo(() => countdownTarget(next), [next])
  // A start date has no time of day: the event is "Today" for the whole day, not "Now".
  const startsToday = next.kind === 'start' && next.date === localIsoDay(now)
  const c = countdownBetween(target, now)
  const pad = (n: number) => String(n).padStart(2, '0')

  const spoken = c.done
    ? `${next.verb}: ${startsToday ? 'today' : 'now'}`
    : c.days > 0
      ? `${c.days} day${c.days === 1 ? '' : 's'} and ${c.hours} hour${c.hours === 1 ? '' : 's'} ${CAPTION[next.kind]}`
      : `${c.hours} hour${c.hours === 1 ? '' : 's'} and ${c.minutes} minute${c.minutes === 1 ? '' : 's'} ${CAPTION[next.kind]}`

  return (
    <section
      aria-labelledby="next-up"
      className={`band-ink grid items-center gap-4 rounded-xl border border-border p-5 sm:grid-cols-[minmax(0,1fr)_auto] sm:gap-6 ${NEXT_UP_EDGE}`}
      data-testid="next-up-card"
    >
      <div className="min-w-0">
        <h2 id="next-up" className="chip-bracket">
          Next up
        </h2>
        <p className="mt-1.5 type-title-sm text-fg-strong">{next.name}</p>
        <p className="mt-1 text-[0.875rem] text-fg-muted">
          {next.verb} <span className="type-numeric">{formatNextUpDate(next.date)}</span>
        </p>
        <div className="mt-3.5 flex flex-wrap items-center gap-2">
          <Button size="sm" asChild className="min-h-11 sm:min-h-0">
            <Link href={`/conferences/${next.eventId}`}>Open event</Link>
          </Button>
          <Button size="sm" variant="outline" asChild className="min-h-11 sm:min-h-0">
            <Link href="/saved">View all saved</Link>
          </Button>
        </div>
      </div>

      <div className="sm:text-right" role="timer" aria-label={spoken}>
        <p
          aria-hidden
          className={cn('font-mono text-[2.125rem] leading-none font-semibold tabular-nums', c.urgent ? 'text-danger-text' : 'text-fg-strong')}
        >
          {c.done ? (
            startsToday ? 'Today' : 'Now'
          ) : c.days > 0 ? (
            <>
              {c.days}d {pad(c.hours)}h
            </>
          ) : (
            <>
              {c.hours}h {pad(c.minutes)}m
            </>
          )}
        </p>
        <p aria-hidden className="type-mono-label mt-2 text-fg-muted">
          {c.done ? 'today' : CAPTION[next.kind]}
        </p>
      </div>
    </section>
  )
}
