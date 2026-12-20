// src/components/home/thread-geometry.ts
//
// Pure geometry behind "the thread" (ThreadSteps): one smooth line through the measured centres of the step dots,
// plus the share of the line's length at which each dot sits (so a dot fills exactly when the drawn line reaches it).
// Kept free of the DOM so it is unit-tested.

export interface Point {
  x: number
  y: number
}

/**
 * A line through every point with horizontal tangents on wide layouts and vertical tangents on a phone (one
 * column): each leg is a gentle S-curve, and the curve arrives at a dot with the same slope the next leg leaves
 * with, so the line reads as one stroke. `amp` is how far a leg bows away from the straight chord, in px.
 */
export function buildThreadPath(points: Point[], amp = 9): string {
  if (points.length === 0) return ''
  const r = (n: number) => Math.round(n * 100) / 100
  let d = `M ${r(points[0].x)} ${r(points[0].y)}`
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1]
    const b = points[i]
    const dx = b.x - a.x
    const dy = b.y - a.y
    if (Math.abs(dx) >= Math.abs(dy)) {
      d += ` C ${r(a.x + dx * 0.45)} ${r(a.y - amp)}, ${r(b.x - dx * 0.45)} ${r(b.y + amp)}, ${r(b.x)} ${r(b.y)}`
    } else {
      d += ` C ${r(a.x + amp)} ${r(a.y + dy * 0.45)}, ${r(b.x - amp)} ${r(b.y - dy * 0.45)}, ${r(b.x)} ${r(b.y)}`
    }
  }
  return d
}

/** Where each point sits along the line as a 0..1 share (by chord length). First is 0, last is 1. */
export function pointFractions(points: Point[]): number[] {
  if (points.length === 0) return []
  const cumulative = [0]
  for (let i = 1; i < points.length; i++) {
    cumulative.push(cumulative[i - 1] + Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y))
  }
  const total = cumulative[cumulative.length - 1]
  if (total === 0) return points.map((_, i) => (points.length === 1 ? 0 : i / (points.length - 1)))
  return cumulative.map((c) => c / total)
}

/** The line is complete a little before the section ends, so the last step lights while it is still on screen. */
export const THREAD_COMPLETE_AT = 0.92

/** Scroll progress (0..1 through the section) -> how much of the line is drawn (0..1). */
export function drawnShare(progress: number): number {
  if (!Number.isFinite(progress) || progress <= 0) return 0
  return Math.min(1, progress / THREAD_COMPLETE_AT)
}

/**
 * Which dots are filled. A dot fills when the drawn line reaches it; the first dot fills as soon as the section
 * starts to scroll (a hair of progress) so the thread visibly begins.
 */
export function stepsLit(fractions: number[], progress: number): boolean[] {
  const drawn = drawnShare(progress)
  return fractions.map((f, i) => (i === 0 ? progress > 0.01 : drawn >= f - 0.0001))
}
