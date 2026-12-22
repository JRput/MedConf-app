import { describe, expect, it } from 'vitest'
import { HERO_FRESHNESS, HOME_HEADLINE, headlineText, heroStatusChips, heroSubline, parseHeadline, wordCount } from '../hero'

describe('homepage hero copy', () => {
  it('keeps the owner headline with "one click" as the only accent', () => {
    expect(headlineText()).toBe('Every medical conference, just one click away.')
    const parts = parseHeadline(HOME_HEADLINE)
    expect(parts.filter((p) => p.accent).map((p) => p.text)).toEqual(['one click'])
  })

  it('a headline without brackets is one plain run', () => {
    expect(parseHeadline('Plain words.')).toEqual([{ text: 'Plain words.', accent: false }])
  })

  it('builds the subline from real counts, in 20 words or fewer', () => {
    const sub = heroSubline(1857, 148)
    expect(sub).toContain('1,857 conferences, courses and CPD events from 148 societies.')
    expect(wordCount(sub)).toBeLessThanOrEqual(20)
    expect(wordCount(heroSubline(123456, 1234))).toBeLessThanOrEqual(20)
  })

  it('status chips use the counts and a truthful freshness line (no clock the page does not have)', () => {
    expect(heroStatusChips(1859, 148)).toEqual({ live: 'Live · 1,859 events', fresh: HERO_FRESHNESS, societies: '148 societies' })
    expect(HERO_FRESHNESS).not.toMatch(/\d/)
  })

  it('uses no em or en dashes', () => {
    expect(`${headlineText()} ${heroSubline(1, 2)} ${HERO_FRESHNESS}`).not.toMatch(/[—–]/)
  })
})
