import { describe, expect, it } from 'vitest'
import { daysBetweenIso, deadlineTone } from '../home-teaser'

describe('deadlineTone', () => {
  it.each([
    [0, 'urgent'],
    [1, 'urgent'],
    [2, 'soon'],
    [7, 'soon'],
    [8, 'plain'],
    [14, 'plain'],
    [-1, 'plain'],
    [null, 'plain'],
    [undefined, 'plain'],
    [Number.NaN, 'plain'],
  ])('%s days -> %s', (days, tone) => {
    expect(deadlineTone(days as number | null | undefined)).toBe(tone)
  })
})

describe('daysBetweenIso', () => {
  it('counts whole UTC days', () => {
    expect(daysBetweenIso('2026-12-25', '2026-12-20')).toBe(5)
    expect(daysBetweenIso('2026-12-20', new Date(Date.UTC(2026, 11, 20, 23, 0)))).toBe(0)
    expect(daysBetweenIso('2026-12-19', '2026-12-20')).toBe(-1)
  })
  it('is null for missing or unreadable dates', () => {
    expect(daysBetweenIso(null, '2026-12-20')).toBeNull()
    expect(daysBetweenIso('soon', '2026-12-20')).toBeNull()
  })
})
