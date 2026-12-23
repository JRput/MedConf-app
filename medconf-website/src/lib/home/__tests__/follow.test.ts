import { describe, expect, it } from 'vitest'
import { FEED_MAX, FEED_ROWS, FOLLOW_CHIPS, alertFor, chipCount, feedFor, initialFollowing } from '../follow'

describe('follow tile illustration', () => {
  it('starts with RCGP, Oncology and ESMO followed and shows three rows', () => {
    const f = initialFollowing()
    expect([...f].sort()).toEqual(['ESMO', 'Oncology', 'RCGP'])
    expect(feedFor(f).map((r) => r.key)).toEqual(['ESMO', 'RCGP', 'Oncology'])
  })

  it('never shows more than three rows, in list order', () => {
    const all = new Set(FOLLOW_CHIPS.map((c) => c.key))
    expect(feedFor(all)).toHaveLength(FEED_MAX)
  })

  it('a followed key always has a row', () => {
    for (const c of FOLLOW_CHIPS) expect(feedFor(new Set([c.key]))).toHaveLength(1)
  })

  it('invented rows never carry a society code or the old feed wording', () => {
    const societies = FOLLOW_CHIPS.filter((c) => c.kind === 'society').map((c) => c.label)
    for (const r of FEED_ROWS) {
      expect(societies).not.toContain(r.tag)
      expect(r.date).not.toMatch(/added|ago|today|yesterday/i)
    }
  })

  it('words the bell alert like the real daily alert', () => {
    const a = alertFor(initialFollowing())!
    expect(a.title).toBe('3 new events for you')
    expect(a.lines).toEqual(['From societies you follow: RCGP, ESMO', 'In your specialty: Oncology'])
    expect(alertFor(new Set(['Oncology']))!.title).toBe('1 new Oncology event')
    expect(alertFor(new Set(['Oncology']))!.lines).toEqual(['In your specialty: Oncology'])
    expect(alertFor(new Set(['BTS']))!.title).toBe('1 new event for you')
  })

  it('unfollowing everything removes the alert', () => {
    expect(feedFor(new Set())).toEqual([])
    expect(alertFor(new Set())).toBeNull()
  })

  it('chip counts are live and hide when missing', () => {
    const counts = { societies: { RCGP: 150 }, specialties: { oncology: 127 } }
    const by = (k: string) => FOLLOW_CHIPS.find((c) => c.key === k)!
    expect(chipCount(by('RCGP'), counts)).toBe(150)
    expect(chipCount(by('Oncology'), counts)).toBe(127)
    expect(chipCount(by('BTS'), counts)).toBeNull()
    expect(chipCount(by('Radiology'), counts)).toBeNull()
  })
})
