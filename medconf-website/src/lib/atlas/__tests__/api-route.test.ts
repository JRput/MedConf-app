import { beforeEach, describe, expect, it, vi } from 'vitest'
import { GENERATED, ev, raw } from './fixture'

const h = vi.hoisted(() => ({
  getUser: vi.fn(),
  rpc: vi.fn(),
  setAllCookies: [] as { name: string; value: string; options?: object }[],
}))

vi.mock('next/headers', () => ({ cookies: async () => ({ getAll: () => [] }) }))
vi.mock('@supabase/ssr', () => ({
  createServerClient: (_u: string, _k: string, opts: { cookies: { setAll: (c: unknown[]) => void } }) => ({
    auth: {
      getUser: async () => {
        if (h.setAllCookies.length) opts.cookies.setAll(h.setAllCookies)
        return h.getUser()
      },
    },
    rpc: h.rpc,
  }),
}))

import { GET } from '@/app/api/atlas/route'

beforeEach(() => {
  h.getUser.mockReset()
  h.rpc.mockReset()
  h.setAllCookies.length = 0
  process.env.NEXT_PUBLIC_SUPABASE_URL = 'http://supabase.test'
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY = 'anon'
})

describe('GET /api/atlas', () => {
  it('401s a signed-out request with private, no-store and never asks the database', async () => {
    h.getUser.mockResolvedValue({ data: { user: null }, error: null })
    const res = await GET()
    expect(res.status).toBe(401)
    expect(await res.json()).toEqual({ error: 'sign_in_required' })
    expect(res.headers.get('cache-control')).toBe('private, no-store')
    expect(h.rpc).not.toHaveBeenCalled()
  })

  it('returns the compact payload to a signed-in user, privately cached for five minutes', async () => {
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    h.rpc.mockResolvedValue({ data: raw([ev({ name: 'BCS Annual Conference' })]), error: null })
    const res = await GET()
    expect(res.status).toBe(200)
    expect(h.rpc).toHaveBeenCalledWith('atlas_data')
    expect(res.headers.get('cache-control')).toBe('private, max-age=300')
    expect(res.headers.get('vary')).toBe('Cookie')
    const body = await res.json()
    expect(body).toMatchObject({ v: 1, g: GENERATED })
    expect(body.ev.n).toEqual(['BCS Annual Conference'])
    expect(JSON.stringify(body)).not.toContain('organiser.example')
  })

  it('500s with no-store when the database call fails, and keeps refreshed session cookies', async () => {
    h.setAllCookies.push({ name: 'sb-token', value: 'refreshed', options: { path: '/' } })
    h.getUser.mockResolvedValue({ data: { user: { id: 'u1' } }, error: null })
    h.rpc.mockResolvedValue({ data: null, error: { message: 'permission denied' } })
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const res = await GET()
    expect(res.status).toBe(500)
    expect(await res.json()).toEqual({ error: 'atlas_unavailable' })
    expect(res.headers.get('cache-control')).toBe('private, no-store')
    expect(res.cookies.get('sb-token')?.value).toBe('refreshed')
    warn.mockRestore()
  })
})
