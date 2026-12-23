'use client'

// Bottom-left totals card ("N events in N places · N countries", "+N online →", "N without a place yet →", the legend
// with the four statuses in words) and the month timeline (All + 12 rolling months, count bars, empty months
// disabled). Every number comes from the same filtered selection as the pins.

import * as React from 'react'
import Link from 'next/link'
import { ArrowRight } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Placements } from '@/lib/atlas/group'
import type { AtlasMonth } from '@/lib/atlas/filters'
import { STATUS_WORDS, type PinStatus } from '@/lib/atlas/status'

const fmt = (n: number) => n.toLocaleString('en-GB')
const plural = (n: number, one: string, many = `${one}s`) => `${fmt(n)} ${n === 1 ? one : many}`

const LEGEND: { status: PinStatus; short: string; colour: string }[] = [
  { status: 'closing', short: 'Closing soon', colour: 'var(--atlas-closing)' },
  { status: 'open', short: 'Open', colour: 'var(--atlas-open)' },
  { status: 'none', short: 'No info', colour: 'var(--atlas-none)' },
  { status: 'closed', short: 'Closed', colour: 'var(--atlas-closed)' },
]

export function countryCount(p: Placements): number {
  let n = 0
  for (const k of p.countries.values()) if (k.key.startsWith('c:')) n++
  return n
}

export function AtlasTotals({ placements, onlineHref, unplacedHref, hidden }: { placements: Placements; onlineHref: string; unplacedHref: string; hidden: boolean }) {
  return (
    <section aria-label="Totals and legend" className={cn('atlas-totals max-w-[340px] rounded-[14px] border border-border bg-surface px-3.5 py-3 shadow-[var(--atlas-shadow)] max-sm:max-w-none max-sm:px-3 max-sm:py-2', hidden && 'lg:hidden')}>
      <p className="type-mono-label text-fg max-sm:text-[0.625rem]">
        <b className="font-semibold">{plural(placements.placedEvents, 'event')}</b> in {plural(placements.cities.size, 'place')} · {plural(countryCount(placements), 'country', 'countries')}
      </p>
      <div className="mt-1 flex flex-wrap gap-x-4">
        {placements.online > 0 && (
          <Link href={onlineHref} className="inline-flex min-h-7 items-center gap-1.5 text-[0.8125rem] font-medium text-brand-text underline-offset-4 outline-none hover-fine:hover:underline focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:min-h-11">
            +{fmt(placements.online)} online
            <ArrowRight className="size-3.5" aria-hidden />
          </Link>
        )}
        {placements.unplaced > 0 && (
          <Link href={unplacedHref} className="inline-flex min-h-7 items-center gap-1.5 text-[0.8125rem] text-fg-muted underline-offset-4 outline-none hover-fine:hover:underline focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:min-h-11">
            {fmt(placements.unplaced)} without a place yet
            <ArrowRight className="size-3.5" aria-hidden />
          </Link>
        )}
      </div>
      <ul aria-label="Pin colours" className="mt-2 grid grid-cols-2 gap-x-3.5 gap-y-1 border-t border-border pt-2 text-[0.75rem] text-fg-muted max-xl:grid-cols-1 max-sm:flex max-sm:flex-wrap max-sm:justify-between max-sm:gap-x-2 max-sm:text-[0.71875rem]">
        {LEGEND.map((l) => (
          <li key={l.status} className="flex items-center gap-1.5 whitespace-nowrap">
            <svg viewBox="0 0 28 36" className="h-[17px] w-[13px] shrink-0" aria-hidden>
              <path d="M14 35 L24.21 22.04 A13 13 0 1 0 3.79 22.04 Z" fill={l.colour} />
            </svg>
            <span className="max-sm:hidden">{STATUS_WORDS[l.status]}</span>
            <span className="sm:hidden">{l.short}</span>
          </li>
        ))}
      </ul>
      <p className="mt-1.5 text-[0.6875rem] text-fg-muted max-sm:hidden">Pin numbers count events per place. Courses running in several towns appear at each.</p>
    </section>
  )
}

export function AtlasTimeline({
  months,
  counts,
  allCount,
  month,
  onMonth,
}: {
  months: readonly AtlasMonth[]
  counts: readonly number[]
  allCount: number
  month: string | null
  onMonth: (key: string | null) => void
}) {
  const max = Math.max(1, ...counts)
  return (
    <nav aria-label="Filter by month" className="atlas-timeline scroll-quiet flex items-stretch gap-0.5 rounded-[14px] border border-border bg-surface p-[5px] shadow-[var(--atlas-shadow)] max-sm:overflow-x-auto">
      <MonthButton pressed={month === null} label={`All dates, ${plural(allCount, 'event')}`} onClick={() => onMonth(null)} bar={null} name="All" sub={fmt(allCount)} all />
      {months.map((m, i) => {
        const n = counts[i] ?? 0
        const pressed = month === m.key
        return (
          <MonthButton
            key={m.key}
            pressed={pressed}
            disabled={!n && !pressed}
            label={`${m.long}, ${plural(n, 'event')}`}
            onClick={() => onMonth(pressed ? null : m.key)}
            bar={n ? 2 + Math.round((16 * n) / max) : 0}
            name={m.short}
            sub={m.year}
          />
        )
      })}
    </nav>
  )
}

function MonthButton({
  pressed,
  disabled = false,
  label,
  onClick,
  bar,
  name,
  sub,
  all = false,
}: {
  pressed: boolean
  disabled?: boolean
  label: string
  onClick: () => void
  bar: number | null
  name: string
  sub: string
  all?: boolean
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
      className={cn(
        'press flex min-h-[58px] w-[50px] flex-none flex-col items-center justify-end gap-[3px] rounded-[9px] px-0.5 py-1.5 text-fg outline-none',
        'transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring max-xl:w-[42px] max-sm:w-[46px]',
        pressed ? 'bg-fg text-bg' : 'enabled:hover-fine:hover:bg-brand-subtle',
        'disabled:cursor-default disabled:text-fg-subtle disabled:opacity-55'
      )}
    >
      <span aria-hidden className="flex h-[18px] w-full items-end justify-center">
        {bar !== null && (
          <span className={cn('atlas-bar w-3 rounded-t-[2px] opacity-85', pressed ? 'bg-bg' : 'bg-[var(--atlas-open)]')} style={{ height: bar }} />
        )}
      </span>
      <span aria-hidden className={cn('font-mono text-[11px] leading-none tracking-[0.06em]', all && 'font-semibold')}>
        {name}
      </span>
      <span aria-hidden className={cn('h-[9px] font-mono text-[9px] leading-none', pressed ? 'opacity-70' : 'text-fg-muted')}>
        {sub}
      </span>
    </button>
  )
}
