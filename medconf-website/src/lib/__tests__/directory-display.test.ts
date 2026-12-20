import { describe, expect, it } from 'vitest'
import { isNewEvent, NEW_EVENT_DAYS } from '../directory-display'

const NOW = new Date('2026-12-20T12:00:00Z')
const daysAgo = (n: number) => new Date(NOW.getTime() - n * 86_400_000).toISOString()

describe('isNewEvent', () => {
  it('is new inside the 7-day window', () => {
    expect(NEW_EVENT_DAYS).toBe(7)
    expect(isNewEvent(daysAgo(0), NOW)).toBe(true)
    expect(isNewEvent(daysAgo(3), NOW)).toBe(true)
    expect(isNewEvent(daysAgo(7), NOW)).toBe(true)
  })
  it('is not new after the window', () => {
    expect(isNewEvent(daysAgo(7.01), NOW)).toBe(false)
    expect(isNewEvent(daysAgo(30), NOW)).toBe(false)
  })
  it('never claims new without usable evidence', () => {
    expect(isNewEvent(null, NOW)).toBe(false)
    expect(isNewEvent(undefined, NOW)).toBe(false)
    expect(isNewEvent('', NOW)).toBe(false)
    expect(isNewEvent('not a date', NOW)).toBe(false)
    expect(isNewEvent(daysAgo(-2), NOW)).toBe(false) // future timestamp
  })
  it('accepts a custom window', () => {
    expect(isNewEvent(daysAgo(10), NOW, 14)).toBe(true)
    expect(isNewEvent(daysAgo(10), NOW, 7)).toBe(false)
  })
})
