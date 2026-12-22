// E5.1 (UX Brief E §5): a signed-out render of the public specialty and society pages holds event names,
// dates and places, and NO fee, CPD-points or deadline value, even when the database function over-returns
// locked columns. The pages are server components: call them, render the tree to static HTML and inspect it.

import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

const h = vi.hoisted(() => {
  const LEAKY = (id: number, over: Record<string, unknown> = {}) => ({
    id,
    conference_name: `Oncology Update ${id}`,
    start_date: '2027-03-01',
    end_date: '2027-03-03',
    city: 'Leeds',
    country: 'United Kingdom',
    event_format: 'in_person',
    event_type: 'conference',
    society: 'ESMO',
    // locked values a compromised function might add:
    price_gbp: 999,
    price_from: 777,
    price_currency: 'GBP',
    fee_label: 'Member fee £450',
    cpd_points: 12,
    cpd_accredited: true,
    abstract_deadline: '2026-12-15',
    next_early_bird_deadline: '2027-01-10',
    venue_name: 'Secret Venue Hall',
    organiser_url: 'https://organiser.example/event',
    ...over,
  })
  return {
    LEAKY,
    rows: [] as unknown[],
    mode: 'ok' as 'ok' | 'missing' | 'error',
    calls: [] as Array<[string, unknown]>,
    tables: [] as string[],
  }
})

vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NEXT_NOT_FOUND')
  },
  useRouter: () => ({ push() {} }),
}))
vi.mock('@/hooks/useAuth', () => ({ useAuth: () => ({ user: null, loading: false }) }))
vi.mock('@supabase/ssr', () => ({
  createServerClient: () => ({
    rpc: async (fn: string, args: unknown) => {
      h.calls.push([fn, args])
      if (h.mode === 'missing') return { data: null, error: { code: 'PGRST202', message: 'nf' } }
      if (h.mode === 'error') return { data: null, error: { code: '42501', message: 'denied' } }
      return { data: h.rows, error: null }
    },
    from(table: string) {
      h.tables.push(table)
      throw new Error('landing pages must not read tables')
    },
    auth: { getUser: async () => ({ data: { user: null }, error: null }) },
  }),
}))

import SpecialtyLandingPage, { generateMetadata as specialtyMetadata } from '@/app/specialties/[slug]/page'
import SocietyLandingPage, { generateMetadata as societyMetadata } from '@/app/societies/[code]/page'
import { LANDING_CTA_TEXT } from '@/lib/landing-copy'
import { SITE_NAME } from '@/lib/site'
import { expandSpecialtyFilter } from '@/lib/directory-query'

const spec = (slug: string) => ({ params: Promise.resolve({ slug }) })
const soc = (code: string) => ({ params: Promise.resolve({ code }) })

/** Visible text + attributes, with the one permitted CTA sentence removed. */
function lockedScan(html: string): string {
  return html.split(LANDING_CTA_TEXT).join(' ')
}

const FORBIDDEN: Array<[string, RegExp]> = [
  ['pound sign', /£/],
  ['euro sign', /€/],
  ['dollar amount', /\$\s?\d/],
  ['fee', /\bfees?\b/i],
  ['CPD points', /cpd[\s_-]*points?/i],
  ['points', /\bpoints?\b/i],
  ['deadline', /deadline/i],
  ['early bird', /early[\s_-]*bird/i],
  ['price', /price/i],
  ['locked value 999', /\b999\b/],
  ['locked value 777', /\b777\b/],
  ['locked value 450', /\b450\b/],
  ['deadline date', /2026-12-15|15 Dec 2026|2027-01-10|10 Jan 2027/],
  ['venue', /Secret Venue Hall/],
  ['organiser url', /organiser\.example/],
]

