'use client'

// The Atlas page: fetches /api/atlas once, decodes it, and owns every piece of state the map, the top bar, the panels,
// the totals, the month timeline and Near me share. ONE filtered selection (lib/atlas/filters.ts) feeds every number.
//
// Layers, top-most first (Escape closes one at a time, lib/atlas/layers.ts): menus and the More filters drawer
// (Radix, close themselves), the search list, the Near me card, the pin popup, the panel / sheet, Near me itself.
// Focus moves into a popup / panel / card when it opens and goes back to where it came from when it closes.
//
// The URL (lib/atlas/url.ts) is rewritten in place (replaceState): filters, month, open city, event, camera. The Near
// me point is never part of it, and nothing here writes to any browser storage. Entering Near me taints the camera
// (lib/atlas/camera-guard.ts): from then on no camera, city or event is written until a flight that starts after Near
// me closed lands on a public place (a city, a country, a search place, a cluster, home / reset), or the page reloads.
// The person's own pans and zooms never clean it.
//
// Motion (F-A8 H2): a layer opened or closed from the keyboard (Enter / Space on a button = click detail 0, Enter in a
// list, Escape) appears and goes at once — `instant` puts data-instant on the popup, the panel / sheet, the Near me card
// and the bottom bar (atlas.css); the search list keeps its own flag. Any pointer press gives the motion back.

import * as React from 'react'
import Link from 'next/link'
import { useTheme } from 'next-themes'
import { RotateCw } from 'lucide-react'
import { toast } from 'sonner'
import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/ui/button'
import { useSaved } from '@/hooks/useSaved'
import { useMediaQuery } from '@/components/calendar/useMediaQuery'
import { AtlasTopBar } from '@/components/atlas/AtlasTopBar'
import { AtlasMap, type AtlasFatal, type AtlasMapHandle, type AtlasSelection } from '@/components/atlas/AtlasMap'
import { AtlasCardContext, type AtlasCardContextValue } from '@/components/atlas/AtlasEventCard'
import { AtlasPanel, type NearState, type PanelState } from '@/components/atlas/AtlasPanel'
import { AtlasPopup } from '@/components/atlas/AtlasPopup'
import { AtlasSearch, type AtlasSearchPick } from '@/components/atlas/AtlasSearch'
import { AtlasControls } from '@/components/atlas/AtlasControls'
import { AtlasNearMe } from '@/components/atlas/AtlasNearMe'
import { AtlasTimeline, AtlasTotals } from '@/components/atlas/AtlasBottomBar'
import { AtlasFiltersDrawer } from '@/components/atlas/AtlasFiltersDrawer'
import { useBottomInset } from '@/components/atlas/useBottomInset'
import { AtlasPayloadError, decodeAtlas, type AtlasData, type AtlasPayload } from '@/lib/atlas/data'
import { atlasFacets, atlasView, clearedState, drawerFilterCount, rollingMonths, type AtlasFilterState } from '@/lib/atlas/filters'
import { DEFAULT_RADIUS, type Units } from '@/lib/atlas/distance'
import { topLayer } from '@/lib/atlas/layers'
import { useAtlasFullscreen } from '@/lib/atlas/fullscreen'
import { rememberAtlasReturn } from '@/lib/atlas/return'
import { directoryHref, monthInWindow, parseAtlasUrl, serializeAtlasUrl, type AtlasCamera, type AtlasUrlState } from '@/lib/atlas/url'
import { CLEAN_GUARD, guardEnterNear, guardExitNear, trackMoveEnd, urlForWrite, type CameraGuard } from '@/lib/atlas/camera-guard'
import type { NearPoint, Placements } from '@/lib/atlas/group'
import type { Padding } from '@/lib/atlas/camera'
import type { DirectoryFilters } from '@/lib/directory-query'
import { localTodayIso } from '@/lib/event/abstract-status'
import { loginHrefFor } from '@/lib/auth/gate'
import { takeNearAsk, withNearAsk } from '@/lib/atlas/policy'
import { timeoutSignal } from '@/lib/atlas/fetch-timeout'

type Load = { state: 'loading' } | { state: 'error'; message: string } | { state: 'ready'; data: AtlasData }

const fmt = (n: number) => n.toLocaleString('en-GB')
const PHONE = '(max-width: 640px)'

