// src/components/auth/SocialSignIn.tsx
// "Continue with Google" / "Continue with LinkedIn" (UX Brief E §4). Renders nothing unless a provider's flag is "on"
// (lib/auth/oauth.ts enabledProviders). Sits above the email form on /auth/login and /auth/signup and carries the same
// terms notice as the form (AuthTerms), so the notice is on screen before either button is pressed.
//
// Click: (1) remember `next` in the 1-hour mc_next cookie (same-device fallback, as email sign-up does); (2) check the
// project's public auth settings so a provider that is not switched on in Supabase shows our message instead of
// Supabase's raw JSON error page (the check fails open: if it cannot be read, the redirect goes ahead); (3)
// signInWithOAuth with redirectTo = /auth/callback?via=&from=&next=. The browser then leaves the site (a full
// navigation, so no client-router cache survives the round trip). No third-party script: the marks are inline SVG.
'use client'

import { useEffect, useState } from 'react'
import { Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { AuthError, AuthTerms } from '@/components/auth/AuthCard'
import { createSupabaseClient } from '@/lib/supabase'
import { setNextCookie } from '@/lib/auth/next-cookie'
import {
  PROVIDERS,
  enabledProviders,
  oauthErrorMessage,
  oauthRedirectTo,
  oauthStartFailedMessage,
  type AuthFrom,
  type ProviderKey,
} from '@/lib/auth/oauth'

/** Google "G" mark (standard four-colour glyph; kept in its own colours on light and dark, per Google's guidance). */
function GoogleMark() {
  return (
    <svg viewBox="0 0 48 48" className="size-[18px]" aria-hidden focusable="false">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  )
}

/** LinkedIn "in" mark in LinkedIn blue; a white plate behind the knock-outs keeps it legible on the dark theme. */
function LinkedInMark() {
  return (
    <svg viewBox="0 0 24 24" className="size-[18px]" aria-hidden focusable="false">
      <rect x="2" y="2" width="20" height="20" rx="2" fill="#fff" />
      <path
        fill="#0A66C2"
        d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"
      />
    </svg>
  )
}

const MARKS: Record<ProviderKey, () => React.ReactElement> = { google: GoogleMark, linkedin: LinkedInMark }

/** False only when the project's public settings say the provider is switched off; any failure to read = true. */
async function providerSwitchedOn(provider: ProviderKey): Promise<boolean> {
  try {
    const url = process.env.NEXT_PUBLIC_SUPABASE_URL
    const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY
    if (!url || !key) return true
    const res = await fetch(`${url}/auth/v1/settings`, { headers: { apikey: key }, cache: 'no-store' })
    if (!res.ok) return true
    const body = (await res.json()) as { external?: Record<string, unknown> }
    return body.external?.[PROVIDERS[provider].id] !== false
  } catch {
    return true
  }
}

export function SocialSignIn({
  from,
  next,
  providers = enabledProviders(),
}: {
  from: AuthFrom
  /** Already validated (resolveNext); '' when there is none. */
  next: string
  /** Defaults to the build-time flags; tests pass an explicit list. */
  providers?: ProviderKey[]
}) {
  const [pending, setPending] = useState<ProviderKey | null>(null)
  // Back from the provider can restore this page from the back/forward cache with `pending` still set.
  useEffect(() => {
    const onShow = (e: PageTransitionEvent) => {
      if (e.persisted) setPending(null)
    }
    window.addEventListener('pageshow', onShow)
    return () => window.removeEventListener('pageshow', onShow)
  }, [])
  const [error, setError] = useState('')

  if (providers.length === 0) return null

  const start = async (provider: ProviderKey) => {
    setError('')
    setPending(provider)
    if (next) setNextCookie(next)
    if (!(await providerSwitchedOn(provider))) {
      setError(oauthErrorMessage('oauth_unavailable', provider, providers) ?? oauthStartFailedMessage(provider))
      setPending(null)
      return
    }
    try {
      const { error: oauthError } = await createSupabaseClient().auth.signInWithOAuth({
        provider: PROVIDERS[provider].id,
        options: { redirectTo: oauthRedirectTo(window.location.origin, provider, from, next) },
      })
      if (oauthError) {
        console.warn('[oauth] start failed', oauthError.name)
        setError(oauthStartFailedMessage(provider))
        setPending(null)
      }
      // On success the browser is already navigating to the provider; `pending` stays set until the page unloads.
    } catch (err) {
      console.warn('[oauth] start failed', (err as { name?: string })?.name)
      setError(oauthStartFailedMessage(provider))
      setPending(null)
    }
  }

  return (
    <div data-social-signin="">
      <div className="space-y-2.5">
        {providers.map((provider) => {
          const Mark = MARKS[provider]
          const label = `Continue with ${PROVIDERS[provider].label}`
          return (
            <Button
              key={provider}
              type="button"
              variant="outline"
              size="lg"
              className="w-full text-[0.9375rem]"
              data-provider={provider}
              disabled={pending !== null}
              aria-busy={pending === provider || undefined}
              onClick={() => void start(provider)}
            >
              {pending === provider ? <Loader2 className="size-[18px] animate-spin" aria-hidden /> : <Mark />}
              <span>{label}</span>
            </Button>
          )
        })}
      </div>
      {error && <AuthError message={error} className="mt-3" />}
      <AuthTerms variant={from === 'signup' ? 'signup' : 'login'} />
      <div className="my-5 flex items-center gap-3 text-[0.8125rem] text-fg-subtle" role="separator" aria-label="or use your email">
        <span className="h-px flex-1 bg-border" aria-hidden />
        <span aria-hidden>or use your email</span>
        <span className="h-px flex-1 bg-border" aria-hidden />
      </div>
    </div>
  )
}