beforeEach(() => {
  h.rows = [h.LEAKY(1), h.LEAKY(2, { start_date: '2027-04-10', end_date: null, event_format: 'online', city: null }), h.LEAKY(3, { start_date: '2027-05-01', event_type: 'course', society: 'RCR' })]
  h.mode = 'ok'
  h.calls.length = 0
  h.tables.length = 0
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

describe('E5.1 specialty page (signed out)', () => {
  it('renders names, dates and places, and no fee / CPD points / deadline value', async () => {
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('oncology')))
    expect(html).toContain('Oncology conferences, courses and CPD events 2027')
    expect(html).toContain('Oncology Update 1')
    expect(html).toContain('1–3 Mar 2027')
    expect(html).toContain('Leeds, United Kingdom')
    expect(html).toContain('href="/conferences/1"')
    expect(html).toContain('March 2027')
    for (const [what, re] of FORBIDDEN) expect(lockedScan(html), what).not.toMatch(re)
  })

  it('carries the sign-up CTA with next = this page, and JSON-LD without offers', async () => {
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('oncology')))
    expect(html).toContain(LANDING_CTA_TEXT)
    expect(html).toContain('href="/auth/signup?next=%2Fspecialties%2Foncology"')
    const ld = /<script type="application\/ld\+json">([\s\S]*?)<\/script>/.exec(html)![1]
    const parsed = JSON.parse(ld)
    expect(parsed['@type']).toBe('ItemList')
    expect(parsed.itemListElement).toHaveLength(3)
    expect(ld).not.toMatch(/offer|price|cpd[\s_-]*points|deadline|fee|999|777/i)
    expect(parsed.itemListElement[2].item.endDate).toBe('2027-05-01') // an end before the start is dropped
  })

  it('reads only the landing_events function, with the directory expansion of the slug', async () => {
    await SpecialtyLandingPage(spec('oncology'))
    expect(h.tables).toEqual([])
    expect(h.calls.every(([fn]) => fn === 'landing_events')).toBe(true)
    expect(h.calls[0][1]).toEqual({ p_kind: 'specialty', p_key: 'oncology', p_specialty_raw: expandSpecialtyFilter(['oncology']) })
  })

  it('404s an unknown slug (and "other") without calling the database', async () => {
    await expect(SpecialtyLandingPage(spec('not-a-specialty'))).rejects.toThrow('NEXT_NOT_FOUND')
    await expect(SpecialtyLandingPage(spec('other'))).rejects.toThrow('NEXT_NOT_FOUND')
    expect(h.calls).toEqual([])
  })

  it('metadata: unique title, canonical, Open Graph; indexable with >= 3 events', async () => {
    const m = await specialtyMetadata(spec('oncology'))
    expect(m.title).toBe(`Oncology conferences, courses and CPD events 2027 — ${SITE_NAME}`)
    expect(m.alternates?.canonical).toMatch(/\/specialties\/oncology$/)
    expect(m.openGraph).toMatchObject({ title: 'Oncology conferences, courses and CPD events 2027' })
    expect(m.robots).toEqual({ index: true, follow: true })
    expect(String(m.description)).not.toMatch(/£|\b999\b|\b777\b|2026-12-15/)
  })

  it('fewer than 3 events -> noindex', async () => {
    h.rows = [h.LEAKY(1), h.LEAKY(2)]
    expect((await specialtyMetadata(spec('oncology'))).robots).toEqual({ index: false, follow: true })
  })

  it('function missing (PGRST202): empty state, noindex, no throw', async () => {
    h.mode = 'missing'
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('oncology')))
    expect(html).toContain('This list is unavailable right now — please try again shortly.')
    expect(html).not.toContain('There are no upcoming')
    expect(html).not.toContain('application/ld+json')
    expect((await specialtyMetadata(spec('oncology'))).robots).toEqual({ index: false, follow: true })
  })

  it('function missing on a society page: the neutral unavailable message, not the empty state', async () => {
    h.mode = 'missing'
    const html = renderToStaticMarkup(await SocietyLandingPage(soc('RCGP')))
    expect(html).toContain('This list is unavailable right now — please try again shortly.')
    expect(html).not.toContain('There are no upcoming')
  })

  it('a function that returned 0 rows keeps the true empty state', async () => {
    h.rows = []
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('oncology')))
    expect(html).toContain('There are no upcoming events in Oncology listed for the next 12 months')
    expect(html).not.toContain('unavailable right now')
  })

  it('multi-location rows show the location line; a flagged row shows the tag and is not in the JSON-LD', async () => {
    h.rows = [
      h.LEAKY(1, { city: null, schedule_type: 'sessions', location_count: 44, location_sample: ['Leeds', 'York', 'Hull'] }),
      h.LEAKY(2, { may_be_cancelled: true, cancel_notice: 'This event has been cancelled' }),
      h.LEAKY(3),
    ]
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('oncology')))
    expect(html).toContain('44 locations · e.g. Leeds, York, Hull +41 more')
    expect(html).not.toContain('Location to be confirmed')
    expect(html.match(/data-testid="may-be-cancelled"/g)).toHaveLength(1)
    expect(html).not.toContain('has been cancelled')
    const parsed = JSON.parse(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/.exec(html)![1])
    expect(parsed.itemListElement.map((i: { item: { url: string } }) => i.item.url.split('/').pop())).toEqual(['1', '3'])
  })

  it('a real error throws (ISR keeps the last good copy)', async () => {
    h.mode = 'error'
    await expect(SpecialtyLandingPage(spec('oncology'))).rejects.toThrow('landing_events failed')
  })
})

describe('E5.1 society page (signed out)', () => {
  it('shows the society full name, kind and country, the events, and no locked value', async () => {
    h.rows = h.rows.map((r) => ({ ...(r as object), society: 'ESMO' }))
    const html = renderToStaticMarkup(await SocietyLandingPage(soc('ESMO')))
    expect(html).toContain('ESMO conferences, courses and CPD events 2027')
    expect(html).toContain('European Society for Medical Oncology')
    expect(html).toContain('International society')
    expect(html).toContain('Oncology Update 3')
    expect(html).toContain('href="/auth/signup?next=%2Fsocieties%2FESMO"')
    for (const [what, re] of FORBIDDEN) expect(lockedScan(html), what).not.toMatch(re)
    expect(h.calls[0]).toEqual(['landing_events', { p_kind: 'society', p_key: 'ESMO' }])
  })

  it('accepts an encoded code and 404s unknown codes and the Community pseudo-society', async () => {
    const html = renderToStaticMarkup(await SocietyLandingPage(soc('Resus%20Council%20UK')))
    expect(html).toContain('Resuscitation Council UK')
    expect(html).toContain('href="/auth/signup?next=%2Fsocieties%2FResus%2520Council%2520UK"')
    await expect(SocietyLandingPage(soc('NOPE'))).rejects.toThrow('NEXT_NOT_FOUND')
    await expect(SocietyLandingPage(soc('Community'))).rejects.toThrow('NEXT_NOT_FOUND')
    const m = await societyMetadata(soc('Resus Council UK'))
    expect(m.alternates?.canonical).toMatch(/\/societies\/Resus%20Council%20UK$/)
  })

  it('empty state when the society has no upcoming events', async () => {
    h.rows = []
    const html = renderToStaticMarkup(await SocietyLandingPage(soc('RCGP')))
    expect(html).toContain('There are no upcoming RCGP events listed for the next 12 months')
    expect((await societyMetadata(soc('RCGP'))).robots).toEqual({ index: false, follow: true })
  })
})
