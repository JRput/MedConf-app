// ATLAS-P2-T2: /api/directory answers sort=nearest exactly like sort=date (the distance sort runs on the device), and a
// signed-out request is still refused before anything is read.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const h = vi.hoisted(() => ({ getUser: vi.fn(), resolveDirectory: vi.fn(), resolveForYou: vi.fn() }))

vi.mock('next/headers', () => ({ cookies: async () => ({ getAll: () => [] }) }))
vi.mock('@supabase/ssr', () => ({
  createServerClient: () => ({ auth: { getUser: async () => h.getUser() } }),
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

beforeEach(() => {
  h.getUser.mockReset()
  h.resolveDirectory.mockReset()
  h.resolveForYou.mockReset()
  process.env.NEXT_PUBLIC_SUPABASE_URL = 'http://supabase.test'
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY = 'anon'
})

describe('GET /api/directory?sort=nearest', () => {
  it('signed out: 401, nothing read (unchanged)', async () => {
    h.getUser.mockResolvedValue({ data: { user: null }, error: null })
    const res = await GET(new Request('http://localhost/api/directory?sort=nearest'))
    expect(res.status).toBe(401)
    expect(res.headers.get('cache-control')).toBe('private, no-store')
    expect(h.resolveDirectory).not.toHaveBeenCalled()
  })

  it('signed in: the directory is read with the date sort, every other filter as sent', async () => {
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    h.resolveDirectory.mockResolvedValue({ page: { rows: [], total: 0, page: 2, pageSize: 30 }, facets: null, usedFixture: false })
    const res = await GET(new Request('http://localhost/api/directory?sort=nearest&specialty=cardiology&page=2'))
    expect(res.status).toBe(200)
    const filters = h.resolveDirectory.mock.calls[0][1]
    expect(filters).toEqual({ ...parseDirectoryUrl('specialty=cardiology&page=2'), sort: 'date' })
  })

  it('For you with sort=nearest also gets the date sort', async () => {
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    h.resolveForYou.mockResolvedValue({ page: { rows: [], total: 0, page: 1, pageSize: 30 }, facets: null, usedFixture: false, forYou: null })
    await GET(new Request('http://localhost/api/directory?view=foryou&sort=nearest'))
    expect(h.resolveForYou.mock.calls[0][2].sort).toBe('date')
  })
})
