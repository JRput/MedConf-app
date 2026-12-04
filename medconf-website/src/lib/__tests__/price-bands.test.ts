import { describe, it, expect } from 'vitest'
import { PRICE_BANDS, bandFor } from '../price-bands'

const RATES = { GBP: 1, USD: 0.79, EUR: 0.85, SGD: 0.59 }

describe('bandFor', () => {
  it('SGD 156 is under-100 (92.04 GBP)', () => expect(bandFor(156, 'SGD', RATES)).toBe('under-100'))
  it('USD 450 is 300-500', () => expect(bandFor(450, 'USD', RATES)).toBe('300-500'))
  it('EUR 120 is 100-300', () => expect(bandFor(120, 'EUR', RATES)).toBe('100-300'))
  it('free in any currency, even without a rate', () => {
    expect(bandFor(0, 'GBP', RATES)).toBe('free')
    expect(bandFor(0, 'HKD', {})).toBe('free')
  })
  it('null/undefined price is unknown', () => {
    expect(bandFor(null, 'GBP', RATES)).toBe('unknown')
    expect(bandFor(undefined, 'GBP', RATES)).toBe('unknown')
  })
  it('missing rate or currency is unknown', () => {
    expect(bandFor(200, 'BRL', RATES)).toBe('unknown')
    expect(bandFor(200, null, RATES)).toBe('unknown')
  })
  it.each([
    [99.99, 'under-100'], [100, '100-300'], [299.99, '100-300'],
    [300, '300-500'], [499.99, '300-500'], [500, 'over-500'], [2500, 'over-500'],
  ])('GBP %s -> %s', (p, b) => expect(bandFor(p, 'GBP', RATES)).toBe(b))
  it('lists five ordered bands with labels', () => {
    expect(PRICE_BANDS.map((b) => b.label)).toEqual(['Free', 'Under £100', '£100–£300', '£300–£500', '£500+'])
  })
})
