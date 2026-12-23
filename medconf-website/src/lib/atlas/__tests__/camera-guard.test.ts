// F-ATLAS findings 1 and 2: Near me's location never reaches the URL, by any way out of Near me.
//
// The pure pieces (lib/atlas/camera-guard.ts) are driven here the way AtlasApp drives them: every camera move has a
// movestart serial and ends with a cause (user / public / other) and whether it reached its target; the page keeps the
// camera only while it is not private, and writes urlForWrite(view, camera, guard). Each Near me exit path the
// reviewer reproduced is replayed, and every URL written on the way is checked for anything near the visitor.
import { describe, expect, it } from 'vitest'
import { DEFAULT_FILTERS } from '@/lib/directory-query'
import { HOME_CENTER } from '@/lib/atlas/config'
import { nearCameraTarget } from '@/lib/atlas/distance'
import { serializeAtlasUrl, type AtlasCamera, type AtlasUrlState } from '@/lib/atlas/url'
import {
  CLEAN_GUARD,
  cameraPrivate,
  guardEnterNear,
  guardExitNear,
  guardMoveEnd,
  trackMoveEnd,
  urlForWrite,
  type CameraTrack,
  type MoveCause,
} from '@/lib/atlas/camera-guard'

// The visitor: Manchester (the reviewer's fake position).
const YOU = { lat: 53.48, lon: -2.24 }
const HOME: AtlasCamera = { lng: HOME_CENTER[0], lat: HOME_CENTER[1], zoom: 1.43 }
const WORLD_VIEW: AtlasCamera = { lng: 12.3, lat: 20, zoom: 1.6 }
const STOCKPORT = { city: 'Stockport', country: 'United Kingdom' }

/** True when a written URL gives away anything about where the visitor is. */
function leaks(qs: string): boolean {
  const p = new URLSearchParams(qs)
  const at = p.get('at')
  if (at) {
    const [lng, lat] = at.split(',').map(Number)
    if (Math.abs(lat - YOU.lat) < 6 && Math.abs(lng - YOU.lon) < 10) return true
  }
  return p.has('city') || p.has('event')
}

/** The page + map, reduced to what the camera guard sees. */
class Page {
  track: CameraTrack = { guard: CLEAN_GUARD, camera: WORLD_VIEW }
  serial = 0
  cam: AtlasCamera = WORLD_VIEW
  view: AtlasUrlState = { filters: { ...DEFAULT_FILTERS, specialty: ['oncology'] }, month: null, city: null, event: null, camera: null }
  written: string[] = []
  private moving: { serial: number; cause: MoveCause; to: AtlasCamera } | null = null

  write() {
    this.written.push(serializeAtlasUrl(urlForWrite(this.view, this.track.camera, this.track.guard)).toString())
  }
  /** A camera move starts (a new one interrupts the running one: its end comes first, not completed). */
  start(cause: MoveCause, to: AtlasCamera) {
    if (this.moving) this.end(false)
    this.moving = { serial: ++this.serial, cause, to }
  }
  /** The running move ends: at its target when completed, otherwise somewhere on the way. */
  end(completed = true) {
    const m = this.moving
    if (!m) return
    this.moving = null
    this.cam = completed ? m.to : { lng: (this.cam.lng + m.to.lng) / 2, lat: (this.cam.lat + m.to.lat) / 2, zoom: (this.cam.zoom + m.to.zoom) / 2 }
    this.track = trackMoveEnd(this.track, { cause: m.cause, completed, serial: m.serial }, this.cam)
    this.write()
  }
  move(cause: MoveCause, to: AtlasCamera) {
    this.start(cause, to)
    this.end()
  }

  enterNear() {
    this.track = { guard: guardEnterNear(this.track.guard), camera: null }
    this.write()
    const t = nearCameraTarget(YOU, 50, 318)
    this.move('other', { lng: t.center[0], lat: t.center[1], zoom: t.zoom }) // fitNear
  }
  /** AtlasApp.exitNear(fly): also closes a popup / flashed event opened from the near list */
  exitNear(fly: boolean) {
    this.track = { guard: guardExitNear(this.track.guard, this.serial), camera: null }
    this.view = { ...this.view, city: null, event: null }
    this.write()
    this.start('other', this.cam) // padding back to the default (a padding-only ease)
    if (fly) this.move('public', HOME) // resetView: HOME_CENTER, longitude included
  }
}

