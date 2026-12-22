import { describe, expect, it } from 'vitest'
import { activeSectionId, presentSections } from '../section-spy'

const tops = (...t: number[]) => t.map((top, i) => ({ id: `s${i}`, top }))

describe('activeSectionId', () => {
  it('is the first section before any has passed the reading line', () => {
    expect(activeSectionId(tops(500, 900), 800, false)).toBe('s0')
  })
  it('is the last section whose top passed the line (35 % of the viewport)', () => {
    expect(activeSectionId(tops(-900, -200, 250, 700), 800, false)).toBe('s2')
  })
  it('is the last section at the end of the page', () => {
    expect(activeSectionId(tops(-900, -200, 600), 800, true)).toBe('s2')
  })
  it('decides by measured top, not array order (list given out of page order)', () => {
    // array order: overview, dates, fees; page order: dates (top -300), overview (top 100), fees (top 900)
    const list = [
      { id: 'overview', top: 100 },
      { id: 'dates', top: -300 },
      { id: 'fees', top: 900 },
    ]
    expect(activeSectionId(list, 800, false)).toBe('overview')
    // before any passes the line: the topmost, not the first in the array
    expect(activeSectionId([{ id: 'b', top: 700 }, { id: 'a', top: 500 }], 800, false)).toBe('a')
    // at the end: the bottom-most on the page
    expect(activeSectionId(list, 800, true)).toBe('fees')
  })
  it('is null with no sections', () => {
    expect(activeSectionId([], 800, false)).toBeNull()
  })
})

describe('presentSections', () => {
  it('drops sections that are not in the DOM', () => {
    const s = [{ id: 'a', label: 'A' }, { id: 'b', label: 'B' }]
    expect(presentSections(s, (id) => id === 'b')).toEqual([{ id: 'b', label: 'B' }])
  })
})
