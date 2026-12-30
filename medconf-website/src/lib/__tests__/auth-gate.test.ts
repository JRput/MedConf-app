import { describe, it, expect, vi, afterEach } from 'vitest'
import { MAX_NEXT_LENGTH, logGetUserError, isGatedPath, isProfileGatedPath, loginHrefFor, landingFor, loginRedirectFor, onboardingRedirectFor, resolveNext, signedOutRedirectFor } from '@/lib/auth/gate'

describe('isGatedPath', () => {
  it.each([
    '/saved', '/settings', '/dashboard', '/onboarding', '/calendar', '/cpd', '/cpd/', '/submit', '/admin', '/admin/moderation', '/admin/sources',
    '/conferences', '/conferences/', '/societies', '/societies/',
    // deeper than one segment under /societies stays gated (only the landing page itself is public)
    '/societies/RCGP/events', '/societies//', '/societies/RCGP/x/y',
  ])('gates %s', (p) => expect(isGatedPath(p)).toBe(true))

  it.each([
    '/', '/conferences/548', '/conferences/548/', '/auth/login', '/auth/signup', '/auth/callback',
    '/api/directory', '/design', '/email/unsubscribe', '/email/unsubscribe/done', '/api/email/unsubscribe', '/conferencesx', '/societiesx',
    // UX Brief E §5: public specialty and society landing pages
    '/societies/RCGP', '/societies/RCGP/', '/societies/Resus%20Council%20UK', '/specialties/oncology', '/specialties/oncology/', '/specialties',
  ])('leaves %s public', (p) => expect(isGatedPath(p)).toBe(false))

  it('E5.2: /societies (the full list) is gated while /societies/<code> is public', () => {
    expect(isGatedPath('/societies')).toBe(true)
    expect(isGatedPath('/societies/')).toBe(true)
    expect(isGatedPath('/societies/ESMO')).toBe(false)
    expect(isProfileGatedPath('/societies/ESMO')).toBe(false)
    expect(isProfileGatedPath('/specialties/oncology')).toBe(false)
  })
})

describe('signedOutRedirectFor', () => {
  const to = (p: string) => signedOutRedirectFor(new URL(`https://x.test${p}`)).href
  it('sends /cpd to the public page about the log, which is not gated itself', () => {
    expect(to('/cpd')).toBe('https://x.test/cpd-log')
    expect(to('/cpd/')).toBe('https://x.test/cpd-log')
    expect(isGatedPath('/cpd-log')).toBe(false)
  })
  it('sends everything else to sign-in with next', () => {
    for (const p of ['/conferences?q=a', '/saved', '/cpd/x', '/societies']) expect(to(p)).toBe(loginRedirectFor(new URL(`https://x.test${p}`)).href)
  })
})

describe('loginRedirectFor', () => {
  it('carries pathname and search as next', () => {
    const r = loginRedirectFor(new URL('http://localhost:3000/conferences?q=cardio'))
    expect(r.origin).toBe('http://localhost:3000')
    expect(r.pathname).toBe('/auth/login')
    expect(r.searchParams.get('next')).toBe('/conferences?q=cardio')
    expect(r.search).toBe('?next=%2Fconferences%3Fq%3Dcardio')
  })
  it('omits next when it fails safeNextPath', () => {
    const r = loginRedirectFor(new URL('http://localhost:3000//evil.com'))
    expect(r.searchParams.has('next')).toBe(false)
  })
})

describe('resolveNext', () => {
  it('rejects unsafe values', () => {
    expect(resolveNext('next=//evil.com')).toBe('/conferences')
    expect(resolveNext('next=javascript:alert(1)')).toBe('/conferences')
    expect(resolveNext('next=https://x')).toBe('/conferences')
  })
  it('keeps a safe path with query', () => {
    const sp = new URLSearchParams({ next: '/conferences?q=cardio&specialty=oncology' })
    expect(resolveNext(sp)).toBe('/conferences?q=cardio&specialty=oncology')
  })
  it('falls back when absent or null', () => {
    expect(resolveNext(null)).toBe('/conferences')
    expect(resolveNext('')).toBe('/conferences')
    expect(resolveNext('x=1', '/dashboard')).toBe('/dashboard')
  })
})

describe('isProfileGatedPath', () => {
  it('does not profile-gate the directory list or societies', () => {
    expect(isProfileGatedPath('/conferences')).toBe(false)
    expect(isProfileGatedPath('/societies')).toBe(false)
  })
  it('profile-gates personal pages', () => {
    expect(isProfileGatedPath('/dashboard')).toBe(true)
    expect(isProfileGatedPath('/cpd')).toBe(true)
    expect(isProfileGatedPath('/admin/moderation')).toBe(true)
    expect(isProfileGatedPath('/admin/sources')).toBe(true)
  })
})