describe('camera guard: the rules', () => {
  it('entering Near me makes the camera private; leaving keeps it tainted', () => {
    const on = guardEnterNear(CLEAN_GUARD)
    expect(cameraPrivate(on)).toBe(true)
    const off = guardExitNear(on, 7)
    expect(off).toEqual({ near: false, tainted: true, closedAt: 7 })
    expect(cameraPrivate(off)).toBe(true)
  })

  it('while Near me is on, nothing clears the taint', () => {
    const on = guardEnterNear(CLEAN_GUARD)
    for (const cause of ['user', 'public', 'other'] as const) expect(guardMoveEnd(on, { cause, completed: true, serial: 99 })).toBe(on)
  })

  it('after Near me: only a COMPLETED public flight that STARTED after it closed cleans the camera (never the person\'s own pan / zoom)', () => {
    const off = guardExitNear(guardEnterNear(CLEAN_GUARD), 10)
    expect(cameraPrivate(guardMoveEnd(off, { cause: 'other', completed: true, serial: 11 }))).toBe(true) // padding / spin
    expect(cameraPrivate(guardMoveEnd(off, { cause: 'public', completed: false, serial: 11 }))).toBe(true) // interrupted
    expect(cameraPrivate(guardMoveEnd(off, { cause: 'user', completed: true, serial: 10 }))).toBe(true) // began during Near me
    expect(cameraPrivate(guardMoveEnd(off, { cause: 'public', completed: true, serial: 9 }))).toBe(true) // began during Near me
    expect(cameraPrivate(guardMoveEnd(off, { cause: 'user', completed: true, serial: 11 }))).toBe(true) // a pan near home
    expect(cameraPrivate(guardMoveEnd(off, { cause: 'user', completed: false, serial: 11 }))).toBe(true)
    expect(cameraPrivate(guardMoveEnd(off, { cause: 'public', completed: true, serial: 11 }))).toBe(false)
  })

  it('a clean camera is never tainted by ordinary moves', () => {
    expect(guardMoveEnd(CLEAN_GUARD, { cause: 'other', completed: false, serial: 3 })).toBe(CLEAN_GUARD)
    expect(guardExitNear(CLEAN_GUARD, 3)).toBe(CLEAN_GUARD)
  })

  it('trackMoveEnd keeps no camera while private', () => {
    const off = guardExitNear(guardEnterNear(CLEAN_GUARD), 1)
    expect(trackMoveEnd({ guard: off, camera: WORLD_VIEW }, { cause: 'other', completed: true, serial: 2 }, { lng: -2.25, lat: 53.5, zoom: 7 }).camera).toBeNull()
    expect(trackMoveEnd({ guard: off, camera: null }, { cause: 'user', completed: true, serial: 2 }, WORLD_VIEW).camera).toBeNull()
    expect(trackMoveEnd({ guard: off, camera: null }, { cause: 'public', completed: true, serial: 2 }, WORLD_VIEW).camera).toEqual(WORLD_VIEW)
  })
})

describe('URL writer: nothing private', () => {
  const view: AtlasUrlState = { filters: { ...DEFAULT_FILTERS, abstractsOpen: true }, month: '2027-03', city: STOCKPORT, event: 4821, camera: null }
  const cam = { lng: -2.25, lat: 53.5, zoom: 7.4 }

  it('while Near me is on: no camera, no city, no event (they name the visitor\'s town); filters and month stay', () => {
    const qs = serializeAtlasUrl(urlForWrite(view, cam, guardEnterNear(CLEAN_GUARD)))
    expect([...qs.keys()].sort()).toEqual(['abstractsOpen', 'month'])
  })

  it('while the camera is still tainted after Near me: the same', () => {
    const qs = serializeAtlasUrl(urlForWrite(view, cam, guardExitNear(guardEnterNear(CLEAN_GUARD), 4)))
    expect(qs.has('at') || qs.has('city') || qs.has('event')).toBe(false)
  })

  it('once clean: the camera, city and event are written again', () => {
    const qs = serializeAtlasUrl(urlForWrite(view, WORLD_VIEW, CLEAN_GUARD))
    expect(qs.get('at')).toBe('12.3,20,1.6')
    expect(qs.get('city')).toBe('Stockport~United Kingdom')
    expect(qs.get('event')).toBe('4821')
  })
})

