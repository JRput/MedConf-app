import { describe, it, expect } from 'vitest'
import { isOnRequestTier, summarisePrices } from '../conference-helpers'
import { toDirectoryEvent } from '../directory'
import type { Conference, PricingTier } from '../types'

const WADE = [
  { tier_label: 'Course fee', price_gbp: 95, currency: 'GBP' },
  { tier_label: 'Full WADE series rate, on request', price_gbp: 85, currency: 'GBP' },
]

describe('OB3: on-request tiers never count toward a from price', () => {
  it('detects the label case-insensitively', () => {
    expect(isOnRequestTier({ tier_label: 'Full WADE series rate, on request' })).toBe(true)
    expect(isOnRequestTier({ tier_label: 'Rate ON REQUEST' })).toBe(true)
    expect(isOnRequestTier({ tier_label: 'Course fee' })).toBe(false)
    expect(isOnRequestTier({ tier_label: null })).toBe(false)
  })
  it('summarisePrices ignores them', () => {
    expect(summarisePrices(WADE)).toMatchObject({ min: 95, max: 95, currency: 'GBP' })
  })
  it('summarisePrices with only on-request tiers has no price', () => {
    expect(summarisePrices([WADE[1]])).toMatchObject({ min: null, max: null })
  })
  it('toDirectoryEvent priceMin is the course fee', () => {
    const e = toDirectoryEvent({ id: 1, conference_name: 'x' } as unknown as Conference, { tiers: WADE as unknown as PricingTier[] })
    expect(e.priceMin).toBe(95)
    expect(e.priceMax).toBe(95)
  })
})
