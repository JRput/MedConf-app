// Near me privacy for the camera (pure). While Near me is on, the map is centred on the visitor's own area, so the
// camera itself would give the location away. Entering Near me TAINTS the camera; while it is tainted nothing derived
// from the camera, and nothing that names the visitor's town, goes into the URL (F-ATLAS findings 1 and 2).
//
// Leaving Near me does not clean the camera by itself: the map is still where Near me put it. The taint clears only on
// the end of a programmed flight to a PUBLIC target (a city, a country, a search place, a cluster expansion, the home /
// reset view) that STARTED after Near me closed and ran to its end — or on a page reload (the guard lives in memory).
// Everything else keeps it tainted: the person's own pans and zooms (a pan near home is still near home), padding-only
// eases (a panel opening or closing), flights interrupted on the way (the camera is somewhere between the visitor's
// area and the target), Near me's own flights, the idle spin. While tainted the URL keeps filters and month only.
// Level-2 decision (recorded in the F-ATLAS report): a move counts as "started after Near me closed" by the map's
// movestart serial number, not by time, so a move that began while Near me was on can never clear it.

import type { AtlasCamera, AtlasUrlState } from '@/lib/atlas/url'

/** Why the camera moved: a person's gesture, a flight to a public place, or anything else (padding, spin, Near me). */
export type MoveCause = 'user' | 'public' | 'other'

export interface MoveEnd {
  cause: MoveCause
  /** false when something else interrupted the move before it reached its target */
  completed: boolean
  /** the map's movestart serial number of this move */
  serial: number
}

export interface CameraGuard {
  /** Near me is on */
  near: boolean
  /** the camera may still show the visitor's area */
  tainted: boolean
  /** movestart serial at the moment Near me closed: only moves that start after it can clear the taint */
  closedAt: number
}

export const CLEAN_GUARD: CameraGuard = { near: false, tainted: false, closedAt: -1 }

export function guardEnterNear(g: CameraGuard): CameraGuard {
  return { ...g, near: true, tainted: true }
}

/** Near me closed (any path). The camera stays tainted until a qualifying move ends. */
export function guardExitNear(g: CameraGuard, serial: number): CameraGuard {
  if (!g.near) return g
  return { near: false, tainted: true, closedAt: serial }
}

export function guardMoveEnd(g: CameraGuard, m: MoveEnd): CameraGuard {
  if (g.near || !g.tainted) return g
  if (m.serial <= g.closedAt) return g
  if (m.cause === 'public' && m.completed) return { ...g, tainted: false }
  return g
}

/** True while the camera, the open city and the open event must stay out of the URL. */
export function cameraPrivate(g: CameraGuard): boolean {
  return g.near || g.tainted
}

/** The camera the page keeps for the URL: none while private, otherwise the map's camera after this move. */
export interface CameraTrack {
  guard: CameraGuard
  camera: AtlasCamera | null
}

export function trackMoveEnd(t: CameraTrack, m: MoveEnd, camera: AtlasCamera): CameraTrack {
  const guard = guardMoveEnd(t.guard, m)
  return { guard, camera: cameraPrivate(guard) ? null : camera }
}

/**
 * What the page writes to the URL: the view, plus the camera, minus anything private. While Near me is on or the camera
 * is tainted there is no camera and no open city / event (they would name the visitor's own town); filters and the
 * month stay.
 */
export function urlForWrite(view: AtlasUrlState, camera: AtlasCamera | null, guard: CameraGuard): AtlasUrlState {
  if (cameraPrivate(guard)) return { ...view, camera: null, city: null, event: null }
  return { ...view, camera }
}
