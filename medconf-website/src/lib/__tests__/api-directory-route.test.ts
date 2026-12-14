import { beforeEach, describe, expect, it, vi } from 'vitest'

const h = vi.hoisted(() => ({
  getUser: vi.fn(),
  resolveDirectory: vi.fn(),
  resolveForYou: vi.fn(),
  setAllCookies: [] as { name: string; value: string; options?: object }[],
}))

vi.mock('next/headers', () => ({ cookies: async () => ({ getAll: () => [] }) }))
vi.mock('@supabase/ssr', () => ({
  createServerClient: (_u: string, _k: string, opts: { cookies: { setAll: (c: unknown[]) => void } }) => ({
    auth: {
      getUser: async () => {
        // Simulate @supabase/ssr refreshing the session during getUser().
        if (h.setAllCookies.length) opts.cookies.setAll(h.setAllCookies)
        return h.getUser()
      },
    },
  }),
}))
vi.mock('@/lib/directory-source', async (orig) => ({
  ...(await orig<typeof import('@/lib/directory-source')>()),
  resolveDirectory: h.resolveDirectory,
}))

vi.mock('@/lib/for-you-query', async (orig) => ({
  ...(await orig<typeof import('@/lib/for-you-query')>()),
  resolveForYou: h.resolveForYou,
}))

import { GET } from '@/app/api/directory/route'
import { parseDirectoryUrl } from '@/lib/directory-url'

const req = () => new Request('http://localhost/api/directory?pageSize=5')

beforeEach(() => {
  h.getUser.mockReset()
  h.resolveDirectory.mockReset()
  h.resolveForYou.mockReset()
  h.setAllCookies.length = 0
  process.env.NEXT_PUBLIC_SUPABASE_URL = 'http://supabase.test'
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY = 'anon'
})

describe('GET /api/directory', () => {
  it('401s with no user and never reads the directory', async () => {
    h.getUser.mockResolvedValue({ data: { user: null }, error: null })
    const res = await GET(req())
    expect(res.status).toBe(401)
    expect(await res.json()).toEqual({ error: 'sign_in_required' })
    expect(res.headers.get('cache-control')).toBe('private, no-store')
    expect(h.resolveDirectory).not.toHaveBeenCalled()
  })

  it('200s for a signed-in user with a private, revalidating cache header', async () => {
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    h.resolveDirectory.mockResolvedValue({ page: { rows: [], total: 0, page: 1, pageSize: 5 }, facets: null, usedFixture: false })
    const res = await GET(req())
    expect(res.status).toBe(200)
    expect(res.headers.get('cache-control')).toBe('private, max-age=0, must-revalidate')
    expect(h.resolveDirectory).toHaveBeenCalledTimes(1)
  })

  it('writes refreshed session cookies onto both the 200 and the 401', async () => {
    h.setAllCookies.push({ name: 'sb-token', value: 'refreshed', options: { path: '/' } })
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    h.resolveDirectory.mockResolvedValue({ page: { rows: [], total: 0, page: 1, pageSize: 5 }, facets: null, usedFixture: false })
    const ok = await GET(req())
    expect(ok.cookies.get('sb-token')?.value).toBe('refreshed')

    h.getUser.mockResolvedValue({ data: { user: null }, error: null })
    const denied = await GET(req())
    expect(denied.status).toBe(401)
    expect(denied.cookies.get('sb-token')?.value).toBe('refreshed')
  })

  it('500s with private, no-store when the directory read throws', async () => {
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    h.resolveDirectory.mockRejectedValue(new Error('db down'))
    const res = await GET(req())
    expect(res.status).toBe(500)
    expect(res.headers.get('cache-control')).toBe('private, no-store')
  })

  // UX Brief E §1: All stays exactly the directory it was; For you is a separate, explicit path.
  it('without a view parameter (or any other value) answers the All directory exactly as before, never For you', async () => {
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    h.resolveDirectory.mockResolvedValue({ page: { rows: [], total: 0, page: 1, pageSize: 5 }, facets: null, usedFixture: false })
    for (const qs of ['pageSize=5&specialty=oncology&facets=1', 'pageSize=5&specialty=oncology&facets=1&view=all', 'pageSize=5&specialty=oncology&facets=1&view=nonsense']) {
      h.resolveDirectory.mockClear()
      const res = await GET(new Request(`http://localhost/api/directory?${qs}`))
      expect(res.status).toBe(200)
      expect(await res.json()).not.toHaveProperty('forYou')
      expect(h.resolveDirectory).toHaveBeenCalledTimes(1)
      expect(h.resolveDirectory.mock.calls[0][1]).toEqual(parseDirectoryUrl('pageSize=5&specialty=oncology'))
      // UX Brief E §2 adds only the user's grade (a pending profile read; this fake client has no profile → null).
      expect(h.resolveDirectory.mock.calls[0][2]).toEqual({ fixture: false, wantFacets: true, withHeadlines: true, grade: expect.any(Promise) })
      expect(await h.resolveDirectory.mock.calls[0][2].grade).toBeNull()
    }
    expect(h.resolveForYou).not.toHaveBeenCalled()
  })

  it('view=foryou answers the For you tab for the signed-in user with the same filters', async () => {
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    const forYou = { specialtyLabels: ['Oncology'], hasPrimarySpecialty: true, followCount: 0, searchCount: 0, homeLabel: null, homeFirst: null, homeIsUk: false, empty: false, truncated: false }
    h.resolveForYou.mockResolvedValue({ page: { rows: [], total: 0, page: 1, pageSize: 5 }, facets: null, usedFixture: false, forYou })
    const res = await GET(new Request('http://localhost/api/directory?pageSize=5&type=course&view=foryou'))
    expect(res.status).toBe(200)
    expect(res.headers.get('cache-control')).toBe('private, max-age=0, must-revalidate')
    expect((await res.json()).forYou).toEqual(forYou)
    expect(h.resolveDirectory).not.toHaveBeenCalled()
    expect(h.resolveForYou).toHaveBeenCalledWith(expect.anything(), 'u1', parseDirectoryUrl('pageSize=5&type=course'), { fixture: false, wantFacets: false, withHeadlines: true, grade: expect.any(Promise) })
  })

  it('view=foryou with no user 401s without reading anything', async () => {
    h.getUser.mockResolvedValue({ data: { user: null }, error: null })
    const res = await GET(new Request('http://localhost/api/directory?view=foryou'))
    expect(res.status).toBe(401)
    expect(h.resolveForYou).not.toHaveBeenCalled()
  })

  it('a For you failure is the opaque 500, never a raw error', async () => {
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    h.resolveForYou.mockRejectedValue(new Error('profile secret detail'))
    const res = await GET(new Request('http://localhost/api/directory?view=foryou'))
    expect(res.status).toBe(500)
    expect(JSON.stringify(await res.json())).not.toContain('secret')
  })
})
