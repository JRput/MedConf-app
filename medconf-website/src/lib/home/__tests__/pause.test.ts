import { afterEach, describe, expect, it } from 'vitest'
import { homeMotion, marqueePaused } from '../pause'

afterEach(() => homeMotion.setPaused(false))

describe('page-wide motion pause', () => {
  it('notifies subscribers and counts each pause', () => {
    let calls = 0
    const off = homeMotion.subscribe(() => calls++)
    const e0 = homeMotion.epoch()
    homeMotion.setPaused(true)
    homeMotion.setPaused(true) // no change, no call
    expect(homeMotion.isPaused()).toBe(true)
    expect(homeMotion.epoch()).toBe(e0 + 1)
    homeMotion.setPaused(false)
    expect(calls).toBe(2)
    off()
    homeMotion.setPaused(true)
    expect(calls).toBe(2)
  })

  it('marquee: page pause pauses it; resuming gives back its own state', () => {
    expect(marqueePaused(false, false, null, 1)).toBe(false)
    expect(marqueePaused(false, true, null, 1)).toBe(true) // page paused
    expect(marqueePaused(true, false, null, 1)).toBe(true) // paused on its own stays paused after resume
  })

  it('marquee: its own play during a page pause plays it, only for that pause', () => {
    expect(marqueePaused(false, true, 4, 4)).toBe(false)
    expect(marqueePaused(false, true, 4, 5)).toBe(true) // a later page pause pauses it again
  })
})
