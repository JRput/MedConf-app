// src/app/societies/page.tsx
// "Browse by society" — the replacement for the old 44-pill source wall (see
// ../../../../reports/website-audit/ux.md #2). Grid of tiles grouped by kind
// (Royal Colleges & Faculties / International societies / Specialist
// societies / Medical defence), each linking into the directory pre-filtered
// to that society. Gated: middleware sends signed-out visitors to
// /auth/login?next=/societies; the page re-checks the session itself (defence in depth) and is noindex.

import { SITE_NAME } from '@/lib/site'
import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'
import { redirect } from 'next/navigation'
import { loginHrefFor, logGetUserError } from '@/lib/auth/gate'
import { resolveDirectory, getSocietyNextDates, wantsFixture } from '@/lib/directory-source'
import { societiesByKind } from '@/lib/taxonomy/societies'
import { formatDateRange } from '@/lib/format'
import { PageHeading } from '@/components/account/PageHeading'
import { SocietiesBrowser } from '@/components/societies/SocietiesBrowser'
import { kindGroup, type BrowseSociety } from '@/components/societies/browse'

export const metadata = {
  title: `Societies — ${SITE_NAME}`,
  description: 'Browse medical conferences and CPD by royal college, faculty, specialist society or international congress.',
  robots: { index: false, follow: false },
}

export default async function SocietiesPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>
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
  if (!user) redirect(loginHrefFor('/societies', rawParams))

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
