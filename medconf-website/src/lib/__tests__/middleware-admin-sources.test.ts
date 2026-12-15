// /admin/sources is gated exactly like /admin/moderation: everything under /admin goes through the
// same middleware branch (signed-in, profile completed, user_profiles.is_admin).
import { beforeEach, describe, expect, it, vi } from 'vitest'

const h = vi.hoisted(() => ({
  user: null as { id: string } | null,
  profile: { data: null as { profile_completed_at: string | null; is_admin?: boolean | null } | null, error: null as unknown },
}))

vi.mock('@supabase/ssr', () => ({
  createServerClient: () => ({
    auth: { getUser: async () => ({ data: { user: h.user }, error: null }) },
    from: () => ({ select: () => ({ eq: () => ({ maybeSingle: async () => h.profile }) }) }),
  }),
}))

import { NextRequest } from 'next/server'
import { middleware } from '../../middleware'

beforeEach(() => {
  process.env.NEXT_PUBLIC_SUPABASE_URL = 'https://example.supabase.co'
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY = 'anon'
  h.user = null
  h.profile = { data: null, error: null }
})

const req = (path: string) => new NextRequest(`http://localhost:3000${path}`)
const location = (res: Response) => res.headers.get('location')

describe.each(['/admin/sources', '/admin/moderation', '/admin/flags'])('middleware %s', (path) => {
  it('sends a signed-out visitor to login with next', async () => {
    const res = await middleware(req(path))
    expect(res.status).toBe(307)
    expect(new URL(location(res)!).pathname).toBe('/auth/login')
    expect(new URL(location(res)!).searchParams.get('next')).toBe(path)
  })

  it('sends a signed-in non-admin to the dashboard', async () => {
    h.user = { id: 'u1' }
    h.profile = { data: { profile_completed_at: '2026-01-01T00:00:00Z', is_admin: false }, error: null }
    const res = await middleware(req(path))
    expect(new URL(location(res)!).pathname).toBe('/dashboard')
  })

  it('treats a missing is_admin as not admin', async () => {
    h.user = { id: 'u1' }
    h.profile = { data: { profile_completed_at: '2026-01-01T00:00:00Z' }, error: null }
    const res = await middleware(req(path))
    expect(new URL(location(res)!).pathname).toBe('/dashboard')
  })

  it('sends an admin with an unfinished profile to onboarding', async () => {
    h.user = { id: 'u1' }
    h.profile = { data: { profile_completed_at: null, is_admin: true }, error: null }
    const res = await middleware(req(path))
    expect(new URL(location(res)!).pathname).toBe('/onboarding')
  })

  it('lets a completed admin through', async () => {
    h.user = { id: 'u1' }
    h.profile = { data: { profile_completed_at: '2026-01-01T00:00:00Z', is_admin: true }, error: null }
    const res = await middleware(req(path))
    expect(location(res)).toBeNull()
    expect(res.status).toBe(200)
  })
})
