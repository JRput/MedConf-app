// src/app/abstract-deadlines/page.tsx
//
// Public page: conferences whose call for abstracts is open, soonest deadline first (owner, 30 Dec 2026). One fifth of
// them, 10 to 20 (public.public_abstract_deadlines, migration 20261231000001); the rest need a free account. How to
// submit stays on the members' event page. Rendered on each visit, no cookies.

import { cache } from 'react'
import type { Metadata } from 'next'
import Link from 'next/link'
import { ChevronRight } from 'lucide-react'
import { PageHeading } from '@/components/account/PageHeading'
import { LandingCta } from '@/components/landing/LandingCta'
import { LandingTeaser } from '@/components/landing/LandingTeaser'
import {
  DEADLINES_DIRECTORY_HREF,
  DEADLINES_PATH,
  daysLeftLabel,
  deadlinePlace,
  deadlinesByMonth,
  deadlinesYear,
  monthName,
  moreDeadlinesText,
} from '@/lib/abstract-deadlines'
import { todayIso } from '@/lib/calendar'
import { formatDateRange } from '@/lib/format'
import { fetchPublicDeadlines } from '@/lib/preview'
import { SITE_NAME } from '@/lib/site'
import { createSupabaseServerClient } from '@/lib/supabase-server'
import { SHARE_OG_IMAGES, SHARE_TWITTER_IMAGES } from '@/app/share-image'

/**
 * Rendered on each visit (one bounded database read). An hourly cached copy goes out once more after it has expired,
 * so a quiet page could greet its next visitor with deadlines or events that had passed days ago (owner, 30 Dec 2026).
 */
export const dynamic = 'force-dynamic'

const load = cache(async () => {
  const r = await fetchPublicDeadlines(createSupabaseServerClient())
  // Thrown: an error page tells search engines to come back, an empty list would not.
  if (r.status === 'error') throw new Error('public_abstract_deadlines failed')
  const today = todayIso()
  const data = r.status === 'ok' ? r.data : { rows: [], total: 0 }
  return { today, year: deadlinesYear(today), unavailable: r.status !== 'ok', total: data.total, rows: data.rows.filter((x) => x.abstract_deadline >= today) }
})

export async function generateMetadata(): Promise<Metadata> {
  const { year, rows } = await load()
  const title = `Medical conference abstract deadlines ${year}`
  const description = 'Medical conferences accepting abstracts now, soonest deadline first, with the closing date, specialty, dates and place of each meeting.'
  return {
    title: `${title} — ${SITE_NAME}`,
    description,
    alternates: { canonical: DEADLINES_PATH },
    openGraph: { title, description, url: DEADLINES_PATH, type: 'website', siteName: SITE_NAME, images: SHARE_OG_IMAGES },
    twitter: { card: 'summary_large_image', title, description, images: SHARE_TWITTER_IMAGES },
    ...(rows.length ? {} : { robots: { index: false, follow: true } }),
  }
}

export default async function AbstractDeadlinesPage() {
  const { today, year, rows, total, unavailable } = await load()
  const hidden = Math.max(0, total - rows.length)
  return (
    <div className="mx-auto max-w-[1180px] px-4 pb-20 sm:px-6">
      <header className="border-b border-border py-6">
        <PageHeading title={`Abstract deadlines ${year}`} suffix={total > 0 ? `${total} open` : undefined} className="mb-0 sm:mb-0" />
        <p className="mt-2 max-w-2xl type-body text-fg-muted">
          Medical conferences accepting abstracts, soonest deadline first.
          {hidden > 0 && ` The next ${rows.length} are listed below.`} Open one for its dates and place.
        </p>
      </header>
      <div className="max-w-3xl space-y-8 pt-6">
        {rows.length === 0 && (
          <p className="rounded-2xl border border-dashed border-border px-5 py-6 type-body text-fg-muted">
            {unavailable
              ? 'This list is unavailable right now. Please try again shortly.'
              : 'No conferences we track are accepting abstracts right now. New calls are added as organisers publish them.'}
          </p>
        )}
        {deadlinesByMonth(rows).map((g) => (
          <section key={g.key} aria-labelledby={`due-${g.key}`} className="space-y-3">
            <h2 id={`due-${g.key}`} className="type-heading py-1 text-fg-strong">
              {g.label}
            </h2>
            <ul className="overflow-hidden rounded-2xl border border-border bg-surface">
              {g.rows.map((r) => {
                const left = daysLeftLabel(r.abstract_deadline, today)
                return (
                  <li key={r.id} className="border-b border-border-subtle last:border-b-0">
                    <Link
                      href={`/conferences/${r.id}`}
                      className="flex min-h-[4rem] items-center gap-4 px-4 py-3 outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset hover-fine:hover:bg-surface-hover"
                    >
                      <time dateTime={r.abstract_deadline} className="w-14 shrink-0 text-center">
                        <span className="block type-title leading-none text-fg-strong">{Number(r.abstract_deadline.slice(8))}</span>{' '}
                        <span className="type-mono-label text-fg-muted">{monthName(r.abstract_deadline).slice(0, 3)}</span>
                      </time>
                      <span className="min-w-0 flex-1">
                        <span className="block text-[0.9375rem] leading-snug font-medium text-fg-strong">{r.conference_name}</span>
                        <span className="mt-1 block text-[0.8125rem] text-fg-muted">
                          {[r.specialty, deadlinePlace(r), r.start_date ? formatDateRange(r.start_date, r.end_date) : null].filter(Boolean).join(' · ')}
                        </span>
                        <span className="mt-1 block text-[0.8125rem] font-medium text-warn-text sm:hidden">{left}</span>
                      </span>
                      <span className="hidden shrink-0 text-[0.8125rem] font-medium text-warn-text sm:block">{left}</span>
                      <ChevronRight className="size-4 shrink-0 text-fg-subtle" aria-hidden />
                    </Link>
                  </li>
                )
              })}
            </ul>
          </section>
        ))}
        {hidden > 0 && rows.length > 0 && <LandingTeaser text={moreDeadlinesText(hidden)} next={DEADLINES_DIRECTORY_HREF} />}
        <LandingCta next={DEADLINES_DIRECTORY_HREF} directoryHref={DEADLINES_DIRECTORY_HREF} teaserShown={hidden > 0 && rows.length > 0} />
      </div>
    </div>
  )
}
