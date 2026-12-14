'use client'

import * as React from 'react'
import { COUNTRIES_OUTSIDE_UK, UK_REGIONS, type HomePlace } from '@/lib/profile/home-region'
import type { Country, UkRegion } from '@/lib/taxonomy/regions'
import { cn } from '@/lib/utils'

export const selectClass = cn(
  'h-11 w-full min-w-0 rounded-md border border-border bg-surface px-3 sm:h-9',
  'text-base md:text-sm text-fg shadow-xs',
  'outline-none focus-visible:border-brand focus-visible:ring-2 focus-visible:ring-ring/35',
  'disabled:cursor-not-allowed disabled:opacity-50 disabled:bg-surface-muted'
)

/** Picking "In the UK" / "Outside the UK" never chooses a region or country for the user: the place stays "not set". */
export function chooseWhere(v: string): { pending: 'uk' | 'abroad' | null; place: HomePlace } {
  return { pending: v === 'uk' || v === 'abroad' ? v : null, place: { kind: 'none' } }
}

/**
 * Optional home place (UX Brief E §1): "UK — <UK region>" or "Outside the UK — <country>". Never required; "Not set"
 * clears it. Native selects: keyboard and screen-reader friendly, and the phone's own picker for the long country list.
 */
export function HomeRegionField({
  value,
  onChange,
  disabled = false,
  idPrefix = 'home',
}: {
  value: HomePlace
  onChange: (next: HomePlace) => void
  disabled?: boolean
  idPrefix?: string
}) {
  // "In the UK" / "Outside the UK" chosen but no region / country picked yet: nothing is saved for the place
  // (the value stays "not set") until an explicit choice is made.
  const [pending, setPending] = React.useState<'uk' | 'abroad' | null>(null)
  const where = value.kind !== 'none' ? value.kind : (pending ?? 'none')
  return (
    <div className="space-y-2">
      <label htmlFor={`${idPrefix}-where`} className="sr-only">
        Where you are based
      </label>
      <select
        id={`${idPrefix}-where`}
        className={selectClass}
        value={where}
        disabled={disabled}
        onChange={(e) => {
          const v = e.target.value
          const c = chooseWhere(v)
          setPending(c.pending)
          onChange(c.place)
        }}
      >
        <option value="none">Not set</option>
        <option value="uk">In the UK</option>
        <option value="abroad">Outside the UK</option>
      </select>

      {where === 'uk' && (
        <>
          <label htmlFor={`${idPrefix}-region`} className="sr-only">
            UK region
          </label>
          <select
            id={`${idPrefix}-region`}
            className={selectClass}
            value={value.kind === 'uk' ? value.region : ''}
            disabled={disabled}
            onChange={(e) => (e.target.value ? onChange({ kind: 'uk', region: e.target.value as UkRegion }) : onChange({ kind: 'none' }))}
          >
            <option value="">Choose a region</option>
            {UK_REGIONS.map((r) => (
              <option key={r} value={r}>
                UK — {r}
              </option>
            ))}
          </select>
        </>
      )}

      {where === 'abroad' && (
        <>
          <label htmlFor={`${idPrefix}-country`} className="sr-only">
            Country
          </label>
          <select
            id={`${idPrefix}-country`}
            className={selectClass}
            value={value.kind === 'abroad' ? value.country : ''}
            disabled={disabled}
            onChange={(e) => (e.target.value ? onChange({ kind: 'abroad', country: e.target.value as Country }) : onChange({ kind: 'none' }))}
          >
            <option value="">Choose a country</option>
            {COUNTRIES_OUTSIDE_UK.map((c) => (
              <option key={c} value={c}>
                Outside the UK — {c}
              </option>
            ))}
          </select>
        </>
      )}
    </div>
  )
}
