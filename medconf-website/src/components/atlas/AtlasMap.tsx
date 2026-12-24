'use client'

// The Atlas engine: MapLibre GL (loaded with a dynamic import, so no other route's bundle carries it), the MediCon
// globe style, MC status pins (country pins zoomed out → city pins and clusters), the mouse tooltip and the idle
// spin. Everything that changes per frame or per mouse move lives in refs and is written straight to the map or the
// DOM: React renders this component once and again only when the data, the filters' result or the theme change.
//
// The page drives it through `placements` (the filtered selection, lib/atlas/filters.ts), `onSelect` (a city pin was
// clicked; null = the map background) and the AtlasMapHandle passed to `onReady` (camera, padding for panels, the
// selected city's ring, Near me's ring and "You" dot, projection for the pin popup, the cities in view).

import 'maplibre-gl/dist/maplibre-gl.css'
import './atlas.css'
import * as React from 'react'
import type { GeoJSONSource, Map as MLMap, MapGeoJSONFeature, MapMouseEvent, Marker, PointLike } from 'maplibre-gl'
import {
  ATLAS_STYLE_URL,
  CLUSTER_MAX_ZOOM,
  CLUSTER_RADIUS,
  CLUSTER_ZOOM_MS,
  COUNTRY_FADE,
  COUNTRY_ZOOM,
  FLY_MS,
  GEONAMES_CREDIT_HTML,
  HOME_CENTER,
  MAX_ZOOM,
  MIN_ZOOM,
  PIN_PIXEL_RATIO_MAX,
  RIM_MAX_ZOOM,
  SPIN_DEG_PER_S,
  SPIN_MAX_ZOOM,
  SPIN_RESUME_MS,
} from '@/lib/atlas/config'
import { basePadding, countryClusterOptions, fitGlobeZoom, frameLonLats, projectedRadius, type Padding } from '@/lib/atlas/camera'
import type { AtlasData } from '@/lib/atlas/data'
import { cityFeature, cityFeatures, countryFeatures, type NearPoint, type PinProps, type Placements } from '@/lib/atlas/group'
import { PALETTE, PIN_COLOURS, paletteOps, type AtlasTheme } from '@/lib/atlas/palette'
import { COUNTRY_KIND_EXPR, CITY_KIND_EXPR, iconImageExpr, iconSizeExpr, parsePinId, pinHeadTop, pinLayout } from '@/lib/atlas/pins'
import { circlePolygon, nearCameraTarget } from '@/lib/atlas/distance'
import type { AtlasCamera } from '@/lib/atlas/url'
import { bestStatus, statusSummary, type PinStatus } from '@/lib/atlas/status'
import type { MoveCause, MoveEnd } from '@/lib/atlas/camera-guard'
import { spinPlan } from '@/lib/atlas/spin'
import { teaserTipHint } from '@/lib/atlas/teaser'
import { drawPin } from '@/components/atlas/draw-pin'
import { maplibreWorkerUrl } from '@/components/atlas/worker-url'

export interface AtlasSelection {
  /** city key ("p<index>") */
  key: string
  city: string
  country: string | null
  lngLat: [number, number]
  /** event indices placed in this city under the current filters */
  events: number[]
}

export interface NearOnMap extends NearPoint {
  /** miles; null = Anywhere (no ring) */
  radiusMi: number | null
}

export interface ProjectedPoint {
  x: number
  y: number
  /** false when the point is behind the globe or outside the map */
  visible: boolean
}

export interface AtlasMapHandle {
  zoomIn(): void
  zoomOut(): void
  /** Back to the whole globe at the home view, longitude included (selection is the caller's to clear). */
  resetView(): void
  flyTo(target: { lng: number; lat: number; zoom?: number }): void
  /** Frame these city keys (e.g. search results). */
  framePlaces(keys: string[]): void
  /** Frame every placed city of these countries (country filter, search). */
  frameCountries(names: string[]): void
  /** Room for a panel/sheet; null = the default padding. The camera eases to it. */
  setPadding(p: Padding | null): void
  /** The chosen city: ringed (one pulse), drawn on top, every other pin faded; pauses the spin. */
  setSelected(key: string | null): void
  /** Near me: radius ring, "You" dot, pins outside the radius faded. null = off. */
  setNear(near: NearOnMap | null): void
  /** Fly so the Near me ring fills the free area (about zoom 7 for 50 miles). */
  fitNear(): void
  /**
   * Camera for an opened city: a popup of `popupHeight` px above the pin, or (no height) a panel beside it. `instant`
   * jumps (the teaser's Places list: a list pick never animates); otherwise keyboard / reduced motion jump as always.
   */
  focusCity(key: string, opts?: { popupHeight?: number; zoom?: number; instant?: boolean }): void
  /** Screen position of a place inside the map container. */
  project(lng: number, lat: number): ProjectedPoint
  /**
   * Called on every camera frame ('move') and once it settles ('moveend', with why it moved: Near me privacy,
   * lib/atlas/camera-guard.ts). Returns an unsubscribe.
   */
  subscribe(fn: (kind: 'move' | 'moveend', end?: MoveEnd) => void): () => void
  /** Serial number of the last camera move that started (a move that starts later has a bigger one). */
  moveSerial(): number
  getCamera(): AtlasCamera
  /** City keys whose pin is on screen (not behind the globe), optionally leaving out a covered strip (a panel). */
  citiesInView(cover?: Partial<Padding>): string[]
  /** Hold the idle spin while a panel, popup or Near me is open. */
  setSpinHold(hold: boolean): void
  /** A list row is hovered: grow that city's pin (mouse only). */
  highlight(key: string | null): void
  /** Pixels from a pin's tip to the top of its head, for a popup anchored above it. */
  pinHeadTop(total: number): number
}

export type AtlasFatal = 'unsupported' | 'load'

