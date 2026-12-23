'use client'

// Near me's consent card (exactly as approved): the owner's wording, then "Use my location" (the browser asks only
// after this tap; coarse, with a timeout) or "Choose a town" (typeahead over the Atlas's own places, no outside
// lookup). The location goes to the page's memory only: it is never stored, never sent, never put in the URL.

import * as React from 'react'
import { LocateFixed } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { AtlasData } from '@/lib/atlas/data'
import { placeIndex } from '@/lib/atlas/search'
import { coarse } from '@/lib/atlas/distance'
import { policyAllowsLocation } from '@/lib/atlas/policy'
import type { NearPoint } from '@/lib/atlas/group'
import { COUNT, FILTER_INPUT, Option, useListNav } from '@/components/atlas/listbox'

export const NEAR_ME_CONSENT = "Use your location to sort events by distance. It's used on this device only and never stored or sent to MediCon."
/** F-ATLAS finding 3: the map tiles for the area shown come from the map service (the camera centre is rounded to ~25 km). */
export const NEAR_ME_TILES = 'The map service loads the general area shown, as with any online map.'

const fmt = (n: number) => n.toLocaleString('en-GB')

export function AtlasNearMe({
  open,
  data,
  panelRef,
  onChoose,
}: {
  open: boolean
  data: AtlasData | null
  panelRef: React.RefObject<HTMLDivElement | null>
  onChoose: (point: NearPoint & { label: string }) => void
}) {
  const [mode, setMode] = React.useState<'ask' | 'town'>('ask')
  const [error, setError] = React.useState<string | null>(null)
  const [finding, setFinding] = React.useState(false)
  const [q, setQ] = React.useState('')
  const [wasOpen, setWasOpen] = React.useState(open)
  if (wasOpen !== open) {
    setWasOpen(open)
    if (open) {
      setMode('ask')
      setError(null)
      setQ('')
    }
  }
  const townRef = React.useRef<HTMLInputElement>(null)
  const index = React.useMemo(() => (data ? placeIndex(data) : []), [data])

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
  const nav = useListNav('atlas-town', towns.length, pickTown, query)

  const townMode = (err: string | null = null) => {
    setMode('town')
    setError(err)
    setQ('')
    requestAnimationFrame(() => townRef.current?.focus())
  }

  const useLocation = () => {
    // blocked by the page's permission policy (the browser would refuse without asking): say so, offer a town
    if (policyAllowsLocation() === false) return townMode("Location isn't available on this page right now. Choose a town instead.")
    if (!('geolocation' in navigator)) return townMode("Your browser can't share a location. Choose a town instead.")
    setFinding(true)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setFinding(false)
        onChoose({ ...coarse({ lat: pos.coords.latitude, lon: pos.coords.longitude }), label: 'Your location' })
      },
      () => {
        setFinding(false)
        townMode("We couldn't get your location. Choose a town instead.")
      },
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 600_000 }
    )
  }

  return (
    <div
      ref={panelRef}
      role="dialog"
      aria-labelledby="atlas-near-title"
      aria-describedby="atlas-near-text"
      data-state={open ? 'open' : 'closed'}
      inert={!open}
      tabIndex={-1}
      className="atlas-consent absolute top-0 right-[calc(100%+10px)] z-[25] w-[330px] rounded-[14px] border border-border bg-surface p-4 text-left shadow-[var(--atlas-shadow-lg)] outline-none max-sm:fixed max-sm:top-auto max-sm:right-2 max-sm:bottom-2 max-sm:left-2 max-sm:w-auto"
    >
      <p className="type-mono-label text-fg-muted">Near me</p>
      <h3 id="atlas-near-title" className="type-poster mt-1 text-[1.625rem] leading-none">
        Events near you
      </h3>
      <p id="atlas-near-text" className="mt-1.5 text-[0.84375rem] text-fg-muted">
        {NEAR_ME_CONSENT} {NEAR_ME_TILES}
      </p>
      {mode === 'ask' ? (
        <div className="mt-3.5 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={useLocation}
            disabled={finding}
            data-autofocus
            className="press inline-flex h-11 items-center gap-2 rounded-[10px] bg-brand px-3.5 text-sm font-semibold text-fg-onbrand outline-none hover-fine:hover:bg-brand-hover focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-70 pointer-fine:h-10"
          >
            <LocateFixed className="size-4" aria-hidden />
            {finding ? 'Finding you…' : 'Use my location'}
          </button>
          <button
            type="button"
            onClick={() => townMode()}
            className="press inline-flex h-11 items-center rounded-[10px] border border-border px-3.5 text-sm font-medium outline-none hover-fine:hover:bg-surface-hover focus-visible:ring-2 focus-visible:ring-ring pointer-fine:h-10"
          >
            Choose a town
          </button>
        </div>
      ) : (
        <div className="mt-3.5">
          <label htmlFor="atlas-town" className="mb-1.5 block text-[0.75rem] font-medium">
            Town or city
          </label>
          <input
            id="atlas-town"
            ref={townRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={nav.onKeyDown}
            placeholder="Start typing a town or city"
            role="combobox"
            aria-expanded="true"
            aria-controls="atlas-town-list"
            aria-autocomplete="list"
            aria-activedescendant={towns.length ? `atlas-town-${nav.active}` : undefined}
            autoComplete="off"
            className={FILTER_INPUT}
          />
          <ul id="atlas-town-list" role="listbox" aria-label="Towns" data-lenis-prevent className="scroll-quiet mt-1.5 max-h-[240px] overflow-y-auto overscroll-contain">
            {towns.map((t, i) => (
              <Option key={t.place.key} id={`atlas-town-${i}`} index={i} active={nav.active === i} onPick={() => pickTown(i)} onHover={() => nav.setActive(i)}>
                <span>
                  {t.place.city}
                  {t.place.country && <span className="text-[0.75rem] text-fg-muted"> · {t.place.country}</span>}
                </span>
                <span className={COUNT}>{fmt(t.all)}</span>
              </Option>
            ))}
            {!towns.length && <li className="px-2.5 py-2 text-[0.75rem] text-fg-muted">No match in our list of places.</li>}
          </ul>
        </div>
      )}
      {error && <p className={cn('mt-2.5 text-[0.78125rem] text-clay-text')}>{error}</p>}
    </div>
  )
}
