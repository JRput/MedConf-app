import { describe, expect, it } from 'vitest'
import { fillSocieties } from '../home-teaser'

describe('fillSocieties (homepage society tiles)', () => {
  const list = [
    { society: 'RCGP', count: 145 },
    { society: 'SCCM', count: 90 },
    { society: 'ESMO', count: 67 },
    { society: 'RSM', count: 62 },
    { society: 'RCP', count: 44 },
    { society: 'EMPTY', count: 0 },
    { society: 'AACR', count: 32 },
  ]

  it('puts the featured societies with events first, then the rest by count', () => {
    const out = fillSocieties(list, { featured: ['RCP', 'ESMO', 'NOPE', 'EMPTY'], limit: 5 })
    expect(out.map((x) => x.society)).toEqual(['RCP', 'ESMO', 'RCGP', 'SCCM', 'RSM'])
  })

  it('never repeats a society or includes one with no events, and respects the limit', () => {
    const out = fillSocieties(list, { featured: ['RCGP', 'RCGP'], limit: 12 })
    expect(out.map((x) => x.society)).toEqual(['RCGP', 'SCCM', 'ESMO', 'RSM', 'RCP', 'AACR'])
    expect(fillSocieties(list, { limit: 2 })).toHaveLength(2)
  })
})