/** Room the panel / sheet takes, so the camera keeps the chosen pin beside it. */
function panelPadding(phone: boolean): Padding {
  if (phone) return { top: 122, bottom: Math.round(window.innerHeight * 0.6) + 12, left: 10, right: 10 }
  const w = window.innerWidth <= 1020 ? 360 : 400
  return { top: 78, bottom: 150, left: w + 12 + 20, right: 72 }
}

function panelCover(phone: boolean): Partial<Padding> {
  if (phone) return { top: 120, bottom: Math.round(window.innerHeight * 0.6) }
  return { left: (window.innerWidth <= 1020 ? 360 : 400) + 12, top: 70 }
}

function findCityKey(p: Placements, city: string, country: string | null): string | null {
  for (const g of p.cities.values()) if (g.place.city === city && (g.place.country ?? null) === country) return g.key
  for (const g of p.cities.values()) if (g.place.city.toLowerCase() === city.toLowerCase() && (!country || g.place.country === country)) return g.key
  return null
}

/** Rewrite the address in place: never a new history entry, never the Near me point (it has no field). */
function replaceUrl(state: AtlasUrlState) {
  // '~' and ',' are safe in a query string: keep the link readable (city=London~United+Kingdom, at=-0.13,51.51,6).
  const qs = serializeAtlasUrl(state).toString().replace(/%7E/gi, '~').replace(/%2C/gi, ',')
  const next = qs ? `${window.location.pathname}?${qs}` : window.location.pathname
  if (next !== window.location.pathname + window.location.search) window.history.replaceState(window.history.state, '', next)
  rememberAtlasReturn(next)
}

function distinctEvents(p: Placements, keys: readonly string[]): number {
  const ids = new Set<number>()
  for (const k of keys) for (const e of p.cities.get(k)?.events ?? []) ids.add(e)
  return ids.size
}

