// src/app/conferences/page.tsx
//
// Server component: resolves the FIRST page straight from `queryDirectory`/
// `queryFacets` (or the dev fixture — see directory-source.ts) using the
// incoming `searchParams`, so the directory is fast and indexable on first
// load. Every filter/sort/page change after that is handled client-side by
// DirectoryClient, which re-fetches via /api/directory and keeps the URL in
// sync. Gated: middleware sends signed-out visitors to /auth/login?next=...,
// and the page re-checks the session itself (defence in depth) and is noindex (event detail pages stay the public, indexable surface).

import { SITE_NAME } from '@/lib/site'
import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'
import { redirect } from 'next/navigation'
import { loginHrefFor, logGetUserError } from '@/lib/auth/gate'
import { parseDirectoryUrl } from '@/lib/directory-url'
import { serverDirectoryFilters } from '@/lib/directory-query'
import { resolveDirectory, wantsFixture } from '@/lib/directory-source'
import { parseDirectoryView } from '@/lib/for-you'
import { resolveForYou } from '@/lib/for-you-query'
import { DirectoryClient } from '@/components/directory/DirectoryClient'
import { fetchUserGrade } from '@/lib/user-grade'

export const metadata = {
  title: `Conference directory — ${SITE_NAME}`,
  description: 'Search medical conferences, courses and CPD opportunities by specialty, date, format, price and society.',
  robots: { index: false, follow: false },
}

export default async function ConferencesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>
}) {
  const rawParams = await searchParams
  const urlParams = new URLSearchParams()
  for (const [key, value] of Object.entries(rawParams)) {
    if (value == null) continue
    urlParams.set(key, Array.isArray(value) ? value.join(',') : value)
  }

  // The URL's own filters go to the client (sort=nearest included: the list sorts by distance on the device); every
  // server read uses `filters`, where sort=nearest is exactly sort=date (ATLAS-P2-T2: no distance, no location here).
  const urlFilters = parseDirectoryUrl(urlParams)
  const filters = serverDirectoryFilters(urlFilters)
  const fixture = wantsFixture(urlParams)

  // Session-gated directory (middleware); request cookies are forwarded so
  // reads run as the signed-in user. A server component can't set cookies,
  // so getAll-only is correct.
  const cookieStore = await cookies()
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    { cookies: { getAll: () => cookieStore.getAll(), setAll: () => {} } }
  )

  const { data: { user }, error: userError } = await supabase.auth.getUser()
  logGetUserError('conferences', userError)
  if (!user) redirect(loginHrefFor('/conferences', rawParams))

  // UX Brief E §2: the grade read runs alongside the directory query ("from £X for <grade>"); never throws.
  const grade = fetchUserGrade(supabase, user.id)

  // "For you" (UX Brief E §1) only on an explicit ?view=foryou; All stays the default and its path is unchanged.
  const view = parseDirectoryView(urlParams)
  if (view === 'foryou') {
    let result: Awaited<ReturnType<typeof resolveForYou>> | null = null
    try {
      result = await resolveForYou(supabase, user.id, filters, { fixture, wantFacets: true, withHeadlines: true, grade })
    } catch (err) {
      console.error('[conferences] for you unavailable', err instanceof Error ? err.message : err)
    }
    return result ? (
      <DirectoryClient
        initialFilters={urlFilters}
        initialView="foryou"
        initialData={{ rows: result.page.rows, total: result.page.total, page: result.page.page, pageSize: result.page.pageSize, facets: result.facets, forYou: result.forYou }}
        fixture={fixture || result.usedFixture}
      />
    ) : (
      <DirectoryClient
        initialFilters={urlFilters}
        initialView="foryou"
        initialData={{ rows: [], total: 0, page: 1, pageSize: filters.pageSize, facets: null, forYou: null }}
        initialError="We couldn’t load the events picked for you."
        fixture={fixture}
      />
    )
  }

  const { page, facets, usedFixture } = await resolveDirectory(supabase, filters, { fixture, wantFacets: true, withHeadlines: true, grade })

  return (
    <DirectoryClient
      initialFilters={urlFilters}
      initialData={{ rows: page.rows, total: page.total, page: page.page, pageSize: page.pageSize, facets }}
      fixture={fixture || usedFixture}
    />
  )
}
