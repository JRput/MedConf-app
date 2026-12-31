// UX Brief E §5 / E5.2: the middleware never redirects the public landing pages (signed out or signed in
// with an unfinished profile), and still sends a signed-out visitor on /societies (the full list) to sign-in.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const h = vi.hoisted(() => ({
  user: null as { id: string } | null,
  profile: { data: null as { profile_completed_at: string | null } | null, error: null as unknown },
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

describe('middleware: public landing pages', () => {
  it.each(['/specialties/oncology', '/societies/RCGP', '/societies/Resus%20Council%20UK'])('lets a signed-out visitor see %s', async (path) => {
    const res = await middleware(req(path))
    expect(res.headers.get('location')).toBeNull()
    expect(res.status).toBe(200)
  })

  it.each(['/specialties/oncology', '/societies/RCGP'])('does not bounce a signed-in visitor with an unfinished profile from %s', async (path) => {
    h.user = { id: 'u1' }
    h.profile = { data: { profile_completed_at: null }, error: null }
    const res = await middleware(req(path))
    expect(res.headers.get('location')).toBeNull()
  })

  it.each(['/conferences', '/societies', '/conferences?utm_source=x&gclid=1', '/abstract-deadlines'])('shows a signed-out visitor the public browse page at %s', async (path) => {
    const res = await middleware(req(path))
    expect(res.headers.get('location')).toBeNull()
    expect(res.status).toBe(200)
  })

  it.each(['/conferences?q=stroke', '/conferences?specialty=oncology&utm_source=x', '/conferences?page=2', '/societies?fixture=1'])('still sends a signed-out visitor on %s to sign-in with next', async (path) => {
    const res = await middleware(req(path))
    expect(res.status).toBe(307)
    const loc = new URL(res.headers.get('location')!)
    expect(loc.pathname).toBe('/auth/login')
    expect(loc.searchParams.get('next')).toBe(path)
  })
})
