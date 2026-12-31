// Ticket R-T4 (owner, 2026-12-14): public specialty/society pages list the next 10 to 20 events (one fifth: owner, 30 Dec 2026), then (only when the
// subject has more) five blurred PLACEHOLDER rows and a sign-in card with the owner's sentence; JSON-LD lists only
// the rows shown; the homepage "Browse by" tiles count exactly what those pages total.

import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

const h = vi.hoisted(() => {
  const row = (id: number, over: Record<string, unknown> = {}) => ({
    id,
    conference_name: `Oncology Update ${id}`,
    start_date: `2027-03-${String(Math.min(id, 28)).padStart(2, '0')}`,
    end_date: null,
    city: 'Leeds',
    country: 'United Kingdom',
    event_format: 'in_person',
    event_type: 'conference',
    society: 'ESMO',
    // locked values a compromised function might add:
    price_gbp: 999,
    cpd_points: 12,
    abstract_deadline: '2026-12-15',
    venue_name: 'Secret Venue Hall',
    ...over,
  })
  return {
    row,
    rows: [] as unknown[],
    home: null as unknown,
    calls: [] as Array<[string, unknown]>,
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
      if (fn === 'home_preview') return { data: h.home, error: null }
      return { data: h.rows, error: null }
    },
    from() {
      throw new Error('no table reads')
    },
    auth: { getUser: async () => ({ data: { user: null }, error: null }) },
  }),
}))

import SpecialtyLandingPage, { generateMetadata as specialtyMetadata } from '@/app/specialties/[slug]/page'
import SocietyLandingPage from '@/app/societies/[code]/page'
import HomePage from '@/app/page'
import { LANDING_CTA_TEXT, LANDING_PLACEHOLDERS, landingMoreText, landingShown } from '@/lib/landing-copy'
import { buildLandingModel, fetchLandingEvents, landingTileCounts, type LandingEvent } from '@/lib/landing'
import { expandSpecialtyFilter } from '@/lib/directory-query'
import { SPECIALTY_PARENTS, canonicalSpecialty } from '@/lib/taxonomy/specialties'
import { sumByParent } from '@/lib/home-teaser'
import type { RpcClient } from '@/lib/preview'
import { SOCIETIES } from '@/lib/taxonomy/societies'

const spec = (slug: string) => ({ params: Promise.resolve({ slug }) })
const soc = (code: string) => ({ params: Promise.resolve({ code }) })

/** The function: landingShown(total) rows, each carrying total_count. */
const page = (total: number, over: Record<string, unknown> = {}) =>
  Array.from({ length: Math.min(total, landingShown(total)) }, (_, i) => h.row(i + 1, { total_count: total, ...over }))

const ldOf = (html: string) => JSON.parse(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/.exec(html)![1])
const placeholderBlock = (html: string) => /<ul[^>]*data-testid="placeholder-rows"[^>]*>([\s\S]*?)<\/ul>/.exec(html)?.[1] ?? null
const textOf = (fragment: string) => fragment.replace(/<[^>]+>/g, '\n').split('\n').map((s) => s.trim()).filter(Boolean)

