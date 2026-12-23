// F-ATLAS findings 5 and 6: the idle spin's frame loop runs only while spinning; the phone sheet's fling velocity is
// read over the last ~100 ms of the drag.
import { describe, expect, it } from 'vitest'
import { spinPlan } from '@/lib/atlas/spin'
import { FLING_WINDOW_MS, flingVelocity, pushSample, type DragSample } from '@/lib/atlas/fling'

describe('idle spin plan', () => {
  it('blocked → no loop and no timer (an event restarts it)', () => {
    expect(spinPlan(true, 60_000, 5000)).toEqual({ run: false, wait: null })
  })
  it('only waiting for the pause after a touch → one timer for the rest of it, no frame loop', () => {
    expect(spinPlan(false, 1200, 5000)).toEqual({ run: false, wait: 3816 })
    expect(spinPlan(false, 5000, 5000)).toEqual({ run: false, wait: 16 })
  })
  it('free → run', () => {
    expect(spinPlan(false, 5001, 5000)).toEqual({ run: true })
  })
})

function drag(points: [number, number][]): DragSample[] {
  let s: DragSample[] = []
  for (const [t, y] of points) s = pushSample(s, { t, y })
  return s
}

describe('phone sheet fling velocity', () => {
  it('a slow drag that ends in a quick flick reads as a flick (whole-drag average would not)', () => {
    // 600 ms creeping down 30 px, then 40 px in the last 60 ms
    const pts: [number, number][] = []
    for (let t = 0; t <= 600; t += 20) pts.push([t, t / 20])
    pts.push([630, 50], [660, 70])
    const s = drag(pts)
    const v = flingVelocity(s, 660)
    expect(70 / 660).toBeLessThan(0.11) // the old whole-drag average
    expect(v).toBeGreaterThan(0.11)
  })

  it('a fast drag that stops before release does not fling', () => {
    const s = drag([[0, 0], [40, 120], [80, 240], [300, 241]])
    expect(Math.abs(flingVelocity(s, 300))).toBeLessThan(0.11)
    // held still, then released later still: 0
    expect(flingVelocity(s, 300 + FLING_WINDOW_MS + 10)).toBe(0)
  })

  it('upwards is negative; a single sample is 0', () => {
    expect(flingVelocity(drag([[0, 300], [30, 260], [60, 200]]), 60)).toBeLessThan(-0.11)
    expect(flingVelocity(drag([[0, 300]]), 10)).toBe(0)
  })

  it('keeps only the samples the window needs (plus one anchor)', () => {
    const pts: [number, number][] = []
    for (let t = 0; t <= 2000; t += 8) pts.push([t, t])
    const s = drag(pts)
    expect(s.length).toBeLessThanOrEqual(Math.ceil(FLING_WINDOW_MS / 8) + 2)
    expect(s[s.length - 1].t).toBe(2000)
    expect(s[0].t).toBeLessThanOrEqual(2000 - FLING_WINDOW_MS)
    expect(flingVelocity(s, 2000)).toBeCloseTo(1, 6)
  })
})
