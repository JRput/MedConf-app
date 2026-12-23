// Camera maths for the globe (pure): the globe's on-screen radius, the start zoom that fits it to the screen, and
// the zoom/centre that frames a set of places. Ported from the approved mockup.

import { COUNTRY_FADE, COUNTRY_ZOOM } from '@/lib/atlas/config'

export interface Padding {
  top: number
  bottom: number
  left: number
  right: number
}

const RAD = Math.PI / 180

/** On-screen radius (px) of the globe at `zoom`, seen with a vertical field of view of `fovDeg` in a viewport `height` px tall. */
export function projectedRadius(zoom: number, lat: number, height: number, fovDeg: number): number {
  const f = (0.5 / Math.tan((fovDeg * RAD) / 2)) * height
  const R = (512 * Math.pow(2, zoom)) / (2 * Math.PI) / Math.cos(lat * RAD)
  const Dc = f + R
  return (f * R) / Math.sqrt(Dc * Dc - R * R)
}

/** Zoom at which the globe fills ~92 % of the free width or the full free height (whichever is tighter). */
export function fitGlobeZoom(width: number, height: number, pad: Padding, lat: number, fovDeg: number): number {
  const w = Math.max(1, width - pad.left - pad.right)
  const h = Math.max(1, height - pad.top - pad.bottom)
  const target = Math.min(w * 0.46, h * 0.5)
  let lo = -1, hi = 5
  for (let i = 0; i < 30; i++) {
    const z = (lo + hi) / 2
    if (projectedRadius(z, lat, height, fovDeg) < target) lo = z
    else hi = z
  }
  return lo
}

export function basePadding(width: number): Padding {
  // Phones: the top bar wraps to two rows and the B2 bottom bar is taller.
  if (width <= 640) return { top: 122, bottom: 210, left: 10, right: 10 }
  return { top: 78, bottom: 150, left: 20, right: 72 }
}

const mercY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * RAD) / 2))

/**
 * Centre and zoom that frame these points inside the padded viewport (80 % of the free area). Never shallower than
 * just past the country→city hand-over, so the country's city pins are what shows; never deeper than zoom 6.
 */
export function frameLonLats(
  points: readonly { lat: number; lon: number }[],
  width: number,
  height: number,
  pad: Padding
): { center: [number, number]; zoom: number } | null {
  if (!points.length) return null
  const lons = points.map((p) => p.lon), lats = points.map((p) => p.lat)
  const minLo = Math.min(...lons), maxLo = Math.max(...lons), minLa = Math.min(...lats), maxLa = Math.max(...lats)
  const W = Math.max(1, width - pad.left - pad.right) * 0.8
  const H = Math.max(1, height - pad.top - pad.bottom) * 0.8
  const zx = Math.log2((W * 360) / (512 * Math.max(maxLo - minLo, 0.4)))
  const zy = Math.log2((H * 2 * Math.PI) / (512 * Math.max(mercY(maxLa) - mercY(minLa), 0.006)))
  const zoom = Math.max(COUNTRY_ZOOM + COUNTRY_FADE + 0.25, Math.min(zx, zy, 6))
  const midLat = Math.atan(Math.sinh((mercY(maxLa) + mercY(minLa)) / 2)) / RAD
  return { center: [(minLo + maxLo) / 2, midLat], zoom }
}