describe('every Near me exit path (the reviewer\'s reproductions)', () => {
  it('Near me → "List the events in view" → the person pans and zooms near home: camera stays tainted, no `at` at all', () => {
    const p = new Page()
    p.enterNear()
    p.exitNear(false) // toggleList → exitNear(false)
    p.start('other', p.cam) // the list panel's padding
    p.end()
    expect(p.written.some(leaks)).toBe(false)
    expect(p.written.every((qs) => !new URLSearchParams(qs).has('at'))).toBe(true)
    expect(cameraPrivate(p.track.guard)).toBe(true)
    // the visitor then drags and zooms around near home: still no camera in the URL (filters stay)
    p.move('user', { lng: -2.49, lat: 53.57, zoom: 7.48 })
    p.move('user', { lng: -2.3, lat: 53.4, zoom: 9 })
    expect(p.written.every((qs) => !new URLSearchParams(qs).has('at'))).toBe(true)
    expect(new URLSearchParams(p.written.at(-1)).get('specialty')).toBe('oncology')
    expect(cameraPrivate(p.track.guard)).toBe(true)
    // only a public target cleans it: reset (home)
    p.move('public', HOME)
    expect(new URLSearchParams(p.written.at(-1)).get('at')).toBe(`${HOME_CENTER[0]},${HOME_CENTER[1]},1.43`)
  })

  it('Near me → ×: flies home; while flying nothing is written; landing writes the home camera', () => {
    const p = new Page()
    p.enterNear()
    p.exitNear(true)
    expect(p.written.some(leaks)).toBe(false)
    expect(new URLSearchParams(p.written.at(-1)).get('at')).toBe(`${HOME_CENTER[0]},${HOME_CENTER[1]},1.43`)
    expect(cameraPrivate(p.track.guard)).toBe(false)
  })

  it('Near me → Escape / × with a near-you city popup open: never written, and closed on the way out', () => {
    const p = new Page()
    p.enterNear()
    p.view = { ...p.view, city: STOCKPORT, event: 4821 } // a popup opened from the near list
    p.write()
    p.exitNear(true)
    expect(p.written.some(leaks)).toBe(false)
    expect(cameraPrivate(p.track.guard)).toBe(false)
  })

  it('Near me → Escape, but the visitor grabs the map during the flight home: the interrupted flight cleans nothing', () => {
    const p = new Page()
    p.enterNear()
    p.track = { guard: guardExitNear(p.track.guard, p.serial), camera: null }
    p.start('public', HOME)
    p.end(false) // interrupted half-way between Manchester and home
    expect(p.written.some(leaks)).toBe(false)
    expect(cameraPrivate(p.track.guard)).toBe(true)
  })

  it('Near me → reset: home flight; nothing near the visitor written', () => {
    const p = new Page()
    p.enterNear()
    p.track = { guard: guardExitNear(p.track.guard, p.serial), camera: null } // resetView in AtlasApp
    p.start('other', p.cam) // setPadding(null)
    p.move('public', HOME) // handle.resetView()
    expect(p.written.some(leaks)).toBe(false)
    expect(new URLSearchParams(p.written.at(-1)).get('at')).toBe(`${HOME_CENTER[0]},${HOME_CENTER[1]},1.43`)
  })

  it('Near me → padding-only moves (panel opening / closing, list rows) while on and after: nothing written', () => {
    const p = new Page()
    p.enterNear()
    p.move('other', p.cam)
    p.move('public', { lng: -2.16, lat: 53.41, zoom: 7.4 }) // a near-you row focused (Stockport) while Near me is on
    p.exitNear(false)
    p.move('other', p.cam)
    p.move('other', p.cam)
    expect(p.written.some(leaks)).toBe(false)
    expect(p.written.every((qs) => !new URLSearchParams(qs).has('at'))).toBe(true)
  })

  it('a public flight that began while Near me was on and lands after it closed cleans nothing', () => {
    const p = new Page()
    p.enterNear()
    p.start('public', { lng: -2.16, lat: 53.41, zoom: 7.4 })
    p.track = { guard: guardExitNear(p.track.guard, p.serial), camera: null }
    p.end()
    expect(p.written.some(leaks)).toBe(false)
  })

  it('after Near me, opening a public place (a country, a city) cleans the camera when the flight lands', () => {
    const p = new Page()
    p.enterNear()
    p.exitNear(false)
    p.move('public', { lng: 2.35, lat: 46.6, zoom: 4.6 }) // France picked in the country filter
    expect(new URLSearchParams(p.written.at(-1)).get('at')).toBe('2.35,46.6,4.6')
  })
})
