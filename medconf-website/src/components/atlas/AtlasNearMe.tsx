'use client'

// Near me's consent card (exactly as approved): the owner's wording, then "Use my location" (the browser asks only
// after this tap; coarse, with a timeout) or "Choose a town" (typeahead over the Atlas's own places, then the bundled
// list of UK towns, loaded only when the picker opens; no outside lookup). The location goes to the page's memory
// only: it is never stored, never sent, never put in the URL. A fix that arrives after the card was closed is
// ignored (F-A8 L2). When this document's permission policy blocks location, "Use my location" asks the page to
// reload once into an /atlas document and reopen this card (lib/atlas/policy.ts, F-A8 M4).

import * as React from 'react'
import { LocateFixed } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { AtlasData } from '@/lib/atlas/data'
import { placeIndex } from '@/lib/atlas/search'
import { coarse } from '@/lib/atlas/distance'
import { loadedDocumentUrl, locationAction, policyAllowsLocation } from '@/lib/atlas/policy'
import { loadUkTowns, townOptions, type UkTown } from '@/lib/atlas/uk-towns'
import type { NearPoint } from '@/lib/atlas/group'
import { COUNT, FILTER_INPUT, Option, useListNav } from '@/components/atlas/listbox'

export const NEAR_ME_CONSENT = "Use your location to sort events by distance. It's used on this device only and never stored or sent to MediCon."
/** F-ATLAS finding 3: the map tiles for the area shown come from the map service (the camera centre is rounded to ~25 km). */
export const NEAR_ME_TILES = 'The map service loads the general area shown, as with any online map.'

const fmt = (n: number) => n.toLocaleString('en-GB')

export function AtlasNearMe({
  open,
  instant = false,
  data,
  panelRef,
  onChoose,
  onNeedsReload,
}: {
  open: boolean
  /** opened / closed from the keyboard: no animation */
  instant?: boolean
  data: AtlasData | null
  panelRef: React.RefObject<HTMLDivElement | null>
  /** fromKeyboard: picked with Enter / Space (what it opens then appears at once) */
  onChoose: (point: NearPoint & { label: string }, fromKeyboard: boolean) => void
  /** location is blocked by this document's policy and a reload into an /atlas document can fix it */
  onNeedsReload: () => void
}) {
  const [mode, setMode] = React.useState<'ask' | 'town'>('ask')
  const [error, setError] = React.useState<string | null>(null)
  const [finding, setFinding] = React.useState(false)
  const [q, setQ] = React.useState('')
  const [wasOpen, setWasOpen] = React.useState(open)
  if (wasOpen !== open) {
    setWasOpen(open)
    setFinding(false)
    if (open) {
      setMode('ask')
      setError(null)
      setQ('')
    }
  }
  // Every "Use my location" tap gets a number; closing the card moves it on, so a late answer is dropped (F-A8 L2).
  const request = React.useRef(0)
  React.useEffect(() => {
    if (!open) request.current++
  }, [open])

  const townRef = React.useRef<HTMLInputElement>(null)
  const index = React.useMemo(() => (data ? placeIndex(data) : []), [data])
  // The bundled UK towns: fetched (as their own file) the first time the town picker opens.
  const [ukTowns, setUkTowns] = React.useState<readonly UkTown[]>([])
  React.useEffect(() => {
    if (mode !== 'town' || ukTowns.length) return
    let live = true
    loadUkTowns().then(
      (t) => {
        if (live) setUkTowns(t)
      },
      () => {
        /* places with events still work without the extra towns */
      }
    )
    return () => {
      live = false
    }
  }, [mode, ukTowns.length])

  const query = q.trim().toLowerCase()
  const towns = townOptions(index, ukTowns, query)
  const pickTown = (i: number, fromKeyboard: boolean) => {
    const t = towns[i]
    if (!t) return
    onChoose({ lat: t.lat, lon: t.lon, label: t.label }, fromKeyboard)
  }
  const nav = useListNav('atlas-town', towns.length, pickTown, query)

  const townMode = (err: string | null = null) => {
    setMode('town')
    setError(err)
    setQ('')
    requestAnimationFrame(() => townRef.current?.focus())
  }

  const locate = (fromKeyboard: boolean) => {
    // blocked by this document's permission policy: reload once into an /atlas document (the card reopens there), or,
    // when that cannot help, say so and offer a town
    const action = locationAction(policyAllowsLocation(), loadedDocumentUrl())
    if (action === 'reload') return onNeedsReload()
    if (action === 'town') return townMode("Location isn't available on this page right now. Choose a town instead.")
    if (!('geolocation' in navigator)) return townMode("Your browser can't share a location. Choose a town instead.")
    const id = ++request.current
    setFinding(true)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        if (id !== request.current) return
        setFinding(false)
        onChoose({ ...coarse({ lat: pos.coords.latitude, lon: pos.coords.longitude }), label: 'Your location' }, fromKeyboard)
      },
      () => {
        if (id !== request.current) return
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
      data-instant={instant ? '' : undefined}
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
            onClick={(e) => locate(e.detail === 0)}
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
              <Option key={t.key} id={`atlas-town-${i}`} index={i} active={nav.active === i} onPick={(kb) => pickTown(i, kb)} onHover={() => nav.setActive(i)}>
                <span>
                  {t.label}
                  {t.sub && <span className="text-[0.75rem] text-fg-muted"> · {t.sub}</span>}
                </span>
                {t.count != null && <span className={COUNT}>{fmt(t.count)}</span>}
              </Option>
            ))}
            {!towns.length && <li className="px-2.5 py-2 text-[0.75rem] text-fg-muted">No match in our list of places and UK towns.</li>}
          </ul>
        </div>
      )}
      {error && <p className={cn('mt-2.5 text-[0.78125rem] text-clay-text')}>{error}</p>}
    </div>
  )
}
