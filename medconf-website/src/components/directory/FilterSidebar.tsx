'use client'

import * as React from 'react'
import type { DirectoryFacets, DirectoryFilters } from '@/lib/directory-query'
import { FilterControls, type FilterPatch } from './FilterControls'

/** The sticky offset: the 64 px header plus a 24 px gap (`top-[88px]` below). */
const STICKY_TOP = 88
/** Gap kept under the panel's bottom edge. */
const BOTTOM_GAP = 16

/**
 * The panel's height budget in px: from wherever its top really is (about 290 px down at the top of the page, 88 px
 * once it is stuck under the header) to 16 px above the window's bottom edge. Pure, so it is unit-tested.
 */
export function filterPanelMax(innerHeight: number, top: number): number {
  return Math.max(0, Math.round(innerHeight - Math.max(STICKY_TOP, top) - BOTTOM_GAP))
}

/**
 * Keeps `--filter-panel-max` on the panel equal to filterPanelMax(): measured once on mount, then at most once per
 * frame on scroll, resize and page-height changes (one read, then one write only when the value changed; passive
 * listeners, so scrolling is never held up).
 */
function usePanelMaxHeight(ref: React.RefObject<HTMLDivElement | null>) {
  React.useEffect(() => {
    const el = ref.current
    if (!el) return
    let frame = 0
    let last = -1
    const measure = () => {
      frame = 0
      // display:none below lg (the aside is hidden): nothing to size.
      if (el.getClientRects().length === 0) return
      const next = filterPanelMax(window.innerHeight, el.getBoundingClientRect().top)
      if (next === last) return
      last = next
      el.style.setProperty('--filter-panel-max', `${next}px`)
    }
    const schedule = () => {
      if (!frame) frame = window.requestAnimationFrame(measure)
    }
    measure()
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule, { passive: true })
    // Content above the panel can change height without a scroll (results arriving, a notice appearing).
    const ro = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(schedule)
    ro?.observe(document.body)
    return () => {
      if (frame) window.cancelAnimationFrame(frame)
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
      ro?.disconnect()
    }
  }, [ref])
}

/**
 * Desktop-only (lg+), sticky — see FilterSheet.tsx for the mobile equivalent.
 *
 * The panel fits the window and scrolls itself (quiet scrollbar), so its last control is always reachable without
 * scrolling the results. Its height is measured from its REAL top (`--filter-panel-max`, usePanelMaxHeight): at the
 * top of the page it sits well below the header and would overhang the window if it were sized as if already stuck at
 * 88 px. Before hydration the CSS fallback is the stuck size. Eight collapsible sections keep it short in practice
 * (FilterSection.tsx).
 *
 * Scroll hand-over: the panel does NOT contain its overscroll (no `overscroll-behavior: contain`; globals.css resets
 * the Lenis rule for `[data-filter-panel]`), so a wheel or trackpad that reaches either end of the panel goes on to
 * scroll the page, as a plain sidebar would. The inner lists (Specialty / Society search, UK regions, countries) keep
 * Lenis' own wheel handling; at their ends they hand the wheel on to the panel and the page (globals.css), so a
 * pointer parked over a list never stops short of the last filter.
 *
 * Nested-scroll guard. An earlier version scrolled inside too, and cmdk's scrollIntoView-on-highlight (the
 * Specialty and Society search lists) walked up to this ancestor and auto-scrolled it to a seemingly random
 * position on first paint. It is prevented here: (1) each cmdk list keeps its own bounded `max-h` +
 * `overflow-y-auto`, and its auto-highlight on mount is switched off with a controlled sentinel `value` in
 * FilterControls.tsx, so nothing is scrolled into view on first paint (a later highlight scrolls with
 * block 'nearest' and only moves the list itself); (2) the lists and this panel carry `data-lenis-prevent` so the
 * smooth-scroll layer never takes their wheel events. Proven in the browser: scrollTop stays 0 after first paint, and
 * typing in both search boxes changes neither the panel's nor the page's scroll position.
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
  const panelRef = React.useRef<HTMLDivElement | null>(null)
  usePanelMaxHeight(panelRef)

  return (
    <aside className="hidden w-[280px] shrink-0 lg:block">
      <div
        ref={panelRef}
        data-lenis-prevent
        data-filter-panel
        className="scrollbar-quiet sticky top-[88px] max-h-[var(--filter-panel-max,calc(100dvh-88px-1rem))] overflow-y-auto rounded-lg border border-border bg-surface p-4"
      >
        <FilterControls filters={filters} facets={facets} onChange={onChange} onClearAll={onClearAll} />
      </div>
    </aside>
  )
}
