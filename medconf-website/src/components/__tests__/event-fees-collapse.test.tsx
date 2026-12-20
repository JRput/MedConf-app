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
    // the rows beyond the sixth sit in their own region, open in the server HTML (collapsed by the stylesheet only
    // when scripting is on) and not inert / aria-hidden before hydration, so no-JS readers can reach them
    const region = html.indexOf('fees-more')
    expect(region).toBeGreaterThan(html.indexOf('Ticket 6'))
    expect(region).toBeLessThan(html.indexOf('Ticket 7'))
    expect(html).not.toContain('inert')
    expect(html).not.toMatch(/aria-hidden="true"[^>]*><table/)
  })

  it('gives the continuation table its own (visually hidden) column headers', () => {
    const html = renderToStaticMarkup(<PricingTable tiers={many(12)} />)
    expect(html.match(/<th scope="col"/g)?.length).toBe(2) // Price + level in the continuation (the main table has its own)
    expect(html.indexOf('<th scope="col"')).toBeGreaterThan(html.indexOf('Ticket 6'))
  })

  it('sizes the price column to the longest amount instead of a fixed width', () => {
    const tiers = Array.from({ length: 10 }, (_, i) => ({ ...tier(i, `Ticket ${i + 1}`), price_gbp: 12500, currency: 'HKD' }) as PricingTier)
    const html = renderToStaticMarkup(<PricingTable tiers={tiers} />)
    expect(html).toContain('--pc:')
    expect(html).toContain('whitespace-nowrap')
    expect(html).not.toContain('w-[5.5rem]')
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
