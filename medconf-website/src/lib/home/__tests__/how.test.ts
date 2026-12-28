import { describe, expect, it } from 'vitest'
import { HOW_STEP_SAY, HOW_STOPS, fillsForStep, howMode, progressFromSentinel, segmentFills, stepFromProgress, stopBody } from '../how'

describe('How it works stops', () => {
  it('is FIND, TRACK, LOG, CONNECT with Connect (MediConnect) coming soon', () => {
    expect(HOW_STOPS.map((s) => s.title)).toEqual(['Find', 'Track', 'Log', 'Connect'])
    expect(HOW_STOPS.filter((s) => s.soon).map((s) => s.title)).toEqual(['Connect'])
    expect(HOW_STOPS[3].lead).toBe('MediConnect.')
    expect(HOW_STOPS[3].fine).toBe('Members only. No chat.')
    expect(HOW_STOPS.filter((s) => s.link).map((s) => s.link)).toEqual([{ href: '/mediconnect', label: 'See what’s coming' }])
    expect(HOW_STOPS[1].body).toContain('Google Calendar or Apple Calendar')
    expect(HOW_STOPS[2].body).toContain('CPD points and reflections')
    expect(HOW_STEP_SAY).toHaveLength(4)
    expect(HOW_STEP_SAY.join(' ')).not.toMatch(/example|Spring|calendar feed/i)
  })

  it('fills the live event count into the Find stop', () => {
    expect(stopBody(HOW_STOPS[0], 1857)).toBe('Search 1,857 events by specialty, place, date and price.')
  })

  it('picks the mode from the viewport and the motion setting', () => {
    expect(howMode({ desktop: true, reducedMotion: false })).toBe('sticky')
    expect(howMode({ desktop: true, reducedMotion: true })).toBe('panel')
    expect(howMode({ desktop: false, reducedMotion: false })).toBe('stacked')
    expect(howMode({ desktop: false, reducedMotion: true })).toBe('stacked')
  })
})

describe('sticky stage maths (one sentinel entry gives the whole state)', () => {
  // four 400 px sentinels; sentinel 0 starts at 1000 px in viewport coordinates
  it('before the track: nothing filled, stop 0 lit', () => {
    const p = progressFromSentinel(0, 1000, 400, 450)
    expect(p).toEqual([0, 0, 0, 0])
    expect(stepFromProgress(p)).toBe(0)
  })

  it('half way through the second segment', () => {
    // sentinel 1 observed at top 1400 - scroll 1150 = 250; line at 450
    const p = progressFromSentinel(1, 250, 400, 450)
    expect(p).toEqual([1, 0.5, 0, 0])
    expect(stepFromProgress(p)).toBe(1)
    expect(segmentFills(p)).toEqual([1, 0.5, 0])
  })

  it('any sentinel gives the same answer, and a jump past the end lights the last stop', () => {
    const fromK2 = progressFromSentinel(2, 650, 400, 450)
    const fromK0 = progressFromSentinel(0, -150, 400, 450)
    expect(fromK2).toEqual(fromK0)
    const end = progressFromSentinel(3, -2000, 400, 450)
    expect(end).toEqual([1, 1, 1, 1])
    expect(stepFromProgress(end)).toBe(3)
  })

  it('a zero-height rect never divides by zero', () => {
    expect(progressFromSentinel(0, 0, 0, 10).every((x) => Number.isFinite(x))).toBe(true)
  })

  it('panel mode fills the segments before the picked stop', () => {
    expect(fillsForStep(0)).toEqual([0, 0, 0])
    expect(fillsForStep(2)).toEqual([1, 1, 0])
    expect(fillsForStep(3)).toEqual([1, 1, 1])
  })
})
