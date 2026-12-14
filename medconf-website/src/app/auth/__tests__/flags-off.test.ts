// UX Brief E §4 review fixes (E4-FX1): with NEXT_PUBLIC_AUTH_GOOGLE / _LINKEDIN unset (production today) the sign-in,
// sign-up and verify pages carry no social markup or copy; the "existing account" hint shows only straight after sign-up.
import { describe, expect, it, vi } from 'vitest'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'

let search = ''
vi.mock('next/navigation', () => ({
  useSearchParams: () => new URLSearchParams(search),
  useRouter: () => ({ push: () => {}, replace: () => {}, prefetch: () => {} }),
}))
vi.mock('@/hooks/useAuth', () => ({
  useAuth: () => ({
    signIn: async () => ({ error: null }),
    signUp: async () => ({ error: null }),
    resendConfirmation: async () => ({ error: null }),
  }),
}))

import LoginPage from '../login/page'
import SignUpPage from '../signup/page'
import { VerifyPanel } from '../verify/VerifyPanel'

const render = (qs: string, page: () => React.ReactElement) => {
  search = qs
  return renderToStaticMarkup(page())
}
const login = (qs = '') => render(qs, () => createElement(LoginPage))
const signup = (qs = '') => render(qs, () => createElement(SignUpPage))
const verify = (email: string, reason: 'unconfirmed' | 'expired' | null) =>
  renderToStaticMarkup(createElement(VerifyPanel, { email, reason, next: '' }))

const NO_SOCIAL = [/Google/, /LinkedIn/, /Continue with/, /with this address/]

describe('flags unset: no social markup or copy', () => {
  it('env flags are unset in this suite', () => {
    expect(process.env.NEXT_PUBLIC_AUTH_GOOGLE).toBeUndefined()
    expect(process.env.NEXT_PUBLIC_AUTH_LINKEDIN).toBeUndefined()
  })
  it('/auth/login', () => {
    for (const h of [login(), login('error=oauth_failed&provider=google'), login('error=oauth_cancelled&provider=linkedin')])
      for (const re of NO_SOCIAL) expect(h).not.toMatch(re)
    // the old, non-oauth error still renders on login
    expect(login('error=expired')).toMatch(/reset link has expired/)
  })
  it('/auth/signup shows no ?error= text (it never did before §4)', () => {
    for (const h of [signup(), signup('error=oauth_failed&provider=google'), signup('error=expired')]) {
      for (const re of NO_SOCIAL) expect(h).not.toMatch(re)
      expect(h).not.toMatch(/reset link has expired/)
      expect(h).not.toMatch(/didn(&#x27;|')t complete/)
    }
    expect(signup()).toContain('18 or over')
  })
})

describe('verify page: existing-account hint only straight after sign-up', () => {
  it('from sign-up (address known, no reason): hint + Sign in link, no social copy with flags off', () => {
    const h = verify('a@b.co', null)
    expect(h).toMatch(/Already have an account with this address\?/)
    expect(h).not.toMatch(/Google|LinkedIn/)
  })
  it('unconfirmed: no hint, Resend button stays', () => {
    const h = verify('a@b.co', 'unconfirmed')
    expect(h).not.toMatch(/with this address/)
    expect(h).toContain('Resend email')
  })
  it('expired: no hint, Resend button stays', () => {
    const h = verify('a@b.co', 'expired')
    expect(h).not.toMatch(/with this address/)
    expect(h).toContain('Resend email')
  })
  it('no address and no reason: no hint either', () => {
    expect(verify('', null)).not.toMatch(/with this address/)
  })
})
