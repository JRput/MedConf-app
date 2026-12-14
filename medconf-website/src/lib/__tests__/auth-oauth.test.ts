// UX Brief E §4 — Google and LinkedIn sign-in: flags (E4.1), `next` through the round trip (E4.3), error / linking
// messages (E4.4), provider-name prefill with no other provider data (no avatars).
import { describe, expect, it } from 'vitest'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, resolve } from 'node:path'
import {
  OAUTH_ERROR_CODES,
  enabledProviders,
  existingAccountHint,
  isFlagOn,
  oauthErrorMessage,
  oauthErrorPath,
  oauthFailureCode,
  oauthRedirectTo,
  parseFrom,
  parseProvider,
  providerFullName,
  socialPasswordHint,
  type ProviderKey,
} from '../auth/oauth'
import { authErrorMessage } from '../auth/errors'

const ALL: ProviderKey[] = ['google', 'linkedin']

describe('flags (E4.1)', () => {
  it('only exactly "on" (trimmed) enables a provider', () => {
    expect(isFlagOn('on')).toBe(true)
    expect(isFlagOn(' on\n')).toBe(true)
    for (const v of [undefined, null, '', 'off', 'ON', 'On', 'true', '1', 'yes', 'on;']) expect(isFlagOn(v)).toBe(false)
  })
  it('both off / unset -> no providers', () => {
    expect(enabledProviders(undefined, undefined)).toEqual([])
    expect(enabledProviders('off', 'false')).toEqual([])
  })
  it('each flag alone, and both on (Google first)', () => {
    expect(enabledProviders('on', undefined)).toEqual(['google'])
    expect(enabledProviders(undefined, 'on')).toEqual(['linkedin'])
    expect(enabledProviders('on', 'on')).toEqual(['google', 'linkedin'])
  })
  it('reads the literal NEXT_PUBLIC_ env vars by default (unset in tests = off)', () => {
    const g = process.env.NEXT_PUBLIC_AUTH_GOOGLE
    const l = process.env.NEXT_PUBLIC_AUTH_LINKEDIN
    expect(enabledProviders()).toEqual(enabledProviders(g, l))
  })
})

describe('redirectTo keeps next (E4.3)', () => {
  const origin = 'https://medconf.vercel.app'
  it('carries a safe next, the provider and the start page', () => {
    const u = new URL(oauthRedirectTo(origin, 'google', 'login', '/conferences/123?tab=fees'))
    expect(u.origin + u.pathname).toBe('https://medconf.vercel.app/auth/callback')
    expect(u.searchParams.get('next')).toBe('/conferences/123?tab=fees')
    expect(u.searchParams.get('via')).toBe('google')
    expect(u.searchParams.get('from')).toBe('login')
  })
  it('drops an unsafe or missing next', () => {
    for (const bad of ['https://evil.example', '//evil.example', '/\\evil', '/a//b', 'javascript:alert(1)', '', null, undefined]) {
      const u = new URL(oauthRedirectTo(origin, 'linkedin', 'signup', bad))
      expect(u.searchParams.has('next')).toBe(false)
      expect(u.searchParams.get('via')).toBe('linkedin')
    }
  })
  it('drops an oversized next', () => {
    const u = new URL(oauthRedirectTo(origin, 'google', 'login', '/conferences?q=' + 'a'.repeat(3000)))
    expect(u.searchParams.has('next')).toBe(false)
  })
  it('tolerates a trailing slash on the origin', () => {
    expect(oauthRedirectTo('http://localhost:3000/', 'google', 'login', '/saved')).toBe(
      'http://localhost:3000/auth/callback?via=google&from=login&next=%2Fsaved'
    )
  })
  it('error path returns to the start page with next', () => {
    expect(oauthErrorPath('signup', 'google', 'oauth_cancelled', '/calendar')).toBe(
      '/auth/signup?error=oauth_cancelled&provider=google&next=%2Fcalendar'
    )
    expect(oauthErrorPath('login', 'linkedin', 'oauth_failed', '//evil')).toBe('/auth/login?error=oauth_failed&provider=linkedin')
  })
  it('parseProvider / parseFrom allow-list', () => {
    expect(parseProvider('google')).toBe('google')
    expect(parseProvider('linkedin')).toBe('linkedin')
    expect(parseProvider('linkedin_oidc')).toBeNull()
    expect(parseProvider('github')).toBeNull()
    expect(parseFrom('signup')).toBe('signup')
    expect(parseFrom('anything')).toBe('login')
    expect(parseFrom(null)).toBe('login')
  })
})

