// src/app/auth/callback/route.ts
// Supabase auth callback for email links: sign-up verification, password
// recovery and email-change confirmation.
//
// Two entry shapes are supported:
//   ?code=...                      PKCE flow (default Supabase template). The
//                                  code verifier lives in the browser that
//                                  requested the email, so the link must be
//                                  opened on that device.
//   ?token_hash=...&type=...       Server-side template flow
//                                  ({{ .SiteURL }}/auth/callback?token_hash=
//                                  {{ .TokenHash }}&type=recovery). Works from
//                                  any device.
//
// `next` (relative paths only, see safeNextPath) says where to land. Default is
// /auth/reset-password for recovery, otherwise /onboarding (its guard bounces
// completed profiles to /dashboard).
//
// Session cookies are buffered in setAll and written onto the redirect
// response. Writing them only to request.cookies (the old behaviour) never
// reached the browser, so verified users were not actually signed in.
// Failures redirect with short codes only, never free text (see
// lib/auth/errors.ts): recovery -> /auth/forgot-password?error=expired,
// everything else -> /auth/verify?reason=expired (resend page). Details are
// logged server-side. Accepted OTP types: signup, email, recovery,
// email_change, magiclink, invite.
// Signup/invite/magiclink (and code) links with a `next` land on
// /onboarding?next= so new users finish their profile first (landingFor).
// Landing on /onboarding with no `next`: a valid same-device `mc_next` cookie
// (set at signup) is forwarded as /onboarding?next=. The cookie is cleared by
// onboarding on completion, not here (a verified user may still be mid-wizard).
//
// Google / LinkedIn (UX Brief E §4): the OAuth round trip comes back here as
// ?via=<google|linkedin>&from=<login|signup>[&next=] plus either ?code= (PKCE,
// handled exactly like an email `code` link: landingFor(null) sends the user
// through /onboarding?next=, which forwards a completed profile straight on and
// shows a new user the wizard with the name prefilled from the provider) or
// ?error=&error_code=&error_description=. With `via` set, a failure goes back
// to the page the user started on as ?error=oauth_*&provider=<via>[&next=]
// (fixed copy in lib/auth/oauth.ts); the description is logged as a code only.
import { NextResponse, after } from 'next/server'
import type { NextRequest } from 'next/server'
import { createServerClient } from '@supabase/ssr'
import type { EmailOtpType } from '@supabase/supabase-js'
import { safeNextPath } from '@/lib/auth/password'
import { landingFor } from '@/lib/auth/gate'
import { oauthErrorPath, oauthFailureCode, parseFrom, parseProvider } from '@/lib/auth/oauth'
import { isNewUser, sendWelcomeEmail } from '@/lib/email/welcome'

const OTP_TYPES: readonly EmailOtpType[] = ['signup', 'email', 'recovery', 'email_change', 'magiclink', 'invite']

type CookieToSet = { name: string; value: string; options?: Parameters<NextResponse['cookies']['set']>[2] }

export async function GET(request: NextRequest) {
  const requestUrl = new URL(request.url)
  const params = requestUrl.searchParams
  const code = params.get('code')
  const tokenHash = params.get('token_hash')
  const rawType = params.get('type')
  const type = OTP_TYPES.find((t) => t === rawType)
  const error = params.get('error')
  const errorDescription = params.get('error_description')

  const isRecovery = rawType === 'recovery'
  const next = safeNextPath(params.get('next'), isRecovery ? '/auth/reset-password' : '/onboarding')

  const failure = () =>
    NextResponse.redirect(
      new URL(isRecovery ? '/auth/forgot-password?error=expired' : '/auth/verify?reason=expired', requestUrl)
    )

  // Set only by our own OAuth redirectTo; anything else is treated as an email link.
  const via = parseProvider(params.get('via'))
  const oauthFailure = (input: Parameters<typeof oauthFailureCode>[0]) => {
    const failCode = oauthFailureCode(input)
    console.error('OAuth callback failed:', via, failCode)
    return NextResponse.redirect(new URL(oauthErrorPath(parseFrom(params.get('from')), via!, failCode, params.get('next')), requestUrl))
  }

  if (error) {
    if (via) return oauthFailure({ error, errorCode: params.get('error_code'), description: errorDescription })
    console.error('Auth callback error:', error, errorDescription)
    return failure()
  }

  if (!code && !(tokenHash && type)) {
    if (via) return oauthFailure({})
    return NextResponse.redirect(new URL('/auth/login', requestUrl))
  }

  const pending: CookieToSet[] = []
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll()
        },
        setAll(cookiesToSet) {
          cookiesToSet.forEach((c) => pending.push(c))
        },
      },
    }
  )

  const { data, error: authError } = code
    ? await supabase.auth.exchangeCodeForSession(code)
    : await supabase.auth.verifyOtp({ type: type!, token_hash: tokenHash! })

  if (authError) {
    if (via) {
      const e = authError as { code?: string; name?: string; message?: string }
      return oauthFailure({ errorCode: e.code ?? null, name: e.name ?? null, description: e.message ?? null })
    }
    console.error('Auth callback failed:', authError)
    // A PKCE recovery link opened on a different device arrives as ?code= with
    // no `type`; the reset destination tells us it was a recovery attempt.
    if (!isRecovery && next === '/auth/reset-password') {
      return NextResponse.redirect(new URL('/auth/forgot-password?error=expired', requestUrl))
    }
    return failure()
  }

  // One-off welcome email for a new account, sent after the redirect so it never slows or breaks the sign-in.
  const user = data?.user
  if (user && next !== '/auth/reset-password' && isNewUser(user, code ? null : rawType)) after(() => sendWelcomeEmail(user))

  // `code` exchanges carry no type, so landingFor treats them as possibly new.
  let landing = landingFor(code ? null : rawType, next)
  if (landing === '/onboarding' && !params.get('next')) {
    const cookieNext = safeNextPath(request.cookies.get('mc_next')?.value ?? null, '')
    if (cookieNext) landing = `/onboarding?next=${encodeURIComponent(cookieNext)}`
  }
  const response = NextResponse.redirect(new URL(landing, requestUrl))
  pending.forEach(({ name, value, options }) => response.cookies.set(name, value, options))
  return response
}
