// Pin images and the map expressions that pick them. A pin is drawn once per (theme, status, number, kind) and cached
// by the engine under an id like "pin|light|closing|548|s"; the expressions below build that id from each feature's
// per-status counts, so the colour is always the best status and the number is always the events total.

import type { AtlasTheme } from '@/lib/atlas/palette'
import type { PinStatus } from '@/lib/atlas/status'

/** s = one city / one country; c = several merged (drawn with a second pin behind). */
export type PinKind = 's' | 'c'

export interface PinId {
  theme: AtlasTheme
  status: PinStatus
  total: number
  kind: PinKind
}

export const PIN_PREFIX = 'pin|'

export function pinImageId(p: PinId): string {
  return `${PIN_PREFIX}${p.theme}|${p.status}|${p.total}|${p.kind}`
}

const STATUSES: readonly PinStatus[] = ['closing', 'open', 'none', 'closed']

export function parsePinId(id: string): PinId | null {
  if (!id.startsWith(PIN_PREFIX)) return null
  const [, theme, status, totalS, kind] = id.split('|')
  const total = Number(totalS)
  if ((theme !== 'light' && theme !== 'dark') || !STATUSES.includes(status as PinStatus)) return null
  if (!Number.isInteger(total) || total < 0 || (kind !== 's' && kind !== 'c')) return null
  return { theme, status: status as PinStatus, total, kind }
}

/** closing > open > none > closed, from the summed per-status counts (works on clusters too). */
export const BEST_STATUS_EXPR = [
  'case',
  ['>', ['get', 'closing'], 0], 'closing',
  ['>', ['get', 'open'], 0], 'open',
  ['>', ['get', 'none'], 0], 'none',
  'closed',
]

/** City layer: a cluster of cities is a merged pin. */
export const CITY_KIND_EXPR = ['case', ['has', 'point_count'], 'c', 's']
/** Country layer: merged neighbours, or one country with several cities, draw the second pin behind. */
export const COUNTRY_KIND_EXPR = ['case', ['any', ['has', 'point_count'], ['>', ['get', 'cities'], 1]], 'c', 's']

export function iconImageExpr(theme: AtlasTheme, kind: unknown = CITY_KIND_EXPR): unknown[] {
  return ['concat', PIN_PREFIX, theme, '|', BEST_STATUS_EXPR, '|', ['to-string', ['get', 'total']], '|', kind]
}

/** Feature key used for hover: a city/country key, or "c<cluster id>" for a merged pin. */
export const HOVER_KEY_EXPR = ['coalesce', ['get', 'key'], ['concat', 'c', ['to-string', ['get', 'cluster_id']]]]

/** Bigger totals draw bigger (0.92 → 1.3); the hovered pin grows 8 %. */
export function iconSizeExpr(hoverKey: string | null): unknown[] {
  return [
    '*',
    ['interpolate', ['linear'], ['get', 'total'], 1, 0.92, 5, 1, 30, 1.1, 150, 1.22, 400, 1.3],
    ['case', ['==', HOVER_KEY_EXPR, hoverKey ?? '\u2014'], 1.08, 1],
  ]
}

/** Layout shared by every pin layer: anchored at the tip, bigger totals drawn on top. */
export function pinLayout(theme: AtlasTheme, kind: unknown, hoverKey: string | null) {
  return {
    'icon-image': iconImageExpr(theme, kind),
    'icon-size': iconSizeExpr(hoverKey),
    'icon-anchor': 'bottom',
    'icon-allow-overlap': true,
    'icon-ignore-placement': false,
    'symbol-sort-key': ['get', 'total'],
    'symbol-z-order': 'source',
  }
}

/** The pin's drawn scale for a total (mirrors iconSizeExpr's interpolation, without hover). */
export function pinScale(total: number): number {
  const stops: [number, number][] = [[1, 0.92], [5, 1], [30, 1.1], [150, 1.22], [400, 1.3]]
  if (total <= stops[0][0]) return stops[0][1]
  for (let i = 1; i < stops.length; i++) {
    const [x1, y1] = stops[i]
    const [x0, y0] = stops[i - 1]
    if (total <= x1) return y0 + ((total - x0) / (x1 - x0)) * (y1 - y0)
  }
  return stops[stops.length - 1][1]
}

/** Pixels from a pin's tip to the top of its head (the image is 41 px tall, anchored at the tip). */
export function pinHeadTop(total: number): number {
  return Math.round(38 * pinScale(total))
}