describe('callback error mapping (E4.4)', () => {
  const cases: Array<[Parameters<typeof oauthFailureCode>[0], string]> = [
    // User pressed Cancel / Deny at the provider.
    [{ error: 'access_denied', description: 'The user denied the request' }, 'oauth_cancelled'],
    [{ error: 'access_denied', errorCode: 'access_denied' }, 'oauth_cancelled'],
    [{ error: 'user_cancelled_login' }, 'oauth_cancelled'],
    [{ error: 'user_cancelled_authorize' }, 'oauth_cancelled'],
    // Provider did not vouch for the email: Supabase sent a confirmation email.
    [{ error: 'access_denied', errorCode: 'provider_email_needs_verification', description: 'Unverified email with linkedin_oidc. A confirmation email has been sent' }, 'oauth_verify_email'],
    // The provider identity belongs to another user (manual linking).
    [{ error: 'server_error', errorCode: 'identity_already_exists' }, 'oauth_linked_elsewhere'],
    // New accounts switched off.
    [{ error: 'access_denied', errorCode: 'signup_disabled', description: 'Signups not allowed for this instance' }, 'oauth_signup_closed'],
    [{ error: 'access_denied', description: 'Signups not allowed for this instance' }, 'oauth_signup_closed'],
    // Provider switched off in Supabase.
    [{ error: 'invalid_request', errorCode: 'provider_disabled' }, 'oauth_unavailable'],
    [{ errorCode: 'oauth_provider_not_supported' }, 'oauth_unavailable'],
    [{ errorCode: 'validation_failed', description: 'Unsupported provider: provider is not enabled' }, 'oauth_unavailable'],
    // Provider gave no email.
    [{ error: 'server_error', description: 'Error getting user email from external provider' }, 'oauth_no_email'],
    // Banned.
    [{ errorCode: 'user_banned' }, 'oauth_blocked'],
    // State / PKCE problems (expired, other browser).
    [{ errorCode: 'bad_oauth_state' }, 'oauth_retry'],
    [{ errorCode: 'bad_oauth_callback' }, 'oauth_retry'],
    [{ errorCode: 'flow_state_expired' }, 'oauth_retry'],
    [{ errorCode: 'flow_state_not_found' }, 'oauth_retry'],
    [{ errorCode: 'bad_code_verifier' }, 'oauth_retry'],
    [{ name: 'AuthPKCECodeVerifierMissingError', description: 'PKCE code verifier not found in storage.' }, 'oauth_retry'],
    [{ description: 'invalid request: both auth code and code verifier should be non-empty' }, 'oauth_retry'],
    // Anything else.
    [{ error: 'server_error', description: 'Something odd <b>html</b>' }, 'oauth_failed'],
    [{}, 'oauth_failed'],
  ]
  it.each(cases)('%j -> %s', (input, code) => {
    expect(oauthFailureCode(input)).toBe(code)
  })

  it('every code has fixed copy per provider, naming the provider where relevant, never raw text', () => {
    for (const code of OAUTH_ERROR_CODES) {
      for (const [p, label] of [['google', 'Google'], ['linkedin', 'LinkedIn']] as const) {
        const m = oauthErrorMessage(code, p, ALL)
        expect(m, `${code}/${p}`).toBeTruthy()
        expect(m).not.toMatch(/supabase|oauth|error_code|provider_|identity_|_/i)
        if (!['oauth_signup_closed', 'oauth_blocked'].includes(code)) expect(m).toContain(label)
      }
    }
  })
  it('specific wording for the linking and cancel cases', () => {
    expect(oauthErrorMessage('oauth_cancelled', 'google', ALL)).toBe('Sign-in with Google was cancelled. Try again, or use your email address below.')
    expect(oauthErrorMessage('oauth_linked_elsewhere', 'linkedin', ALL)).toMatch(/^That LinkedIn account is already linked to a different MedConf account\./)
    expect(oauthErrorMessage('oauth_verify_email', 'linkedin', ALL)).toMatch(/confirm your email address first/)
  })
  it('flag off: no oauth copy for that provider (a crafted link shows nothing)', () => {
    expect(oauthErrorMessage('oauth_failed', 'google', [])).toBeNull()
    expect(oauthErrorMessage('oauth_failed', 'linkedin', ['google'])).toBeNull()
    expect(oauthErrorMessage('oauth_failed', 'google', ['google'])).toMatch(/Google/)
    expect(authErrorMessage('oauth_failed', 'google', [])).toBeNull()
    // default arg reads the env flags, which are unset under vitest
    expect(oauthErrorMessage('oauth_failed', 'google')).toBeNull()
  })
  it('unknown code or unknown provider -> null (no attacker-chosen text)', () => {
    expect(oauthErrorMessage('oauth_nope', 'google', ALL)).toBeNull()
    expect(oauthErrorMessage('oauth_failed', 'github', ALL)).toBeNull()
    expect(oauthErrorMessage('oauth_failed', null, ALL)).toBeNull()
    expect(oauthErrorMessage('<script>', 'google', ALL)).toBeNull()
    expect(oauthErrorMessage('toString', 'google', ALL)).toBeNull()
  })
  it('the shared login mapper (authErrorMessage) resolves the OAuth codes and keeps the old ones', () => {
    expect(authErrorMessage('oauth_cancelled', 'google', ALL)).toBe(oauthErrorMessage('oauth_cancelled', 'google', ALL))
    expect(authErrorMessage('oauth_cancelled', undefined, ALL)).toBeNull()
    expect(authErrorMessage('expired', 'google')).toMatch(/reset link has expired/)
  })
})

