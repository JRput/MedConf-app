// src/components/directory/PublicDirectory.tsx
//
// /conferences for a visitor who isn't signed in (owner, 30 Dec 2026): ways in to the public pages, with counts. Search
// and filters open sign-up. Places (UK, cities, international) join when their pages exist. Server component.

import Link from 'next/link'
import { ArrowRight, CalendarClock, Lock, Search } from 'lucide-react'
import { PageHeading } from '@/components/account/PageHeading'
import { InkGate } from '@/components/auth/InkGate'
import { SignInActions } from '@/components/auth/SignInPrompt'
import { DEADLINES_PATH, deadlinesYear } from '@/lib/abstract-deadlines'
import { signUpHref } from '@/lib/auth/urls'
import { landingSpecialty, landingTileCounts, specialtyPagePath } from '@/lib/landing'
import type { HomePreview } from '@/lib/preview'
import { SPECIALTY_PARENTS } from '@/lib/taxonomy/specialties'

const FOCUS = 'outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring hover-fine:hover:bg-surface-hover'
const TILE = `flex min-h-14 items-center justify-between gap-3 rounded-lg border border-border bg-surface px-4 py-3 ${FOCUS}`

export function PublicDirectory({ preview, today }: { preview: HomePreview | null; today: string }) {
  const parents = SPECIALTY_PARENTS.filter((p) => landingSpecialty(p.slug))
  const counts = Array.isArray(preview?.landing_specialties) ? landingTileCounts(preview.landing_specialties, parents.map((p) => p.slug)) : null
  const tiles = counts ? parents.filter((p) => (counts[p.slug] ?? 0) > 0) : parents
  return (
    <div className="mx-auto max-w-[1180px] px-4 pb-20 sm:px-6">
      <header className="border-b border-border py-6">
        <PageHeading title="Browse medical events" className="mb-0 sm:mb-0" />
        <Link href={signUpHref('/conferences')} className={`mt-4 flex min-h-12 max-w-2xl items-center gap-3 rounded-lg border border-border-strong bg-surface px-4 text-fg-muted ${FOCUS}`}>
          <Search className="size-5 shrink-0" aria-hidden />
          <span className="flex-1 truncate">Search every event</span>
          <span className="inline-flex shrink-0 items-center gap-1.5 text-[0.8125rem]">
            <Lock className="size-3.5" aria-hidden />
            Free account
          </span>
        </Link>
      </header>
      <div className="space-y-10 pt-8">
        <BigLink href={DEADLINES_PATH} title={`Abstract deadlines ${deadlinesYear(today)}`} text="Conferences accepting abstracts, soonest first" />
        <section aria-labelledby="by-specialty">
          <h2 id="by-specialty" className="type-poster-sm mb-4 text-fg-strong">
            By specialty
          </h2>
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {tiles.map((p) => (
              <li key={p.slug}>
                <Link href={specialtyPagePath(p.slug)} className={TILE}>
                  <span className="font-medium text-fg-strong">{p.label}</span>
                  {counts && (
                    <span className="type-numeric text-[0.8125rem] text-fg-muted">
                      {counts[p.slug]}
                      <span className="sr-only"> events</span>
                    </span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
          <Link href="/societies" className="mt-4 inline-flex min-h-11 items-center gap-1.5 rounded-md text-[0.9375rem] font-medium text-brand-text underline-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-ring hover-fine:hover:underline">
            Browse by society
            <ArrowRight className="size-4" aria-hidden />
          </Link>
        </section>
        <InkGate className="space-y-3">
          <p className="type-heading text-fg-strong">Search and filter everything with a free account</p>
          <p className="type-body text-fg-muted">See fees, CPD points and booking links, save events and get reminders.</p>
          <SignInActions next="/conferences" />
        </InkGate>
      </div>
    </div>
  )
}

function BigLink({ href, title, text }: { href: string; title: string; text: string }) {
  return (
    <Link href={href} className={`flex items-center gap-4 rounded-2xl border border-border bg-surface p-5 ${FOCUS}`}>
      <CalendarClock className="size-6 shrink-0 text-brand-text" aria-hidden />
      <span className="flex-1">
        <span className="block type-heading text-fg-strong">{title}</span>
        <span className="text-[0.875rem] text-fg-muted">{text}</span>
      </span>
      <ArrowRight className="size-4 shrink-0 text-fg-subtle" aria-hidden />
    </Link>
  )
}
