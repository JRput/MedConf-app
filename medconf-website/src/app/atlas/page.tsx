// src/app/atlas/page.tsx
// The Atlas: a full-screen globe of every upcoming in-person and hybrid event (UX_ROADMAP/ATLAS_PLAN.md).
//
// Public since Atlas Phase 2 (ticket ATLAS-P2-T1; plan §9 decision 2, §11):
//  - signed in: the full Atlas, unchanged. Its map data comes from /api/atlas, which refuses signed-out requests;
//    nothing from atlas_data() is rendered into this HTML.
//  - signed out: the TEASER. This page calls public.atlas_preview() (anon-executable, SECURITY DEFINER, places and
//    counts only — no event names, ids, dates, fees, CPD or abstract status) and passes the parsed result to the client
//    as props, so the teaser never requests anything. atlas_data() and /api/atlas are never called for a signed-out
//    visitor. A failed call shows a calm "The map isn't available right now" with the way in.
//    The preview is the same for every anonymous visitor, so it is fetched with a cookie-less client and shared for ten
//    minutes (lib/atlas-preview-cache.ts, F-ATLAS-P2 #2); errors are never cached. The signed-in branch is untouched.
//
// Indexing (Level-2 decision, ATLAS-P2-T1 report): indexable, canonical /atlas. A crawler is signed out, so it only ever
// sees the teaser, which holds nothing the homepage does not already show (places and counts).

import type { Metadata } from 'next'
import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'
import { SITE_NAME } from '@/lib/site'
import { loginHrefFor, logGetUserError } from '@/lib/auth/gate'
import { signUpHref } from '@/lib/auth/urls'
import { safeNextPath } from '@/lib/auth/password'
import { AtlasApp } from '@/components/atlas/AtlasApp'
import { AtlasTeaser } from '@/components/atlas/AtlasTeaser'
import { AtlasTeaserTopBar, AtlasTeaserUnavailable } from '@/components/atlas/AtlasTeaserParts'
import { getAtlasPreview } from '@/lib/atlas-preview-cache'
import { parseAtlasUrl } from '@/lib/atlas/url'

const DESCRIPTION = 'Every upcoming medical conference and course on one globe: see where events are, city by city.'

export const metadata: Metadata = {
  title: `Atlas — ${SITE_NAME}`,
  description: DESCRIPTION,
  alternates: { canonical: '/atlas' },
  openGraph: { title: `Atlas — ${SITE_NAME}`, description: DESCRIPTION, url: '/atlas', type: 'website', siteName: SITE_NAME },
  robots: { index: true, follow: true },
}

export default async function AtlasPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>
}) {
  const rawParams = await searchParams
  const cookieStore = await cookies()
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    { cookies: { getAll: () => cookieStore.getAll(), setAll: () => {} } }
  )
  const { data: { user }, error: userError } = await supabase.auth.getUser()
  logGetUserError('atlas', userError)

  // The shared-link state (filters, month, city, camera) is read on the server too, so the first render matches.
  const query = new URLSearchParams()
  for (const [k, v] of Object.entries(rawParams)) {
    if (typeof v === 'string') query.set(k, v)
    else if (Array.isArray(v) && v.length) query.set(k, v[0])
  }

  if (user) return <AtlasApp initialQuery={query.toString()} />

  // Signed out: the teaser. Sign in / sign up come back to this same address (validated by safeNextPath).
  const signInHref = loginHrefFor('/atlas', query)
  const qs = query.toString()
  const next = safeNextPath(qs ? `/atlas?${qs}` : '/atlas', '/atlas')
  const signUp = signUpHref(next)

  // Shared ten-minute copy from a cookie-less client (never this request's own client); null = the call failed.
  const preview = await getAtlasPreview()
  if (!preview) {
    return (
      <div className="atlas-root fixed inset-0 isolate overflow-hidden bg-bg text-fg">
        <AtlasTeaserTopBar signInHref={signInHref} signUpHref={signUp} />
        <AtlasTeaserUnavailable signInHref={signInHref} signUpHref={signUp} />
      </div>
    )
  }

  const shared = parseAtlasUrl(query)
  return <AtlasTeaser preview={preview} signInHref={signInHref} signUpHref={signUp} initialCity={shared.city} initialCamera={shared.camera} />
}
