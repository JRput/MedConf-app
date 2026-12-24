'use client'

// The public Atlas teaser (signed out): the signed-in engine (AtlasMap, same style, pins, clusters, country pins, spin,
// zoom / reset, theme) fed ONLY by atlas_preview() — places and counts, passed in as props by the page, never fetched
// here. A city pin opens a small card with the place, its number of events and the way in; clusters and country pins
// zoom in to split, as signed in. No search, filters, month bar, Near me or list (signed-in features). This component
// makes no request of its own, never asks for the visitor's location, writes nothing to the address bar or to any
// browser storage.

import * as React from 'react'
import { useTheme } from 'next-themes'
import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/ui/button'
import { AtlasMap, type AtlasFatal, type AtlasMapHandle, type AtlasSelection } from '@/components/atlas/AtlasMap'
import { AtlasControls } from '@/components/atlas/AtlasControls'
import { AtlasTeaserCard } from '@/components/atlas/AtlasTeaserCard'
import { AtlasTeaserTopBar, AtlasTeaserTotals, AtlasTeaserUnavailable } from '@/components/atlas/AtlasTeaserParts'
import { teaserData, teaserPlacements, teaserTotals, type AtlasPreview } from '@/lib/atlas/teaser'
import type { AtlasCamera, AtlasCityRef } from '@/lib/atlas/url'
import type { Placements } from '@/lib/atlas/group'

function findCityKey(p: Placements, ref: AtlasCityRef): string | null {
  for (const g of p.cities.values()) if (g.place.city === ref.city && (g.place.country ?? null) === ref.country) return g.key
  for (const g of p.cities.values()) if (g.place.city.toLowerCase() === ref.city.toLowerCase() && (!ref.country || g.place.country === ref.country)) return g.key
  return null
}