describe('anti-enumeration hints for the two linking orders (E4.4)', () => {
  it('login hint (Google account, user types a password) only when a provider is on, and never claims an account exists', () => {
    expect(socialPasswordHint([])).toBeNull()
    const h = socialPasswordHint(['google', 'linkedin'])!
    expect(h).toContain('Google or LinkedIn')
    expect(h).toContain('Forgot password')
    expect(h).toMatch(/^Created your account with/)
  })
  it('verify-page hint (Google account, user signs up with email) explains why no email arrives', () => {
    expect(existingAccountHint([])).toMatch(/We don't send a new link for it: sign in instead/)
    expect(existingAccountHint([])).not.toContain('Google')
    expect(existingAccountHint(['google'])).toContain('perhaps one made with Google?')
  })
})

describe('provider name prefill (no avatars or other provider data)', () => {
  it('reads full_name, then name, then given_name + family_name', () => {
    expect(providerFullName({ full_name: 'Asha Patel', name: 'Other' })).toBe('Asha Patel')
    expect(providerFullName({ name: '  Tom   Jones ' })).toBe('Tom Jones')
    expect(providerFullName({ given_name: 'Mei', family_name: 'Lin' })).toBe('Mei Lin')
    expect(providerFullName({ given_name: 'Mei' })).toBe('Mei')
  })
  it('ignores everything else the provider sends', () => {
    const meta = {
      avatar_url: 'https://lh3.googleusercontent.com/a/x',
      picture: 'https://media.licdn.com/x.jpg',
      email: 'a@b.com',
      sub: '1234',
      locale: 'en-GB',
    }
    expect(providerFullName(meta)).toBe('')
    expect(providerFullName({ ...meta, name: 'Ravi Shah' })).toBe('Ravi Shah')
  })
  it('never prefills an email address, control characters or an overlong value', () => {
    expect(providerFullName({ name: 'someone@nhs.net' })).toBe('')
    expect(providerFullName({ name: 'Ann\u0000\u0007 Lee' })).toBe('Ann Lee')
    expect(providerFullName({ name: 'x'.repeat(101) })).toBe('')
    expect(providerFullName({ name: 42, full_name: ['a'] })).toBe('')
    expect(providerFullName(null)).toBe('')
    expect(providerFullName('Ann')).toBe('')
  })
})

describe('source guards', () => {
  const SRC = resolve(__dirname, '../..')
  const walk = (dir: string, out: string[] = []): string[] => {
    for (const name of readdirSync(dir)) {
      const p = join(dir, name)
      if (statSync(p).isDirectory()) {
        if (name !== '__tests__' && name !== '__fixtures__') walk(p, out)
      } else if (/\.(tsx?|jsx?)$/.test(name)) out.push(p)
    }
    return out
  }
  it('no code reads or writes provider avatars / pictures (only the doc comment in oauth.ts names them)', () => {
    const hits = walk(SRC)
      .filter((f) => !f.endsWith(join('lib', 'auth', 'oauth.ts')))
      .filter((f) => /avatar_url|\.picture\b|['"]picture['"]/.test(readFileSync(f, 'utf8')))
    expect(hits).toEqual([])
  })
  it('onboarding takes only the name from the provider metadata', () => {
    const src = readFileSync(join(SRC, 'app', 'onboarding', 'page.tsx'), 'utf8')
    expect(src).toContain('providerFullName(user.user_metadata)')
    // user_metadata is touched exactly once, through providerFullName.
    expect(src.match(/user_metadata/g)).toHaveLength(1)
    // The profile upsert writes no provider fields.
    expect(src).not.toMatch(/avatar|picture|identities|app_metadata/)
  })
  it('the OAuth buttons go through signInWithOAuth with redirectTo from oauthRedirectTo (no third-party script)', () => {
    const src = readFileSync(join(SRC, 'components', 'auth', 'SocialSignIn.tsx'), 'utf8')
    expect(src).toContain('signInWithOAuth')
    expect(src).toContain('redirectTo: oauthRedirectTo(window.location.origin, provider, from, next)')
    expect(src).not.toMatch(/<script|accounts\.google\.com\/gsi|platform\.linkedin\.com/)
  })
})
