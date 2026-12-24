'use client'

// The directory's "Nearest" list (ATLAS-P2-T2), entirely on the visitor's device:
//   1. no place yet → the Near me card (NearestPlaceCard): Use my location / Choose a town
//   2. the Atlas data is fetched ONCE (/api/atlas: signed-in, no parameters, so nothing about the place is sent) and
//      decoded in the browser; kept in this module's memory for a few minutes so Back from an event page is instant
//   3. the CURRENT directory filters select events through the Atlas's own filter code, each gets its distance to its
//      nearest pin (lib/atlas/nearest.ts), sorted nearest first and paged here with the directory's page size
//   4. rows are the directory's own row component, with a distance line above each
// The map engine is never loaded here: only the data and the distance code.
//
// The place lives in the parent's state and nearest-memory.ts. It is never put in the URL, storage, a cookie, a request
// or analytics. The row expanded in place is kept in this component's state, NOT in `?open=` as on the date list: on a
// distance-sorted page the opened event would name the visitor's area. For the same reason every link to an event page
// here is never prefetched and carries no Referer (ResultsList `privateLinks`, F-ATLAS-P2 #1): a prefetch of the
// nearest events' pages would tell the server the visitor's area.
//
// After a place is chosen, focus moves to the summary line ("N events by distance from Leeds", tabIndex -1) so a
// screen reader announces the sorted list (F-ATLAS-P2 #6). The number of events listed goes up to the page header
// (onTotal) so the header counts what is actually shown (#7).

import * as React from 'react'
import { LocateFixed } from 'lucide-react'
import { cn } from '@/lib/utils'
import { localTodayIso } from '@/lib/event/abstract-status'
import { decodeAtlas, type AtlasData, type AtlasPayload } from '@/lib/atlas/data'
import { timeoutSignal } from '@/lib/atlas/fetch-timeout'
import type { Units } from '@/lib/atlas/distance'
import {
  nearestDistanceLine,
  nearestEvents,
  nearestPage,
  nearestRow,
  notInNearestLine,
  type NearestItem,
  type NearestPlace,
} from '@/lib/atlas/nearest'
import type { DirectoryFacets, DirectoryFilters } from '@/lib/directory-query'
import { NearestPlaceCard } from './NearestPlaceCard'
import { ResultsList } from './ResultsList'
import { Pagination } from './Pagination'

/* ------------------------------------------------------------------ the Atlas data, once */

class SignedOut extends Error {}

/** Matches /api/atlas's `private, max-age=300`. */
const FRESH_MS = 5 * 60_000
let cached: { at: number; promise: Promise<AtlasData>; data: AtlasData | null } | null = null

function freshCache() {
  return cached && Date.now() - cached.at < FRESH_MS ? cached : null
}

function loadAtlasData(): Promise<AtlasData> {
  const hit = freshCache()
  if (hit) return hit.promise
  // Gives up after 20 s (lib/atlas/fetch-timeout.ts): the list then shows its error state with Try again.
  const timeout = timeoutSignal()
  const entry: NonNullable<typeof cached> = {
    at: Date.now(),
    data: null,
    // No query string, no body: the request is the same for every visitor wherever they are.
    promise: fetch('/api/atlas', { credentials: 'same-origin', signal: timeout.signal })
      .then(async (res) => {
        if (res.status === 401) throw new SignedOut()
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        return decodeAtlas((await res.json()) as AtlasPayload)
      })
      .finally(timeout.done),
  }
  entry.promise.then(
    (d) => {
      entry.data = d
    },
    () => {
      if (cached === entry) cached = null
    }
  )
  cached = entry
  return entry.promise
}

type Load = { state: 'loading' } | { state: 'ready'; data: AtlasData } | { state: 'error' }

