import { describe, expect, it } from 'vitest'
import { FEED_MAX, FEED_ROWS, FOLLOW_CHIPS, alertFor, chipCount, feedFor, initialFollowing } from '../follow'

describe('follow tile illustration', () => {
  it('starts with RCGP, Oncology and ESMO followed and shows the two Oncology rows', () => {
    const f = initialFollowing()
    expect([...f].sort()).toEqual(['ESMO', 'Oncology', 'RCGP'])
    expect(feedFor(f).map((r) => r.title)).toEqual(['Breast cancer update day', 'Radiotherapy masterclass'])
  })

  it('rows never appear because a society chip is on', () => {
    const societies = FOLLOW_CHIPS.filter((c) => c.kind === 'society').map((c) => c.key)
    expect(feedFor(new Set(societies))).toEqual([])
    for (const r of FEED_ROWS) expect(societies).not.toContain(r.key)
    expect(feedFor(new Set(['Oncology', 'ESMO'])).map((r) => r.title)).toEqual(feedFor(new Set(['Oncology'])).map((r) => r.title))
  })

  it('never shows more than three rows, in list order', () => {
    const all = new Set(FOLLOW_CHIPS.map((c) => c.key))
    expect(feedFor(all)).toHaveLength(FEED_MAX)
  })

  it('a followed specialty always has a row', () => {
    for (const c of FOLLOW_CHIPS.filter((x) => x.kind === 'specialty')) expect(feedFor(new Set([c.key])).length).toBeGreaterThan(0)
  })

  it('invented rows never carry a society code or the old feed wording', () => {
    const societies = FOLLOW_CHIPS.filter((c) => c.kind === 'society').map((c) => c.label)
    for (const r of FEED_ROWS) {
      expect(societies).not.toContain(r.tag)
      expect(r.date).not.toMatch(/added|ago|today|yesterday/i)
    }
  })

  it('words the bell alert like the real daily alert, invented events only under a specialty', () => {
    const a = alertFor(initialFollowing())!
    expect(a.title).toBe('2 new Oncology events')
    expect(a.lines).toEqual(['Oncology: Breast cancer update day, Radiotherapy masterclass'])
    expect(alertFor(new Set(['Oncology', 'Paediatrics']))!.title).toBe('3 new events for you')
    expect(alertFor(new Set(['Paediatrics']))!.title).toBe('1 new Paediatrics event')
    for (const a2 of [a, alertFor(new Set(['Oncology', 'BTS', 'RCGP', 'ESMO']))!]) {
      for (const line of a2.lines) expect(line).not.toMatch(/societies|RCGP|ESMO|BTS/)
    }
  })

  it('a society chip never adds an event or a line; no new events means no alert', () => {
    expect(alertFor(new Set(['BTS']))).toBeNull()
    expect(alertFor(new Set(['Paediatrics', 'BTS']))).toEqual(alertFor(new Set(['Paediatrics'])))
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
