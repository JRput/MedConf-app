'use client'

import * as React from 'react'
import Link from 'next/link'
import { MapIcon } from 'lucide-react'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { parseDirectoryUrl, parseOpenParam, serializeDirectoryFilters, withOpenParam } from '@/lib/directory-url'
import { countActiveFilters, serverDirectoryFilters, sortAfterQueryChange, type DirectoryFacets, type DirectoryFilters, type DirectoryPage, type DirectorySort } from '@/lib/directory-query'
import { directoryHeaderTotal, pageAfterPlace, shouldReloadForNearest, type NearestPlace } from '@/lib/atlas/nearest'
import { loadedDocumentUrl, policyAllowsLocation } from '@/lib/atlas/policy'
import type { Units } from '@/lib/atlas/distance'
import { Button } from '@/components/ui/button'
import { useSaved } from '@/hooks/useSaved'
import { SearchInput } from './SearchInput'
import { QuickFilterChips } from './QuickFilterChips'
import { ActiveFilterChips } from './ActiveFilterChips'
import { FilterSidebar } from './FilterSidebar'
import { FilterSheet } from './FilterSheet'
import { SortMenu } from './SortMenu'
import { SaveSearchButton } from './SaveSearchButton'
import { ResultsList } from './ResultsList'
import { Pagination } from './Pagination'
import { CommandPalette } from './CommandPalette'
import { DirectoryTabs } from './DirectoryTabs'
import { ForYouEmpty, ForYouNotice, ForYouSortLabel } from './ForYouNotice'
import { parseDirectoryView, withView, type DirectoryView, type ForYouSummary } from '@/lib/for-you'
import { SignInPrompt } from '@/components/auth/SignInPrompt'
import { AnimatedNumber } from '@/components/motion/AnimatedNumber'
import type { FilterPatch } from './FilterControls'
import { NearestResults } from './NearestResults'
import { atlasHrefFor } from './atlas-link'
import { forgetPlace, rememberPlace, rememberUnits, rememberedPlace, rememberedUnits } from './nearest-memory'

interface DirectoryData {
  rows: DirectoryPage['rows']
  total: number
  page: number
  pageSize: number
  facets: DirectoryFacets | null
  /** For you tab only (UX Brief E §1): what the list is based on; absent on the All tab. */
  forYou?: ForYouSummary | null
}

/**
 * Owns all directory interaction state. The FIRST page is server-rendered by
 * app/conferences/page.tsx straight off `queryDirectory`/`queryFacets` (fast,
 * indexable); every filter/sort/page change after that goes through this
 * client component, which re-fetches via /api/directory and pushes the new
 * state into the URL so links stay shareable.
 *
 * Sort "Nearest" (ATLAS-P2-T2) is the one exception: the list is sorted on the device (NearestResults). The URL says
 * sort=nearest, but the request to /api/directory is built from serverDirectoryFilters (sort=date) and the place is
 * kept in memory only (nearest-memory.ts), never in the URL, a request, storage or analytics.
 */
/** Thrown when /api/directory answers 401 / sign_in_required. */
class SignedOutError extends Error {}