beforeEach(() => {
  h.rows = []
  h.home = null
  h.calls.length = 0
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

describe('the owner sentence', () => {
  it('reads exactly as the owner wrote it; N = total − 10; one hidden event is singular', () => {
    expect(landingMoreText(127, 'Oncology')).toBe(
      '127 more Oncology events in the next 12 months — create a free account to see them all, plus fees, CPD points and abstract deadlines.'
    )
    expect(landingMoreText(1, 'RCGP')).toBe(
      '1 more RCGP event in the next 12 months — create a free account to see them all, plus fees, CPD points and abstract deadlines.'
    )
    expect(landingMoreText(1234, 'ESMO')).toMatch(/^1,234 more ESMO events/)
  })

  it('page model: hidden = total − 10 only above 10; the meta description uses the total', () => {
    const ev = (id: number): LandingEvent => ({
      id, conference_name: `E${id}`, start_date: '2027-01-10', end_date: null, city: 'Leeds', country: 'United Kingdom',
      event_format: 'in_person', event_type: 'conference', society: 'RCP', schedule_type: null, location_count: null,
      location_sample: null, may_be_cancelled: false,
    })
    const base = { kind: 'specialty' as const, key: 'oncology', subject: 'Oncology', introSubject: 'in Oncology', describe: 'Oncology', today: '2026-12-14', siteUrl: 'https://x.test' }
    const ten = Array.from({ length: 10 }, (_, i) => ev(i + 1))
    expect(buildLandingModel({ ...base, events: ten, total: 10 })).toMatchObject({ hidden: 0, moreText: null, total: 10 })
    const m11 = buildLandingModel({ ...base, events: ten, total: 11 })
    expect(m11).toMatchObject({ hidden: 1, total: 11 })
    expect(m11.moreText).toMatch(/^1 more Oncology event in/)
    const big = buildLandingModel({ ...base, events: ten, total: 137 })
    expect(big.hidden).toBe(127)
    expect(big.description).toMatch(/^137 upcoming Oncology conferences, courses and CPD events in the next 12 months/)
    // The first 10 rows all start in 2027, but the unseen 127 can start any time in the window.
    expect(big.heading).toBe('Oncology conferences, courses and CPD events 2026–27')
    expect(JSON.parse(big.jsonLd!).numberOfItems).toBe(10)
  })
})

describe('how many a list shows (owner, 30 Dec 2026)', () => {
  it.each([[3, 10], [10, 10], [50, 10], [58, 12], [66, 13], [100, 20], [156, 20], [2000, 20]])('%i events -> %i rows at most', (total, n) => {
    expect(landingShown(total)).toBe(n)
  })
})

describe('the data path keeps at most one fifth, 10 to 20 rows', () => {
  it('total_count is read from the rows; never more than 20 rows kept', async () => {
    const client: RpcClient = { rpc: async () => ({ data: page(137), error: null }) }
    const r = await fetchLandingEvents(client, 'society', 'RCP')
    expect(r).toMatchObject({ status: 'ok', total: 137 })
    if (r.status === 'ok') expect(r.data).toHaveLength(20)
  })

  it('an over-returning (or pre-migration) function is cut to 10; with no total_count the total is the rows returned', async () => {
    const old: RpcClient = { rpc: async () => ({ data: Array.from({ length: 25 }, (_, i) => h.row(i + 1)), error: null }) }
    const r = await fetchLandingEvents(old, 'society', 'RCP')
    expect(r).toMatchObject({ status: 'ok', total: 25 })
    if (r.status === 'ok') expect(r.data.map((e) => e.id)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
  })
})

describe('specialty page with more than 10 events (signed out)', () => {
  it('20 real rows, 5 placeholder rows with no real data, the owner sentence, JSON-LD of the 20 shown', async () => {
    // A function that (wrongly) returned 25 rows: the page must still render 20.
    h.rows = Array.from({ length: 25 }, (_, i) => h.row(i + 1, { total_count: 137 }))
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('oncology')))
    for (let i = 1; i <= 20; i++) expect(html).toContain(`>Oncology Update ${i}<`)
    for (let i = 21; i <= 25; i++) expect(html).not.toContain(`Oncology Update ${i}<`)
    expect(html.match(/href="\/conferences\/\d+"/g)).toHaveLength(20)

    const block = placeholderBlock(html)
    expect(block).not.toBeNull()
    expect(textOf(block!)).toEqual(LANDING_PLACEHOLDERS.flatMap((p) => [p.name, p.meta]))
    expect(block).not.toMatch(/href=|Oncology Update|Leeds|2027|ESMO/)
    expect(block!.match(/<li/g)).toHaveLength(5)
  })

  it('carries the sentence, a sign-up/sign-in pair whose next is the directory filter, and no bottom CTA', async () => {
    h.rows = page(137)
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('oncology')))
    expect(html).toContain(landingMoreText(117, 'Oncology'))
    expect(html).toContain('href="/auth/signup?next=%2Fconferences%3Fspecialty%3Doncology"')
    expect(html).toContain('href="/auth/login?next=%2Fconferences%3Fspecialty%3Doncology"')
    expect(html).not.toContain(LANDING_CTA_TEXT)
    // the blur frame of the homepage teaser, hidden from assistive tech
    expect(html).toContain('[filter:blur(6px)]')
    expect(html).toMatch(/aria-hidden="true" inert=""[^>]*\[filter:blur\(6px\)\]/)
    // no per-month count of the first rows (it would read as the month total)
    expect(html).not.toMatch(/>20 events</)
    // nothing locked, apart from the owner's own sentence
    const scan = html.split(landingMoreText(117, 'Oncology')).join(' ')
    expect(scan).not.toMatch(/£|\b999\b|cpd[\s_-]*points|deadline|Secret Venue Hall|\bfees?\b/i)
    const ld = ldOf(html)
    expect(ld.numberOfItems).toBe(20)
    expect(ld.itemListElement).toHaveLength(20)
  })

  it('exactly 11 events: "1 more … event"', async () => {
    h.rows = page(11)
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('oncology')))
    expect(html).toContain(landingMoreText(1, 'Oncology'))
    expect(html).toContain('data-testid="placeholder-rows"')
  })

  it('the leadership-management CTA keeps the non-clinical switch in next (encoded)', async () => {
    h.rows = page(40)
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('leadership-management')))
    expect(html).toContain('href="/auth/signup?next=%2Fconferences%3Fspecialty%3Dleadership-management%26nonclinical%3D1"')
  })

  it('metadata uses the total', async () => {
    h.rows = page(137)
    const m = await specialtyMetadata(spec('oncology'))
    expect(String(m.description)).toMatch(/^137 upcoming Oncology/)
    expect(m.robots).toEqual({ index: true, follow: true })
  })
})

