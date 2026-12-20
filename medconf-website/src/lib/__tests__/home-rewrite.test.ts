// KINETIC_PLAN §9 / ticket T3-B: signed-in "/" with a finished profile is served the dashboard (a rewrite at the same
// URL); signed-out and unfinished-profile visitors keep the public homepage. Cookies set during the request survive.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const h = vi.hoisted(() => ({
  user: null as { id: string } | null,
  profile: { data: null as { profile_completed_at: string | null } | null, error: null as unknown },
  refreshCookie: false,
}))

vi.mock('@supabase/ssr', () => ({
  createServerClient: (_u: string, _k: string, opts: { cookies: { setAll: (c: Array<{ name: string; value: string; options?: object }>) => void } }) => ({
    auth: {
      getUser: async () => {
        // A refreshed session: the real client calls setAll while resolving the user.
        if (h.refreshCookie) opts.cookies.setAll([{ name: 'sb-access-token', value: 'refreshed', options: { path: '/' } }])
        return { data: { user: h.user }, error: null }
      },
    },
    from: () => ({ select: () => ({ eq: () => ({ maybeSingle: async () => h.profile }) }) }),
  }),
}))

import { NextRequest, NextResponse } from 'next/server'
import { middleware } from '../../middleware'
import { PERSONAL_HOME_PATH, rewriteHomeToDashboard, shouldRewriteHomeToDashboard } from '../auth/home-rewrite'

beforeEach(() => {
  process.env.NEXT_PUBLIC_SUPABASE_URL = 'https://example.supabase.co'
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY = 'anon'
  h.user = null
  h.profile = { data: null, error: null }
  h.refreshCookie = false
})

const req = (path: string) => new NextRequest(`http://localhost:3000${path}`)
const rewriteTarget = (res: Response) => res.headers.get('x-middleware-rewrite')

describe('shouldRewriteHomeToDashboard', () => {
  const base = { pathname: '/', signedIn: true, profileCompletedAt: '2026-12-01T10:00:00Z' }
  it('is true only for "/" + signed in + finished profile', () => {
    expect(shouldRewriteHomeToDashboard(base)).toBe(true)
  })
  it.each([
    ['signed out', { ...base, signedIn: false }],
    ['profile not finished (null)', { ...base, profileCompletedAt: null }],
    ['profile row missing', { ...base, profileCompletedAt: undefined }],
    ['empty timestamp', { ...base, profileCompletedAt: '' }],
    ['another path', { ...base, pathname: '/conferences' }],
    ['"/" with a trailing path', { ...base, pathname: '/x/' }],
  ])('is false: %s', (_name, input) => {
    expect(shouldRewriteHomeToDashboard(input)).toBe(false)
  })
})

describe('rewriteHomeToDashboard', () => {
  it('rewrites to the dashboard and copies every cookie from the in-flight response', () => {
    const request = req('/')
    const response = NextResponse.next()
    response.cookies.set('sb-access-token', 'abc', { path: '/', httpOnly: true })
    response.cookies.set('sb-refresh-token', 'def', { path: '/' })
    const res = rewriteHomeToDashboard(request, response)
    expect(rewriteTarget(res)).toBe(`http://localhost:3000${PERSONAL_HOME_PATH}`)
    expect(res.headers.get('location')).toBeNull()
    expect(res.cookies.get('sb-access-token')?.value).toBe('abc')
    expect(res.cookies.get('sb-refresh-token')?.value).toBe('def')
  })
})

describe('middleware: "/"', () => {
  it('serves the dashboard to a signed-in user with a finished profile', async () => {
    h.user = { id: 'u1' }
    h.profile = { data: { profile_completed_at: '2026-12-01T10:00:00Z' }, error: null }
    const res = await middleware(req('/'))
    expect(rewriteTarget(res)).toBe(`http://localhost:3000${PERSONAL_HOME_PATH}`)
    expect(res.headers.get('location')).toBeNull()
  })

  it('keeps the refreshed session cookie on the rewrite (a dropped cookie would sign the user out)', async () => {
    h.user = { id: 'u1' }
    h.refreshCookie = true
    h.profile = { data: { profile_completed_at: '2026-12-01T10:00:00Z' }, error: null }
    const res = await middleware(req('/'))
    expect(rewriteTarget(res)).toContain(PERSONAL_HOME_PATH)
    expect(res.cookies.get('sb-access-token')?.value).toBe('refreshed')
  })

  it('shows the public homepage to a signed-out visitor', async () => {
    const res = await middleware(req('/'))
    expect(rewriteTarget(res)).toBeNull()
    expect(res.headers.get('location')).toBeNull()
    expect(res.status).toBe(200)
  })

  it('shows the public homepage when the profile is unfinished or missing (no redirect to onboarding from "/")', async () => {
    h.user = { id: 'u1' }
    h.profile = { data: { profile_completed_at: null }, error: null }
    let res = await middleware(req('/'))
    expect(rewriteTarget(res)).toBeNull()
    expect(res.headers.get('location')).toBeNull()
    h.profile = { data: null, error: null }
    res = await middleware(req('/'))
    expect(rewriteTarget(res)).toBeNull()
    expect(res.headers.get('location')).toBeNull()
  })

  it('does not rewrite any other path', async () => {
    h.user = { id: 'u1' }
    h.profile = { data: { profile_completed_at: '2026-12-01T10:00:00Z' }, error: null }
    for (const path of ['/dashboard', '/specialties/oncology', '/conferences/12']) {
      const res = await middleware(req(path))
      expect(rewriteTarget(res)).toBeNull()
    }
  })
})