function useAtlasData(onSignedOut: () => void): { load: Load; retry: () => void } {
  const [load, setLoad] = React.useState<Load>(() => {
    const data = freshCache()?.data
    return data ? { state: 'ready', data } : { state: 'loading' }
  })
  const [attempt, setAttempt] = React.useState(0)
  const signedOutRef = React.useRef(onSignedOut)
  React.useEffect(() => {
    signedOutRef.current = onSignedOut
  })

  React.useEffect(() => {
    let live = true
    loadAtlasData().then(
      (data) => {
        if (live) setLoad({ state: 'ready', data })
      },
      (err: unknown) => {
        if (!live) return
        if (err instanceof SignedOut) signedOutRef.current()
        else {
          console.warn('[directory] nearest data failed', err instanceof Error ? err.message : err)
          setLoad({ state: 'error' })
        }
      }
    )
    return () => {
      live = false
    }
  }, [attempt])

  const retry = React.useCallback(() => {
    setLoad({ state: 'loading' })
    setAttempt((n) => n + 1)
  }, [])
  return { load, retry }
}

/* ------------------------------------------------------------------ the list */

const fmt = (n: number) => n.toLocaleString('en-GB')

export function NearestResults({
  filters,
  place,
  units,
  focusCard,
  savedIds,
  facets,
  onToggleSave,
  onPlace,
  onUnits,
  onBackToDate,
  onPage,
  onClearAll,
  onBroadenDate,
  onSignedOut,
  onTotal,
}: {
  filters: DirectoryFilters
  place: NearestPlace | null
  units: Units
  /** the card opened from the sort menu: move focus into it */
  focusCard: boolean
  savedIds: Set<number>
  facets: DirectoryFacets | null
  onToggleSave: (id: number) => void
  /** a place was chosen (null: choose again) */
  onPlace: (place: NearestPlace | null) => void
  onUnits: (units: Units) => void
  onBackToDate: () => void
  onPage: (page: number) => void
  onClearAll: () => void
  onBroadenDate: () => void
  onSignedOut: () => void
  /** the number of events listed by distance (null while there is no list): the page header shows it */
  onTotal?: (total: number | null) => void
}) {
  const { load, retry } = useAtlasData(onSignedOut)
  const data = load.state === 'ready' ? load.data : null
  const [openId, setOpenId] = React.useState<number | null>(null)

  // Re-sorted on the device whenever the filters or the place change.
  const result = React.useMemo(
    () => (data && place ? nearestEvents(data, filters, place, localTodayIso()) : null),
    [data, filters, place]
  )

  const total = result ? result.items.length : null
  React.useEffect(() => {
    onTotal?.(total)
  }, [onTotal, total])
  React.useEffect(() => () => onTotal?.(null), [onTotal])

  // A place was just chosen: focus the summary line once it is on screen (it waits for the data when still loading).
  const summaryRef = React.useRef<HTMLParagraphElement>(null)
  const focusSummary = React.useRef(false)
  const choosePlace = (next: NearestPlace | null) => {
    focusSummary.current = next !== null
    onPlace(next)
  }
  React.useEffect(() => {
    if (!focusSummary.current || !summaryRef.current) return
    focusSummary.current = false
    summaryRef.current.focus()
  })

  if (!place) {
    return <NearestPlaceCard data={data} dataFailed={load.state === 'error'} focusOnMount={focusCard} onChoose={choosePlace} onCancel={onBackToDate} />
  }

  const hasDateFilter = !!(filters.datePreset || filters.dateFrom || filters.dateTo)
  const common = {
    facets,
    savedIds,
    onToggleSave: (id: number) => onToggleSave(id),
    onClearAll,
    onBroadenDate,
    hasDateFilter,
    scope: filters.scope,
  }

  if (!data || !result) {
    return (
      <ResultsList
        {...common}
        rows={[]}
        loading={load.state === 'loading'}
        error={load.state === 'error' ? 'The events near you could not be loaded.' : null}
        onRetry={retry}
      />
    )
  }

  const page = nearestPage(result.items, filters.page, filters.pageSize)
  const byId = new Map<number, NearestItem>()
  const rows = page.rows.map((item) => {
    const row = nearestRow(item, data)
    byId.set(row.id, item)
    return row
  })
  const leftOut = notInNearestLine(result.online, result.unplaced)
  const placeName = place.label === 'Your location' ? 'your location' : place.label

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-lg border border-border bg-surface px-3 py-2">
        <NearestSummaryLine ref={summaryRef} count={result.items.length} placeName={placeName} onChangePlace={() => onPlace(null)} />
        <div className="flex items-center gap-2.5">
          <span className="text-[0.75rem] text-fg-muted max-sm:hidden">Measured to each city centre</span>
          <div role="group" aria-label="Units" className="flex rounded-[9px] border border-border bg-bg p-0.5">
            {(['mi', 'km'] as const).map((u) => (
              <button
                key={u}
                type="button"
                aria-pressed={units === u}
                onClick={() => onUnits(u)}
                className={cn(
                  'h-11 rounded-[7px] px-3 text-[0.8125rem] font-medium text-fg-muted outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring pointer-fine:h-[30px]',
                  units === u && 'bg-surface text-fg shadow-xs'
                )}
              >
                {u === 'mi' ? 'Miles' : 'km'}
              </button>
            ))}
          </div>
        </div>
      </div>

      {(leftOut || filters.region.length > 0) && (
        <p className="mb-3 text-[0.8125rem] text-fg-muted">
          {leftOut}
          {filters.region.length > 0 && <> The region filter isn’t used here: distance does that job.</>}{' '}
          <button
            type="button"
            onClick={onBackToDate}
            className="press -my-2 inline-flex h-11 items-center rounded-sm font-medium text-brand-text underline-offset-4 outline-none hover-fine:hover:underline focus-visible:ring-2 focus-visible:ring-ring pointer-fine:my-0 pointer-fine:h-auto"
          >
            Sort by date
          </button>
        </p>
      )}

      <ResultsList
        {...common}
        rows={rows}
        loading={false}
        error={null}
        onRetry={retry}
        openId={openId}
        onOpenChange={setOpenId}
        privateLinks
        rowNote={(event) => {
          const item = byId.get(event.id)
          return item ? nearestDistanceLine(item, data, units) : null
        }}
      />

      <div className="mt-6">
        <Pagination page={page.page} pageSize={filters.pageSize} total={result.items.length} onChange={onPage} />
      </div>
    </div>
  )
}

