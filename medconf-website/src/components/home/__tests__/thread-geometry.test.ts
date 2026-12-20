import { describe, expect, it } from 'vitest'
import { buildThreadPath, drawnShare, pointFractions, stepsLit, THREAD_COMPLETE_AT } from '../thread-geometry'

describe('buildThreadPath', () => {
  it('is empty without points and a lone move with one', () => {
    expect(buildThreadPath([])).toBe('')
    expect(buildThreadPath([{ x: 9, y: 9 }])).toBe('M 9 9')
  })

  it('passes through every point (the path ends on each dot centre)', () => {
    const pts = [
      { x: 9, y: 9 },
      { x: 270, y: 9 },
      { x: 540, y: 9 },
      { x: 810, y: 9 },
    ]
    const d = buildThreadPath(pts)
    expect(d.startsWith('M 9 9')).toBe(true)
    expect(d.match(/C /g)).toHaveLength(3)
    for (const p of pts.slice(1)) expect(d).toContain(`, ${p.x} ${p.y}`)
  })

  it('uses vertical tangents when the dots stack (phone layout)', () => {
    const d = buildThreadPath(
      [
        { x: 9, y: 10 },
        { x: 9, y: 200 },
      ],
      8
    )
    // first control point sits to the side of the start, below it; no horizontal travel
    expect(d).toBe('M 9 10 C 17 95.5, 1 114.5, 9 200')
  })

  it('arrives and leaves a dot with the same slope (one smooth stroke)', () => {
    const pts = [
      { x: 0, y: 0 },
      { x: 100, y: 0 },
      { x: 200, y: 0 },
    ]
    const nums = buildThreadPath(pts, 10).match(/-?\d+(\.\d+)?/g)!.map(Number)
    // M x y | C c1x c1y c2x c2y x y | C c1x c1y c2x c2y x y
    const [, , , , c2x, c2y, bx, by, n1x, n1y] = nums.slice(0, 10)
    expect([bx - c2x, by - c2y]).toEqual([n1x - bx, n1y - by])
  })

  it('keeps the same slope on a vertical leg too', () => {
    const pts = [
      { x: 9, y: 0 },
      { x: 9, y: 100 },
      { x: 9, y: 200 },
    ]
    const nums = buildThreadPath(pts, 8).match(/-?\d+(\.\d+)?/g)!.map(Number)
    const [, , , , c2x, c2y, bx, by, n1x, n1y] = nums.slice(0, 10)
    expect([bx - c2x, by - c2y]).toEqual([n1x - bx, n1y - by])
  })
})

describe('pointFractions', () => {
  it('runs 0..1 by chord length', () => {
    expect(pointFractions([{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 400, y: 0 }])).toEqual([0, 0.25, 1])
  })
  it('handles empty, single and zero-length input', () => {
    expect(pointFractions([])).toEqual([])
    expect(pointFractions([{ x: 5, y: 5 }])).toEqual([0])
    expect(pointFractions([{ x: 1, y: 1 }, { x: 1, y: 1 }, { x: 1, y: 1 }])).toEqual([0, 0.5, 1])
  })
})

describe('drawnShare and stepsLit', () => {
  it('clamps and completes just before the end of the section', () => {
    expect(drawnShare(-1)).toBe(0)
    expect(drawnShare(Number.NaN)).toBe(0)
    expect(drawnShare(THREAD_COMPLETE_AT)).toBe(1)
    expect(drawnShare(1)).toBe(1)
    expect(drawnShare(THREAD_COMPLETE_AT / 2)).toBeCloseTo(0.5)
  })

  it('lights a dot only once the drawn line reaches it', () => {
    const fr = [0, 1 / 3, 2 / 3, 1]
    expect(stepsLit(fr, 0)).toEqual([false, false, false, false])
    expect(stepsLit(fr, 0.02)).toEqual([true, false, false, false])
    expect(stepsLit(fr, THREAD_COMPLETE_AT * 0.5)).toEqual([true, true, false, false])
    expect(stepsLit(fr, 1)).toEqual([true, true, true, true])
  })
})