interface Props {
  data: AtlasData
  placements: Placements
  theme: AtlasTheme
  /** Camera from a shared link; otherwise the whole globe. */
  initialCamera?: AtlasCamera | null
  onReady: (handle: AtlasMapHandle) => void
  onFatal: (reason: AtlasFatal) => void
  onSelect?: (selection: AtlasSelection | null) => void
  onContextLost?: (lost: boolean) => void
  /**
   * Public teaser (signed out, lib/atlas/teaser.ts): the data has places and counts only. Tooltips then name the
   * place and its number of events, never an event or an abstract status. Off = the signed-in Atlas, unchanged.
   */
  teaser?: boolean
}

const CITY_LAYER = 'mc-pins'
const COUNTRY_LAYER = 'mc-country-pins'
const CITY_SOURCE = 'mc-cities'
const COUNTRY_SOURCE = 'mc-countries'
const SEL_SOURCE = 'mc-selected'
const SEL_RING = 'mc-sel'
const SEL_PIN = 'mc-sel-pin'
const NEAR_SOURCE = 'mc-ring'
const FADED = 0.3
const EMPTY = { type: 'FeatureCollection' as const, features: [] as never[] }
const LOAD_TIMEOUT_MS = 20_000

const STATUS_DOT: Record<PinStatus, string> = {
  closing: 'var(--atlas-closing)',
  open: 'var(--atlas-open)',
  none: 'var(--atlas-none)',
  closed: 'var(--atlas-closed)',
}

const fmt = (n: number) => n.toLocaleString('en-GB')
const plural = (n: number, one: string, many = `${one}s`) => `${fmt(n)} ${n === 1 ? one : many}`

const SUM = (prop: string) => ['+', ['get', prop]]

export function webglAvailable(): boolean {
  try {
    const c = document.createElement('canvas')
    return !!(c.getContext('webgl2') || c.getContext('webgl'))
  } catch {
    return false
  }
}

function graticule() {
  const features: { type: 'Feature'; properties: object; geometry: { type: 'LineString'; coordinates: [number, number][] } }[] = []
  for (let lon = -180; lon < 180; lon += 20) {
    const c: [number, number][] = []
    for (let lat = -80; lat <= 80; lat += 2) c.push([lon, lat])
    features.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: c } })
  }
  for (let lat = -60; lat <= 60; lat += 20) {
    const c: [number, number][] = []
    for (let lon = -180; lon <= 180; lon += 2) c.push([lon, lat])
    features.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: c } })
  }
  return { type: 'FeatureCollection' as const, features }
}

/** The biggest pin under the pointer wins (bigger totals are drawn on top). */
function topFeature(fs: MapGeoJSONFeature[]): MapGeoJSONFeature | undefined {
  let best: MapGeoJSONFeature | undefined
  for (const f of fs) if (!best || Number(f.properties.total) > Number(best.properties.total)) best = f
  return best
}

