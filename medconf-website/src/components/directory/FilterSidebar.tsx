'use client'

import type { DirectoryFacets, DirectoryFilters } from '@/lib/directory-query'
import { FilterControls, type FilterPatch } from './FilterControls'

/**
 * Desktop-only (lg+), sticky — see FilterSheet.tsx for the mobile equivalent.
 *
 * The panel fits the window under the sticky header and scrolls itself (quiet scrollbar), so its bottom is always
 * reachable without scrolling the results. Height = viewport minus the sticky offset (88 px: the 64 px header + a
 * 24 px gap) minus a 16 px bottom gap. Eight collapsible sections keep it short in practice (FilterSection.tsx).
 *
 * Nested-scroll guard. An earlier version scrolled inside too, and cmdk's scrollIntoView-on-highlight (the
 * Specialty and Society search lists) walked up to this ancestor and auto-scrolled it to a seemingly random
 * position on first paint. It is prevented here: (1) each cmdk list keeps its own bounded `max-h` +
 * `overflow-y-auto`, and its auto-highlight (the thing that calls scrollIntoView) is switched off with a
 * controlled sentinel `value` in FilterControls.tsx, so nothing is highlighted or scrolled into view until the
 * user hovers or arrows; (2) the lists and this panel carry `data-lenis-prevent` so the smooth-scroll layer never
 * takes their wheel events; (3) `overscroll-behavior: contain` (scroll-quiet) stops a list's scroll chaining into
 * the panel and the panel's into the page. Proven in the browser: scrollTop stays 0 after first paint, and typing
 * in both search boxes changes neither the panel's nor the page's scroll position.
 */
export function FilterSidebar({
  filters,
  facets,
  onChange,
  onClearAll,
}: {
  filters: DirectoryFilters
  facets: DirectoryFacets | null
  onChange: (patch: FilterPatch) => void
  onClearAll: () => void
}) {
  return (
    <aside className="hidden w-[280px] shrink-0 lg:block">
      <div
        data-lenis-prevent
        data-filter-panel
        className="scroll-quiet sticky top-[88px] max-h-[calc(100dvh-88px-1rem)] overflow-y-auto rounded-lg border border-border bg-surface p-4"
      >
        <FilterControls filters={filters} facets={facets} onChange={onChange} onClearAll={onClearAll} />
      </div>
    </aside>
  )
}
