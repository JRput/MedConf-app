// /auth/callback with the Google / LinkedIn round trip (UX Brief E §4): success goes through onboarding with `next`
// (E4.3), failures go back to the start page with a short code (E4.4), email links behave exactly as before.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { NextRequest } from 'next/server'

const exchange = vi.fn()
const verifyOtp = vi.fn()
vi.mock('@supabase/ssr', () => ({
  createServerClient: (_u: string, _k: string, opts: { cookies: { setAll: (c: unknown[]) => void } }) => ({
    auth: {
      exchangeCodeForSession: async (code: string) => {
        const r = await exchange(code)
        if (!r?.error) opts.cookies.setAll([{ name: 'sb-test-auth-token', value: 'v', options: { path: '/' } }])
        return r
      },
      verifyOtp,
    },
  }),
}))

import { GET } from '@/app/auth/callback/route'

const BASE = 'https://www.medi-con.co.uk'
const call = (qs: string, cookie?: string) =>
  GET(new NextRequest(`${BASE}/auth/callback?${qs}`, cookie ? { headers: { cookie } } : undefined))
const loc = (r: Response) => {
  const u = new URL(r.headers.get('location')!)
  return u.pathname + u.search
}

beforeEach(() => {
  exchange.mockReset()
  verifyOtp.mockReset()
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

describe('OAuth success', () => {
  it('new or returning user lands on /onboarding?next=<next> with the session cookies set (E4.3)', async () => {
    exchange.mockResolvedValue({ error: null })
    const r = await call('via=google&from=login&next=%2Fconferences%2F42&code=abc')
    expect(exchange).toHaveBeenCalledWith('abc')
    expect(loc(r)).toBe('/onboarding?next=%2Fconferences%2F42')
    expect(r.headers.get('set-cookie')).toContain('sb-test-auth-token=v')
  })
  it('no next in the URL: the same-device mc_next cookie is forwarded', async () => {
    exchange.mockResolvedValue({ error: null })
    const r = await call('via=linkedin&from=signup&code=abc', 'mc_next=%2Fcalendar')
    expect(loc(r)).toBe('/onboarding?next=%2Fcalendar')
  })
  it('no next anywhere: plain /onboarding (completed profiles are forwarded to /dashboard there)', async () => {
    exchange.mockResolvedValue({ error: null })
    expect(loc(await call('via=google&from=login&code=abc'))).toBe('/onboarding')
  })
  // Not a regression test: the success landing ignores `next` unless it passes safeNextPath, and old code (no `via`
  // handling) took the same path for a ?code= link, so this passes before and after §4. It pins the behaviour.
  it('an unsafe next is dropped', async () => {
    exchange.mockResolvedValue({ error: null })
    expect(loc(await call('via=google&from=login&next=%2F%2Fevil.example&code=abc'))).toBe('/onboarding')
  })
})

describe('OAuth failure -> start page with a short code, never Supabase text (E4.4)', () => {
  it('user cancelled at Google, started on sign-up: back to sign-up with next', async () => {
    const r = await call('via=google&from=signup&next=%2Fsaved&error=access_denied&error_description=The+user+denied')
    expect(loc(r)).toBe('/auth/signup?error=oauth_cancelled&provider=google&next=%2Fsaved')
    expect(exchange).not.toHaveBeenCalled()
  })
  it('provider_email_needs_verification', async () => {
    const r = await call('via=linkedin&from=login&error=access_denied&error_code=provider_email_needs_verification&error_description=Unverified+email')
    expect(loc(r)).toBe('/auth/login?error=oauth_verify_email&provider=linkedin')
  })
  it('identity_already_exists', async () => {
    const r = await call('via=google&from=login&error=server_error&error_code=identity_already_exists')
    expect(loc(r)).toBe('/auth/login?error=oauth_linked_elsewhere&provider=google')
  })
  it('signup disabled', async () => {
    const r = await call('via=google&from=signup&error=access_denied&error_code=signup_disabled')
    expect(loc(r)).toBe('/auth/signup?error=oauth_signup_closed&provider=google')
  })
  it('code exchange fails (started in another browser)', async () => {
    exchange.mockResolvedValue({ error: { name: 'AuthPKCECodeVerifierMissingError', message: 'PKCE code verifier not found in storage.' } })
    const r = await call('via=google&from=login&next=%2Fcpd&code=abc')
    expect(loc(r)).toBe('/auth/login?error=oauth_retry&provider=google&next=%2Fcpd')
    expect(r.headers.get('set-cookie') ?? '').not.toContain('sb-test-auth-token')
  })
  it('code exchange fails with a flow-state code', async () => {
    exchange.mockResolvedValue({ error: { code: 'flow_state_expired', name: 'AuthApiError', message: 'x' } })
    expect(loc(await call('via=linkedin&from=signup&code=abc'))).toBe('/auth/signup?error=oauth_retry&provider=linkedin')
  })
  it('neither code nor error', async () => {
    expect(loc(await call('via=google&from=login'))).toBe('/auth/login?error=oauth_failed&provider=google')
  })
  it('the redirect never carries the description', async () => {
    const r = await call('via=google&from=login&error=server_error&error_description=%3Cscript%3Ealert(1)%3C%2Fscript%3E')
    expect(r.headers.get('location')).not.toMatch(/script|alert/)
  })
})

describe('email links are unchanged', () => {
  it('an error without our via marker still goes to the resend page', async () => {
    const r = await call('error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid')
    expect(loc(r)).toBe('/auth/verify?reason=expired')
  })
  it('an unknown via value is ignored (treated as an email link)', async () => {
    const r = await call('via=github&error=access_denied')
    expect(loc(r)).toBe('/auth/verify?reason=expired')
  })
  it('no params at all -> /auth/login', async () => {
    expect(loc(await call(''))).toBe('/auth/login')
  })
  it('token_hash signup link still lands on onboarding', async () => {
    verifyOtp.mockResolvedValue({ error: null })
    expect(loc(await call('token_hash=t&type=signup&next=%2Fsaved'))).toBe('/onboarding?next=%2Fsaved')
  })
})
