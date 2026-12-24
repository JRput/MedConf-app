'use client'

// The public Atlas teaser (signed out): the signed-in engine (AtlasMap, same style, pins, clusters, country pins, spin,
// zoom / reset, theme) fed ONLY by atlas_preview() — places and counts, passed in as props by the page, never fetched
// here. A city pin opens a small card with the place, its number of events and the way in; clusters and country pins
// zoom in to split, as signed in. No search, filters, month bar, Near me or events list (signed-in features). "List
// places" (F-ATLAS-P2 #3) opens every place with its count as buttons: the keyboard and screen-reader route to the
// cards. This component makes no request of its own, never asks for the visitor's location, writes nothing to the
// address bar or to any browser storage.

import * as React from 'react'
import { useTheme } from 'next-themes'
import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/ui/button'
import { AtlasMap, type AtlasFatal, type AtlasMapHandle, type AtlasSelection } from '@/components/atlas/AtlasMap'
import { AtlasControls } from '@/components/atlas/AtlasControls'
import { AtlasTeaserCard } from '@/components/atlas/AtlasTeaserCard'
import { AtlasTeaserPlaces } from '@/components/atlas/AtlasTeaserPlaces'
import { AtlasTeaserTopBar, AtlasTeaserTotals, AtlasTeaserUnavailable } from '@/components/atlas/AtlasTeaserParts'
import { teaserData, teaserPlaceList, teaserPlacements, teaserTotals, type AtlasPreview } from '@/lib/atlas/teaser'
import { topLayer } from '@/lib/atlas/layers'
import { useAtlasFullscreen } from '@/lib/atlas/fullscreen'
import { useBottomInset } from '@/components/atlas/useBottomInset'
import type { AtlasCamera, AtlasCityRef } from '@/lib/atlas/url'
import type { Placements } from '@/lib/atlas/group'
import type { Padding } from '@/lib/atlas/camera'

