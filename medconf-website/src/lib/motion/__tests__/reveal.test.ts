import { describe, it, expect } from 'vitest'
import { staggerIndex, startsBelowFold, STAGGER_MAX, revealCleanupDelay, unreachableByScroll, REVEAL_DURATION_MS } from '../reveal'
import { formatNumber } from '../format'

describe('staggerIndex', () => {
  it('counts up then caps at the sixth step', () => {
    expect([0, 1, 5, 6, 40].map(staggerIndex)).toEqual([0, 1, 5, STAGGER_MAX - 1, STAGGER_MAX - 1])
  })
  it('is safe for bad input', () => {
    expect(staggerIndex(-3)).toBe(0)
    expect(staggerIndex(NaN)).toBe(0)
  })
})

describe('startsBelowFold', () => {
  it('only elements at or beyond the viewport bottom are hidden', () => {
    expect(startsBelowFold(0, 800)).toBe(false)
    expect(startsBelowFold(799, 800)).toBe(false)
    expect(startsBelowFold(-200, 800)).toBe(false)
    expect(startsBelowFold(800, 800)).toBe(true)
    expect(startsBelowFold(1500, 800)).toBe(true)
  })
})

describe('formatNumber', () => {
  it('uses en-GB grouping', () => {
    expect(formatNumber(1894)).toBe('1,894')
    expect(formatNumber(1234567)).toBe('1,234,567')
    expect(formatNumber(0.5, { style: 'percent' })).toBe('50%')
  })
})

describe('revealCleanupDelay', () => {
  it('outlasts the transition plus the longest stagger', () => {
    expect(revealCleanupDelay(1)).toBeGreaterThan(REVEAL_DURATION_MS)
    expect(revealCleanupDelay(20)).toBe(REVEAL_DURATION_MS + (STAGGER_MAX - 1) * 40 + 100)
    expect(revealCleanupDelay(0)).toBe(revealCleanupDelay(1))
  })
})

describe('unreachableByScroll', () => {
  it('is true only at the end of the page with the element still below the fold', () => {
    expect(unreachableByScroll(900, 800, 200, 1000)).toBe(true)
    expect(unreachableByScroll(900, 800, 0, 3000)).toBe(false) // can still scroll
    expect(unreachableByScroll(300, 800, 200, 1000)).toBe(false) // already in view
  })
})
