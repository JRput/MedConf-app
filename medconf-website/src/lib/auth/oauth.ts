// src/lib/auth/oauth.ts
// Google and LinkedIn sign-in (UX Brief E §4, owner decision 5). Pure helpers, no React, safe on server and client.
//
// Flags: a provider's button renders only when its build-time flag is exactly "on" (whitespace trimmed):
//   NEXT_PUBLIC_AUTH_GOOGLE=on, NEXT_PUBLIC_AUTH_LINKEDIN=on. Unset or anything else = hidden. NEXT_PUBLIC_ values are
//   inlined at build time, so changing a flag needs a fresh build (a Git push; a plain Vercel redeploy can reuse the cache).
//
// Round trip: button -> Supabase /auth/v1/authorize -> provider -> Supabase -> /auth/callback?via=<p>&from=<page>&next=<n>
//   (+ ?code=, or ?error=&error_code=&error_description= on failure). `via` and `from` are OUR markers so the callback can
//   tell an OAuth failure from an email-link failure; both are allow-listed. `next` is validated with safeNextPath twice
//   (here and in the callback). Failures go back to the page the user started on with a SHORT code (never provider or
//   Supabase free text), mapped to fixed copy by oauthErrorMessage().
//
// Identity linking (Supabase, documented at supabase.com/docs/guides/auth/identities "How Auth links identities"):
//   identities with the same email are linked automatically to ONE user; when a new identity is linked, any other
//   UNCONFIRMED identities of that user are removed (pre-account-takeover protection). A provider that does not vouch for
//   the email returns provider_email_needs_verification and Supabase sends a confirmation email. Email sign-up for an
//   address that already belongs to an OAuth user returns an obfuscated user and sends NO email (anti-enumeration); the
//   user can add a password later through "Forgot password" (updateUser({ password })).
import { safeNextPath } from '@/lib/auth/password'
import { SITE_NAME } from '@/lib/site'

export type ProviderKey = 'google' | 'linkedin'
/** Supabase provider ids. LinkedIn is the OpenID Connect provider (the legacy `linkedin` one is deprecated). */
export type SupabaseOAuthProvider = 'google' | 'linkedin_oidc'
export type AuthFrom = 'login' | 'signup'

export const PROVIDERS: Record<ProviderKey, { id: SupabaseOAuthProvider; label: string }> = {
  google: { id: 'google', label: 'Google' },
  linkedin: { id: 'linkedin_oidc', label: 'LinkedIn' },
}

/** Exactly "on" (trimmed) turns a provider on. */
export function isFlagOn(value: string | null | undefined): boolean {
  return typeof value === 'string' && value.trim() === 'on'
}

/**
 * Providers whose flag is on, in display order (Google first). The defaults read the env vars LITERALLY so Next inlines
 * them into the client bundle; tests pass explicit values.
 */
export function enabledProviders(
  google: string | undefined = process.env.NEXT_PUBLIC_AUTH_GOOGLE,
  linkedin: string | undefined = process.env.NEXT_PUBLIC_AUTH_LINKEDIN
): ProviderKey[] {
  const out: ProviderKey[] = []
  if (isFlagOn(google)) out.push('google')
  if (isFlagOn(linkedin)) out.push('linkedin')
  return out
}

export function parseProvider(value: string | null | undefined): ProviderKey | null {
  return value === 'google' || value === 'linkedin' ? value : null
}

export function parseFrom(value: string | null | undefined): AuthFrom {
  return value === 'signup' ? 'signup' : 'login'
}

/** Longest encoded `next` we carry through the provider round trip (same cap as the login redirect). */
const MAX_NEXT = 2048

function usableNext(next: string | null | undefined): string {
  const n = safeNextPath(next, '')
  return n && encodeURIComponent(n).length <= MAX_NEXT ? n : ''
}

/** `<origin>/auth/callback?via=<provider>&from=<page>[&next=<safe next>]` — the redirectTo handed to signInWithOAuth. */
export function oauthRedirectTo(origin: string, provider: ProviderKey, from: AuthFrom, next: string | null | undefined): string {
  const q = new URLSearchParams({ via: provider, from })
  const n = usableNext(next)
  if (n) q.set('next', n)
  return `${origin.replace(/\/+$/, '')}/auth/callback?${q.toString()}`
}

// ---- Errors -------------------------------------------------------------------------------------------------------

export const OAUTH_ERROR_CODES = [
  'oauth_cancelled',
  'oauth_verify_email',
  'oauth_linked_elsewhere',
  'oauth_signup_closed',
  'oauth_unavailable',
  'oauth_no_email',
  'oauth_retry',
  'oauth_blocked',
  'oauth_failed',
] as const
export type OAuthErrorCode = (typeof OAUTH_ERROR_CODES)[number]

const RETRY_CODES = new Set([
  'bad_oauth_state',
  'bad_oauth_callback',
  'flow_state_expired',
  'flow_state_not_found',
  'bad_code_verifier',
  'otp_expired',
])

/**
 * Maps what Supabase / the provider put on the callback (`error`, `error_code`, `error_description`), or the error an
 * exchangeCodeForSession call returned (`code`, `name`, `message`), to one short code. The description is read ONLY
 * here, on the server, and never leaves it.
 */
