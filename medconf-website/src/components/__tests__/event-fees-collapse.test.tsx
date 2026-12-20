// Fee table (kinetic T5): more than 8 rows show the first 6 and a "Show all N prices" control; nothing is
// hidden from the markup, reordered or dropped, and a matching "Your grade" row beyond the first 6 is summarised.
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { PricingTable } from '@/components/conferences/PricingTable'
import type { PricingTier } from '@/lib/types'

const tier = (i: number, label: string, price = 100 + i): PricingTier =>
  ({ id: `t${i}`, conference_id: 1, tier_label: label, price_gbp: price, currency: 'GBP', is_early_bird: false, early_bird_deadline: null }) as unknown as PricingTier

const many = (n: number) => Array.from({ length: n }, (_, i) => tier(i, `Ticket ${i + 1}`))

describe('PricingTable collapse', () => {
  it('does nothing for 8 rows or fewer', () => {
    const html = renderToStaticMarkup(<PricingTable tiers={many(8)} />)
    expect(html).not.toContain('Show all')
    expect(html).not.toContain('table-fixed')
  })

  it('offers "Show all N prices" over 8 rows and keeps every row in order', () => {
    const html = renderToStaticMarkup(<PricingTable tiers={many(12)} />)
    expect(html).toContain('Show all 12 prices')
    expect(html).toContain('aria-expanded="false"')
    const labels = [...html.matchAll(/Ticket (\d+)/g)].map((m) => Number(m[1]))
    expect(labels).toEqual(Array.from({ length: 12 }, (_, i) => i + 1))
    // the rows beyond the sixth sit in the closed (inert) region
    expect(html.indexOf('inert')).toBeGreaterThan(html.indexOf('Ticket 6'))
    expect(html.indexOf('inert')).toBeLessThan(html.indexOf('Ticket 7'))
  })

  it('summarises a matching grade row that sits beyond the first six', () => {
    const tiers = [...many(9).slice(0, 8), tier(8, 'Registrar', 90)]
    const html = renderToStaticMarkup(<PricingTable tiers={tiers} grade="Registrar" />)
    expect(html).toContain('your-grade-summary')
    expect(html).toContain('Your grade:')
    expect(html).toContain('Registrar — <span')
  })

  it('has no summary when the matching row is within the first six', () => {
    const tiers = [tier(0, 'Registrar', 90), ...many(10).slice(1)]
    const html = renderToStaticMarkup(<PricingTable tiers={tiers} grade="Registrar" />)
    expect(html).not.toContain('your-grade-summary')
  })
})
