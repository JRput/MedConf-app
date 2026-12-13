// D3-T2: the event page (server component) shows the cancellation notice near the title while
// conferences.cancel_notice is set — signed in with the organiser link, anonymous (teaser) as a flag only with no
// link and no notice text. Same harness as event-detail-page.test.tsx: call the page, inspect the element tree.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const h = vi.hoisted(() => {
  const FULL: Record<string, unknown> = {
    id: 548, source_id: 3, source_url: 'https://organiser.example/secret-source', conference_name: 'Cardiology Update 2027',
    specialty: 'Cardiology', event_type: 'conference', start_date: '2027-03-01', end_date: '2027-03-03', start_time: null,
    venue_name: null, city: 'Leeds', region: 'Yorkshire', event_format: 'in_person', is_sold_out: false, cpd_accredited: false,
    cpd_points: null, abstract_open: false, abstract_deadline: null, abstract_deadline_note: null,
    organiser_url: 'https://organiser.example/event', booking_url: 'https://organiser.example/book', description: 'About it.',
    is_on_demand: false, on_demand_original_date: null, is_flagship: false, archived: false, created_at: '2026-01-01', updated_at: '2026-01-01',
  }
  return {
    FULL,
    notice: undefined as string | null | undefined,
    preview: null as Record<string, unknown> | null,
    user: null as unknown,
  }
})

vi.mock('next/headers', () => ({ cookies: async () => ({ getAll: () => [], set() {} }) }))
vi.mock('next/navigation', () => ({
  notFound: () => {
    throw new Error('NEXT_NOT_FOUND')
  },
}))
vi.mock('@supabase/ssr', () => ({
  createServerClient: () => ({
    rpc: async () =>
      h.preview ? { data: h.preview, error: null } : { data: null, error: { code: 'PGRST202', message: 'not found' } },
    auth: { getUser: async () => ({ data: { user: h.user }, error: null }) },
    from(table: string) {
      const conference = h.notice === undefined ? { ...h.FULL } : { ...h.FULL, cancel_notice: h.notice }
      const result = {
        data: table === 'conferences' ? conference : table === 'scraper_sources' ? { society: 'RCP' } : [],
        error: null,
      }
      const q: Record<string, unknown> = {}
      for (const m of ['select', 'eq', 'neq', 'gte', 'lte', 'lt', 'gt', 'is', 'not', 'or', 'ilike', 'overlaps', 'contains', 'order', 'in', 'limit', 'range']) q[m] = () => q
      q.single = async () => result
      q.then = (res: (v: unknown) => unknown) => Promise.resolve(result).then(res)
      return q
    },
  }),
}))

import ConferenceDetailPage from '@/app/conferences/[id]/page'

/** Element tree → JSON with every prop; element types become their display name. */
function walk(node: unknown): unknown {
  if (node === null || typeof node !== 'object') return typeof node === 'function' || typeof node === 'symbol' ? undefined : node
  if (Array.isArray(node)) return node.map(walk)
  const rec = node as Record<string, unknown>
  if ('$$typeof' in rec) {
    const t = rec.type as { displayName?: string; name?: string } | string
    return { type: typeof t === 'string' ? t : (t?.displayName ?? t?.name ?? 'Component'), props: walk(rec.props) }
  }
  return Object.fromEntries(Object.entries(rec).map(([k, v]) => [k, walk(v)]))
}
const render = async () => JSON.stringify(walk(await ConferenceDetailPage({ params: Promise.resolve({ id: '548' }) })))

describe('event page cancellation notice (signed in)', () => {
  beforeEach(() => {
    h.user = { id: 'u1' }
    h.preview = null
  })
  it('flagged → CancelNotice near the title, linked to the organiser page', async () => {
    h.notice = 'The 2027 meeting has been cancelled'
    const out = await render()
    expect(out).toContain('"type":"CancelNotice","props":{"href":"https://organiser.example/event"}')
  })
  it('no notice (null) or column absent (undefined) → no CancelNotice', async () => {
    for (const v of [null, undefined]) {
      h.notice = v
      expect(await render()).not.toContain('CancelNotice')
    }
  })
})

describe('event page cancellation notice (anonymous teaser)', () => {
  beforeEach(() => {
    h.user = null
    h.notice = undefined
  })
  const PREVIEW = {
    id: 548, conference_name: 'Cardiology Update 2027', specialty: 'Cardiology', event_type: 'conference', event_format: 'in_person',
    is_flagship: false, is_on_demand: false, start_date: '2027-03-01', end_date: '2027-03-03', city: 'Leeds', region: 'Yorkshire',
    society: 'RCP', description_excerpt: 'About it.',
  }
  it('preview flag true → the teaser carries may_be_cancelled and never the notice text or a link', async () => {
    h.preview = { ...PREVIEW, may_be_cancelled: true, cancel_notice: 'SECRET-NOTICE' }
    const out = await render()
    expect(out).toContain('"may_be_cancelled":true')
    expect(out).not.toContain('SECRET-NOTICE')
    expect(out).not.toContain('organiser.example')
  })
  it('older function without the key → flag false', async () => {
    h.preview = { ...PREVIEW }
    expect(await render()).toContain('"may_be_cancelled":false')
  })
})
