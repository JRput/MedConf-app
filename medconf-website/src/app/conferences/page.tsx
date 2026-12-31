// src/app/conferences/page.tsx
//
// Server component: resolves the FIRST page straight from `queryDirectory`/
// `queryFacets` (or the dev fixture — see directory-source.ts) using the
// incoming `searchParams`, so the directory is fast and indexable on first
// load. Every filter/sort/page change after that is handled client-side by
// DirectoryClient, which re-fetches via /api/directory and keeps the URL in
// sync. Signed out, the plain address shows the public browse page (PublicDirectory); with a search or a filter the
// middleware sends visitors to /auth/login?next=..., and the page re-checks the session itself (defence in depth).

import type { Metadata } from 'next'
import { SITE_NAME } from '@/lib/site'
import { SHARE_OG_IMAGES, SHARE_TWITTER_IMAGES } from '@/app/share-image'
import { todayIso } from '@/lib/calendar'
import { getBrowsePreview } from '@/lib/home-preview-cache'
import { PublicDirectory } from '@/components/directory/PublicDirectory'
import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'
import { redirect } from 'next/navigation'
import { isPublicBrowse, loginHrefFor, logGetUserError } from '@/lib/auth/gate'
import { parseDirectoryUrl } from '@/lib/directory-url'
import { serverDirectoryFilters } from '@/lib/directory-query'
import { resolveDirectory, wantsFixture } from '@/lib/directory-source'
import { parseDirectoryView } from '@/lib/for-you'
import { resolveForYou } from '@/lib/for-you-query'
import { DirectoryClient } from '@/components/directory/DirectoryClient'
import { fetchUserGrade } from '@/lib/user-grade'

type SearchParams = Promise<Record<string, string | string[] | undefined>>

/** The plain address is the public browse page (what search engines see); a search or filter is the members' list. */
export async function generateMetadata({ searchParams }: { searchParams: SearchParams }): Promise<Metadata> {
  const open = isPublicBrowse('/conferences', Object.keys(await searchParams))
  const title = 'Medical conferences, courses and CPD events by specialty'
  const description = 'Browse upcoming medical conferences, courses and CPD events by specialty, and see which are accepting abstracts now.'
  if (!open) return { title: `Conference directory — ${SITE_NAME}`, robots: { index: false, follow: false } }
  return {
    title: `${title} — ${SITE_NAME}`,
    description,
    alternates: { canonical: '/conferences' },
    openGraph: { title, description, url: '/conferences', type: 'website', siteName: SITE_NAME, images: SHARE_OG_IMAGES },
    twitter: { card: 'summary_large_image', title, description, images: SHARE_TWITTER_IMAGES },
  }
}

export default async function ConferencesPage({
  searchParams,
}: {
  searchParams: SearchParams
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
  if (!user) {
    if (!isPublicBrowse('/conferences', Object.keys(rawParams))) redirect(loginHrefFor('/conferences', rawParams))
    return <PublicDirectory preview={await getBrowsePreview()} today={todayIso()} />
  }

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
