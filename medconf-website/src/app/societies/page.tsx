// src/app/societies/page.tsx
// "Browse by society" — the replacement for the old 44-pill source wall (see
// ../../../../reports/website-audit/ux.md #2). Grid of tiles grouped by kind
// (Royal Colleges & Faculties / International societies / Specialist
// societies / Medical defence), each linking into the directory pre-filtered
// to that society. Signed out, the plain address lists the same societies linking to their public pages
// (PublicSocieties); any other query goes to sign-in.

import type { Metadata } from 'next'
import { SITE_NAME } from '@/lib/site'
import { SHARE_OG_IMAGES, SHARE_TWITTER_IMAGES } from '@/app/share-image'
import { getBrowsePreview } from '@/lib/home-preview-cache'
import { PublicSocieties } from '@/components/societies/PublicSocieties'
import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'
import { redirect } from 'next/navigation'
import { isPublicBrowse, loginHrefFor, logGetUserError } from '@/lib/auth/gate'
import { resolveDirectory, getSocietyNextDates, wantsFixture } from '@/lib/directory-source'
import { societiesByKind } from '@/lib/taxonomy/societies'
import { formatDateRange } from '@/lib/format'
import { PageHeading } from '@/components/account/PageHeading'
import { SocietiesBrowser } from '@/components/societies/SocietiesBrowser'
import { kindGroup, type BrowseSociety } from '@/components/societies/browse'

type SearchParams = Promise<Record<string, string | string[] | undefined>>

export async function generateMetadata({ searchParams }: { searchParams: SearchParams }): Promise<Metadata> {
  const open = isPublicBrowse('/societies', Object.keys(await searchParams))
  const title = 'Medical societies and royal colleges: conferences and events'
  const description = 'Browse medical conferences and CPD by royal college, faculty, specialist society or international congress.'
  if (!open) return { title: `Societies — ${SITE_NAME}`, robots: { index: false, follow: false } }
  return {
    title: `${title} — ${SITE_NAME}`,
    description,
    alternates: { canonical: '/societies' },
    openGraph: { title, description, url: '/societies', type: 'website', siteName: SITE_NAME, images: SHARE_OG_IMAGES },
    twitter: { card: 'summary_large_image', title, description, images: SHARE_TWITTER_IMAGES },
  }
}

export default async function SocietiesPage({
  searchParams,
}: {
  searchParams: SearchParams
}) {
  const rawParams = await searchParams
  const urlParams = new URLSearchParams()
  for (const [key, value] of Object.entries(rawParams)) {
    if (value != null) urlParams.set(key, Array.isArray(value) ? value.join(',') : value)
  }
  const fixture = wantsFixture(urlParams)

  const cookieStore = await cookies()
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    { cookies: { getAll: () => cookieStore.getAll(), setAll: () => {} } }
  )

  const { data: { user }, error: userError } = await supabase.auth.getUser()
  logGetUserError('societies', userError)
  if (!user) {
    if (!isPublicBrowse('/societies', Object.keys(rawParams))) redirect(loginHrefFor('/societies', rawParams))
    return <PublicSocieties preview={await getBrowsePreview()} />
  }

  const [{ facets, usedFixture }, nextDates] = await Promise.all([
    resolveDirectory(supabase, {}, { fixture, wantFacets: true }),
    getSocietyNextDates(supabase, { fixture }),
  ])

  // 'Community' (user-submitted events) is a directory chip, not a society.
  const grouped = Object.fromEntries(
    Object.entries(societiesByKind(Object.keys(facets?.society ?? {}))).map(([kind, list]) => [kind, list.filter((s) => s.short !== 'Community')])
  ) as ReturnType<typeof societiesByKind>

  // The same societies and counts as before, flattened for the client list (A–Z index + kind filter).
  const items: BrowseSociety[] = (Object.entries(grouped) as Array<[keyof typeof grouped, (typeof grouped)[keyof typeof grouped]]>).flatMap(([kind, list]) =>
    list.map((s) => {
      const next = nextDates[s.short]
      return {
        short: s.short,
        name: s.name,
        country: s.country,
        group: kindGroup(kind),
        count: facets?.society[s.short] ?? 0,
        next: next ? formatDateRange(next, null) : null,
      }
    })
  )

  return (
    <div className="mx-auto max-w-[1180px] px-4 pb-20 sm:px-6">
      <header className="border-b border-border py-6">
        <PageHeading title="Browse by society" suffix={`${items.length} societies`} className="mb-0 sm:mb-0" />
        <p className="mt-1.5 max-w-2xl text-[0.8125rem] text-fg-muted">
          Every royal college, faculty, specialist society and international congress {SITE_NAME} tracks. Pick one to see
          just its events, or follow it to get its new events in your daily alerts.
        </p>
        {usedFixture && <p className="mt-2 type-mono-label text-warn-text">Showing sample data — live counts will appear once connected.</p>}
      </header>

      <SocietiesBrowser items={items} />
    </div>
  )
}
