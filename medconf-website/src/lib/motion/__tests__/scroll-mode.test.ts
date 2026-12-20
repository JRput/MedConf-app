import { describe, it, expect } from 'vitest'
import { scrollModeFor, smoothScrollEnabled, SCROLL_LERP, LENIS_PREVENT_SELECTOR } from '../scroll-mode'

describe('scrollModeFor', () => {
  it('home is strong only while signed out', () => {
    expect(scrollModeFor('/', false)).toBe('strong')
    expect(scrollModeFor('/', true)).toBe('mild')
  })
  it('specialty and single-society pages are strong', () => {
    expect(scrollModeFor('/specialties/oncology', false)).toBe('strong')
    expect(scrollModeFor('/specialties/oncology/', true)).toBe('strong')
    expect(scrollModeFor('/societies/ESMO', false)).toBe('strong')
  })
  it('the bare lists are mild (they are sign-in gated)', () => {
    expect(scrollModeFor('/societies', false)).toBe('mild')
    expect(scrollModeFor('/specialties', false)).toBe('mild')
    expect(scrollModeFor('/specialties/', false)).toBe('mild')
  })
  it('legal pages are strong, ignoring trailing slash, query and hash', () => {
    for (const p of ['/privacy', '/terms', '/cookies', '/terms/', '/cookies?x=1', '/privacy#data']) {
      expect(scrollModeFor(p, true)).toBe('strong')
    }
  })
  it('everything else is mild', () => {
    for (const p of ['/conferences', '/conferences/548', '/dashboard', '/saved', '/cpd', '/calendar', '/settings', '/auth/login', '/admin/sources', '/design']) {
      expect(scrollModeFor(p, true)).toBe('mild')
    }
  })
  it('does not match look-alike prefixes', () => {
    expect(scrollModeFor('/privacy-settings', false)).toBe('mild')
    expect(scrollModeFor('/societiesx/a', false)).toBe('mild')
  })
})

describe('lerp values', () => {
  it('strong is floatier than mild', () => {
    expect(SCROLL_LERP.strong).toBeCloseTo(0.09)
    expect(SCROLL_LERP.mild).toBeCloseTo(0.2)
    expect(SCROLL_LERP.strong).toBeLessThan(SCROLL_LERP.mild)
  })
})

describe('smoothScrollEnabled', () => {
  it('is off for reduced motion and for touch devices', () => {
    expect(smoothScrollEnabled({ reducedMotion: false, coarsePointer: false })).toBe(true)
    expect(smoothScrollEnabled({ reducedMotion: true, coarsePointer: false })).toBe(false)
    expect(smoothScrollEnabled({ reducedMotion: false, coarsePointer: true })).toBe(false)
  })
})

describe('LENIS_PREVENT_SELECTOR', () => {
  it('covers the opt-out attribute and Radix surfaces', () => {
    expect(LENIS_PREVENT_SELECTOR).toContain('[data-lenis-prevent]')
    expect(LENIS_PREVENT_SELECTOR).toContain('[role="dialog"]')
    expect(LENIS_PREVENT_SELECTOR).toContain('[role="menu"]')
  })
})
