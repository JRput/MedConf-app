'use client'

import { X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { CHIP_TYPE } from '@/components/ui/badge'
import type { DirectoryFilters } from '@/lib/directory-query'
import { SPECIALTY_PARENTS } from '@/lib/taxonomy/specialties'
import { PRICE_BANDS } from '@/lib/price-bands'
import { societyInfo } from '@/lib/taxonomy/societies'
import type { FilterPatch } from './FilterControls'

export const SPECIALTY_LABEL = new Map(SPECIALTY_PARENTS.map((p) => [p.slug, p.label]))
export const FORMAT_LABEL: Record<string, string> = { in_person: 'In person', online: 'Online', hybrid: 'Hybrid' }
export const TYPE_LABEL: Record<string, string> = { conference: 'Conference', course: 'Course', workshop: 'Workshop', degree: 'Degree' }
export const DATE_PRESET_LABEL: Record<string, string> = { 'this-month': 'This month', 'next-3-months': 'Next 3 months', 'this-year': 'This year' }
export const PRICE_LABEL: Record<string, string> = Object.fromEntries(PRICE_BANDS.map((b) => [b.value, b.label]))
const SCOPE_LABEL: Record<string, string> = { uk: 'UK', international: 'International', online: 'Online events' }

export interface Chip {
  key: string
  label: string
  remove: FilterPatch
}

export function buildChips(f: DirectoryFilters): Chip[] {
  const chips: Chip[] = []

  if (f.q) chips.push({ key: 'q', label: `"${f.q}"`, remove: { q: '' } })

  if (f.datePreset) chips.push({ key: 'date', label: DATE_PRESET_LABEL[f.datePreset], remove: { datePreset: null } })
  else if (f.dateFrom || f.dateTo) chips.push({ key: 'date', label: 'Custom dates', remove: { dateFrom: null, dateTo: null } })

  for (const v of f.format) chips.push({ key: `format:${v}`, label: FORMAT_LABEL[v] ?? v, remove: { format: f.format.filter((x) => x !== v) } })
  for (const v of f.type) chips.push({ key: `type:${v}`, label: TYPE_LABEL[v] ?? v, remove: { type: f.type.filter((x) => x !== v) } })
  for (const v of f.specialty) chips.push({ key: `spec:${v}`, label: SPECIALTY_LABEL.get(v) ?? v, remove: { specialty: f.specialty.filter((x) => x !== v) } })
  for (const v of f.region) chips.push({ key: `region:${v}`, label: v, remove: { region: f.region.filter((x) => x !== v) } })

  if (f.scope) chips.push({ key: 'scope', label: SCOPE_LABEL[f.scope] ?? f.scope, remove: { scope: null, region: [], countryName: [] } })
  for (const v of f.countryName) chips.push({ key: `cname:${v}`, label: v, remove: { countryName: f.countryName.filter((x) => x !== v) } })
  if (f.price !== 'any') chips.push({ key: 'price', label: PRICE_LABEL[f.price] ?? f.price, remove: { price: 'any' } })
  for (const v of f.society) chips.push({ key: `soc:${v}`, label: societyInfo(v)?.name ?? v, remove: { society: f.society.filter((x) => x !== v) } })

  if (f.nonClinical) chips.push({ key: 'nonclinical', label: 'Including non-clinical', remove: { nonClinical: false } })
  if (f.cpd) chips.push({ key: 'cpd', label: 'CPD accredited', remove: { cpd: false } })
  if (f.abstractsOpen) chips.push({ key: 'abstracts', label: 'Abstracts open', remove: { abstractsOpen: false } })
  if (f.abstractsOpening) chips.push({ key: 'abstracts-opening', label: 'Abstracts opening soon', remove: { abstractsOpening: false } })
  if (f.earlyBirdSoon) chips.push({ key: 'earlybird', label: 'Early bird ending soon', remove: { earlyBirdSoon: false } })

  return chips
}

/**
 * The removable chips for every active filter. Two homes:
 * - `panel`: head of the filter panel (desktop sidebar and phone sheet), directly under "Filters [ n ]".
 * - `results` (default): above the results. Hidden from lg up because the sidebar already shows the same
 *   chips there; below lg the sheet is closed while the results are on screen, so they stay.
 * Renders nothing when no filter is active.
 */
export function ActiveFilterChips({
  filters,
  onChange,
  surface = 'results',
}: {
  filters: DirectoryFilters
  onChange: (patch: FilterPatch) => void
  surface?: 'results' | 'panel'
}) {
  const chips = buildChips(filters)
  if (!chips.length) return null

  return (
    <div className={cn('flex flex-wrap items-center gap-1.5', surface === 'results' && 'lg:hidden')} role="list" aria-label="Active filters">
      {chips.map((chip) => (
        <Button
          key={chip.key}
          variant="subtle"
          size="xs"
          className={cn('max-w-full min-w-0 rounded-full pr-1.5', CHIP_TYPE, surface === 'panel' && 'max-lg:h-11 max-lg:pl-3 max-lg:pr-2.5 pointer-coarse:h-11 pointer-coarse:pl-3 pointer-coarse:pr-2.5')}
          onClick={() => onChange(chip.remove)}
          role="listitem"
        >
          <span className="truncate">{chip.label}</span>
          <X className="size-3" aria-hidden />
          <span className="sr-only">Remove filter: {chip.label}</span>
        </Button>
      ))}
    </div>
  )
}
