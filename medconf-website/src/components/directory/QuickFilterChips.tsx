'use client'

import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { CHIP_TYPE } from '@/components/ui/badge'
import type { DirectoryFacets, DirectoryFilters } from '@/lib/directory-query'
import type { FilterPatch } from './FilterControls'

/**
 * The four one-tap shortcuts the W2 brief calls out by name. Each toggles a
 * real filter field — clicking one twice returns to the previous state — so
 * there's no separate "quick filter" state to keep in sync with the sidebar.
 */
export function QuickFilterChips({ filters, onChange, facets }: { filters: DirectoryFilters; onChange: (patch: FilterPatch) => void; facets?: DirectoryFacets | null }) {
  const isThisMonth = filters.datePreset === 'this-month'
  const isOnline = filters.format.length === 1 && filters.format[0] === 'online'
  const isFree = filters.price === 'free'
  const isAbstractsOpen = filters.abstractsOpen
  const isAbstractsOpening = filters.abstractsOpening
  const isEarlyBird = filters.earlyBirdSoon
  const earlyBirdCount = facets?.earlyBirdSoon

  return (
    <div className="flex flex-wrap gap-1.5">
      <Chip active={isThisMonth} onClick={() => onChange({ datePreset: isThisMonth ? null : 'this-month', dateFrom: null, dateTo: null })}>
        This month
      </Chip>
      <Chip active={isOnline} onClick={() => onChange({ format: isOnline ? [] : ['online'] })}>
        Online
      </Chip>
      <Chip active={isFree} onClick={() => onChange({ price: isFree ? 'any' : 'free' })}>
        Free
      </Chip>
      <Chip active={isAbstractsOpen} onClick={() => onChange({ abstractsOpen: !isAbstractsOpen, abstractsOpening: false })}>
        Abstracts open
      </Chip>
      <Chip active={isAbstractsOpening} onClick={() => onChange({ abstractsOpening: !isAbstractsOpening, abstractsOpen: false })}>
        Abstracts opening soon
      </Chip>
      <Chip active={isEarlyBird} onClick={() => onChange({ earlyBirdSoon: !isEarlyBird })}>
        Early bird ending soon
        {typeof earlyBirdCount === 'number' && <span className="ml-1 tabular-nums text-fg-subtle">({earlyBirdCount.toLocaleString('en-GB')})</span>}
      </Chip>
    </div>
  )
}

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <Button variant={active ? 'subtle' : 'outline'} size="sm" className={CHIP_TYPE} aria-pressed={active} onClick={onClick}>
      {children}
    </Button>
  )
}