describe('loginHrefFor', () => {
  it('builds next from pathname and a searchParams record', () => {
    expect(loginHrefFor('/conferences', { q: 'cardio', specialty: ['a', 'b'], skip: undefined }))
      .toBe('/auth/login?next=' + encodeURIComponent('/conferences?q=cardio&specialty=a%2Cb'))
  })
  it('works with no params and with URLSearchParams', () => {
    expect(loginHrefFor('/societies')).toBe('/auth/login?next=%2Fsocieties')
    expect(loginHrefFor('/societies', new URLSearchParams('q=x'))).toBe('/auth/login?next=' + encodeURIComponent('/societies?q=x'))
  })
  it('drops next when the result is unsafe', () => {
    expect(loginHrefFor('/conferences', { q: 'a b' })).toBe('/auth/login?next=' + encodeURIComponent('/conferences?q=a+b'))
    expect(loginHrefFor('/a//b')).toBe('/auth/login')
    expect(loginHrefFor('//evil.com')).toBe('/auth/login')
  })
})

describe('logGetUserError', () => {
  afterEach(() => vi.restoreAllMocks())
  it('stays silent for the normal no-session case and for no error', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    logGetUserError('middleware', { name: 'AuthSessionMissingError', status: 400 })
    logGetUserError('middleware', null)
    expect(warn).not.toHaveBeenCalled()
  })
  it('logs real failures once, with status and name only', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    logGetUserError('middleware', { name: 'AuthRetryableFetchError', status: 502, message: 'secret-ish' })
    expect(warn).toHaveBeenCalledTimes(1)
    expect(warn).toHaveBeenCalledWith('[gate] getUser failed middleware 502 AuthRetryableFetchError')
  })
})

describe('next length cap', () => {
  const long = 'x'.repeat(3000)
  it('loginHrefFor drops an oversized next', () => {
    expect(loginHrefFor('/conferences', { q: long })).toBe('/auth/login')
  })
  it('loginRedirectFor drops an oversized next', () => {
    const r = loginRedirectFor(new URL('http://localhost:3000/conferences?q=' + long))
    expect(r.searchParams.has('next')).toBe(false)
  })
  it('keeps a next just under the cap', () => {
    const q = 'y'.repeat(MAX_NEXT_LENGTH - 100)
    expect(loginHrefFor('/conferences', { q })).toContain('next=')
  })
})

// onboardingRedirectFor is new: previously the middleware redirected to a bare /onboarding,
// so the searchParams.get('next') assertions below fail on the old behaviour.
describe('onboardingRedirectFor', () => {
  it('carries pathname and search as next', () => {
    const r = onboardingRedirectFor(new URL('http://localhost:3000/conferences/5?tab=fees'))
    expect(r.pathname).toBe('/onboarding')
    expect(r.searchParams.get('next')).toBe('/conferences/5?tab=fees')
  })
  it('omits next when unsafe, oversized or already onboarding', () => {
    expect(onboardingRedirectFor(new URL('http://localhost:3000//evil.com')).searchParams.has('next')).toBe(false)
    expect(onboardingRedirectFor(new URL('http://localhost:3000/dashboard?q=' + 'x'.repeat(3000))).searchParams.has('next')).toBe(false)
    expect(onboardingRedirectFor(new URL('http://localhost:3000/onboarding')).searchParams.has('next')).toBe(false)
  })
})

// landingFor is new, so all of these fail on the previous code (callback redirected straight to `next`).
describe('landingFor', () => {
  it('routes new-account links through onboarding with next', () => {
    for (const t of ['signup', 'invite', 'magiclink'])
      expect(landingFor(t, '/conferences?q=x')).toBe('/onboarding?next=%2Fconferences%3Fq%3Dx')
    expect(landingFor(null, '/conferences')).toBe('/onboarding?next=%2Fconferences')
  })
  it('defaults to /onboarding without a usable next', () => {
    expect(landingFor('signup', null)).toBe('/onboarding')
    expect(landingFor('signup', '//evil.com')).toBe('/onboarding')
    expect(landingFor('signup', '/onboarding')).toBe('/onboarding')
  })
  it('keeps recovery on the reset page', () => {
    expect(landingFor('recovery', '/conferences')).toBe('/auth/reset-password')
    expect(landingFor('recovery', null)).toBe('/auth/reset-password')
    expect(landingFor(null, '/auth/reset-password')).toBe('/auth/reset-password')
  })
  it('sends email-change confirmations straight to next', () => {
    expect(landingFor('email_change', '/settings')).toBe('/settings')
  })
})
