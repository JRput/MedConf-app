'use client'

// "More filters": the directory's OWN filter panel (FilterControls, verbatim: same sections, labels, chips and order)
// fed with counts computed from the Atlas's filtered selection, in a drawer (right on desktop, bottom on phones).
// The wording is never forked; the Atlas only supplies the facet numbers.

import * as React from 'react'
import { X } from 'lucide-react'
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { FilterControls, type FilterPatch } from '@/components/directory/FilterControls'
import type { DirectoryFilters } from '@/lib/directory-query'
import type { AtlasFacets } from '@/lib/atlas/filters'

const fmt = (n: number) => n.toLocaleString('en-GB')

export function AtlasFiltersDrawer({
  open,
  phone,
  filters,
  facets,
  shown,
  onOpenChange,
  onChange,
  onClearAll,
}: {
  open: boolean
  phone: boolean
  filters: DirectoryFilters
  facets: AtlasFacets | null
  /** events on the map under the current filters */
  shown: number
  onOpenChange: (open: boolean) => void
  onChange: (patch: FilterPatch) => void
  onClearAll: () => void
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side={phone ? 'bottom' : 'right'}
        data-lenis-prevent
        showCloseButton={false}
        className={
          phone
            ? 'max-h-[86dvh] gap-0 rounded-t-[18px] border-border bg-surface p-0'
            : 'top-3 right-3 bottom-3 h-auto w-[380px] gap-0 rounded-[14px] border border-border bg-surface p-0 sm:max-w-[380px]'
        }
      >
        <SheetHeader className="relative border-b border-border px-[18px] pt-4 pb-3">
          <p className="type-mono-label text-fg-muted">Same filters as the directory</p>
          <SheetTitle className="type-poster text-[1.75rem] leading-none">More filters</SheetTitle>
          <SheetClose
            aria-label="Close filters"
            className="press absolute top-3 right-3 grid size-11 place-items-center rounded-[9px] text-fg-muted outline-none hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg focus-visible:ring-2 focus-visible:ring-ring pointer-fine:size-9"
          >
            <X className="size-[18px]" aria-hidden />
          </SheetClose>
          <SheetDescription className="sr-only">Narrow the Atlas by date, format, type, specialty, location, price, society and more. Changes apply to the map straight away.</SheetDescription>
        </SheetHeader>
        <div className="scroll-quiet min-h-0 flex-1 overflow-y-auto px-[18px] py-3">
          <FilterControls filters={filters} facets={facets?.directory ?? null} onChange={onChange} onClearAll={onClearAll} showTitle={false} />
        </div>
        <div className="flex gap-2 border-t border-border px-[18px] py-3">
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            className="press h-11 flex-1 rounded-[10px] bg-brand text-sm font-semibold text-fg-onbrand outline-none hover-fine:hover:bg-brand-hover focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            Show {fmt(shown)} {shown === 1 ? 'event' : 'events'}
          </button>
        </div>
      </SheetContent>
    </Sheet>
  )
}