describe('10 or fewer events: no blurred rows, the usual CTA', () => {
  it.each([3, 10])('%i events', async (n) => {
    h.rows = page(n)
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('oncology')))
    expect(html).not.toContain('data-testid="placeholder-rows"')
    expect(html).not.toContain('data-testid="landing-teaser"')
    expect(html).not.toContain('[filter:blur(6px)]')
    expect(html).toContain(LANDING_CTA_TEXT)
    expect(html).toContain('href="/auth/signup?next=%2Fspecialties%2Foncology"')
    expect(ldOf(html).numberOfItems).toBe(n)
    expect(html).toContain(`>${n} events<`)
  })

  it('empty state unchanged', async () => {
    h.rows = []
    const html = renderToStaticMarkup(await SpecialtyLandingPage(spec('oncology')))
    expect(html).toContain('There are no upcoming events in Oncology listed for the next 12 months')
    expect(html).not.toContain('data-testid="landing-teaser"')
  })
})

describe('society page with more than 10 events', () => {
  it('"N more RCGP events …", next = the directory society filter, JSON-LD of 20', async () => {
    h.rows = page(137, { society: 'RCGP' })
    const html = renderToStaticMarkup(await SocietyLandingPage(soc('RCGP')))
    expect(html).toContain(landingMoreText(117, 'RCGP'))
    expect(html).toContain('href="/auth/signup?next=%2Fconferences%3Fsociety%3DRCGP"')
    expect(ldOf(html).numberOfItems).toBe(20)
    expect(textOf(placeholderBlock(html)!)).toEqual(LANDING_PLACEHOLDERS.flatMap((p) => [p.name, p.meta]))
  })

  it('a code with a space is encoded in next', async () => {
    h.rows = page(12, { society: 'Resus Council UK' })
    const html = renderToStaticMarkup(await SocietyLandingPage(soc('Resus Council UK')))
    expect(html).toContain('href="/auth/signup?next=%2Fconferences%3Fsociety%3DResus%2520Council%2520UK"')
    expect(html).toContain(landingMoreText(2, SOCIETIES['Resus Council UK'].short))
  })
})

