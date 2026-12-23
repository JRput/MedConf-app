// Phone sheet fling (pure; F-ATLAS finding 6). The release velocity is measured over the LAST ~100 ms of pointer
// samples, not averaged over the whole drag: a slow drag that ends in a flick dismisses, a fast drag that stops before
// letting go does not (emil-design-eng: "Calculate velocity", "A quick flick should be enough").

export interface DragSample {
  /** ms (performance.now) */
  t: number
  /** px (clientY) */
  y: number
}

export const FLING_WINDOW_MS = 100

/** Keep the samples a velocity reading can use: the newest, plus everything within the window before it (and one older anchor). */
export function pushSample(samples: DragSample[], s: DragSample, windowMs = FLING_WINDOW_MS): DragSample[] {
  const next = [...samples, s]
  let first = 0
  while (first < next.length - 2 && s.t - next[first + 1].t >= windowMs) first++
  return first ? next.slice(first) : next
}

/**
 * px per ms (positive = downwards) over the last `windowMs` before `now`. The pointer still at the end of the drag
 * (no movement in the window) reads 0.
 */
export function flingVelocity(samples: readonly DragSample[], now: number, windowMs = FLING_WINDOW_MS): number {
  if (samples.length < 2) return 0
  const last = samples[samples.length - 1]
  if (now - last.t >= windowMs) return 0
  // the oldest sample inside the window, or the anchor just before it (interpolated to the window's start)
  const from = now - windowMs
  let i = samples.length - 1
  while (i > 0 && samples[i - 1].t >= from) i--
  let a = samples[i]
  if (i > 0 && a.t > from) {
    const b = samples[i - 1]
    const k = (from - b.t) / Math.max(1e-6, a.t - b.t)
    a = { t: from, y: b.y + (a.y - b.y) * k }
  }
  if (a === last) return 0
  return (last.y - a.y) / Math.max(1, now - a.t)
}
