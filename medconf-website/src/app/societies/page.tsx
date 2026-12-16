// src/app/societies/page.tsx
// "Browse by society" — the replacement for the old 44-pill source wall (see
// ../../../../reports/website-audit/ux.md #2). Grid of tiles grouped by kind
// (Royal Colleges & Faculties / International societies / Specialist
// societies / Medical defence), each linking into the directory pre-filtered
// to that society. Gated: middleware sends signed-out visitors to
// /auth/login?next=/societies; the page re-checks the session itself (defence in depth) and is noindex.

import Link from 'next/link'
import { createServerClient } from '@supabase/ssr'
import { cookies } from 'next/headers'
import { redirect } from 'next/navigation'
import { loginHrefFor, logGetUserError } from '@/lib/auth/gate'
import { ArrowRight, Building2, Globe2, Shield, Stethoscope } from 'lucide-react'
import { resolveDirectory, getSocietyNextDates, wantsFixture } from '@/lib/directory-source'
import { societiesByKind, type SocietyKind } from '@/lib/taxonomy/societies'
import { formatDateRange } from '@/lib/format'
import { FollowButton } from '@/components/societies/FollowButton'
import { FlagIcon } from '@/components/admin/FlagIcon'

export const metadata = {
  title: 'Societies — MedConf',
  description: 'Browse medical conferences and CPD by royal college, faculty, specialist society or international congress.',
  robots: { index: false, follow: false },
}

const KIND_META: Record<SocietyKind, { label: string; Icon: typeof Building2 }> = {
  'royal-college': { label: 'Royal Colleges & Faculties', Icon: Building2 },
  faculty: { label: 'Royal Colleges & Faculties', Icon: Building2 },
  specialist: { label: 'Specialist societies', Icon: Stethoscope },
  international: { label: 'International societies', Icon: Globe2 },
  defence: { label: 'Medical defence', Icon: Shield },
  other: { label: 'Other', Icon: Building2 },
}
const KIND_ORDER: SocietyKind[] = ['royal-college', 'international', 'specialist', 'defence', 'other']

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

  return (
    <div className="mx-auto max-w-[1180px] px-4 pb-20 sm:px-6">
      <header className="border-b border-border py-6">
        <h1 className="type-h1 text-fg-strong">Browse by society</h1>
        <p className="mt-1.5 max-w-2xl text-[0.8125rem] text-fg-muted">
          Every royal college, faculty, specialist society and international congress MedConf tracks. Pick one to see
          just its events, or follow it to get its new events in your daily alerts.
        </p>
        {usedFixture && <p className="mt-2 type-mono-label text-warn-text">Showing sample data — live counts will appear once connected.</p>}
      </header>

      <div className="space-y-10 pt-8">
        {KIND_ORDER.filter((kind) => grouped[kind]?.length).map((kind) => {
          const { label, Icon } = KIND_META[kind]
          // 'faculty' folds into the same heading as 'royal-college' — skip a duplicate section.
          if (kind === 'faculty') return null
          const list = kind === 'royal-college' ? [...grouped['royal-college'], ...grouped.faculty].sort((a, b) => a.name.localeCompare(b.name)) : grouped[kind]

          return (
            <section key={kind}>
              <h2 className="type-mono-label mb-3 flex items-center gap-2 text-fg-subtle">
                <Icon className="size-4" aria-hidden />
                {label}
                <span className="text-fg-subtle">· {list.length}</span>
              </h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {list.map((s) => {
                  const count = facets?.society[s.short] ?? 0
                  const next = nextDates[s.short]
                  return (
                    <div
                      key={s.short}
                      className="group relative flex flex-col gap-2 rounded-lg border border-border bg-surface p-4 transition-colors duration-150 hover:bg-surface-hover has-[h3_a:focus-visible]:ring-2 has-[h3_a:focus-visible]:ring-ring has-[h3_a:focus-visible]:ring-offset-2 has-[h3_a:focus-visible]:ring-offset-bg"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <h3 className="text-[0.9375rem] font-medium leading-snug text-fg-strong">
                          {/* The whole tile opens the society's events; the Follow button sits above that link. */}
                          <Link
                            href={`/conferences?society=${encodeURIComponent(s.short)}`}
                            className="outline-none after:absolute after:inset-0 after:rounded-lg after:content-['']"
                          >
                            {s.name}
                          </Link>
                        </h3>
                        <ArrowRight className="size-4 shrink-0 text-fg-subtle transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-brand-text" aria-hidden />
                      </div>
                      <p className="type-mono-label text-fg-subtle">{s.country}</p>
                      <div className="mt-auto flex items-end justify-between gap-3">
                        <p className="text-[0.8125rem] text-fg-muted">
                          {count} upcoming event{count === 1 ? '' : 's'}
                          {next && <span> · next {formatDateRange(next, null)}</span>}
                        </p>
                        <div className="flex shrink-0 items-center gap-1">
                          {/* Admin-only: flag the whole society (renders nothing for everyone else) */}
                          <FlagIcon kind="society" society={s.short} name={s.name} />
                          <FollowButton code={s.short} name={s.name} next="/societies" />
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            </section>
          )
        })}
      </div>
    </div>
  )
}