describe('homepage tiles = public page totals', () => {
  /** A fixture of live window rows (what landing_events / home_preview.landing_* count). */
  const FIXTURE: Array<{ specialty: string; society: string }> = [
    ...Array.from({ length: 3 }, () => ({ specialty: 'Clinical Oncology', society: 'RCR' })),
    ...Array.from({ length: 9 }, () => ({ specialty: 'Oncology', society: 'ESMO' })),
    ...Array.from({ length: 4 }, () => ({ specialty: 'Cardiology', society: 'ESC' })),
    ...Array.from({ length: 2 }, () => ({ specialty: 'Acute Medicine', society: 'RCP' })),
    { specialty: 'oncology', society: 'ESMO' }, // casing drift: the directory maps it to Oncology, the SQL list does not
    { specialty: 'Totally Unknown Label', society: 'RCP' },
  ]
  const group = <K extends 'specialty' | 'society'>(k: K) => {
    const m = new Map<string, number>()
    for (const r of FIXTURE) m.set(r[k], (m.get(r[k]) ?? 0) + 1)
    return [...m.entries()].map(([v, count]) => ({ [k]: v, count })) as Array<Record<K, string> & { count: number }>
  }
  /** What the public specialty page totals: rows whose specialty is in the list it passes (specialty = ANY(list)). */
  const pageTotal = (slug: string) => FIXTURE.filter((r) => expandSpecialtyFilter([slug]).includes(r.specialty)).length

  it('landingTileCounts equals the page total for every parent', () => {
    const tiles = landingTileCounts(group('specialty'), SPECIALTY_PARENTS.map((p) => p.slug))
    for (const p of SPECIALTY_PARENTS) expect(tiles[p.slug], p.slug).toBe(pageTotal(p.slug))
    expect(tiles.oncology).toBe(12)
    expect(tiles.cardiology).toBe(4)
    // the old parent sum (case-insensitive) would have shown 13 on a page that lists 12
    expect(sumByParent(group('specialty'), (raw) => canonicalSpecialty(raw).parent).oncology).toBe(13)
  })

  it('the rendered homepage tiles show the landing counts (not the all-upcoming ones)', async () => {
    h.home = {
      counts: { events: 900, societies: 5, specialties: 6, closing_soon: 0, this_month: 0, online_this_month: 0, active_sources: 160, non_clinical: 0 },
      closing_soon: [],
      this_month: [],
      // the all-upcoming arrays (hero chips): deliberately different numbers
      specialties: [{ specialty: 'Oncology', count: 500 }, { specialty: 'Clinical Oncology', count: 50 }, { specialty: 'Cardiology', count: 300 }],
      societies: [{ society: 'ESMO', count: 400 }, { society: 'RCP', count: 200 }],
      landing_specialties: group('specialty'),
      landing_societies: group('society'),
    }
    const html = renderToStaticMarkup(await HomePage())
    const tile = (href: string) => {
      const m = new RegExp(`href="${href.replace(/[?]/g, '\\?')}"[^>]*>[\\s\\S]*?type-numeric[^>]*>(\\d+)<`).exec(html)
      return m ? Number(m[1]) : null
    }
    expect(tile('/specialties/oncology')).toBe(pageTotal('oncology'))
    expect(tile('/specialties/cardiology')).toBe(pageTotal('cardiology'))
    expect(tile('/societies/ESMO')).toBe(10)
    expect(tile('/societies/RCP')).toBe(3)
  })

  it('a database without the landing_* keys keeps the old tile counts', async () => {
    h.home = {
      counts: { events: 900, societies: 1, specialties: 1, closing_soon: 0, this_month: 0, online_this_month: 0 },
      closing_soon: [],
      this_month: [],
      specialties: [{ specialty: 'Oncology', count: 500 }],
      societies: [{ society: 'ESMO', count: 400 }],
    }
    const html = renderToStaticMarkup(await HomePage())
    expect(html).toMatch(/href="\/specialties\/oncology"[^>]*>[\s\S]*?type-numeric[^>]*>500</)
  })
})