/** Room for the Places list beside (wide screens) or below (phones) the pins, as the signed-in panel leaves. */
function placesPadding(): Padding {
  if (window.matchMedia('(max-width: 640px)').matches) return { top: 70, bottom: Math.round(window.innerHeight * 0.5) + 12, left: 10, right: 10 }
  return { top: 78, bottom: 150, left: 320 + 12 + 20, right: 72 }
}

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
  const instantCamera = React.useRef(false)

  const openCity = React.useCallback((key: string, opts: { camera?: boolean; opener?: HTMLElement; instant?: boolean } = {}) => {
    const a = document.activeElement
    opener.current = opts.opener ?? (a instanceof HTMLElement && a !== document.body ? a : null)
    moveCamera.current = opts.camera ?? true
    instantCamera.current = !!opts.instant
    setInstant(!!opts.instant)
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
    if (moveCamera.current) handle?.focusCity(key, { popupHeight: height, instant: instantCamera.current })
    moveCamera.current = true
    instantCamera.current = false
    cardRef.current?.focus({ preventScroll: true })
  }

  /* ------------------------------------------------------------------ the Places list */
  const placeItems = React.useMemo(() => teaserPlaceList(placements), [placements])
  const placesId = React.useId()
  const [placesOpen, setPlacesOpen] = React.useState(false)
  const [placesInstant, setPlacesInstant] = React.useState(false)
  const placesButton = React.useRef<HTMLButtonElement>(null)
  const placesTitle = React.useRef<HTMLHeadingElement>(null)
  const focusPlacesTitle = React.useRef(false)

  const openPlaces = (fromKeyboard: boolean) => {
    setPlacesInstant(fromKeyboard)
    setPlacesOpen(true)
    focusPlacesTitle.current = true
    handle?.setPadding(placesPadding())
  }
  const closePlaces = React.useCallback(
    (fromKeyboard: boolean) => {
      setPlacesInstant(fromKeyboard)
      setPlacesOpen(false)
      handle?.setPadding(null)
      // A card opened from the list stays open: its way back is now the "List places" button.
      const el = opener.current
      if (el && document.getElementById(placesId)?.contains(el)) opener.current = placesButton.current
      if (!cardKey) placesButton.current?.focus({ preventScroll: true })
    },
    [handle, placesId, cardKey]
  )
  // Focus moves into the list once it is shown (the title, so its name is read first).
  React.useEffect(() => {
    if (!placesOpen || !focusPlacesTitle.current) return
    focusPlacesTitle.current = false
    placesTitle.current?.focus({ preventScroll: true })
  }, [placesOpen])

  // A place picked in the list: its card opens at once (no motion) and takes focus; Escape comes back to this button.
  const pickPlace = (key: string, button: HTMLButtonElement) => {
    if (key === cardKey) {
      opener.current = button
      cardRef.current?.focus({ preventScroll: true })
      return
    }
    openCity(key, { opener: button, instant: true })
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
    handle?.setSpinHold(!!cardKey || placesOpen)
  }, [handle, cardKey, placesOpen])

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

  // Escape closes the top-most layer at once (a keyboard action never animates): the card, then the Places list.
  const fullscreen = useAtlasFullscreen()
  const fsActive = fullscreen.active
  const fsExit = fullscreen.exit
  React.useEffect(() => {
    if (!cardKey && !placesOpen && !fsActive) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return
      // The teaser reuses the Atlas layer names: the card is 'popup', the Places list sits in the 'near' slot (both are
      // above 'fullscreen'). Keep this order if LAYER_ORDER changes (layers.test.ts pins popup before near).
      const layer = topLayer({ popup: !!cardKey, near: placesOpen, fullscreen: fsActive })
      if (!layer) return
      e.preventDefault()
      if (layer === 'popup') closeCard(true)
      else if (layer === 'near') closePlaces(true)
      else fsExit()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [cardKey, placesOpen, fsActive, fsExit, closeCard, closePlaces])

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
    setPlacesOpen(false)
    restored.current = false
    setAttempt((a) => a + 1)
  }

  const coverDone = mapReady || !!fatal
  const rootRef = React.useRef<HTMLDivElement>(null)
  const barRef = React.useRef<HTMLDivElement>(null)
  useBottomInset(rootRef, barRef, mapReady && !fatal && !placesOpen)

  return (
    <div ref={rootRef} data-lenis-prevent className="atlas-root fixed inset-0 isolate overflow-hidden overscroll-none bg-bg text-fg">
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
          <AtlasTeaserPlaces
            id={placesId}
            open={placesOpen}
            instant={placesInstant}
            items={placeItems}
            activeKey={cardKey}
            titleRef={placesTitle}
            onPick={pickPlace}
            onClose={closePlaces}
          />
          <AtlasControls
            teaser
            dark={theme === 'dark'}
            onZoomIn={() => handle?.zoomIn()}
            onZoomOut={() => handle?.zoomOut()}
            onReset={resetView}
            onTheme={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
            fullscreenSupported={fullscreen.supported}
            fullscreenActive={fsActive}
            onFullscreen={fullscreen.toggle}
            placesOpen={placesOpen}
            placesRef={placesButton}
            placesId={placesId}
            onPlaces={(fromKeyboard) => (placesOpen ? closePlaces(fromKeyboard) : openPlaces(fromKeyboard))}
          />
          {/* On phones the card sits above the map credit (MapLibre's compact attribution), which stays readable. While
              the Places list is open it covers this corner, so the totals step aside (the list says how many places). */}
          {!placesOpen && (
            <div ref={barRef} className="pointer-events-none absolute right-[72px] bottom-7 left-3 z-10 flex items-end max-sm:right-2 max-sm:bottom-11 max-sm:left-2 [&>*]:pointer-events-auto">
              <AtlasTeaserTotals totals={totals} />
            </div>
          )}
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