/**
 * "N events by distance from Leeds · Change place". Focusable (tabIndex -1): it takes focus right after a place is
 * chosen so a screen reader announces the sorted list (F-ATLAS-P2 #6); later changes (filters) are announced by the
 * live region it already is.
 */
export function NearestSummaryLine({
  ref,
  count,
  placeName,
  onChangePlace,
}: {
  ref?: React.Ref<HTMLParagraphElement>
  count: number
  placeName: string
  onChangePlace: () => void
}) {
  return (
    <p
      ref={ref}
      tabIndex={-1}
      data-nearest-summary
      className="flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5 rounded-sm text-[0.8125rem] text-fg-muted outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
      aria-live="polite"
    >
      <LocateFixed className="size-3.5 shrink-0 text-brand-text" aria-hidden />
      <span>
        {fmt(count)} {count === 1 ? 'event' : 'events'} by distance from <b className="font-semibold text-fg">{placeName}</b>
      </span>
      <span aria-hidden className="text-fg-subtle">
        ·
      </span>
      <button
        type="button"
        onClick={onChangePlace}
        className="press -my-2 inline-flex h-11 items-center rounded-sm font-medium text-brand-text underline-offset-4 outline-none hover-fine:hover:underline focus-visible:ring-2 focus-visible:ring-ring pointer-fine:my-0 pointer-fine:h-auto"
      >
        Change place
      </button>
    </p>
  )
}