export function AtlasApp({ initialQuery = '' }: { initialQuery?: string }) {
  const initial = React.useMemo(() => parseAtlasUrl(initialQuery), [initialQuery])
  // After the one reload "Use my location" may need (lib/atlas/policy.ts, F-A8 M4) the address carries `near=ask`:
  // it is taken out at once (never kept, never shared) and the Near me card reopens once the map is ready.
  const [nearAsk, setNearAsk] = React.useState(false)
  React.useEffect(() => {
    const taken = takeNearAsk(window.location.search)
    if (taken.search !== window.location.search) window.history.replaceState(window.history.state, '', window.location.pathname + taken.search)
    if (taken.ask) setNearAsk(true)
  }, [])
  // "Back to Atlas" on an event page returns here; the address as loaded counts until the first rewrite.
  React.useEffect(() => {
    rememberAtlasReturn(window.location.pathname + window.location.search)
  }, [])
  const { resolvedTheme, setTheme } = useTheme()
  const theme = resolvedTheme === 'dark' ? 'dark' : 'light'
  const phone = useMediaQuery(PHONE)
  const { isSaved, toggleSave } = useSaved()

  /* ------------------------------------------------------------------ location permission (per document) */
  // Only /atlas is served with geolocation=(self) (next.config.ts) and a Permissions-Policy belongs to the document:
  // arriving by an in-app link keeps the first page's geolocation=(). Nothing reloads on entry (F-A8 M4): only a tap
  // on "Use my location" while blocked reloads this address once, with the one-shot `near=ask` (no position in it).
  const reloadForLocation = () => window.location.replace(withNearAsk(window.location.pathname + window.location.search))

  /* ------------------------------------------------------------------ data */
  const [attempt, setAttempt] = React.useState(0)
  const [load, setLoad] = React.useState<Load>({ state: 'loading' })
  const [fatal, setFatal] = React.useState<AtlasFatal | null>(null)
  const [mapReady, setMapReady] = React.useState(false)
  const [contextLost, setContextLost] = React.useState(false)
  const [handle, setHandle] = React.useState<AtlasMapHandle | null>(null)

  React.useEffect(() => {
    const ctrl = new AbortController()
    // Gives up after 20 s (then the error state below, with Try again); the unmount abort still applies.
    const timeout = timeoutSignal(undefined, ctrl.signal)
    fetch('/api/atlas', { credentials: 'same-origin', signal: timeout.signal })
      .then(async (res) => {
        if (res.status === 401) {
          // Signed out meanwhile: back here after signing in, with this same view (filters, month, city, camera).
          window.location.assign(loginHrefFor('/atlas', new URLSearchParams(window.location.search)))
          return
        }
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        const data = decodeAtlas((await res.json()) as AtlasPayload)
        setLoad({ state: 'ready', data })
      })
      .catch((err: unknown) => {
        if (ctrl.signal.aborted) return
        console.warn('[atlas] data failed', err instanceof Error ? err.name : err)
        setLoad({
          state: 'error',
          message: err instanceof AtlasPayloadError ? 'The map data was not in the expected shape.' : 'The events could not be loaded.',
        })
      })
      .finally(timeout.done)
    return () => ctrl.abort()
  }, [attempt])

  const retry = React.useCallback(() => {
    setLoad({ state: 'loading' })
    setFatal(null)
    setMapReady(false)
    setHandle(null)
    setContextLost(false)
    setAttempt((a) => a + 1)
  }, [])

  const data = load.state === 'ready' ? load.data : null
  const [today] = React.useState(() => localTodayIso())
  const months = React.useMemo(() => rollingMonths(today), [today])
  const todayDate = React.useMemo(() => new Date(`${today}T12:00:00`), [today])

  /* ------------------------------------------------------------------ filters → the one selection */
  // A shared month outside the 12-month timeline is dropped, never applied unseen (F-A8 L4).
  const [fs, setFs] = React.useState<AtlasFilterState>(() => ({ filters: initial.filters, month: monthInWindow(initial.month, today) }))
  const view = React.useMemo(() => (data ? atlasView(data, fs, today) : null), [data, fs, today])
  const facets = React.useMemo(() => (data ? atlasFacets(data, fs, today, months) : null), [data, fs, today, months])
  const placements = view?.placements ?? null

  /* ------------------------------------------------------------------ layers */
  const [popupKey, setPopupKey] = React.useState<string | null>(null)
  const [panel, setPanel] = React.useState<PanelState | null>(null)
  const [near, setNearState] = React.useState<NearState | null>(null)
  const [units, setUnits] = React.useState<Units>('mi')
  const [consentOpen, setConsentOpen] = React.useState(false)
  const [drawerOpen, setDrawerOpen] = React.useState(false)
  const [searchOpen, setSearchOpen] = React.useState(false)
  const [searchClose, setSearchClose] = React.useState(0)
  const [flashEvent, setFlashEvent] = React.useState<number | null>(null)
  const [listKey, setListKey] = React.useState<string | null>(null)
  const [inViewKeys, setInViewKeys] = React.useState<string[]>([])
  const [announce, setAnnounce] = React.useState('')
  // The last layer change came from the keyboard: the layers show data-instant (no animation). Any pointer press on the
  // page clears it, so mouse and touch keep the motion.
  const [instant, setInstant] = React.useState(false)
  React.useEffect(() => {
    const onDown = () => setInstant(false)
    document.addEventListener('pointerdown', onDown, true)
    return () => document.removeEventListener('pointerdown', onDown, true)
  }, [])

  const selectedKey = popupKey ?? (panel?.mode === 'city' ? panel.key : null) ?? listKey
  const popupTitleRef = React.useRef<HTMLDivElement>(null)
  const panelTitleRef = React.useRef<HTMLHeadingElement>(null)
  const consentRef = React.useRef<HTMLDivElement>(null)
  const nearMeRef = React.useRef<HTMLButtonElement>(null)
  const opener = React.useRef<HTMLElement | null>(null)
  const popupCamera = React.useRef(true)

  const rememberOpener = () => {
    const a = document.activeElement
    opener.current = a instanceof HTMLElement && a !== document.body ? a : null
  }
  const returnFocus = () => {
    const el = opener.current
    opener.current = null
    if (el && el.isConnected) el.focus({ preventScroll: true })
  }
  const applyPadding = (open: boolean) => handle?.setPadding(open ? panelPadding(phone) : null)

  /* ------------------------------------------------------------------ cities, popup, panel */
  const openCity = (key: string, opts: { eventId?: number | null; moveCamera?: boolean; p?: Placements; fromKeyboard?: boolean } = {}) => {
    const p = opts.p ?? placements
    const g = p?.cities.get(key)
    if (!g) return
    const moveCamera = opts.moveCamera ?? true
    setInstant(!!opts.fromKeyboard)
    rememberOpener()
    setFlashEvent(opts.eventId ?? null)
    if (near && panel?.mode === 'near' && (g.total > 3 || phone)) {
      setPopupKey(null)
      setListKey(key)
      if (moveCamera) handle?.focusCity(key, { zoom: handle.getCamera().zoom })
      return
    }
    if (phone || g.total > 3) {
      setPopupKey(null)
      setListKey(null)
      setPanel({ mode: 'city', key, city: g.place.city, country: g.place.country })
      applyPadding(true)
      if (moveCamera) handle?.focusCity(key)
    } else {
      if (panel?.mode === 'city') {
        setPanel(null)
        applyPadding(false)
      }
      setListKey(null)
      popupCamera.current = moveCamera
      setPopupKey(key)
    }
  }

  const onPopupMeasured = (key: string, height: number) => {
    if (popupCamera.current) handle?.focusCity(key, { popupHeight: height })
    popupCamera.current = true
    popupTitleRef.current?.focus({ preventScroll: true })
  }

  const closePopup = (focusBack = true, fromKeyboard = false) => {
    if (!popupKey) return
    setInstant(fromKeyboard)
    setPopupKey(null)
    setFlashEvent(null)
    if (focusBack) returnFocus()
  }

  /**
   * Every way out of Near me comes here (×, Escape, the list button, reset). The map is still centred on the visitor's
   * area, so the camera stays tainted: `fly` goes home (HOME_CENTER, longitude included), whose landing cleans it;
   * otherwise it stays tainted until a flight to a public place lands (panning around near home never cleans it).
   */
  const exitNear = (fly = true, fromKeyboard = false) => {
    if (!near) return
    setInstant(fromKeyboard)
    guardRef.current = guardExitNear(guardRef.current, handle?.moveSerial() ?? 0)
    cameraRef.current = null
    setNearState(null)
    handle?.setNear(null)
    setListKey(null)
    // a popup / flashed event opened from the near list names the visitor's area: it closes with Near me
    setPopupKey(null)
    setFlashEvent(null)
    if (panel?.mode === 'near') {
      setPanel(null)
      applyPadding(false)
    }
    if (fly) handle?.resetView()
  }

  const closePanel = (fromKeyboard = false) => {
    if (!panel) return
    setInstant(fromKeyboard)
    if (panel.mode === 'near') exitNear(true, fromKeyboard)
    else {
      setPanel(null)
      setListKey(null)
      applyPadding(false)
    }
    setFlashEvent(null)
    returnFocus()
  }

  // Focus moves into a panel when it opens (popup: once measured, above).
  const panelId = panel ? (panel.mode === 'city' ? `city:${panel.key}` : panel.mode) : null
  React.useEffect(() => {
    if (panelId) panelTitleRef.current?.focus({ preventScroll: true })
  }, [panelId])

  /* ------------------------------------------------------------------ Near me */
  const openConsent = (fromKeyboard = false) => {
    setInstant(fromKeyboard)
    if (near) {
      if (panel?.mode !== 'near') {
        setPopupKey(null)
        setPanel({ mode: 'near' })
        applyPadding(true)
      }
      return
    }
    if (consentOpen) return closeConsent(true, fromKeyboard)
    rememberOpener()
    setConsentOpen(true)
    requestAnimationFrame(() => consentRef.current?.querySelector<HTMLElement>('[data-autofocus]')?.focus({ preventScroll: true }))
  }
  const closeConsent = (focusBack = true, fromKeyboard = false) => {
    setInstant(fromKeyboard)
    setConsentOpen(false)
    if (focusBack) returnFocus()
  }
  // Back from the one reload: the card reopens (focus on "Use my location") so the visitor can tap again.
  React.useEffect(() => {
    if (!nearAsk || !mapReady || !data) return
    setNearAsk(false)
    opener.current = nearMeRef.current
    setConsentOpen(true)
    const r = requestAnimationFrame(() => consentRef.current?.querySelector<HTMLElement>('[data-autofocus]')?.focus({ preventScroll: true }))
    return () => cancelAnimationFrame(r)
  }, [nearAsk, mapReady, data])
  const enterNear = (loc: NearPoint & { label: string }, fromKeyboard = false) => {
    setInstant(fromKeyboard)
    setConsentOpen(false)
    opener.current = nearMeRef.current
    setPopupKey(null)
    setListKey(null)
    setFlashEvent(null)
    const next: NearState = { ...loc, radius: DEFAULT_RADIUS }
    guardRef.current = guardEnterNear(guardRef.current)
    cameraRef.current = null
    setNearState(next)
    setPanel({ mode: 'near' })
    applyPadding(true)
    handle?.setNear({ lat: next.lat, lon: next.lon, radiusMi: next.radius })
    handle?.fitNear()
  }
  const setRadius = (r: number | null) => {
    if (!near) return
    const next = { ...near, radius: r }
    setNearState(next)
    handle?.setNear({ lat: next.lat, lon: next.lon, radiusMi: r })
    handle?.fitNear()
  }

  /* ------------------------------------------------------------------ controls */
  const resetView = (fromKeyboard = false) => {
    setInstant(fromKeyboard)
    setPopupKey(null)
    setPanel(null)
    setListKey(null)
    setFlashEvent(null)
    if (near) {
      guardRef.current = guardExitNear(guardRef.current, handle?.moveSerial() ?? 0)
      cameraRef.current = null
      setNearState(null)
      handle?.setNear(null)
    }
    handle?.setPadding(null)
    handle?.resetView()
  }
  const toggleList = (fromKeyboard = false) => {
    if (panel?.mode === 'inview') return closePanel(fromKeyboard)
    setInstant(fromKeyboard)
    rememberOpener()
    if (near) exitNear(false, fromKeyboard)
    setPopupKey(null)
    setListKey(null)
    setPanel({ mode: 'inview' })
    applyPadding(true)
  }

  /* ------------------------------------------------------------------ filters */
  const setFilters = (next: AtlasFilterState) => {
    setFs(next)
    if (!data) return
    // The open popup follows the filters: gone → closed; now more than 3 events → the panel.
    if (popupKey) {
      const g = atlasView(data, next, today).placements.cities.get(popupKey)
      if (!g) setPopupKey(null)
      else if (g.total > 3) {
        setPopupKey(null)
        setPanel({ mode: 'city', key: g.key, city: g.place.city, country: g.place.country })
        applyPadding(true)
      }
    }
  }
  const patchFilters = (patch: Partial<DirectoryFilters>) => setFilters({ ...fs, filters: { ...fs.filters, ...patch } })
  const setMonth = (month: string | null) => setFilters({ ...fs, month })
  const clearFilters = () => setFilters(clearedState())

  const onPick = (pick: AtlasSearchPick, fromKeyboard = false) => {
    if (!data || !placements) return
    if (pick.kind === 'text') return patchFilters({ q: pick.text })
    if (pick.kind === 'country') return handle?.frameCountries([pick.country])
    if (pick.kind === 'event') return openCity(pick.cityKey, { eventId: data.events[pick.event].id, fromKeyboard })
    const key = findCityKey(placements, pick.city, pick.country)
    if (key) return openCity(key, { fromKeyboard })
    toast(`No events in ${pick.city} match these filters.`)
    const place = data.places.find((p) => p.city === pick.city && p.country === pick.country && p.lat !== null)
    if (place && place.lat !== null && place.lon !== null) handle?.flyTo({ lng: place.lon, lat: place.lat, zoom: 5 })
  }

  /* ------------------------------------------------------------------ map wiring */
  const onReady = React.useCallback((h: AtlasMapHandle) => {
    setHandle(h)
    setMapReady(true)
  }, [])

  const openCityRef = React.useRef(openCity)
  const closePopupRef = React.useRef(closePopup)
  React.useEffect(() => {
    openCityRef.current = openCity
    closePopupRef.current = closePopup
  })
  const onSelect = React.useCallback((sel: AtlasSelection | null) => {
    if (sel) openCityRef.current(sel.key)
    else closePopupRef.current(false)
  }, [])

  React.useEffect(() => {
    handle?.setSelected(selectedKey)
  }, [handle, selectedKey])

  React.useEffect(() => {
    handle?.setSpinHold(!!(popupKey || panel || near))
  }, [handle, popupKey, panel, near])

  // Cities in view: for the "In view" list and the polite "N events in view" announcement. Throttled while the
  // camera moves (the idle spin moves it every frame), settled once it stops, and redone when the filters change.
  const placementsRef = React.useRef(placements)
  const coverRef = React.useRef<Partial<Padding>>({})
  React.useEffect(() => {
    placementsRef.current = placements
    coverRef.current = panel ? panelCover(phone) : {}
  })
  React.useEffect(() => {
    if (!handle) return
    let timer = 0
    let last = 0
    const run = () => {
      timer = 0
      last = performance.now()
      const p = placementsRef.current
      if (!p) return
      const keys = handle.citiesInView(coverRef.current)
      setInViewKeys((prev) => (prev.length === keys.length && prev.every((k, i) => k === keys[i]) ? prev : keys))
      const n = distinctEvents(p, keys)
      setAnnounce(`${fmt(n)} ${n === 1 ? 'event' : 'events'} in view`)
    }
    const schedule = (kind: 'move' | 'moveend') => {
      if (timer) window.clearTimeout(timer)
      const wait = kind === 'moveend' ? 250 : Math.max(0, 600 - (performance.now() - last))
      timer = window.setTimeout(run, wait)
    }
    schedule('moveend')
    const off = handle.subscribe(schedule)
    return () => {
      off()
      if (timer) window.clearTimeout(timer)
    }
  }, [handle, placements, panelId, phone])

  /* ------------------------------------------------------------------ shareable URL (replaceState only) */
  const cameraRef = React.useRef<AtlasCamera | null>(initial.camera)
  const guardRef = React.useRef<CameraGuard>(CLEAN_GUARD)
  const urlReady = React.useRef(false)
  const openCityKey = popupKey ?? (panel?.mode === 'city' ? panel.key : null)
  const urlCity = openCityKey && placements?.cities.get(openCityKey)?.place
  const urlState: AtlasUrlState = {
    filters: fs.filters,
    month: fs.month,
    city: urlCity ? { city: urlCity.city, country: urlCity.country } : panel?.mode === 'city' ? { city: panel.city, country: panel.country } : null,
    event: flashEvent,
    camera: null,
  }
  const urlRef = React.useRef(urlState)
  const urlKey = serializeAtlasUrl(urlState).toString()
  React.useEffect(() => {
    urlRef.current = urlState
  })
  React.useEffect(() => {
    if (urlReady.current) replaceUrl(urlForWrite(urlRef.current, cameraRef.current, guardRef.current))
  }, [urlKey, near])
  React.useEffect(() => {
    if (!handle) return
    let t = 0
    const off = handle.subscribe((kind, end) => {
      if (kind !== 'moveend' || !end) return
      // While the camera is tainted by Near me it is not kept (and so never written); see lib/atlas/camera-guard.ts.
      const next = trackMoveEnd({ guard: guardRef.current, camera: cameraRef.current }, end, handle.getCamera())
      guardRef.current = next.guard
      cameraRef.current = next.camera
      window.clearTimeout(t)
      t = window.setTimeout(() => {
        if (urlReady.current) replaceUrl(urlForWrite(urlRef.current, cameraRef.current, guardRef.current))
      }, 400)
    })
    return () => {
      off()
      window.clearTimeout(t)
    }
  }, [handle])

  // A shared link: open its city (on its event) once the map is ready; the camera stays where the link put it.
  const restored = React.useRef(false)
  React.useEffect(() => {
    if (restored.current || !handle || !placements || !data) return
    restored.current = true
    const ref = initial.city
    const t = window.setTimeout(() => {
      if (ref) {
        const key = findCityKey(placements, ref.city, ref.country)
        const eventId = initial.event && data.events.some((e) => e.id === initial.event) ? initial.event : null
        if (key) openCityRef.current(key, { eventId, moveCamera: !initial.camera, p: placements })
      }
      urlReady.current = true
      replaceUrl(urlForWrite(urlRef.current, cameraRef.current, guardRef.current))
    }, 0)
    return () => window.clearTimeout(t)
  }, [handle, placements, data, initial])

  /* ------------------------------------------------------------------ Escape + outside clicks */
  const fullscreen = useAtlasFullscreen()
  const escRef = React.useRef<(e: KeyboardEvent) => void>(() => {})
  React.useEffect(() => {
    escRef.current = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return
      const layer = topLayer({ search: searchOpen, consent: consentOpen, popup: !!popupKey, panel: !!panel, near: !!near, fullscreen: fullscreen.active })
      if (!layer) return
      e.preventDefault()
      // Escape is a keyboard action: the layer goes at once.
      if (layer === 'search') setSearchClose((n) => n + 1)
      else if (layer === 'consent') closeConsent(true, true)
      else if (layer === 'popup') closePopup(true, true)
      else if (layer === 'panel') closePanel(true)
      else if (layer === 'near') exitNear(true, true)
      else if (layer === 'fullscreen') fullscreen.exit()
    }
  })
  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => escRef.current(e)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])
  React.useEffect(() => {
    if (!consentOpen) return
    const onDown = (e: PointerEvent) => {
      const t = e.target as Node
      if (consentRef.current?.contains(t) || nearMeRef.current?.contains(t)) return
      setConsentOpen(false)
    }
    document.addEventListener('pointerdown', onDown)
    return () => document.removeEventListener('pointerdown', onDown)
  }, [consentOpen])

  /* ------------------------------------------------------------------ graphics context */
  const [contextStuck, setContextStuck] = React.useState(false)
  React.useEffect(() => {
    if (!contextLost) return
    const t = window.setTimeout(() => setContextStuck(true), 8000)
    return () => {
      window.clearTimeout(t)
      setContextStuck(false)
    }
  }, [contextLost])

  const failed = load.state === 'error' || fatal === 'load'
  const unsupported = fatal === 'unsupported'
  const coverDone = mapReady || failed || unsupported

  const cardCtx = React.useMemo<AtlasCardContextValue | null>(
    () => (data ? { data, today, units, isSaved, toggleSave: (id: number) => void toggleSave(id) } : null),
    [data, today, units, isSaved, toggleSave]
  )

  const rootRef = React.useRef<HTMLDivElement>(null)
  const barRef = React.useRef<HTMLDivElement>(null)
  useBottomInset(rootRef, barRef, mapReady && !!cardCtx)

  const nearPoint = near ? { lat: near.lat, lon: near.lon } : null
  const searchNode = (
    <AtlasSearch data={data} placements={placements} activeText={fs.filters.q} onPick={onPick} onOpenChange={setSearchOpen} closeSignal={searchClose} />
  )

  return (
    <div ref={rootRef} data-lenis-prevent className="atlas-root fixed inset-0 isolate overflow-hidden overscroll-none bg-bg text-fg">
      {data && placements && !failed && !unsupported && (
        <AtlasMap
          key={attempt}
          data={data}
          placements={placements}
          theme={theme}
          initialCamera={initial.camera}
          onReady={onReady}
          onFatal={setFatal}
          onSelect={onSelect}
          onContextLost={setContextLost}
        />
      )}

      <AtlasTopBar
        filters={fs.filters}
        facets={facets}
        directoryHref={directoryHref(fs.filters, {}, fs.month, todayDate)}
        search={searchNode}
        onPatch={patchFilters}
        onCountriesChanged={(c) => {
          if (c.length && !near) handle?.frameCountries(c)
        }}
        onOpenDrawer={() => setDrawerOpen(true)}
        drawerCount={drawerFilterCount(fs.filters)}
      />

      {cardCtx && placements && mapReady && (
        <AtlasCardContext.Provider value={cardCtx}>
          <AtlasPopup
            cityKey={popupKey}
            instant={instant}
            placements={placements}
            handle={handle}
            near={nearPoint}
            flashEvent={flashEvent}
            titleRef={popupTitleRef}
            onClose={(kb) => closePopup(true, kb)}
            onMeasured={onPopupMeasured}
          />

          <AtlasControls
            nearActive={!!near}
            listOpen={panel?.mode === 'inview'}
            dark={theme === 'dark'}
            nearMeRef={nearMeRef}
            onNearMe={openConsent}
            onZoomIn={() => handle?.zoomIn()}
            onZoomOut={() => handle?.zoomOut()}
            onReset={resetView}
            onList={toggleList}
            onTheme={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
            fullscreenSupported={fullscreen.supported}
            fullscreenActive={fullscreen.active}
            onFullscreen={fullscreen.toggle}
          >
            <AtlasNearMe open={consentOpen} instant={instant} data={data} panelRef={consentRef} onChoose={enterNear} onNeedsReload={reloadForLocation} />
          </AtlasControls>

          <div
            ref={barRef}
            data-panel={panel ? '' : undefined}
            data-instant={instant ? '' : undefined}
            className="atlas-bottombar pointer-events-none absolute right-[72px] bottom-7 left-3 z-10 flex items-end justify-between gap-3 max-sm:right-2 max-sm:bottom-2 max-sm:left-2 max-sm:flex-col max-sm:items-stretch max-sm:gap-1.5 [&>*]:pointer-events-auto"
          >
            <AtlasTotals
              placements={placements}
              onlineHref={directoryHref(fs.filters, { format: ['online'] }, fs.month, todayDate)}
              regionSet={fs.filters.region.length > 0}
              hidden={!!panel}
            />
            <AtlasTimeline months={months} counts={facets?.months ?? []} allCount={facets?.monthsAll ?? 0} month={fs.month} onMonth={setMonth} />
          </div>

          <AtlasPanel
            panel={panel}
            instant={instant}
            phone={phone}
            data={cardCtx.data}
            placements={placements}
            near={near}
            units={units}
            inViewKeys={inViewKeys}
            flashEvent={flashEvent}
            nearFocusKey={panel?.mode === 'near' ? listKey : null}
            titleRef={panelTitleRef}
            onClose={closePanel}
            onUnits={setUnits}
            onRadius={setRadius}
            onRowActivate={(key) => {
              setListKey(key)
              handle?.focusCity(key, { zoom: Math.max(handle.getCamera().zoom, near ? handle.getCamera().zoom : 4) })
            }}
            onRowHover={(key) => handle?.highlight(key)}
            onClearFilters={clearFilters}
          />
        </AtlasCardContext.Provider>
      )}

      <AtlasFiltersDrawer
        open={drawerOpen}
        phone={phone}
        filters={fs.filters}
        facets={facets}
        shown={placements?.placedEvents ?? 0}
        onOpenChange={setDrawerOpen}
        onChange={patchFilters}
        onClearAll={clearFilters}
      />

      <p className="sr-only" aria-live="polite">
        {mapReady ? announce : ''}
      </p>

      {/* Loading cover: the MC mark on the page colour, gone once the first frame with pins is drawn. */}
      <div className="atlas-cover absolute inset-0 z-30 grid place-items-center bg-bg" data-state={coverDone ? 'done' : 'loading'} aria-hidden={coverDone}>
        <div className="flex flex-col items-center gap-3" role="status">
          <Logo size="md" wordmark={false} />
          <p className="font-mono text-[11px] tracking-[0.06em] text-fg-muted uppercase">Loading the Atlas</p>
        </div>
      </div>

      {(failed || unsupported) && (
        <div className="absolute inset-0 z-30 grid place-items-center bg-bg px-6 pt-24">
          <div className="max-w-sm text-center" role="alert">
            <Logo size="md" wordmark={false} className="mx-auto" />
            {unsupported ? (
              <>
                <h1 className="mt-4 text-lg font-semibold">This browser cannot show the map</h1>
                <p className="mt-2 text-sm text-fg-muted">
                  The Atlas needs WebGL graphics, which are switched off or not available here. Every event is in the directory list.
                </p>
              </>
            ) : (
              <>
                <h1 className="mt-4 text-lg font-semibold">The Atlas could not load</h1>
                <p className="mt-2 text-sm text-fg-muted">
                  {load.state === 'error' ? load.message : 'The map could not be drawn.'} Check your connection and try again, or use the directory list.
                </p>
              </>
            )}
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              {!unsupported && (
                <Button onClick={retry} className="pointer-coarse:h-11">
                  <RotateCw aria-hidden />
                  Try again
                </Button>
              )}
              <Button asChild variant={unsupported ? 'default' : 'outline'} className="pointer-coarse:h-11">
                <Link href={directoryHref(fs.filters, {}, fs.month, todayDate)}>Open the directory list</Link>
              </Button>
            </div>
          </div>
        </div>
      )}

      {contextLost && (
        <div className="absolute inset-x-0 bottom-16 z-30 flex justify-center px-4" role="status">
          <div className="flex items-center gap-3 rounded-xl border border-border bg-surface px-4 py-3 text-sm shadow-md">
            <span>{contextStuck ? 'The map stopped drawing.' : 'Restoring the map…'}</span>
            {contextStuck && (
              <Button size="sm" onClick={retry} className="pointer-coarse:h-11">
                Reload the map
              </Button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