export function DirectoryClient({
  initialFilters,
  initialView = 'all',
  initialData,
  initialError = null,
  fixture,
}: {
  initialFilters: DirectoryFilters
  /** The tab the server rendered (?view=foryou); All otherwise. */
  initialView?: DirectoryView
  initialData: DirectoryData
  initialError?: string | null
  fixture: boolean
}) {
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const [isPending, startTransition] = React.useTransition()
  const { savedIds, toggleSave } = useSaved()

  const filters = React.useMemo(() => parseDirectoryUrl(searchParams), [searchParams])
  // All / For you lives in the URL only (?view=foryou): kept while the user moves around the directory, gone on a
  // fresh visit to /conferences, so All is always the default on first load (E1.4). No browser storage.
  const view = parseDirectoryView(searchParams)
  // Chips, toggles and the tab show a change the instant they are pressed: the optimistic value holds until the
  // navigation that carries it into the URL has finished, then the real URL value takes over (they are equal).
  const [shownFilters, setShownFilters] = React.useOptimistic(filters)
  const [shownView, setShownView] = React.useOptimistic(view)
  // Kinetic D2: the row expanded in place lives only in the URL (?open=<id>), so refresh and Back keep it. It is not a
  // filter: `navigate` rebuilds the query from the filters, so any filter / sort / page change drops it.
  const openId = parseOpenParam(searchParams)
  const setOpenId = React.useCallback(
    (id: number | null) => {
      const qs = withOpenParam(window.location.search, id).toString()
      // A history REPLACE outside the router (Next keeps useSearchParams in step): no new entry, no scroll, and no
      // server round trip just to open a row.
      window.history.replaceState(null, '', `${pathname}${qs ? `?${qs}` : ''}${window.location.hash}`)
    },
    [pathname]
  )

  const [data, setData] = React.useState<DirectoryData>(initialData)
  const [loading, setLoading] = React.useState(false)
  const [error, setError] = React.useState<string | null>(initialError)
  const [signedOut, setSignedOut] = React.useState(false)
  // The server never sorts by distance: a fetch key (and request) uses the server's filters, so switching between Date
  // and Nearest re-uses the page already loaded (its facets and total) instead of asking again.
  const lastKeyRef = React.useRef(JSON.stringify([serverDirectoryFilters(initialFilters), initialView]))
  const abortRef = React.useRef<AbortController | null>(null)
  // For you "Try again": the URL does not change, so a counter forces the re-fetch.
  const [retryCount, setRetryCount] = React.useState(0)

  React.useEffect(() => {
    const serverFilters = serverDirectoryFilters(filters)
    const key = JSON.stringify([serverFilters, view])
    if (key === lastKeyRef.current) return
    lastKeyRef.current = key

    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller

    setLoading(true)
    setError(null)
    setSignedOut(false)

    const params = withView(serializeDirectoryFilters(serverFilters), view)
    params.set('facets', '1')
    if (fixture) params.set('fixture', '1')

    fetch(`/api/directory?${params.toString()}`, { signal: controller.signal })
      .then((r) => {
        if (r.status === 401) throw new SignedOutError()
        if (!r.ok) throw new Error(`Request failed (${r.status})`)
        return r.json()
      })
      .then((json: { rows: DirectoryPage['rows']; total: number; page: number; pageSize: number; facets: DirectoryFacets | null; forYou?: ForYouSummary | null; error?: string }) => {
        if (json.error === 'sign_in_required') throw new SignedOutError()
        if (json.error) throw new Error(json.error)
        setData({ rows: json.rows, total: json.total, page: json.page, pageSize: json.pageSize, facets: json.facets, forYou: json.forYou ?? null })
        setLoading(false)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        if (err instanceof SignedOutError) {
          setSignedOut(true)
          setLoading(false)
          return
        }
        setError(
          view === 'foryou'
            ? 'We couldn’t load the events picked for you.'
            : err instanceof Error ? err.message : 'Something went wrong loading the directory.'
        )
        setLoading(false)
      })

    return () => controller.abort()
  }, [filters, view, fixture, retryCount])

  function navigate(next: DirectoryFilters, nextView: DirectoryView = shownView) {
    // Every filter parameter is kept; only the view parameter is added or removed (E1.1).
    const params = withView(serializeDirectoryFilters(next), nextView)
    const qs = params.toString()
    startTransition(() => {
      setShownFilters(next)
      setShownView(nextView)
      router.push(qs ? `${pathname}?${qs}` : pathname, { scroll: false })
    })
  }

  function patch(p: FilterPatch) {
    const next: DirectoryFilters = { ...shownFilters, ...p }
    if (!('page' in p)) next.page = 1
    // Typing a search switches to Relevance, clearing it goes back to Date; an explicit sort stays.
    if ('q' in p && !('sort' in p)) next.sort = sortAfterQueryChange(shownFilters, next.q)
    navigate(next)
  }

  function switchView(next: DirectoryView) {
    if (next === shownView) return
    navigate({ ...shownFilters, page: 1 }, next)
  }

  /* ------------------------------------------------------------------ Nearest (device only) */
  // The place and the units live here and in nearest-memory.ts (module memory: survives Back from an event page, gone
  // on reload). Nothing else ever sees them.
  const [place, setPlaceState] = React.useState<NearestPlace | null>(() => rememberedPlace())
  const [units, setUnitsState] = React.useState<Units>(() => rememberedUnits())
  const [focusNearestCard, setFocusNearestCard] = React.useState(false)
  const nearestOn = shownView !== 'foryou' && shownFilters.sort === 'nearest'
  const nearestInUrl = view !== 'foryou' && filters.sort === 'nearest'

  // The events listed by distance (NearestResults reports it): while Nearest is on the header counts those (F-ATLAS-P2 #7).
  const [nearestTotal, setNearestTotal] = React.useState<number | null>(null)

  const setPlace = (next: NearestPlace | null) => {
    rememberPlace(next)
    setPlaceState(next)
    setFocusNearestCard(next === null)
    // A new place is a new order: start again from its nearest events (F-ATLAS-P2 #5).
    const page = pageAfterPlace(next, shownFilters.page)
    if (page !== null) patch({ page })
  }
  const setUnits = (next: Units) => {
    rememberUnits(next)
    setUnitsState(next)
  }
  function changeSort(sort: DirectorySort) {
    if (sort === shownFilters.sort) return
    if (sort === 'nearest') setFocusNearestCard(true)
    else {
      forgetPlace()
      setPlaceState(null)
    }
    patch({ sort })
  }

  // A Permissions-Policy belongs to the document: arriving at /conferences by an in-app link keeps the first page's
  // geolocation=(). While Nearest is waiting for a place, reload once if this document was not loaded at /conferences
  // (lib/atlas/nearest.ts shouldReloadForNearest; the reloaded one was, so it never repeats). The reload keeps the
  // address, which holds no place.
  React.useEffect(() => {
    if (!nearestInUrl || place) return
    if (shouldReloadForNearest(policyAllowsLocation(), loadedDocumentUrl())) window.location.reload()
  }, [nearestInUrl, place])

  function clearAll() {
    navigate({ ...shownFilters, q: '', dateFrom: null, dateTo: null, datePreset: null, format: [], type: [], specialty: [], region: [], scope: null, countryName: [], nonClinical: false, price: 'any', society: [], cpd: false, abstractsOpen: false, abstractsOpening: false, earlyBirdSoon: false, sort: sortAfterQueryChange(shownFilters, ''), page: 1 })
  }

  const activeFilterCount = countActiveFilters(shownFilters)
  const forYou = view === 'foryou'
  const forYouSummary = forYou ? data.forYou ?? null : null
  // Before the first For you answer arrives (switching from All), the summary is unknown: show the list's loading state.
  const forYouEmpty = forYou && !!forYouSummary?.empty && !loading && !isPending && !error
  // Live societies from the facets (same definition as the homepage); hidden until the facets load.
  const societyCount = data.facets?.societiesLive ?? null
  const headerTotal = directoryHeaderTotal(nearestOn, nearestTotal, data.total)

  return (
    <div className="mx-auto max-w-[1320px] px-4 pb-20 sm:px-6">
      <CommandPalette fixture={fixture} />

      <header className="border-b border-border py-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h1 className="type-poster text-fg-strong">Conference directory</h1>
          {/* One span inside the chip: chip-bracket is a flex row, and loose text nodes would lose their spaces. */}
          <p className="chip-bracket">
            <span>
              <AnimatedNumber value={headerTotal} /> event{headerTotal === 1 ? '' : 's'}
              {societyCount !== null && ` · ${societyCount.toLocaleString()} societies`}
            </span>
          </p>
        </div>

        <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <SearchInput value={filters.q} onChange={(q) => patch({ q })} className="w-full sm:max-w-sm" />
          <QuickFilterChips filters={shownFilters} onChange={patch} facets={data.facets} />
        </div>

        <div className="mt-4">
          <DirectoryTabs value={shownView} onChange={switchView} />
        </div>
      </header>

      <div className="flex flex-col gap-6 pt-6 lg:flex-row">
        <FilterSidebar filters={shownFilters} facets={data.facets} onChange={patch} onClearAll={clearAll} />

        <div className="min-w-0 flex-1">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <FilterSheet filters={shownFilters} facets={data.facets} activeCount={activeFilterCount} onChange={patch} onClearAll={clearAll} />
              <ActiveFilterChips filters={shownFilters} onChange={patch} />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {forYou ? (
                <ForYouSortLabel summary={forYouSummary} />
              ) : (
                <>
                  <SaveSearchButton filters={filters} />
                  {/* The Atlas with the same filters (sort, page and region are list-only and dropped). */}
                  <Button asChild variant="outline" size="sm" className="h-11 sm:h-8">
                    <Link href={atlasHrefFor(shownFilters)}>
                      <MapIcon aria-hidden />
                      Map
                    </Link>
                  </Button>
                  <SortMenu value={shownFilters.sort} hasQuery={!!shownFilters.q.trim()} onChange={changeSort} />
                </>
              )}
            </div>
          </div>

          {forYou && forYouSummary && !forYouSummary.empty && !signedOut && !error && <ForYouNotice summary={forYouSummary} />}

          {signedOut ? (
            <SignInPrompt
              next={`${pathname}${searchParams.toString() ? `?${searchParams.toString()}` : ''}`}
              title="Your session has ended"
            />
          ) : forYouEmpty ? (
            <ForYouEmpty />
          ) : nearestOn ? (
            <NearestResults
              filters={shownFilters}
              place={place}
              units={units}
              focusCard={focusNearestCard}
              savedIds={savedIds}
              facets={data.facets}
              onToggleSave={(id) => toggleSave(id)}
              onPlace={setPlace}
              onUnits={setUnits}
              onBackToDate={() => changeSort('date')}
              onPage={(page) => patch({ page })}
              onClearAll={clearAll}
              onBroadenDate={() => patch({ datePreset: null, dateFrom: null, dateTo: null })}
              onSignedOut={() => setSignedOut(true)}
              onTotal={setNearestTotal}
            />
          ) : (
          <ResultsList
            rows={data.rows}
            loading={loading || isPending}
            error={error}
            facets={data.facets}
            savedIds={savedIds}
            onToggleSave={(id) => toggleSave(id)}
            onClearAll={clearAll}
            onBroadenDate={() => patch({ datePreset: null, dateFrom: null, dateTo: null })}
            hasDateFilter={!!(filters.datePreset || filters.dateFrom || filters.dateTo)}
            scope={filters.scope}
            onRetry={() => {
              if (!forYou) return navigate(filters)
              lastKeyRef.current = ''
              setRetryCount((n) => n + 1)
            }}
            emptyTitle={forYou ? 'No upcoming events match your interests and filters' : undefined}
            emptyHint={forYou ? 'Try clearing a filter, or add specialties, societies or saved searches in Settings.' : undefined}
            openId={openId}
            onOpenChange={setOpenId}
          />
          )}

          {!forYouEmpty && !nearestOn && (
            <div className="mt-6">
              <Pagination page={data.page} pageSize={data.pageSize} total={data.total} onChange={(page) => patch({ page })} />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
