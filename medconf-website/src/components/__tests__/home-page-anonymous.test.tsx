// K-HOME: the rebuilt public homepage (mockup E) keeps the anonymous guarantee. Even if home_preview over-returned
// locked fields on its rows, the page reduces them to plain strings on the server: no fee, CPD value, exact
// deadline, venue or booking link reaches the HTML. It makes no table reads and only the one RPC.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

const h = vi.hoisted(() => ({ calls: [] as string[], home: null as unknown }))

vi.mock('next/navigation', () => ({ useRouter: () => ({ push() {} }), usePathname: () => '/' }))
vi.mock('@/hooks/useAuth', () => ({ useAuth: () => ({ user: null, loading: false }) }))
vi.mock('@supabase/ssr', () => ({
  createServerClient: () => ({
    rpc: async (fn: string) => {
      h.calls.push(fn)
      return { data: h.home, error: null }
    },
    from() {
      throw new Error('no table reads')
    },
    auth: { getUser: async () => ({ data: { user: null }, error: null }) },
  }),
}))

import HomePage from '@/app/page'

const LOCKED = {
  price_gbp: 987.65,
  cpd_points: 23.5,
  abstract_deadline: '2027-01-09',
  venue_name: 'Secret Venue Hall',
  booking_url: 'https://tickets.example.org/book',
}

beforeEach(() => {
  h.calls.length = 0
  h.home = {
    counts: { events: 1859, societies: 148, specialties: 40, closing_soon: 12, this_month: 15, online_this_month: 3, active_sources: 160, non_clinical: 217 },
    closing_soon: [
      { id: 11, name: 'Liver Retreat', society: 'BASL', days_left: 0, ...LOCKED },
      { id: 12, name: 'Urology Course', society: 'EAU', days_left: 10, ...LOCKED },
    ],
    this_month: Array.from({ length: 9 }, (_, i) => ({
      id: 100 + i,
      name: `Month Event ${i}`,
      society: 'RCGP',
      start_date: '2026-12-28',
      end_date: null,
      ...LOCKED,
    })),
    specialties: [{ specialty: 'Oncology', count: 127 }, { specialty: 'Cardiology', count: 50 }],
    societies: [{ society: 'RCGP', count: 145 }, { society: 'ESMO', count: 67 }],
  }
})

describe('public homepage (mockup E) anonymous guarantee', () => {
  it('renders the new sections from one RPC and no table reads', async () => {
    const html = renderToStaticMarkup(await HomePage())
    expect(h.calls).toEqual(['home_preview'])
    for (const heading of ['How it', 'Also with a', 'Live', 'Closing', 'This month', 'Browse by', 'Your next congress is']) {
      expect(html).toContain(heading)
    }
    expect(html).toContain('closes today')
    expect(html).toContain('closes in 10 days')
    expect(html).toContain('id="specialties"')
  })

  it('never leaks fees, CPD values, exact deadlines, venues or booking links', async () => {
    const html = renderToStaticMarkup(await HomePage())
    expect(html).not.toContain('987')
    expect(html).not.toContain('23.5')
    expect(html).not.toContain('2027-01-09')
    expect(html).not.toMatch(/\d{4}-\d{2}-\d{2}/)
    expect(html).not.toContain('Secret Venue Hall')
    expect(html).not.toContain('tickets.example.org')
  })

  it('the "This month" teaser keeps its sign-in blur', async () => {
    const html = renderToStaticMarkup(await HomePage())
    expect(html).toContain('Month Event 0')
    expect(html).toMatch(/aria-hidden="true"[^>]*inert/)
  })
})