export function AtlasTeaser({
  preview,
  signInHref,
  signUpHref,
  initialCity = null,
  initialCamera = null,
}: {
  preview: AtlasPreview
  /** header buttons: back to this same /atlas address after signing in */
  signInHref: string
  signUpHref: string
  /** a shared link's place: its card opens once the map is ready */
  initialCity?: AtlasCityRef | null
  initialCamera?: AtlasCamera | null
}) {
  const { resolvedTheme, setTheme } = useTheme()
  const theme = resolvedTheme === 'dark' ? 'dark' : 'light'

  const data = React.useMemo(() => teaserData(preview), [preview])
  const placements = React.useMemo(() => teaserPlacements(preview, data), [preview, data])
  const totals = React.useMemo(() => teaserTotals(preview), [preview])

  const [attempt, setAttempt] = React.useState(0)
  const [fatal, setFatal] = React.useState<AtlasFatal | null>(null)
  const [mapReady, setMapReady] = React.useState(false)
  const [handle, setHandle] = React.useState<AtlasMapHandle | null>(null)
  const [contextLost, setContextLost] = React.useState(false)

  /* ------------------------------------------------------------------ the card */
  const [cardKey, setCardKey] = React.useState<string | null>(null)
  const [instant, setInstant] = React.useState(false)
  const cardRef = React.useRef<HTMLDivElement>(null)
  const opener = React.useRef<HTMLElement | null>(null)
  const moveCamera = React.useRef(true)

  const openCity = React.useCallback((key: string, opts: { camera?: boolean } = {}) => {
    const a = document.activeElement
    opener.current = a instanceof HTMLElement && a !== document.body ? a : null
    moveCamera.current = opts.camera ?? true
    setInstant(false)
    setCardKey(key)
  }, [])

  const closeCard = React.useCallback((fromKeyboard: boolean) => {
    setInstant(fromKeyboard)
    setCardKey(null)
    const el = opener.current
    opener.current = null
    if (el && el.isConnected) el.focus({ preventScroll: true })
  }, [])

  const onMeasured = (key: string, height: number) => {
    if (moveCamera.current) handle?.focusCity(key, { popupHeight: height })
    moveCamera.current = true
    cardRef.current?.focus({ preventScroll: true })
  }

  const onSelect = React.useCallback(
    (sel: AtlasSelection | null) => {
      if (sel) openCity(sel.key)
      else setCardKey((k) => (k ? null : k))
    },
    [openCity]
  )

  const onReady = React.useCallback((h: AtlasMapHandle) => {
    setHandle(h)
    setMapReady(true)
  }, [])

  React.useEffect(() => {
    handle?.setSelected(cardKey)
    handle?.setSpinHold(!!cardKey)
  }, [handle, cardKey])

  // A shared link: open its place once the map is ready (the camera stays where the link put it, if it said).
  const restored = React.useRef(false)
  React.useEffect(() => {
    if (restored.current || !handle || !initialCity) return
    const key = findCityKey(placements, initialCity)
    if (!key) return
    const t = window.setTimeout(() => {
      restored.current = true
      openCity(key, { camera: !initialCamera })
    }, 0)
    return () => window.clearTimeout(t)
  }, [handle, placements, initialCity, initialCamera, openCity])

  // Escape closes the card, at once (a keyboard action never animates).
  React.useEffect(() => {
    if (!cardKey) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return
      e.preventDefault()
      closeCard(true)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [cardKey, closeCard])

  /* ------------------------------------------------------------------ controls */
  const resetView = () => {
    setCardKey(null)
    handle?.resetView()
  }

  const retry = () => {
    setFatal(null)
    setMapReady(false)
    setHandle(null)
    setContextLost(false)
    setCardKey(null)
    restored.current = false
    setAttempt((a) => a + 1)
  }

  const coverDone = mapReady || !!fatal

  return (
    <div data-lenis-prevent className="atlas-root fixed inset-0 isolate overflow-hidden overscroll-none bg-bg text-fg">
      {!fatal && (
        <AtlasMap
          key={attempt}
          teaser
          data={data}
          placements={placements}
          theme={theme}
          initialCamera={initialCamera}
          onReady={onReady}
          onFatal={setFatal}
          onSelect={onSelect}
          onContextLost={setContextLost}
        />
      )}

      <AtlasTeaserTopBar signInHref={signInHref} signUpHref={signUpHref} />

      {mapReady && !fatal && (
        <>
          <AtlasTeaserCard
            cityKey={cardKey}
            instant={instant}
            placements={placements}
            handle={handle}
            cardRef={cardRef}
            onClose={closeCard}
            onMeasured={onMeasured}
          />
          <AtlasControls
            teaser
            dark={theme === 'dark'}
            onZoomIn={() => handle?.zoomIn()}
            onZoomOut={() => handle?.zoomOut()}
            onReset={resetView}
            onTheme={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
          />
          {/* On phones the card sits above the map credit (MapLibre's compact attribution), which stays readable. */}
          <div className="pointer-events-none absolute right-[72px] bottom-7 left-3 z-10 flex items-end max-sm:right-2 max-sm:bottom-11 max-sm:left-2 [&>*]:pointer-events-auto">
            <AtlasTeaserTotals totals={totals} />
          </div>
        </>
      )}

      {/* Loading cover: the MC mark on the page colour, gone once the first frame with pins is drawn. */}
      <div className="atlas-cover absolute inset-0 z-30 grid place-items-center bg-bg" data-state={coverDone ? 'done' : 'loading'} aria-hidden={coverDone}>
        <div className="flex flex-col items-center gap-3" role="status">
          <Logo size="md" wordmark={false} />
          <p className="font-mono text-[11px] tracking-[0.06em] text-fg-muted uppercase">Loading the Atlas</p>
        </div>
      </div>

      {fatal && (
        <AtlasTeaserUnavailable
          signInHref={signInHref}
          signUpHref={signUpHref}
          reason={fatal === 'unsupported' ? 'unsupported' : 'unavailable'}
          onRetry={fatal === 'load' ? retry : undefined}
        />
      )}

      {contextLost && !fatal && (
        <div className="absolute inset-x-0 bottom-16 z-30 flex justify-center px-4" role="status">
          <div className="flex items-center gap-3 rounded-xl border border-border bg-surface px-4 py-3 text-sm shadow-md">
            <span>Restoring the map…</span>
            <Button size="sm" variant="outline" onClick={retry} className="pointer-coarse:h-11">
              Reload the map
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
