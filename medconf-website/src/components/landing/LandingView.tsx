// src/components/landing/LandingView.tsx
//
// The body of the public specialty and society pages (UX Brief E §5). Server component, no hooks. Built
// ONLY from LandingEvent (lib/landing.ts: id, name, dates, city, country, format, type, society), so fees,
// CPD points and deadlines cannot reach the page: they are never fetched. Each row links to the event's
// public teaser page. Ticket R-T4: the next events (landingShown: 10 to 20); when the subject has more, LandingTeaser adds
// five blurred placeholder rows and the sign-in card ("N more … events in the next 12 months — …").

import { SITE_NAME } from '@/lib/site'
import Link from 'next/link'
import { ChevronRight } from 'lucide-react'
import { formatDateRange } from '@/lib/format'
import { societyInfo } from '@/lib/taxonomy/societies'
import { groupByMonth, placeLine, type LandingEvent } from '@/lib/landing'
import { FormatBadge } from '@/components/domain/FormatBadge'
import { MayBeCancelledTag } from '@/components/domain/MayBeCancelledTag'
import { LandingCta } from '@/components/landing/LandingCta'
import { LandingTeaser } from '@/components/landing/LandingTeaser'
import { FlagIcon } from '@/components/admin/FlagIcon'
import { AnimatedNumber } from '@/components/motion/AnimatedNumber'
import { Reveal } from '@/components/motion/Reveal'

const TYPE_LABEL: Record<string, string> = {
  conference: 'Conference',
  course: 'Course',
  workshop: 'Workshop',
  degree: 'Degree',
}

const HOVER = 'hover-fine:hover:bg-surface-hover'
const LINK =
  'rounded-sm text-brand-text underline-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-ring [@media(hover:hover)_and_(pointer:fine)]:hover:underline'

