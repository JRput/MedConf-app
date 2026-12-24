// /atlas (ATLAS-P2-T1): signed in → the full Atlas, untouched; signed out → the teaser fed by atlas_preview() only, as
// props; a failed call → the calm unavailable state. Also the teaser card and totals as rendered HTML: places and
// counts, the way in, never an event, a status or a fee.
import * as React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

const h = vi.hoisted(() => ({ getUser: vi.fn(), rpc: vi.fn() }))

vi.mock('next/headers', () => ({ cookies: async () => ({ getAll: () => [] }) }))
// The data cache is Next's runtime; here the cached function runs every time (lib/atlas-preview-cache.ts has its own test).
vi.mock('next/cache', () => ({ unstable_cache: <T,>(fn: T) => fn }))
vi.mock('@supabase/ssr', () => ({
  createServerClient: () => ({ auth: { getUser: async () => h.getUser() }, rpc: h.rpc }),
}))
vi.mock('@/components/atlas/AtlasApp', () => ({ AtlasApp: function AtlasApp() { return null } }))
vi.mock('@/components/atlas/AtlasTeaser', () => ({ AtlasTeaser: function AtlasTeaser() { return null } }))

import AtlasPage, { metadata } from '@/app/atlas/page'
import { AtlasApp } from '@/components/atlas/AtlasApp'
import { AtlasTeaser } from '@/components/atlas/AtlasTeaser'
import { AtlasTeaserCard } from '@/components/atlas/AtlasTeaserCard'
import { AtlasTeaserTotals } from '@/components/atlas/AtlasTeaserParts'
import { parseAtlasPreview, teaserPlacements, teaserTotals, type AtlasPreview } from '@/lib/atlas/teaser'

const PREVIEW_RAW = {
  generated: '2026-12-23',
  places: [
    { city: 'London', country: 'United Kingdom', lat: 51.51, lon: -0.13, n: 297 },
    { city: 'Paris', country: 'France', lat: 48.86, lon: 2.35, n: 1 },
  ],
  placed: 1192,
  online: 595,
  unplaced: 92,
}

beforeEach(() => {
  h.getUser.mockReset()
  h.rpc.mockReset()
  process.env.NEXT_PUBLIC_SUPABASE_URL = 'http://supabase.test'
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY = 'anon'
})

const run = (params: Record<string, string> = {}) => AtlasPage({ searchParams: Promise.resolve(params) }) as Promise<React.ReactElement<Record<string, unknown>>>

describe('/atlas page', () => {
  it('signed in: the full Atlas with the shared-link query, and no database call from the page', async () => {
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    const el = await run({ city: 'London~United Kingdom', month: '2027-01' })
    expect(el.type).toBe(AtlasApp)
    expect(el.props.initialQuery).toBe('city=London%7EUnited+Kingdom&month=2027-01')
    expect(h.rpc).not.toHaveBeenCalled()
  })

  it('signed out: calls atlas_preview() only and hands the teaser places + counts as props', async () => {
    h.getUser.mockResolvedValue({ data: { user: null }, error: null })
    h.rpc.mockResolvedValue({ data: { ...PREVIEW_RAW, places: [{ ...PREVIEW_RAW.places[0], name: 'Secret Congress' }] }, error: null })
    const el = await run({ city: 'London~United Kingdom', at: '-0.1,51.5,6' })
    expect(h.rpc.mock.calls).toEqual([['atlas_preview']])
    expect(el.type).toBe(AtlasTeaser)
    const props = el.props as { preview: AtlasPreview; signInHref: string; signUpHref: string; initialCity: unknown; initialCamera: unknown }
    expect(props.preview).toEqual({ places: [{ city: 'London', country: 'United Kingdom', lat: 51.51, lon: -0.13, n: 297 }], placed: 1192, online: 595, unplaced: 92 })
    expect(JSON.stringify(props)).not.toContain('Secret Congress')
    expect(props.initialCity).toEqual({ city: 'London', country: 'United Kingdom' })
    expect(props.initialCamera).toEqual({ lng: -0.1, lat: 51.5, zoom: 6 })
    // header buttons come back to this same address
    const next = '/atlas?city=London%7EUnited+Kingdom&at=-0.1%2C51.5%2C6'
    expect(props.signInHref).toBe(`/auth/login?next=${encodeURIComponent(next)}`)
    expect(props.signUpHref).toBe(`/auth/signup?next=${encodeURIComponent(next)}`)
  })

  it('signed out with a failed call: the calm unavailable state with the way in, no teaser', async () => {
    h.getUser.mockResolvedValue({ data: { user: null }, error: null })
    h.rpc.mockResolvedValue({ data: null, error: { code: '42883', message: 'function does not exist' } })
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const el = await run()
    const html = renderToStaticMarkup(el)
    expect(html).toContain("The map isn&#x27;t available right now")
    expect(html).toContain('href="/auth/login?next=%2Fatlas"')
    expect(html).toContain('href="/auth/signup?next=%2Fatlas"')
    expect(warn).toHaveBeenCalledWith('[atlas] atlas_preview failed', '42883')
    warn.mockRestore()
  })

  it('is indexable with /atlas as the canonical address (a crawler only ever sees the teaser)', () => {
    expect(metadata.robots).toEqual({ index: true, follow: true })
    expect(metadata.alternates).toEqual({ canonical: '/atlas' })
  })
})

describe('teaser card and totals (rendered)', () => {
  const preview = parseAtlasPreview(PREVIEW_RAW)!
  const placements = teaserPlacements(preview)

  it('the card names the place and its count, and signs in back to that place', () => {
    const html = renderToStaticMarkup(
      <AtlasTeaserCard cityKey="p0" instant={false} placements={placements} handle={null} cardRef={{ current: null }} onClose={() => {}} onMeasured={() => {}} />
    )
    expect(html).toContain('London, United Kingdom')
    expect(html).toContain('297 upcoming events')
    expect(html).toContain('Sign in to see them')
    expect(html).toContain('Create a free account')
    const next = encodeURIComponent('/atlas?city=London%7EUnited+Kingdom')
    expect(html).toContain(`href="/auth/login?next=${next}"`)
    expect(html).toContain(`href="/auth/signup?next=${next}"`)
    expect(html).not.toMatch(/[Aa]bstract|closing|£|CPD/)
    // one event reads singular
    const one = renderToStaticMarkup(
      <AtlasTeaserCard cityKey="p1" instant={false} placements={placements} handle={null} cardRef={{ current: null }} onClose={() => {}} onMeasured={() => {}} />
    )
    expect(one).toContain('1 upcoming event<')
    expect(one).toContain('Sign in to see it')
  })

  it('the totals show both numbers (events · place listings = the pin sum), places and countries, "+595 online", the unplaced count as plain text and the note at every width, with no status legend', () => {
    const html = renderToStaticMarkup(<AtlasTeaserTotals totals={teaserTotals(preview)} />)
    expect(html).toContain('1,192 events</b> · 298 place listings')
    expect(html).toContain('2 places · 2 countries')
    expect(html).toContain('+595 online')
    expect(html).toContain('92 without a place yet')
    expect(html).toContain('Pin numbers count events per place. Courses running in several towns appear at each.')
    // the note is never hidden on phones (F-A8 M1)
    expect(html).not.toMatch(/max-sm:hidden[^>]*>Pin numbers/)
    expect(html).not.toMatch(/Abstracts open|closing soon|No abstract information|<a /)
  })
})
