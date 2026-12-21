import { describe, expect, it } from 'vitest'
import { FEED_MAX, FOLLOW_CHIPS, alertLine, feedFor, initialFollowing } from '../follow'

describe('follow tile example feed', () => {
  it('starts with RCGP, Oncology and ESMO followed and shows their three newest rows', () => {
    const f = initialFollowing()
    expect([...f].sort()).toEqual(['ESMO', 'Oncology', 'RCGP'])
    expect(feedFor(f).map((r) => r.code)).toEqual(['ESMO', 'RCGP', 'Oncology'])
    expect(alertLine(f)).toBe('5 new Oncology events this week')
  })

  it('never shows more than three rows, in feed order', () => {
    const all = new Set(FOLLOW_CHIPS.map((c) => c.key))
    expect(feedFor(all)).toHaveLength(FEED_MAX)
  })

  it('unfollowing everything empties the feed and changes the alert', () => {
    const none = new Set<string>()
    expect(feedFor(none)).toEqual([])
    expect(alertLine(none)).toBe('Alerts appear here for what you follow')
  })

  it('a followed key always has a feed row', () => {
    for (const c of FOLLOW_CHIPS) expect(feedFor(new Set([c.key]))).toHaveLength(1)
  })
})