export function LandingView({
  heading,
  crumb,
  intro,
  subtitle,
  headerSlot,
  events,
  today,
  pagePath,
  directoryHref,
  emptyText,
  unavailable = false,
  showSociety,
  jsonLd,
  related,
  moreText = null,
  total,
}: {
  heading: string
  /** Last breadcrumb label (the specialty or society). */
  crumb: string
  intro: string
  /** Society pages: full name, kind and country. */
  subtitle?: React.ReactNode
  /** Reserved for the signed-in Follow button (Brief E §3). */
  headerSlot?: React.ReactNode
  events: LandingEvent[]
  /** YYYY-MM-DD: running events are listed under the current month. */
  today: string
  /** This page's own path, used as the sign-up `next`. */
  pagePath: string
  directoryHref: string
  emptyText: string
  /** True when the list could not be read (function missing): shows a neutral notice, never the empty-state copy. */
  unavailable?: boolean
  /** Specialty pages show each event's society; society pages do not repeat it. */
  showSociety: boolean
  /** Pre-serialised JSON-LD, or null when there is nothing to describe. */
  jsonLd: string | null
  related?: { title: string; links: Array<{ href: string; label: string }> }
  /**
   * The owner's sign-in sentence when the subject has more events than are listed (buildLandingModel.moreText);
   * null when every event is listed (no blurred rows, the usual LandingCta).
   */
  moreText?: string | null
  /**
   * How many events the subject has in the next 12 months (buildLandingModel.total, the count the page already
   * states in its intro). Shown beside the heading; nothing else is added.
   */
  total?: number
}) {
  const groups = groupByMonth(events, today)
  const teaser = !unavailable && groups.length > 0 && !!moreText

  return (
    <div className="min-h-[calc(100vh-4rem)] bg-bg">
      <div className="mx-auto max-w-[1180px] px-4 py-6 sm:px-6 sm:py-10">
        <nav aria-label="Breadcrumb" className="mb-3 flex min-w-0 items-center gap-1.5 type-mono-label text-fg-muted">
          <Link href="/" className={`inline-flex min-h-11 shrink-0 items-center ${LINK} text-fg-muted`}>
            Home
          </Link>
          <ChevronRight className="size-3.5 shrink-0 text-fg-subtle" aria-hidden />
          <span className="truncate text-fg-subtle" aria-current="page">
            {crumb}
          </span>
        </nav>

        <div className="max-w-3xl space-y-8">
          <header className="space-y-3 border-b border-border pb-8">
            {/*
              Header band, as a homepage section title: the h1 keeps the full SEO heading (type-title, sentence case as
              written) and the count the page already shows in its intro follows as a bracketed mono chip, counted up
              once if it starts below the fold. The one bold thing on the page is the title.
            */}
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-3">
              <h1 className="type-title text-fg-strong">
                {heading}
              </h1>
              {!unavailable && typeof total === 'number' && total > 0 && (
                <p className="chip-bracket sm:whitespace-nowrap">
                  <span>
                    <AnimatedNumber value={total} countUpOnView /> {total === 1 ? 'event' : 'events'} in 12 months
                  </span>
                </p>
              )}
            </div>
            {subtitle}
            {headerSlot}
            {intro && <p className="type-body text-fg-muted">{intro}</p>}
          </header>

          {unavailable ? (
            <section aria-label="List unavailable" className="rounded-2xl border border-dashed border-border px-5 py-6" data-testid="landing-unavailable">
              <p className="type-body text-fg-muted">This list is unavailable right now — please try again shortly.</p>
            </section>
          ) : groups.length === 0 ? (
            <section aria-label="No upcoming events" className="rounded-2xl border border-dashed border-border px-5 py-6">
              <p className="type-body text-fg-muted">{emptyText}</p>
              <p className="mt-3 type-small">
                <Link href="/" className={LINK}>
                  See what is on across {SITE_NAME}
                </Link>
              </p>
            </section>
          ) : (
            <div className="space-y-8">
              {groups.map((g) => (
                <section key={g.key} aria-labelledby={`month-${g.key}`} className="space-y-3">
                  {/* Month labels stick under the header while their own events scroll past */}
                  <h2 id={`month-${g.key}`} className="sticky top-16 z-10 -mx-1 flex flex-wrap items-baseline gap-x-3 bg-bg px-1 py-2">
                    <span className="type-heading text-fg-strong">{g.label}</span>
                    {/* A per-month count of the listed rows would read as the month's total: only on a full list. */}
                    {!teaser && (
                      <span className="chip-bracket">
                        {g.events.length} {g.events.length === 1 ? 'event' : 'events'}
                      </span>
                    )}
                  </h2>
                  {/* Rows rise in 40 ms apart the first time the list scrolls into view (nothing on screen at load moves) */}
                  <Reveal as="ul" stagger className="overflow-hidden rounded-2xl border border-border bg-surface">
                    {g.events.map((e) => {
                      const society = showSociety && e.society ? (societyInfo(e.society)?.short ?? e.society) : null
                      return (
                        <li key={e.id} className="flex items-center border-b border-border-subtle last:border-b-0">
                          <Link
                            href={`/conferences/${e.id}`}
                            className={`group flex min-h-[4rem] min-w-0 flex-1 items-center justify-between gap-4 px-4 py-3 transition-colors duration-150 outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset ${HOVER}`}
                          >
                            <span className="min-w-0">
                              <span className="block text-[0.9375rem] leading-snug font-medium text-fg-strong">{e.conference_name}</span>
                              <span className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.8125rem] text-fg-muted">
                                <span className="type-numeric">{formatDateRange(e.start_date, e.end_date)}</span>
                                <span aria-hidden>·</span>
                                <span>{placeLine(e)}</span>
                                {e.event_type && TYPE_LABEL[e.event_type] && (
                                  <>
                                    <span aria-hidden>·</span>
                                    <span>{TYPE_LABEL[e.event_type]}</span>
                                  </>
                                )}
                                {e.event_format && e.event_format !== 'online' && (
                                  <>
                                    <span aria-hidden>·</span>
                                    <FormatBadge format={e.event_format} size="md" />
                                  </>
                                )}
                                {society && (
                                  <>
                                    <span aria-hidden>·</span>
                                    <span className="font-medium text-fg">{society}</span>
                                  </>
                                )}
                                <MayBeCancelledTag show={e.may_be_cancelled} />
                              </span>
                            </span>
                            <ChevronRight
                              className="size-4 shrink-0 text-fg-subtle transition-transform duration-200 ease-[var(--ease-out)] motion-reduce:transition-none hover-fine:group-hover:translate-x-1"
                              aria-hidden
                            />
                          </Link>
                          {/* Admin-only flag (client component: renders nothing for everyone else) */}
                          <FlagIcon kind="event" conferenceId={e.id} name={e.conference_name} className="mr-2" />
                        </li>
                      )
                    })}
                  </Reveal>
                </section>
              ))}
              {teaser && <LandingTeaser text={moreText!} next={directoryHref} />}
            </div>
          )}

          <LandingCta next={pagePath} directoryHref={directoryHref} teaserShown={teaser} />

          {related && related.links.length > 0 && (
            <nav aria-label={related.title} className="space-y-3 border-t border-border-subtle pt-6">
              <h2 className="chip-bracket">{related.title}</h2>
              <ul className="flex flex-wrap gap-2">
                {related.links.map((l) => (
                  <li key={l.href}>
                    <Link
                      href={l.href}
                      className="inline-flex min-h-11 items-center rounded-full border border-border-strong bg-surface px-4 type-small text-fg outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring hover-fine:hover:bg-surface-hover"
                    >
                      {l.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
          )}
        </div>
      </div>
      {jsonLd && <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd }} />}
    </div>
  )
}
