// UX Brief E §5: E5.3 sitemap, E5.5 homepage tiles (signed out vs signed in), robots, and the event
// teaser's specialty / society links to the public pages.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

const h = vi.hoisted(() => ({
  user: null as { id: string } | null,
  landingMode: 'ok' as 'ok' | 'missing',
  /** keys (slug or society code) that have >= 3 upcoming events */
  big: new Set<string>(['oncology', 'ESMO', 'Resus Council UK']),
  landingCalls: 0,
}))

vi.mock('next/navigation', () => ({ useRouter: () => ({ push() {} }), notFound: () => { throw new Error('NEXT_NOT_FOUND') } }))
vi.mock('@/components/auth/GateProvider', () => ({
  useGate: () => ({ user: h.user, loading: false, openGate: () => {} }),
}))
vi.mock('@supabase/ssr', () => ({
  createServerClient: () => ({
    rpc: (fn: string, args: { p_key?: string }) => {
      const result = (data: unknown, error: unknown = null) => Promise.resolve({ data, error })
      if (fn === 'sitemap_events') {
        const p = result([{ id: 42, updated_at: null }])
        return Object.assign(p, { range: () => result([{ id: 42, updated_at: null }]) })
      }
      if (fn === 'landing_events') {
        h.landingCalls++
        if (h.landingMode === 'missing') return result(null, { code: 'PGRST202', message: 'nf' })
        const n = h.big.has(args.p_key ?? '') ? 3 : 2
        const rows = Array.from({ length: n }, (_, i) => ({ id: i + 1, conference_name: `E${i}`, start_date: '2027-03-01' }))
        return Object.assign(result(rows), { range: () => result(rows) })
      }
      return result({})
    },
    from() {
      throw new Error('no table reads expected')
    },
  }),
}))

import sitemap from '@/app/sitemap'
import robots from '@/app/robots'
import { BrowseTiles } from '@/components/home/BrowseTiles'
import { EventTeaser } from '@/components/event/EventTeaser'
import { browseTileHref } from '@/lib/home-teaser'
import { allLandingPages } from '@/lib/landing'
import type { PublicEventFields } from '@/lib/event-public'

beforeEach(() => {
  h.user = null
  h.landingMode = 'ok'
  h.landingCalls = 0
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  vi.spyOn(console, 'error').mockImplementation(() => {})
})
afterEach(() => vi.restoreAllMocks())

describe('E5.3 sitemap', () => {
  it('lists the specialty and society pages with >= 3 upcoming events, and not the others', async () => {
    const urls = (await sitemap()).map((e) => e.url)
    expect(urls.some((u) => u.endsWith('/conferences/42'))).toBe(true)
    expect(urls.some((u) => u.endsWith('/specialties/oncology'))).toBe(true)
    expect(urls.some((u) => u.endsWith('/societies/ESMO'))).toBe(true)
    expect(urls.some((u) => u.endsWith('/societies/Resus%20Council%20UK'))).toBe(true)
    expect(urls.some((u) => u.endsWith('/specialties/cardiology'))).toBe(false)
    expect(urls.some((u) => u.endsWith('/societies/RCGP'))).toBe(false)
    for (const p of ['/conferences', '/societies', '/abstract-deadlines']) expect(urls.filter((u) => u.endsWith(p))).toHaveLength(1) // public browse pages
    expect(h.landingCalls).toBe(allLandingPages().length) // bounded by the taxonomy, one call per page
  })

  it('lists no landing pages (and still works) while the function is missing', async () => {
    h.landingMode = 'missing'
    const urls = (await sitemap()).map((e) => e.url)
    expect(urls.some((u) => u.includes('/specialties/') || /\/societies\/./.test(u))).toBe(false)
    expect(urls.some((u) => u.endsWith('/conferences/42'))).toBe(true)
    expect(h.landingCalls).toBeLessThanOrEqual(8) // stops after the first 'missing' per worker
  })
})

describe('robots', () => {
  it('does not disallow the public landing pages', () => {
    const rules = robots().rules
    const first = Array.isArray(rules) ? rules[0] : rules
    const disallow = ([] as string[]).concat(first.disallow ?? [])
    for (const path of ['/specialties/oncology', '/societies/ESMO']) {
      expect(disallow.some((d) => path === d || path.startsWith(d.endsWith('/') ? d : `${d}/`))).toBe(false)
    }
  })
})

describe('E5.5 homepage tiles', () => {
  const tiles = [
    { label: 'Oncology', href: '/conferences?specialty=oncology', publicHref: '/specialties/oncology', count: 10 },
    { label: 'ESMO', href: '/conferences?society=ESMO', publicHref: '/societies/ESMO', count: 5 },
    { label: 'No page', href: '/conferences?society=XYZ', publicHref: null, count: 1 },
  ]

  it('browseTileHref: public page signed out, directory signed in, directory when there is no page', () => {
    expect(browseTileHref(tiles[0], false)).toBe('/specialties/oncology')
    expect(browseTileHref(tiles[0], true)).toBe('/conferences?specialty=oncology')
    expect(browseTileHref(tiles[2], false)).toBe('/conferences?society=XYZ')
  })

  it('signed out: the tiles render links to the public pages', () => {
    const html = renderToStaticMarkup(<BrowseTiles tiles={tiles} />)
    expect(html).toContain('href="/specialties/oncology"')
    expect(html).toContain('href="/societies/ESMO"')
    expect(html).not.toContain('href="/conferences?specialty=oncology"')
    expect(html).toContain('href="/conferences?society=XYZ"') // no public page: gated directory link as before
  })

  it('signed in: the tiles keep going to the filtered directory', () => {
    h.user = { id: 'u1' }
    const html = renderToStaticMarkup(<BrowseTiles tiles={tiles} />)
    expect(html).toContain('href="/conferences?specialty=oncology"')
    expect(html).toContain('href="/conferences?society=ESMO"')
    expect(html).not.toContain('href="/specialties/oncology"')
  })
})

describe('event teaser links to the public pages', () => {
  const pub: PublicEventFields = {
    id: 548,
    conference_name: 'ESMO Congress 2027',
    specialty: 'Clinical Oncology',
    event_type: 'conference',
    event_format: 'in_person',
    is_flagship: false,
    is_on_demand: false,
    start_date: '2027-10-01',
    end_date: '2027-10-05',
    city: 'Berlin',
    region: null,
    society: 'ESMO',
    schedule_type: null,
    location_count: null,
    location_sample: null,
    description_excerpt: null,
  }

  it('the specialty and society chips link to /specialties/<parent> and /societies/<code>', () => {
    const html = renderToStaticMarkup(<EventTeaser event={pub} />)
    expect(html).toContain('href="/specialties/oncology"')
    expect(html).toContain('href="/societies/ESMO"')
  })

  it('no link when there is no page (unknown specialty, Community submissions)', () => {
    const html = renderToStaticMarkup(<EventTeaser event={{ ...pub, specialty: 'Something Unmapped', society: 'Community' }} />)
    expect(html).not.toContain('href="/specialties/')
    expect(html).not.toContain('href="/societies/')
  })
})