export function AtlasMap({ data, placements, theme, initialCamera, onReady, onFatal, onSelect, onContextLost, teaser = false }: Props) {
  const containerRef = React.useRef<HTMLDivElement>(null)
  const rimRef = React.useRef<SVGCircleElement>(null)
  const tipRef = React.useRef<HTMLDivElement>(null)

  // Latest props for the engine's long-lived listeners (synced after render, never during it).
  const live = React.useRef({ data, placements, theme, initialCamera, onReady, onFatal, onSelect, onContextLost, teaser })
  React.useEffect(() => {
    live.current = { data, placements, theme, initialCamera, onReady, onFatal, onSelect, onContextLost, teaser }
  })

  // The engine's own hooks into the data/theme effects below (set once the map is ready).
  const engine = React.useRef<{ setPlacements(p: Placements): void; setTheme(t: AtlasTheme): void } | null>(null)

  React.useEffect(() => {
    const container = containerRef.current
    if (!container) return
    let disposed = false
    let map: MLMap | null = null
    let raf = 0
    const cleanups: (() => void)[] = []
    const fatal = (reason: AtlasFatal) => {
      if (!disposed) live.current.onFatal(reason)
    }

    const start = async () => {
      // Checked before anything heavy is downloaded.
      if (!webglAvailable()) return fatal('unsupported')
      let ml: typeof import('maplibre-gl')
      try {
        ml = await import('maplibre-gl')
      } catch {
        return fatal('load')
      }
      if (disposed) return
      ml.setWorkerUrl(maplibreWorkerUrl())

      try {
        map = new ml.Map({
          container,
          style: ATLAS_STYLE_URL,
          center: HOME_CENTER,
          zoom: 1.5,
          minZoom: MIN_ZOOM,
          maxZoom: MAX_ZOOM,
          maxPitch: 0,
          dragRotate: false,
          pitchWithRotate: false,
          touchPitch: false,
          keyboard: false, // our own handler below: keyboard moves never animate
          // compact (an ⓘ button) only on narrow screens, open everywhere else
          attributionControl: { customAttribution: GEONAMES_CREDIT_HTML },
          fadeDuration: 150,
        })
      } catch {
        return fatal('unsupported')
      }
      const m = map
      m.touchZoomRotate.disableRotation()

      /* ---------------------------------------------------------------- state (refs, not React) */
      const reducedMQ = window.matchMedia('(prefers-reduced-motion: reduce)')
      const fineMQ = window.matchMedia('(hover: hover) and (pointer: fine)')
      let reduced = reducedMQ.matches
      let styleLoaded = false
      let ready = false
      let shown = false
      let hoverKey: string | null = null
      let selectedKey: string | null = null
      let lastUser = -1e9
      let lastT = performance.now()
      let keyboardInput = false
      let pointerType = 'mouse'
      let extraPadding: Padding | null = null
      let near: NearOnMap | null = null
      let hold = false
      let youMarker: Marker | null = null
      let pulseRaf = 0
      const subscribers = new Set<(kind: 'move' | 'moveend', end?: MoveEnd) => void>()
      // Why the camera moves (Near me privacy, lib/atlas/camera-guard.ts). Every programmed move carries
      // { mcMove, mcCause } as MapLibre event data; a person's gesture carries originalEvent. `activeMove` is the move
      // that should be running: a newer programmed move, or a touch / wheel on the map, makes an older move's end
      // "interrupted". `serial` counts movestarts, so the page can tell which moves began after Near me closed.
      let moveIds = 0
      let activeMove = 0
      let serial = 0
      let currentSerial = 0
      const tag = (cause: MoveCause | 'spin') => {
        activeMove = ++moveIds
        return { mcMove: activeMove, mcCause: cause }
      }
      let monoFamily = 'monospace'
      const instant = () => reduced || keyboardInput
      const now = () => performance.now()

      const onReducedChange = () => {
        reduced = reducedMQ.matches
        if (ready) setPaint(CITY_LAYER, 'icon-opacity-transition', { duration: reduced ? 0 : 200 })
        kickSpin()
      }
      reducedMQ.addEventListener('change', onReducedChange)
      cleanups.push(() => reducedMQ.removeEventListener('change', onReducedChange))

      const onKeyCapture = () => { keyboardInput = true }
      const onPointerCapture = (e: PointerEvent) => {
        keyboardInput = false
        pointerType = e.pointerType || 'mouse'
      }
      // A press, touch or wheel on the map can stop a programmed flight midway: that flight no longer counts as
      // having reached its target (captured before MapLibre's own listeners see the event).
      const onUserInput = () => { activeMove = 0 }
      window.addEventListener('keydown', onKeyCapture, true)
      // Any press anywhere on the page (a search result, a panel row, a button) ends "keyboard input", not only one on
      // the map: a flight started by a mouse click animates (F-A8 L6).
      document.addEventListener('pointerdown', onPointerCapture, true)
      container.addEventListener('pointermove', onPointerCapture, true)
      container.addEventListener('pointerdown', onUserInput, true)
      container.addEventListener('wheel', onUserInput, { capture: true, passive: true })
      container.addEventListener('touchstart', onUserInput, { capture: true, passive: true })
      cleanups.push(() => {
        window.removeEventListener('keydown', onKeyCapture, true)
        document.removeEventListener('pointerdown', onPointerCapture, true)
        container.removeEventListener('pointermove', onPointerCapture, true)
        container.removeEventListener('pointerdown', onUserInput, true)
        container.removeEventListener('wheel', onUserInput, true)
        container.removeEventListener('touchstart', onUserInput, true)
      })

      const setPaint = (id: string, prop: string, value: unknown) => {
        try { m.setPaintProperty(id, prop as never, value as never) } catch { /* layer absent in this style version */ }
      }
      const setLayout = (id: string, prop: string, value: unknown) => {
        try { m.setLayoutProperty(id, prop as never, value as never) } catch { /* layer absent in this style version */ }
      }

      const padding = (): Padding => extraPadding ?? basePadding(container.clientWidth)
      const homeZoom = () => fitGlobeZoom(container.clientWidth, container.clientHeight, padding(), HOME_CENTER[1], m.getVerticalFieldOfView())
      // Country pins merge by what the START view shows on this screen (lib/atlas/camera.ts countryClusterOptions; the
      // panel padding is left out so opening a panel never re-clusters).
      const countryMerge = () => {
        const w = container.clientWidth
        return countryClusterOptions(w, fitGlobeZoom(w, container.clientHeight, basePadding(w), HOME_CENTER[1], m.getVerticalFieldOfView()))
      }
      let merge = { clusterRadius: 0, clusterMaxZoom: 0 }

      const camera = (opts: { center: [number, number]; zoom: number }, ms: number, cause: MoveCause) => {
        if (instant()) m.jumpTo({ ...opts, padding: padding() }, tag(cause))
        else m.flyTo({ ...opts, padding: padding(), duration: ms, essential: true, easing: easeInOut }, tag(cause))
      }

      /* ---------------------------------------------------------------- style */
      const applyTheme = () => {
        const t = live.current.theme
        for (const op of paletteOps(m.getStyle().layers, t)) {
          if (op.op === 'paint') setPaint(op.id, op.prop, op.value)
          else if (op.op === 'layout') setLayout(op.id, op.prop, op.value)
          else try { m.setLayerZoomRange(op.id, op.min, op.max) } catch { /* absent */ }
        }
        setPaint('mc-grat', 'line-color', PALETTE[t].grat)
        setLayout(CITY_LAYER, 'icon-image', iconImageExpr(t, CITY_KIND_EXPR))
        setLayout(COUNTRY_LAYER, 'icon-image', iconImageExpr(t, COUNTRY_KIND_EXPR))
        setLayout(SEL_PIN, 'icon-image', iconImageExpr(t, CITY_KIND_EXPR))
        const ring = PIN_COLOURS[t].open[0]
        setPaint(SEL_RING, 'circle-stroke-color', ring)
        setPaint(SEL_RING, 'circle-color', t === 'dark' ? 'rgba(103,189,178,.14)' : 'rgba(15,118,110,.12)')
        setPaint('mc-ring-fill', 'fill-color', ring)
        setPaint('mc-ring-line', 'line-color', ring)
      }
      const applySizes = () => {
        setLayout(CITY_LAYER, 'icon-size', iconSizeExpr(hoverKey))
        setLayout(COUNTRY_LAYER, 'icon-size', iconSizeExpr(hoverKey))
        setLayout(SEL_PIN, 'icon-size', iconSizeExpr(hoverKey))
      }
      /** Selected city: every other pin fades. Near me: pins outside the radius fade. Cross-fade countries ↔ cities. */
      const applyOpacity = () => {
        const cases: unknown[] = ['case']
        if (selectedKey) cases.push(true, FADED)
        if (near && near.radiusMi != null) cases.push(['>', ['get', 'dist'], near.radiusMi + 0.01], FADED)
        const base = cases.length === 1 ? 1 : [...cases, 1]
        const lo = COUNTRY_ZOOM - COUNTRY_FADE, hi = COUNTRY_ZOOM + COUNTRY_FADE
        setPaint(CITY_LAYER, 'icon-opacity', ['interpolate', ['linear'], ['zoom'], lo, 0, hi, base])
        setPaint(COUNTRY_LAYER, 'icon-opacity', ['interpolate', ['linear'], ['zoom'], lo, base, hi, 0])
      }
      const setPinData = (p: Placements) => {
        ;(m.getSource(CITY_SOURCE) as GeoJSONSource | undefined)?.setData(cityFeatures(p, near) as never)
        ;(m.getSource(COUNTRY_SOURCE) as GeoJSONSource | undefined)?.setData(countryFeatures(p, near) as never)
        const g = selectedKey ? p.cities.get(selectedKey) : undefined
        ;(m.getSource(SEL_SOURCE) as GeoJSONSource | undefined)?.setData(
          (g ? { type: 'FeatureCollection', features: [cityFeature(g, near)] } : EMPTY) as never
        )
      }
      const pulse = () => {
        cancelAnimationFrame(pulseRaf)
        if (!selectedKey || reduced) {
          setPaint(SEL_RING, 'circle-radius', 9)
          setPaint(SEL_RING, 'circle-stroke-opacity', 1)
          return
        }
        // One ring pulse, then still (never an endless animation).
        const t0 = performance.now(), key = selectedKey
        const step = (t: number) => {
          const k = Math.min(1, (t - t0) / 520)
          const e = 1 - Math.pow(1 - k, 3)
          setPaint(SEL_RING, 'circle-radius', 9 + 9 * (1 - e))
          setPaint(SEL_RING, 'circle-stroke-opacity', 0.35 + 0.65 * e)
          if (k < 1 && selectedKey === key) pulseRaf = requestAnimationFrame(step)
        }
        pulseRaf = requestAnimationFrame(step)
      }
      cleanups.push(() => cancelAnimationFrame(pulseRaf))
      const drawNear = () => {
        const src = m.getSource(NEAR_SOURCE) as GeoJSONSource | undefined
        src?.setData((near && near.radiusMi != null ? { type: 'FeatureCollection', features: [circlePolygon(near.lat, near.lon, near.radiusMi)] } : EMPTY) as never)
        youMarker?.remove()
        youMarker = null
        if (near) {
          const el = document.createElement('div')
          el.className = 'atlas-you'
          el.setAttribute('aria-hidden', 'true')
          el.innerHTML = '<i></i><span>You</span>'
          youMarker = new ml.Marker({ element: el, anchor: 'top', offset: [0, -7] }).setLngLat([near.lon, near.lat]).addTo(m)
        }
      }
      cleanups.push(() => youMarker?.remove())

      // Pins are drawn on demand, the first time a (theme, status, number, kind) is needed (MapLibre 6 resolver:
      // the `styleimagemissing` event alone is too late for the first layout).
      m.setMissingStyleImageResolver((imageId) => {
        const id = parsePinId(imageId)
        if (!id || m.hasImage(imageId)) return
        const pr = Math.min(PIN_PIXEL_RATIO_MAX, Math.max(2, Math.ceil(window.devicePixelRatio || 1)))
        m.addImage(imageId, drawPin(id, pr, monoFamily), { pixelRatio: pr })
      })

      m.on('error', (ev) => {
        // Before the style has loaded nothing can be drawn: show the error screen. Later errors (a tile that
        // failed) are left to the engine's own retries.
        if (!styleLoaded) fatal('load')
        else console.warn('[atlas] map error', ev.error?.message)
      })

      const timeout = window.setTimeout(() => { if (!ready) fatal('load') }, LOAD_TIMEOUT_MS)
      cleanups.push(() => window.clearTimeout(timeout))

      m.on('style.load', async () => {
        styleLoaded = true
        m.setProjection({ type: 'globe' })
        // No atmosphere glow (owner rule): a hairline rim is drawn instead.
        try { m.setSky({ 'atmosphere-blend': 0 }) } catch { /* older style spec */ }
        const family = getComputedStyle(document.documentElement).getPropertyValue('--font-mono-jb').trim()
        if (family) monoFamily = family
        try { await document.fonts.load(`600 10px ${monoFamily}`) } catch { /* fall back to whatever is loaded */ }
        if (disposed || m.getSource(CITY_SOURCE)) return

        const t = live.current.theme
        const p = live.current.placements
        const firstSymbol = m.getStyle().layers.find((l) => l.type === 'symbol')?.id
        m.addSource('mc-grat', { type: 'geojson', data: graticule() })
        m.addLayer({
          id: 'mc-grat', type: 'line', source: 'mc-grat',
          paint: { 'line-color': PALETTE[t].grat, 'line-width': 0.6, 'line-opacity': ['interpolate', ['linear'], ['zoom'], 2.5, 1, 4, 0] },
        }, firstSymbol)
        merge = countryMerge()
        m.addSource(COUNTRY_SOURCE, {
          type: 'geojson', data: countryFeatures(p), cluster: true,
          clusterRadius: merge.clusterRadius, clusterMaxZoom: merge.clusterMaxZoom,
          clusterProperties: { total: SUM('total'), closing: SUM('closing'), open: SUM('open'), none: SUM('none'), closed: SUM('closed'), cities: SUM('cities') },
        })
        m.addSource(CITY_SOURCE, {
          type: 'geojson', data: cityFeatures(p), cluster: true,
          clusterRadius: CLUSTER_RADIUS, clusterMaxZoom: CLUSTER_MAX_ZOOM,
          clusterProperties: { total: SUM('total'), closing: SUM('closing'), open: SUM('open'), none: SUM('none'), closed: SUM('closed'), cities: SUM('cities') },
        })
        const lo = COUNTRY_ZOOM - COUNTRY_FADE, hi = COUNTRY_ZOOM + COUNTRY_FADE
        // Country pins hand over to city pins with a short cross-fade (no popping).
        m.addLayer({
          id: COUNTRY_LAYER, type: 'symbol', source: COUNTRY_SOURCE, maxzoom: hi,
          layout: pinLayout(t, COUNTRY_KIND_EXPR, null) as never,
          paint: { 'icon-opacity': ['interpolate', ['linear'], ['zoom'], lo, 1, hi, 0] },
        })
        m.addLayer({
          id: CITY_LAYER, type: 'symbol', source: CITY_SOURCE, minzoom: lo,
          layout: pinLayout(t, CITY_KIND_EXPR, null) as never,
          paint: {
            'icon-opacity': ['interpolate', ['linear'], ['zoom'], lo, 0, hi, 1],
            'icon-opacity-transition': { duration: reduced ? 0 : 200 },
          },
        })
        // Near me ring (under the pins) and the chosen city's ring + pin (over them).
        m.addSource(NEAR_SOURCE, { type: 'geojson', data: EMPTY })
        m.addLayer({ id: 'mc-ring-fill', type: 'fill', source: NEAR_SOURCE, paint: { 'fill-color': PIN_COLOURS[t].open[0], 'fill-opacity': 0.06 } }, COUNTRY_LAYER)
        m.addLayer({ id: 'mc-ring-line', type: 'line', source: NEAR_SOURCE, paint: { 'line-color': PIN_COLOURS[t].open[0], 'line-width': 1.2, 'line-opacity': 0.85 } }, COUNTRY_LAYER)
        m.addSource(SEL_SOURCE, { type: 'geojson', data: EMPTY })
        m.addLayer({
          id: SEL_RING, type: 'circle', source: SEL_SOURCE,
          paint: { 'circle-radius': 9, 'circle-color': 'rgba(15,118,110,.12)', 'circle-stroke-width': 1.5, 'circle-stroke-color': PIN_COLOURS[t].open[0], 'circle-pitch-alignment': 'map' },
        })
        m.addLayer({
          id: SEL_PIN, type: 'symbol', source: SEL_SOURCE,
          layout: { ...pinLayout(t, CITY_KIND_EXPR, null), 'icon-ignore-placement': true } as never,
        })
        applyTheme()
        applyOpacity()
        const start = live.current.initialCamera
        if (start) m.jumpTo({ center: [start.lng, start.lat], zoom: start.zoom, padding: padding() })
        else m.jumpTo({ center: HOME_CENTER, zoom: homeZoom(), padding: padding() })
        updateRim()
        ready = true
        engine.current = {
          setPlacements(next) {
            setPinData(next)
          },
          setTheme() {
            applyTheme()
          },
        }
        // The cover lifts on the first idle frame (pins and tiles drawn), or after 5 s on a slow tile server.
        // The spin starts only then: it would otherwise keep the map from ever going idle.
        const reveal = () => {
          if (shown || disposed) return
          shown = true
          window.clearTimeout(timeout)
          live.current.onReady(handle)
          kickSpin()
        }
        m.once('idle', reveal)
        const revealTimer = window.setTimeout(reveal, 5000)
        cleanups.push(() => window.clearTimeout(revealTimer))
      })

      /* ---------------------------------------------------------------- hairline rim (no glow) */
      const updateRim = () => {
        const c = rimRef.current
        if (!c || !styleLoaded) return
        const z = m.getZoom()
        if (z > RIM_MAX_ZOOM) { c.setAttribute('r', '0'); return }
        const mp = m.getPadding()
        const pad = { top: mp.top ?? 0, bottom: mp.bottom ?? 0, left: mp.left ?? 0, right: mp.right ?? 0 }
        const w = container.clientWidth, h = container.clientHeight
        c.setAttribute('cx', String(pad.left + (w - pad.left - pad.right) / 2))
        c.setAttribute('cy', String(pad.top + (h - pad.top - pad.bottom) / 2))
        c.setAttribute('r', String(projectedRadius(z, m.getCenter().lat, h, m.getVerticalFieldOfView())))
      }
      m.on('move', updateRim)
      m.on('resize', updateRim)
      m.on('resize', () => {
        if (!ready) return
        const next = countryMerge()
        if (next.clusterRadius === merge.clusterRadius && next.clusterMaxZoom === merge.clusterMaxZoom) return
        merge = next
        // `cluster: true` must be passed again: setClusterOptions without it switches clustering off.
        ;(m.getSource(COUNTRY_SOURCE) as GeoJSONSource | undefined)?.setClusterOptions({ cluster: true, ...next })
      })
      m.on('movestart', () => { currentSerial = ++serial })
      m.on('move', () => subscribers.forEach((f) => f('move')))
      m.on('moveend', (e) => {
        const ev = e as typeof e & { mcMove?: number; mcCause?: MoveCause | 'spin' }
        const cause: MoveCause = e.originalEvent ? 'user' : ev.mcCause === 'user' || ev.mcCause === 'public' ? ev.mcCause : 'other'
        const end: MoveEnd = { cause, completed: ev.mcMove == null || ev.mcMove === activeMove, serial: currentSerial }
        subscribers.forEach((f) => f('moveend', end))
        kickSpin()
      })

      /* ---------------------------------------------------------------- idle spin */
      // The frame loop runs only while the globe spins (lib/atlas/spin.ts): when the spin is not allowed the loop
      // stops, and it is restarted by whatever can allow it again (the map settling or going idle, the tab coming
      // back, hover / selection / a panel ending, reduced motion switched off); the pause after a touch is one timer.
      for (const ev of ['mousedown', 'touchstart', 'wheel', 'dragstart'] as const) m.on(ev, () => { lastUser = now() })
      let spinTimer = 0
      const spinBlocked = () =>
        disposed || !shown || reduced || document.hidden || !!hoverKey || !!selectedKey || hold || m.getZoom() > SPIN_MAX_ZOOM || m.isMoving()
      function kickSpin() {
        if (raf || disposed) return
        window.clearTimeout(spinTimer)
        spinTimer = 0
        const plan = spinPlan(spinBlocked(), now() - lastUser, SPIN_RESUME_MS)
        if (plan.run) {
          lastT = now()
          raf = requestAnimationFrame(spin)
        } else if (plan.wait != null) spinTimer = window.setTimeout(kickSpin, plan.wait)
      }
      const spin = (t: number) => {
        raf = 0
        if (!spinPlan(spinBlocked(), t - lastUser, SPIN_RESUME_MS).run) return kickSpin()
        const dt = Math.min(0.1, Math.max(0, t - lastT) / 1000)
        lastT = t
        raf = requestAnimationFrame(spin) // before the jump: its moveend must not start a second loop
        const c = m.getCenter()
        m.jumpTo({ center: [c.lng - SPIN_DEG_PER_S * dt, c.lat] }, tag('spin'))
      }
      m.on('idle', kickSpin)
      const onVisibility = () => kickSpin()
      document.addEventListener('visibilitychange', onVisibility)
      cleanups.push(() => {
        document.removeEventListener('visibilitychange', onVisibility)
        window.clearTimeout(spinTimer)
      })

      /* ---------------------------------------------------------------- tooltip (mouse only) */
      let tipTimer = 0
      let tipHiddenAt = 0
      let tipToken = 0
      const tip = tipRef.current
      // `status` is left out in the teaser (abstract status is signed-in information).
      const showTip = (lines: { title: string; meta: string; status?: string; dot: PinStatus; hint?: string }, x: number, y: number) => {
        if (!tip) return
        tip.replaceChildren()
        const add = (cls: string, text: string) => {
          const el = document.createElement('div')
          el.className = cls
          el.textContent = text
          tip.appendChild(el)
          return el
        }
        add('atlas-tip-title', lines.title)
        add('atlas-tip-meta', lines.meta)
        if (lines.status != null) {
          const st = add('atlas-tip-status', lines.status)
          const dot = document.createElement('i')
          dot.className = 'atlas-tip-dot'
          dot.style.background = STATUS_DOT[lines.dot]
          st.prepend(dot)
        }
        if (lines.hint) add('atlas-tip-meta atlas-tip-hint', lines.hint)
        const place = () => {
          const w = tip.offsetWidth, h = tip.offsetHeight
          tip.style.left = `${Math.max(8, Math.min(container.clientWidth - w - 8, x - w / 2))}px`
          tip.style.top = `${Math.max(8, y - h - 46)}px`
        }
        window.clearTimeout(tipTimer)
        // Skip the delay and the animation once a tooltip has just been open (emil-design-eng).
        if (tip.dataset.state === 'open' || now() - tipHiddenAt < 400) {
          tip.setAttribute('data-instant', '')
          place()
          tip.dataset.state = 'open'
        } else {
          tip.removeAttribute('data-instant')
          tipTimer = window.setTimeout(() => { place(); tip.dataset.state = 'open' }, 120)
        }
      }
      const hideTip = () => {
        window.clearTimeout(tipTimer)
        tipToken++
        if (!tip) return
        if (tip.dataset.state === 'open') tipHiddenAt = now()
        tip.dataset.state = 'closed'
      }
      cleanups.push(() => window.clearTimeout(tipTimer))

      const setHover = (key: string | null) => {
        if (hoverKey === key) return
        hoverKey = key
        applySizes()
        if (!key) kickSpin()
      }

      const activeLayer = () => (m.getZoom() < COUNTRY_ZOOM ? COUNTRY_LAYER : CITY_LAYER)

      const pickAt = (point: { x: number; y: number }, coarse: boolean) => {
        if (!ready) return undefined
        const layer = activeLayer()
        const geom: PointLike | [PointLike, PointLike] = coarse
          ? [[point.x - 22, point.y - 22], [point.x + 22, point.y + 22]]
          : [point.x, point.y]
        const f = topFeature(m.queryRenderedFeatures(geom, { layers: [layer] }))
        return f ? { f, layer } : undefined
      }

      const leaves = async (layer: string, clusterId: number) => {
        const src = m.getSource(layer === CITY_LAYER ? CITY_SOURCE : COUNTRY_SOURCE) as GeoJSONSource | undefined
        if (!src) return []
        const fs = await src.getClusterLeaves(clusterId, 500, 0)
        return fs.map((l) => l.properties as PinProps)
      }

      const onMove = (e: MapMouseEvent) => {
        if (!fineMQ.matches || pointerType !== 'mouse') return
        const hit = pickAt(e.point, false)
        if (!hit) {
          m.getCanvas().style.cursor = ''
          if (hoverKey) { setHover(null); hideTip() }
          return
        }
        m.getCanvas().style.cursor = 'pointer'
        const p = hit.f.properties as PinProps & { cluster?: boolean; cluster_id?: number }
        const key = p.cluster ? `c${p.cluster_id}` : String(p.key)
        if (hoverKey === key) return
        setHover(key)
        const counts = { closing: Number(p.closing), open: Number(p.open), none: Number(p.none), closed: Number(p.closed) }
        const dot = bestStatus(counts)
        const isTeaser = live.current.teaser
        const status = isTeaser ? undefined : statusSummary(counts)
        const total = Number(p.total)
        const token = ++tipToken
        const { x, y } = e.point
        if (hit.layer === CITY_LAYER && !p.cluster) {
          const g = live.current.placements.cities.get(String(p.key))
          if (!g) return
          if (isTeaser) {
            showTip({ title: g.place.country ? `${g.place.city}, ${g.place.country}` : g.place.city, meta: `${plural(g.total, 'upcoming event')}`, dot, hint: teaserTipHint(g.total) }, x, y)
            return
          }
          const evs = live.current.data.events
          const first = g.events.map((i) => evs[i]).find((ev) => ev.status === dot) ?? evs[g.events[0]]
          showTip({ title: first?.name ?? g.place.city, meta: `${g.place.city}${g.total > 1 ? ` · +${fmt(g.total - 1)} more` : ''}`, status, dot }, x, y)
          return
        }
        if (hit.layer === COUNTRY_LAYER && !p.cluster) {
          showTip({ title: String(p.label), meta: `${plural(total, 'event')} · ${plural(Number(p.cities), 'city', 'cities')}`, status, dot, hint: 'Click to zoom in' }, x, y)
          return
        }
        leaves(hit.layer, Number(p.cluster_id))
          .then((ls) => {
            if (token !== tipToken) return
            const names = ls.sort((a, b) => Number(b.total) - Number(a.total)).map((l) => String(l.label))
            const listed = names.slice(0, 3).join(', ') + (names.length > 3 ? ` +${names.length - 3} more` : '')
            const what = hit.layer === CITY_LAYER ? plural(names.length, 'city', 'cities') : plural(names.length, 'country', 'countries')
            showTip({ title: listed, meta: `${what} · ${plural(total, 'event')}`, status, dot, hint: 'Click to zoom in' }, x, y)
          })
          .catch(() => {})
      }
      m.on('mousemove', onMove)
      const onLeave = () => {
        m.getCanvas().style.cursor = ''
        setHover(null)
        hideTip()
      }
      m.getCanvas().addEventListener('mouseleave', onLeave)
      cleanups.push(() => m.getCanvas().removeEventListener('mouseleave', onLeave))
      m.on('movestart', () => { if (keyboardInput) hideTip() })

      /* ---------------------------------------------------------------- clicks */
      const framePoints = (points: { lat: number; lon: number }[]) => {
        const target = frameLonLats(points, container.clientWidth, container.clientHeight, padding())
        if (!target) return
        lastUser = now()
        camera(target, FLY_MS, 'public')
      }
      const frameKeys = (keys: string[]) => {
        const cities = live.current.placements.cities
        framePoints(keys.flatMap((k) => {
          const g = cities.get(k)
          return g ? [{ lat: g.place.lat, lon: g.place.lon }] : []
        }))
      }
      const frameCountries = (keys: string[]) => {
        const countries = live.current.placements.countries
        framePoints(keys.flatMap((k) => countries.get(k)?.cities.map((c) => ({ lat: c.place.lat, lon: c.place.lon })) ?? []))
      }

      m.on('click', async (e) => {
        const hit = pickAt(e.point, pointerType !== 'mouse')
        hideTip()
        if (!hit) {
          live.current.onSelect?.(null)
          return
        }
        lastUser = now()
        const p = hit.f.properties as PinProps & { cluster?: boolean; cluster_id?: number }
        if (hit.layer === COUNTRY_LAYER) {
          if (!p.cluster) frameCountries([String(p.key)])
          else frameCountries((await leaves(COUNTRY_LAYER, Number(p.cluster_id)).catch(() => [])).map((l) => String(l.key)))
          return
        }
        if (p.cluster) {
          const src = m.getSource(CITY_SOURCE) as GeoJSONSource | undefined
          try {
            const z = await src!.getClusterExpansionZoom(Number(p.cluster_id))
            const center = (hit.f.geometry as GeoJSON.Point).coordinates as [number, number]
            const target = { center, zoom: Math.min(z + 0.15, 8), padding: padding() }
            if (instant()) m.jumpTo(target, tag('public'))
            else m.easeTo({ ...target, duration: CLUSTER_ZOOM_MS, easing: easeInOut, essential: true }, tag('public'))
          } catch { /* cluster vanished under a data update */ }
          return
        }
        const g = live.current.placements.cities.get(String(p.key))
        if (!g) return
        live.current.onSelect?.({ key: g.key, city: g.place.city, country: g.place.country, lngLat: [g.place.lon, g.place.lat], events: g.events })
      })

      /* ---------------------------------------------------------------- keyboard (never animated) */
      const canvas = m.getCanvas()
      canvas.tabIndex = 0
      canvas.setAttribute('aria-label', 'Atlas map. Arrow keys move the map, plus and minus zoom.')
      const onKey = (e: KeyboardEvent) => {
        if (e.altKey || e.ctrlKey || e.metaKey) return
        const step = e.shiftKey ? 300 : 100
        let handled = true
        switch (e.key) {
          case 'ArrowLeft': m.panBy([-step, 0], { duration: 0 }, tag('user')); break
          case 'ArrowRight': m.panBy([step, 0], { duration: 0 }, tag('user')); break
          case 'ArrowUp': m.panBy([0, -step], { duration: 0 }, tag('user')); break
          case 'ArrowDown': m.panBy([0, step], { duration: 0 }, tag('user')); break
          case '+': case '=': m.jumpTo({ zoom: Math.min(MAX_ZOOM, m.getZoom() + 1) }, tag('user')); break
          case '-': case '_': m.jumpTo({ zoom: Math.max(MIN_ZOOM, m.getZoom() - 1) }, tag('user')); break
          default: handled = false
        }
        if (handled) {
          e.preventDefault()
          lastUser = now()
        }
      }
      canvas.addEventListener('keydown', onKey)
      cleanups.push(() => canvas.removeEventListener('keydown', onKey))

      /* ---------------------------------------------------------------- graphics context */
      m.on('webglcontextlost', () => { if (!disposed) live.current.onContextLost?.(true) })
      m.on('webglcontextrestored', () => { if (!disposed) live.current.onContextLost?.(false) })

      /* ---------------------------------------------------------------- handle for the page (B2) */
      const handle: AtlasMapHandle = {
        zoomIn() {
          lastUser = now()
          if (instant()) m.jumpTo({ zoom: Math.min(MAX_ZOOM, m.getZoom() + 1) }, tag('user'))
          else m.zoomIn({ duration: 300 }, tag('user'))
        },
        zoomOut() {
          lastUser = now()
          if (instant()) m.jumpTo({ zoom: Math.max(MIN_ZOOM, m.getZoom() - 1) }, tag('user'))
          else m.zoomOut({ duration: 300 }, tag('user'))
        },
        resetView() {
          lastUser = now() - SPIN_RESUME_MS + 1600 // spin resumes soon after landing
          // The home view's own longitude: keeping the current one would carry Near me's area into the URL.
          camera({ center: HOME_CENTER, zoom: homeZoom() }, 1300, 'public')
        },
        flyTo({ lng, lat, zoom }) {
          lastUser = now()
          camera({ center: [lng, lat], zoom: zoom ?? Math.max(m.getZoom(), 4) }, FLY_MS, 'public')
        },
        framePlaces: frameKeys,
        frameCountries(names) {
          const set = new Set(names)
          const keys = [...live.current.placements.countries.values()].filter((k) => set.has(k.label)).map((k) => k.key)
          frameCountries(keys)
        },
        setPadding(p) {
          extraPadding = p
          if (instant()) m.jumpTo({ padding: padding() }, tag('other'))
          else m.easeTo({ padding: padding(), duration: 260, easing: easeInOut, essential: true }, tag('other'))
        },
        setSelected(key) {
          selectedKey = key
          if (key) lastUser = now()
          setPinData(live.current.placements)
          applyOpacity()
          pulse()
          kickSpin()
        },
        setNear(next) {
          near = next
          setPinData(live.current.placements)
          applyOpacity()
          drawNear()
          if (!next) lastUser = now() - SPIN_RESUME_MS + 1600
          kickSpin()
        },
        fitNear() {
          if (!near) return
          lastUser = now()
          const pad = padding()
          const w = container.clientWidth - pad.left - pad.right, h = container.clientHeight - pad.top - pad.bottom
          // Centred on the 0.25° grid point, zoom ≤ 9: the tiles loaded show the general area only (the ring and the
          // "You" dot above still use the true point, drawn on this device).
          camera(nearCameraTarget(near, near.radiusMi, Math.min(w, h) / 2 - 18), 1400, 'other')
        },
        focusCity(key, opts = {}) {
          const g = live.current.placements.cities.get(key)
          if (!g) return
          lastUser = now()
          const center: [number, number] = [g.place.lon, g.place.lat]
          if (opts.popupHeight == null) {
            camera({ center, zoom: opts.zoom ?? Math.max(m.getZoom(), 4) }, 1000, 'public')
            return
          }
          // Land the pin low enough that the card above it clears the top bar.
          const pad = padding()
          const cy = pad.top + (container.clientHeight - pad.top - pad.bottom) / 2
          const need = pad.top + opts.popupHeight + 18 + pinHeadTop(g.total)
          const target = { center, zoom: opts.zoom ?? Math.max(m.getZoom(), COUNTRY_ZOOM + COUNTRY_FADE + 0.4), offset: [0, Math.max(0, need - cy)] as [number, number], padding: pad }
          m.easeTo({ ...target, duration: opts.instant || instant() ? 0 : 600, easing: easeInOut, essential: true }, tag('public'))
        },
        project(lng, lat) {
          const p = m.project([lng, lat])
          // On the globe a point on the far side still projects onto the screen; unprojecting that pixel lands on the
          // near side, far from the point, so a round trip that misses by more than ~1.5° means "behind the globe".
          const back = m.unproject(p)
          const occluded = angleDeg(lat, lng, back.lat, back.lng) > 1.5
          const visible = !occluded && p.x >= 0 && p.y >= 0 && p.x <= container.clientWidth && p.y <= container.clientHeight
          return { x: p.x, y: p.y, visible }
        },
        subscribe(fn) {
          subscribers.add(fn)
          return () => { subscribers.delete(fn) }
        },
        moveSerial() {
          return serial
        },
        getCamera() {
          const c = m.getCenter()
          return { lng: c.lng, lat: c.lat, zoom: m.getZoom() }
        },
        citiesInView(cover = {}) {
          const out: string[] = []
          const w = container.clientWidth, h = container.clientHeight
          for (const g of live.current.placements.cities.values()) {
            const p = handle.project(g.place.lon, g.place.lat)
            if (!p.visible) continue
            if (p.x < (cover.left ?? 0) || p.x > w - (cover.right ?? 0) || p.y < (cover.top ?? 0) || p.y > h - (cover.bottom ?? 0)) continue
            out.push(g.key)
          }
          return out
        },
        setSpinHold(next) {
          hold = next
          if (!next) lastUser = now() - SPIN_RESUME_MS + 1600
          kickSpin()
        },
        highlight(key) {
          if (!fineMQ.matches) return
          setHover(key)
        },
        pinHeadTop,
      }
    }

    start()

    return () => {
      disposed = true
      cancelAnimationFrame(raf)
      raf = 0
      cleanups.forEach((f) => f())
      engine.current = null
      map?.remove()
      map = null
    }
  }, [])

  // Filters changed: new pin data, same camera.
  React.useEffect(() => {
    engine.current?.setPlacements(placements)
  }, [placements])

  // Theme changed: restyle in place (no reload).
  React.useEffect(() => {
    engine.current?.setTheme(theme)
  }, [theme])

  return (
    <div className="absolute inset-0">
      {/* maplibre-gl.css makes the container position: relative, so it is sized by width/height, not insets. */}
      <div ref={containerRef} className="atlas-map h-full w-full" />
      <svg className="atlas-rim pointer-events-none absolute inset-0 h-full w-full" aria-hidden focusable="false">
        <circle ref={rimRef} cx={0} cy={0} r={0} />
      </svg>
      <div ref={tipRef} className="atlas-tip" data-state="closed" aria-hidden />
    </div>
  )
}

function angleDeg(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const r = Math.PI / 180
  const a = Math.sin(((lat2 - lat1) * r) / 2) ** 2 + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(((lon2 - lon1) * r) / 2) ** 2
  return (2 * Math.asin(Math.min(1, Math.sqrt(a)))) / r
}

/** --ease-in-out (cubic-bezier(0.77, 0, 0.175, 1)) for camera flights. */
function easeInOut(x: number): number {
  return cubicBezier(0.77, 0, 0.175, 1, x)
}

function cubicBezier(x1: number, y1: number, x2: number, y2: number, x: number): number {
  if (x <= 0) return 0
  if (x >= 1) return 1
  const bx = (t: number) => 3 * x1 * t * (1 - t) * (1 - t) + 3 * x2 * t * t * (1 - t) + t * t * t
  const by = (t: number) => 3 * y1 * t * (1 - t) * (1 - t) + 3 * y2 * t * t * (1 - t) + t * t * t
  let lo = 0, hi = 1, t = x
  for (let i = 0; i < 22; i++) {
    t = (lo + hi) / 2
    if (bx(t) < x) lo = t
    else hi = t
  }
  return by(t)
}
