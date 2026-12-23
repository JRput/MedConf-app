// Draws one MC pin into pixels for the map engine (browser only). The MC mark paths are the logo pack's own
// (src/components/brand/Logo.tsx); the teardrop is 28 × 36 with its head centred at (14, 14) and its tip at (14, 35).

import { PIN_COLOURS } from '@/lib/atlas/palette'
import type { PinId } from '@/lib/atlas/pins'

const MC_A =
  'M65.830 422.482L65.830 242.038A187.195 187.195 0 0 1 92.038 156.312L92.038 452.430L146.636 514.823L146.636 98.096A187.195 187.195 0 0 1 184.075 78.173L184.075 557.607L238.674 620.000L238.674 0.000A252.713 252.713 0 0 0 65.830 422.482Z'
const MC_B =
  'M266.753 0.000L266.753 620.000L442.892 418.715A252.713 252.713 0 0 0 498.546 310.793L430.502 310.793A187.195 187.195 0 0 1 393.071 376.158L321.351 458.116L321.351 78.173A187.195 187.195 0 0 1 430.502 193.796L498.546 193.796A252.713 252.713 0 0 0 266.753 0.000Z'
const PIN_PATH = 'M14 35 L24.21 22.04 A13 13 0 1 0 3.79 22.04 Z'
const MARK_W = 498.546
const MARK_H = 620

let paths: { pin: Path2D; a: Path2D; b: Path2D } | null = null

export interface DrawnPin {
  width: number
  height: number
  data: Uint8Array
}

/** `monoFamily` is the page's JetBrains Mono font-family list (next/font), already loaded. */
export function drawPin(id: PinId, pixelRatio: number, monoFamily: string): DrawnPin {
  paths ??= { pin: new Path2D(PIN_PATH), a: new Path2D(MC_A), b: new Path2D(MC_B) }
  const P = PIN_COLOURS[id.theme]
  const [fill, mark] = P[id.status]
  const label = id.total > 1 ? id.total.toLocaleString('en-GB') : ''
  const font = `600 10px ${monoFamily}`

  const measure = document.createElement('canvas').getContext('2d')
  if (measure) measure.font = font
  const textW = label && measure ? Math.ceil(measure.measureText(label).width) : 0
  const bw = label ? Math.max(15, textW + 8) : 0
  const half = Math.ceil(Math.max(16, id.kind === 'c' ? 19.5 : 0, label ? 12 + bw / 2 + 1.5 : 0))
  const W = half * 2, H = 41, cx = W / 2, top = 6

  const canvas = document.createElement('canvas')
  canvas.width = Math.ceil(W * pixelRatio)
  canvas.height = Math.ceil(H * pixelRatio)
  const g = canvas.getContext('2d')
  if (!g) return { width: canvas.width, height: canvas.height, data: new Uint8Array(canvas.width * canvas.height * 4) }
  g.scale(pixelRatio, pixelRatio)
  g.lineJoin = 'round'

  const pinAt = (dx: number, dy: number, alpha: number) => {
    g.save()
    g.translate(cx - 14 + dx, top + dy - 0.5)
    g.globalAlpha = alpha
    g.fillStyle = fill
    g.strokeStyle = P.stroke
    g.lineWidth = 1.5
    g.stroke(paths!.pin)
    g.fill(paths!.pin)
    g.restore()
  }

  // A second, paler pin behind = several cities (or countries) merged into this one.
  if (id.kind === 'c') pinAt(4.5, -3, 0.42)
  g.save()
  g.shadowColor = 'rgba(0,0,0,.22)'
  g.shadowBlur = 2
  g.shadowOffsetY = 1
  pinAt(0, 0, 1)
  g.restore()
  pinAt(0, 0, 1)

  // The MC mark, centred in the pin's head.
  const mh = 14.5, s = mh / MARK_H, mw = MARK_W * s
  g.save()
  g.translate(cx - mw / 2, top + 13.5 - mh / 2)
  g.scale(s, s)
  g.fillStyle = mark
  g.fill(paths.a)
  g.fill(paths.b)
  g.restore()

  // Count badge, mono, top right of the head.
  if (label) {
    const bx = cx + 12 - bw / 2, by = 0.75, bh = 15
    g.beginPath()
    g.roundRect(bx, by, bw, bh, bh / 2)
    g.fillStyle = P.badgeBg
    g.strokeStyle = P.stroke
    g.lineWidth = 1.5
    g.stroke()
    g.fill()
    g.fillStyle = P.badgeFg
    g.font = font
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    g.fillText(label, bx + bw / 2, by + bh / 2 + 0.6)
  }

  const img = g.getImageData(0, 0, canvas.width, canvas.height)
  return { width: canvas.width, height: canvas.height, data: new Uint8Array(img.data.buffer) }
}