export function oauthFailureCode(input: {
  error?: string | null
  errorCode?: string | null
  description?: string | null
  name?: string | null
}): OAuthErrorCode {
  const code = (input.errorCode ?? '').trim().toLowerCase()
  const err = (input.error ?? '').trim().toLowerCase()
  const desc = (input.description ?? '').toLowerCase()
  const name = input.name ?? ''

  if (code === 'provider_email_needs_verification') return 'oauth_verify_email'
  if (code === 'identity_already_exists') return 'oauth_linked_elsewhere'
  if (code === 'signup_disabled') return 'oauth_signup_closed'
  if (code === 'provider_disabled' || code === 'oauth_provider_not_supported') return 'oauth_unavailable'
  if (code === 'user_banned') return 'oauth_blocked'
  if (RETRY_CODES.has(code) || name === 'AuthPKCECodeVerifierMissingError') return 'oauth_retry'
  if (/code verifier/.test(desc)) return 'oauth_retry'
  // Supabase: "Error getting user email from external provider" (the provider did not share an email address).
  if (/getting user email|email .*(missing|not provided)|no email/.test(desc)) return 'oauth_no_email'
  if (/unsupported provider|provider is not enabled/.test(desc)) return 'oauth_unavailable'
  if (/signups? not allowed/.test(desc)) return 'oauth_signup_closed'
  // The person pressed Cancel / Deny on the provider's screen (OAuth `error=access_denied`; LinkedIn
  // also sends `user_cancelled_login` / `user_cancelled_authorize`).
  if (code === 'access_denied' || err === 'access_denied' || err.startsWith('user_cancelled')) return 'oauth_cancelled'
  return 'oauth_failed'
}

/** Fixed copy for a short OAuth code; null for anything that is not one (or an unknown provider). */
export function oauthErrorMessage(
  code: string | null | undefined,
  providerParam: string | null | undefined,
  enabled: ProviderKey[] = enabledProviders()
): string | null {
  if (!code || !(OAUTH_ERROR_CODES as readonly string[]).includes(code)) return null
  const provider = parseProvider(providerParam)
  // With the provider's flag off (production today) a crafted ?error=oauth_*&provider= link shows nothing.
  if (!provider || !enabled.includes(provider)) return null
  const p = PROVIDERS[provider].label
  switch (code as OAuthErrorCode) {
    case 'oauth_cancelled':
      return `Sign-in with ${p} was cancelled. Try again, or use your email address below.`
    case 'oauth_verify_email':
      return `We need to confirm your email address first. We've sent you a confirmation link: open it, then choose Continue with ${p} again.`
    case 'oauth_linked_elsewhere':
      return `That ${p} account is already linked to a different ${SITE_NAME} account. Sign in to that account instead, or use your email address.`
    case 'oauth_signup_closed':
      return `New accounts can't be created right now. If you already have an account, sign in with your email address.`
    case 'oauth_unavailable':
      return `Sign-in with ${p} isn't available right now. Use your email address instead.`
    case 'oauth_no_email':
      return `${p} didn't share an email address with us, and we need one for your account. Use your email address instead.`
    case 'oauth_retry':
      return `Your sign-in with ${p} timed out or was started in a different browser. Please try again.`
    case 'oauth_blocked':
      return `This account can't sign in. Contact us if you think this is a mistake.`
    case 'oauth_failed':
      return `Sign-in with ${p} didn't complete. Try again, or use your email address.`
  }
}

/** Where a failed OAuth round trip lands: the page it started on, with the short code, the provider and `next`. */
export function oauthErrorPath(from: AuthFrom, provider: ProviderKey, code: OAuthErrorCode, next: string | null | undefined): string {
  const q = new URLSearchParams({ error: code, provider })
  const n = usableNext(next)
  if (n) q.set('next', n)
  return `/auth/${from}?${q.toString()}`
}

/** Message the button shows when signInWithOAuth itself fails before leaving the site (network, misconfiguration). */
export function oauthStartFailedMessage(provider: ProviderKey): string {
  return `We couldn't start sign-in with ${PROVIDERS[provider].label}. Check your connection and try again, or use your email address.`
}

/**
 * Hint shown under "Email or password is incorrect." when social sign-in is on. Deliberately generic: it never says
 * whether an account exists or how it was created (anti-enumeration).
 */
export function socialPasswordHint(providers: ProviderKey[]): string | null {
  if (providers.length === 0) return null
  const names = providers.map((p) => PROVIDERS[p].label).join(' or ')
  return `Created your account with ${names}? Use the ${names} button above, or set a password with Forgot password.`
}

/**
 * Line on the "Check your email" page. Email sign-up for an address that already has an account (password, Google or
 * LinkedIn) sends no email at all (Supabase anti-enumeration), so the page says what to do instead without saying
 * whether this address has an account.
 */
export function existingAccountHint(providers: ProviderKey[]): string {
  const via = providers.length ? `, perhaps one made with ${providers.map((p) => PROVIDERS[p].label).join(' or ')}` : ''
  return `Already have an account with this address${via}? We don't send a new link for it: sign in instead. Forgot password lets you add a password to any account.`
}

// ---- Provider name -> onboarding prefill ---------------------------------------------------------------------------

const NAME_MAX = 100

function clean(value: unknown): string {
  if (typeof value !== 'string') return ''
  // Control characters removed, whitespace collapsed.
  const s = value.replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim()
  if (!s || s.length > NAME_MAX) return ''
  // Some providers fall back to the email address as the display name: never prefill that.
  if (s.includes('@')) return ''
  return s
}

/**
 * The person's name from the provider's metadata, for prefilling the required name step at onboarding. Reads ONLY
 * full_name, name, given_name and family_name; everything else the provider sends (avatar_url, picture, email, sub,
 * locale, …) is ignored and never stored by us. Returns '' when there is no usable name.
 */
export function providerFullName(metadata: unknown): string {
  if (!metadata || typeof metadata !== 'object') return ''
  const m = metadata as Record<string, unknown>
  const direct = clean(m.full_name) || clean(m.name)
  if (direct) return direct
  return clean([clean(m.given_name), clean(m.family_name)].filter(Boolean).join(' '))
}
