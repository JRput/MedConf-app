'use client'

// The directory's "Nearest" sort asks for a place first, with the Atlas's Near me card and the owner's wording
// (components/atlas/AtlasNearMe.tsx): "Use my location" (the browser asks only after this tap; coarse, with a timeout)
// or "Choose a town" (typeahead over the Atlas's own places; no outside lookup). The Atlas's map-service sentence is
// left out on purpose: no map loads here. The chosen place goes to the caller, which keeps it in memory only
// (nearest-memory.ts): never stored, never sent, never in the URL.

import * as React from 'react'
import { LocateFixed, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { NEAR_ME_CONSENT } from '@/components/atlas/AtlasNearMe'
import { COUNT, FILTER_INPUT, Option, useListNav } from '@/components/atlas/listbox'
import type { AtlasData } from '@/lib/atlas/data'
import { placeIndex } from '@/lib/atlas/search'
import { coarse } from '@/lib/atlas/distance'
import { policyAllowsLocation } from '@/lib/atlas/policy'
import type { NearestPlace } from '@/lib/atlas/nearest'

const fmt = (n: number) => n.toLocaleString('en-GB')

/** The Atlas's own messages (AtlasNearMe), so both pages say the same thing. */
export const BLOCKED_MESSAGE = "Location isn't available on this page right now. Choose a town instead."
const NO_GEO_MESSAGE = "Your browser can't share a location. Choose a town instead."
const FAILED_MESSAGE = "We couldn't get your location. Choose a town instead."

export function NearestPlaceCard({
  data,
  dataFailed,
  focusOnMount = false,
  onChoose,
  onCancel,
}: {
  /** the Atlas data, for the town list (null while it loads) */
  data: AtlasData | null
  dataFailed: boolean
  /** move focus into the card when it opens from the sort menu */
  focusOnMount?: boolean
  onChoose: (place: NearestPlace) => void
  /** back to the date order */
  onCancel: () => void
}) {
  const [mode, setMode] = React.useState<'ask' | 'town'>('ask')
  const [error, setError] = React.useState<string | null>(null)
  const [finding, setFinding] = React.useState(false)
  const [q, setQ] = React.useState('')
  const firstRef = React.useRef<HTMLButtonElement>(null)
  const townRef = React.useRef<HTMLInputElement>(null)
  const index = React.useMemo(() => (data ? placeIndex(data) : []), [data])

  React.useEffect(() => {
    if (!focusOnMount) return
    const id = requestAnimationFrame(() => firstRef.current?.focus())
    return () => cancelAnimationFrame(id)
  }, [focusOnMount])

  const query = q.trim().toLowerCase()
  const towns = !query
    ? index.slice(0, 6)
    : [
        ...index.filter((x) => x.place.city.toLowerCase().startsWith(query)),
        ...index.filter((x) => !x.place.city.toLowerCase().startsWith(query) && `${x.place.city} ${x.place.country ?? ''}`.toLowerCase().includes(query)),
      ].slice(0, 8)
  const pickTown = (i: number) => {
    const t = towns[i]
    if (!t || t.place.lat === null || t.place.lon === null) return
    onChoose({ lat: t.place.lat, lon: t.place.lon, label: t.place.city })
  }
  const nav = useListNav('nearest-town', towns.length, pickTown, query)

  const townMode = (err: string | null = null) => {
    setMode('town')
    setError(err)
    setQ('')
    requestAnimationFrame(() => townRef.current?.focus())
  }

  const useLocation = () => {
    // blocked by the page's permission policy (the browser would refuse without asking): say so, offer a town
    if (policyAllowsLocation() === false) return townMode(BLOCKED_MESSAGE)
    if (!('geolocation' in navigator)) return townMode(NO_GEO_MESSAGE)
    setFinding(true)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setFinding(false)
        onChoose({ ...coarse({ lat: pos.coords.latitude, lon: pos.coords.longitude }), label: 'Your location' })
      },
      () => {
        setFinding(false)
        townMode(FAILED_MESSAGE)
      },
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 600_000 }
    )
  }

  return (
    <section
      aria-labelledby="nearest-title"
      aria-describedby="nearest-text"
      className="relative rounded-lg border border-border bg-surface p-4 sm:max-w-[460px] sm:p-5"
    >
      <button
        type="button"
        onClick={onCancel}
        aria-label="Cancel and sort by date"
        className="press absolute top-2 right-2 inline-flex size-11 items-center justify-center rounded-md text-fg-muted outline-none transition-colors duration-150 hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg focus-visible:ring-2 focus-visible:ring-ring pointer-fine:size-8"
      >
        <X className="size-4" aria-hidden />
      </button>
      <p className="type-mono-label text-fg-muted">Near me</p>
      <h2 id="nearest-title" className="type-poster mt-1 pr-10 text-[1.625rem] leading-none text-fg-strong">
        Events near you
      </h2>
      <p id="nearest-text" className="mt-1.5 text-[0.84375rem] text-fg-muted">
        {NEAR_ME_CONSENT}
      </p>

      {mode === 'ask' ? (
        <div className="mt-3.5 flex flex-wrap gap-2">
          <Button ref={firstRef} type="button" onClick={useLocation} disabled={finding} className="h-11 pointer-fine:h-9">
            <LocateFixed aria-hidden />
            {finding ? 'Finding you…' : 'Use my location'}
          </Button>
          <Button type="button" variant="outline" onClick={() => townMode()} className="h-11 pointer-fine:h-9">
            Choose a town
          </Button>
        </div>
      ) : (
        <div className="mt-3.5">
          <label htmlFor="nearest-town" className="mb-1.5 block text-[0.75rem] font-medium text-fg">
            Town or city
          </label>
          <input
            id="nearest-town"
            ref={townRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={nav.onKeyDown}
            placeholder="Start typing a town or city"
            role="combobox"
            aria-expanded="true"
            aria-controls="nearest-town-list"
            aria-autocomplete="list"
            aria-activedescendant={towns.length ? `nearest-town-${nav.active}` : undefined}
            autoComplete="off"
            className={FILTER_INPUT}
          />
          <ul id="nearest-town-list" role="listbox" aria-label="Towns" data-lenis-prevent className="scroll-quiet mt-1.5 max-h-[240px] overflow-y-auto overscroll-contain">
            {towns.map((t, i) => (
              <Option key={t.place.key} id={`nearest-town-${i}`} index={i} active={nav.active === i} onPick={() => pickTown(i)} onHover={() => nav.setActive(i)}>
                <span>
                  {t.place.city}
                  {t.place.country && <span className="text-[0.75rem] text-fg-muted"> · {t.place.country}</span>}
                </span>
                <span className={COUNT}>{fmt(t.all)}</span>
              </Option>
            ))}
            {!towns.length && (
              <li className="px-2.5 py-2 text-[0.75rem] text-fg-muted">
                {data ? 'No match in our list of places.' : dataFailed ? 'Our list of places could not be loaded.' : 'Loading our list of places…'}
              </li>
            )}
          </ul>
        </div>
      )}
      {error && (
        <p role="status" className={cn('mt-2.5 text-[0.78125rem] text-clay-text')}>
          {error}
        </p>
      )}
    </section>
  )
}
