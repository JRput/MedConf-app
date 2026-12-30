'use client'

import * as React from 'react'
import Link from 'next/link'
import { ArrowRight, ArrowUpRight } from 'lucide-react'
import { cn } from '@/lib/utils'
import { locationLine, type DirectoryEvent } from '@/lib/directory'
import { formatDateRange, formatMoney } from '@/lib/format'
import { abstractStatus, informativeNote } from '@/lib/event/abstract-status'
import { deadlineCountdown, todayIso } from '@/lib/calendar'
import { downloadIcsFeed, icsFeedCount } from '@/lib/ics'
import { googleCalendarUrlForEvent } from '@/lib/calendar-links'
import { CalendarMenu } from '@/components/event/AddToCalendarMenu'
import { isCourseLike } from '@/lib/conference-helpers'
import { gradeShortName } from '@/lib/grade-pricing'
import { isMultiLocation, multiLocationLine, plural, undatedLabel } from '@/lib/courses/schedule'
import { Button } from '@/components/ui/button'
import { CpdLabel } from '@/components/domain/CpdLabel'
import { FormatBadge } from '@/components/domain/FormatBadge'
import { MayBeCancelledTag } from '@/components/domain/MayBeCancelledTag'
import { SaveToggle } from '@/components/domain/SaveToggle'
import { gradePriceCaption, gradePriceNote } from '@/components/domain/PriceLabel'
import { ExpandPanelIdContext } from '@/components/domain/EventRow'

/**
 * Kinetic D2: what a directory row shows when it expands in place. Built ONLY from the row's own DirectoryEvent (no
 * new query): key dates, a short fee summary, CPD and place, then the actions. Everything deeper (the full fee table,
 * sessions, abstracts) stays on the event page, one click away ("Open full page", "See all N prices").
 *
 *   ≥ 1024 px  two columns: dates + fees | details + actions
 *   below      one column, same order
 *
 * Fees never take more than four short lines, whatever the event publishes: the grade price, up to three headline
 * prices, then the overall price if there is room; the rest is "See all N prices" on the full page.
 */
/**
 * Links to the event page from a list whose ORDER says where the visitor is (the Nearest sort, F-ATLAS-P2 #1): never
 * prefetched (a prefetch of the nearest events' pages would tell the server the visitor's area) and opened without a
 * Referer (a full-page open would otherwise carry ?sort=nearest).
 */
export const PRIVATE_EVENT_LINK = { prefetch: false, referrerPolicy: 'no-referrer' } as const

export function EventSummaryCard({
  event,
  saved = false,
  onToggleSave,
  privateLinks = false,
  className,
}: {
  event: DirectoryEvent
  saved?: boolean
  onToggleSave?: (next: boolean) => void
  /** the list's order reveals the visitor's area (Nearest): PRIVATE_EVENT_LINK on every event-page link */
  privateLinks?: boolean
  className?: string
}) {
  const linkProps = privateLinks ? PRIVATE_EVENT_LINK : {}
  const dates = summaryKeyDates(event, todayIso())
  const where = summaryPlace(event)
  // An undated hub (local centres / no dates listed) has no real date to put in a calendar, whatever start_date holds.
  const canExport = !undatedLabel(event.scheduleType) && icsFeedCount([event]) > 0
  const organiser = safeExternalUrl(event.organiserUrl)

  return (
    <div
      className={cn(
        // One tonal step below the row (surface-muted), a hairline on top; on wide rows the text lines up with the title.
        'border-t border-border-subtle bg-surface-muted px-3 py-4 @row-sm:pr-4 @row-sm:pl-20',
        className
      )}
      data-testid="event-summary"
    >
      <div className="grid gap-x-8 gap-y-5 lg:grid-cols-2">
        <div className="min-w-0 space-y-5">
          {dates.length > 0 && (
            <dl className="flex flex-wrap gap-x-7 gap-y-3" aria-label="Key dates">
              {dates.map((d) => (
                <div key={d.key} className="min-w-0" data-key-date={d.key}>
                  <dt className="type-mono-label text-fg-subtle">{d.label}</dt>
                  <dd className="mt-1.5 type-numeric text-[0.875rem] font-medium text-fg">{d.value}</dd>
                  {d.sub && <dd className={cn('mt-0.5 text-[0.75rem]', d.tone ?? 'text-fg-muted')}>{d.sub}</dd>}
                </div>
              ))}
            </dl>
          )}

          <FeesSummary event={event} organiser={organiser} linkProps={linkProps} />
        </div>

        <div className="min-w-0 space-y-5">
          {(where || event.format || event.cpdAccredited || event.mayBeCancelled) && (
            <dl className="flex flex-wrap gap-x-7 gap-y-3">
              {(where || event.format) && (
                <div className="min-w-0">
                  <dt className="type-mono-label text-fg-subtle">Where</dt>
                  <dd className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[0.875rem] text-fg">
                    {event.format && <FormatBadge format={event.format} />}
                    {where && <span className="min-w-0">{where}</span>}
                  </dd>
                </div>
              )}
              {event.cpdAccredited && (
                <div>
                  <dt className="type-mono-label text-fg-subtle">CPD</dt>
                  <dd className="mt-1.5">
                    <CpdLabel accredited={event.cpdAccredited} points={event.cpdPoints} size="md" />
                  </dd>
                </div>
              )}
              {event.mayBeCancelled && (
                <div>
                  <dt className="sr-only">Status</dt>
                  <dd className="mt-1.5 flex flex-wrap items-center gap-2 text-[0.8125rem] text-fg-muted">
                    <MayBeCancelledTag show />
                    Check the organiser&apos;s site
                  </dd>
                </div>
              )}
            </dl>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <Button asChild className="h-11 grow sm:grow-0">
              <Link href={event.href} {...linkProps}>
                Open full page
                <ArrowRight aria-hidden />
              </Link>
            </Button>
            {organiser && (
              <Button asChild variant="outline" className="h-11">
                <a href={organiser} target="_blank" rel="noopener noreferrer">
                  Organiser site
                  <ArrowUpRight aria-hidden />
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
              </Button>
            )}
            {canExport && (
              <CalendarMenu
                google={googleCalendarUrlForEvent(event)}
                onDownload={() => downloadIcsFeed([event], icsName(event))}
                triggerClassName="xl:h-11"
              />
            )}
            <SaveToggle
              saved={saved}
              onToggle={onToggleSave}
              label={event.name}
              className="size-11 border border-border bg-surface hover-fine:hover:border-border-strong"
            />
          </div>
        </div>
      </div>
    </div>
  )
}

/** The most fee lines the summary shows (grade price, headline prices, overall price) before "See all". */
export const MAX_FEE_LINES = 4

function FeesSummary({
  event,
  organiser,
  linkProps,
}: {
  event: DirectoryEvent
  organiser: string | null
  linkProps: Partial<typeof PRIVATE_EVENT_LINK>
}) {
  // The list renders a row AND a compact card per event (one hidden by a container query), so the same summary can be
  // mounted twice: ids are scoped by the panel that holds it to stay unique on the page.
  const headingId = `${React.useContext(ExpandPanelIdContext) ?? `ev-sum-${event.id}`}-fees`
  const lines = feeLines(event)
  const n = event.tierCount
  const seeAll = n === 0 ? null : n === undefined ? 'See all prices' : n === 1 ? 'See the price details' : `See all ${n} prices`

  return (
    <section aria-labelledby={headingId}>
      <h4 id={headingId} className="type-mono-label text-fg-subtle">
        Fees
      </h4>
      {lines.length === 0 ? (
        <p className="mt-1.5 text-[0.875rem] text-fg-muted" data-fee-line="none">
          No published price
          {organiser && (
            <>
              {' · '}
              <a
                href={organiser}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-0.5 rounded-sm text-brand-text underline-offset-4 outline-none hover-fine:hover:underline focus-visible:ring-2 focus-visible:ring-ring"
              >
                check the organiser site
                <ArrowUpRight className="size-3.5" strokeWidth={1.75} aria-hidden />
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            </>
          )}
        </p>
      ) : (
        <ul className="mt-1.5 space-y-1">
          {lines.map((l) => (
            <li key={l.key} data-fee-line={l.kind} title={l.title ?? undefined} className="flex flex-wrap items-baseline gap-x-2 text-[0.875rem] leading-snug">
              <span className="text-fg-muted">{l.label}</span>
              <span className={cn('type-numeric font-medium', l.free ? 'text-ok-text' : 'text-fg')}>{l.value}</span>
              {l.note && <span className="text-[0.75rem] text-fg-subtle">{l.note}</span>}
            </li>
          ))}
        </ul>
      )}
      {seeAll && (lines.length > 0 || (n ?? 0) > 0) && (
        <Link
          href={feesHref(event)}
          {...linkProps}
          className="mt-2 inline-flex min-h-11 items-center gap-1 rounded-sm text-[0.8125rem] font-medium text-brand-text underline-offset-4 outline-none hover-fine:hover:underline focus-visible:ring-2 focus-visible:ring-ring"
        >
          {seeAll}
          <ArrowRight className="size-3.5" aria-hidden />
        </Link>
      )}
    </section>
  )
}

export interface FeeLine {
  key: string
  kind: 'grade' | 'headline' | 'overall'
  label: string
  value: string
  note: string | null
  free: boolean
  title?: string | null
}

/**
 * The fee lines, in order, at most MAX_FEE_LINES: (a) the signed-in user's grade price, (b) up to three headline
 * prices, (c) the overall price from the row (lowest, or the range when the row has one) with the "approx. £" hint
 * for non-GBP money. Nothing is computed from tiers here and nothing is guessed: no headline = (a)/(c) only.
 */
export function feeLines(event: DirectoryEvent): FeeLine[] {
  const out: FeeLine[] = []
  const gp = event.gradePrice
  if (gp) {
    const grade = gradeShortName(gp.grade)
    const range = gp.max > gp.min
    const free = !gp.membersOnly && gp.min === 0 && !range
    out.push({
      key: 'grade',
      kind: 'grade',
      label: `${grade} (your grade)`,
      value: gp.membersOnly ? 'Members: free' : free ? 'Free' : `${range ? 'from ' : ''}${formatMoney(gp.min, gp.currency)}`,
      note: [gradePriceCaption(gp), approxText(gp.currency, gp.approxGbp)].filter(Boolean).join(' · ') || null,
      free: free || !!gp.membersOnly,
      // The full member / non-member sentence on hover (the visible caption is the short form).
      title: gradePriceNote(gp),
    })
  }

  for (const h of (event.headline ?? []).slice(0, 3)) {
    out.push({
      key: `h-${h.key}-${h.label}`,
      kind: 'headline',
      label: h.label,
      value: h.text,
      note: h.note,
      free: h.amount === 0,
    })
  }

  if (out.length < MAX_FEE_LINES && typeof event.priceMin === 'number' && Number.isFinite(event.priceMin)) {
    const min = event.priceMin
    const max = typeof event.priceMax === 'number' && Number.isFinite(event.priceMax) ? event.priceMax : min
    const single = event.tierCount === 1
    const free = min === 0 && max === 0
    const label = max > min ? 'All prices' : single ? 'Price' : 'Lowest price'
    const value =
      max > min
        ? `${min === 0 ? 'Free' : formatMoney(min, event.currency)}–${formatMoney(max, event.currency)}`
        : free
          ? 'Free'
          : formatMoney(min, event.currency)
    const approx = min > 0 ? approxText(event.currency, event.priceFromGbp) : null
    out.push({
      key: 'overall',
      kind: 'overall',
      label,
      value,
      note: approx ? (max > min ? `lowest ${approx}` : approx) : null,
      free,
    })
  }

  return out.slice(0, MAX_FEE_LINES)
}

/** "approx. £252" for a non-GBP amount whose pound value is known (same rounding as PriceLabel). */
function approxText(currency: string | null | undefined, gbp: number | null | undefined): string | null {
  if (!currency || currency.toUpperCase() === 'GBP' || typeof gbp !== 'number' || !(gbp > 0)) return null
  return `approx. ${formatMoney(Math.max(1, Math.round(gbp)), 'GBP')}`
}

/**
 * Where "See all prices" lands on the event page. The page renders exactly one of two sections
 * (app/conferences/[id]/page.tsx): #ev-sessions when the event is course-like AND has stored sessions, otherwise
 * #ev-fees. A non-course event therefore always has #ev-fees. For a course the row cannot prove which one exists (it
 * carries no session count, and `scheduleType` says how dates are published, not that sessions are stored), so it
 * gets the plain event page: never an anchor that may be missing.
 */
export function feesHref(event: Pick<DirectoryEvent, 'href' | 'eventType'>): string {
  return isCourseLike(event.eventType) ? event.href : `${event.href}#ev-fees`
}

export interface SummaryKeyDate {
  key: 'event' | 'abstracts' | 'earlybird'
  label: string
  value: string
  sub: string | null
  tone?: string
}

/** Only the dates the row actually has: event dates (or a course's next session / schedule), abstracts, early bird. */
export function summaryKeyDates(event: DirectoryEvent, today: string): SummaryKeyDate[] {
  const out: SummaryKeyDate[] = []

  const undated = undatedLabel(event.scheduleType)
  if (undated) {
    out.push({ key: 'event', label: 'Dates', value: undated, sub: null })
  } else if (event.startDate) {
    if (event.isOnDemand) {
      // On-demand rows store the access deadline as start_date.
      out.push({ key: 'event', label: 'Watch until', value: formatDateRange(event.startDate, null), sub: null })
    } else if (isCourseLike(event.eventType) && event.scheduleType === 'sessions') {
      // A course's start is its next session and its end the last session: the span is not one booking.
      out.push({ key: 'event', label: 'Next session', value: formatDateRange(event.startDate, null), sub: null })
    } else {
      out.push({ key: 'event', label: 'Event', value: formatDateRange(event.startDate, event.endDate), sub: null })
    }
  }

  const abs = abstractStatus({ open: event.abstractOpen, deadline: event.abstractDeadline, note: event.abstractDeadlineNote, opens: event.abstractOpens, opensText: event.abstractOpensText }, today)
  const absNote = informativeNote(abs)
  if (abs.openingSoon) {
    out.push({ key: 'abstracts', label: 'Abstracts', value: abs.opening ?? '', sub: abs.dateText ? `Closes ${abs.dateText}` : null })
  } else if (abs.kind === 'open-dated' && abs.deadline && abs.days !== null) {
    out.push({
      key: 'abstracts',
      label: 'Abstracts close',
      value: abs.dateText ?? '',
      sub: deadlineCountdown(abs.deadline, today),
      tone: abs.days <= 3 ? 'text-danger-text' : abs.days <= 14 ? 'text-warn-text' : undefined,
    })
  } else if (abs.kind === 'closed' && !abs.dateText) {
    out.push({ key: 'abstracts', label: 'Abstracts', value: 'Closed', sub: absNote, tone: 'text-fg-subtle' })
  } else if (abs.kind === 'closed') {
    out.push({ key: 'abstracts', label: 'Abstracts closed', value: abs.dateText ?? '', sub: null, tone: 'text-fg-subtle' })
  } else if (abs.kind === 'dated-unconfirmed') {
    out.push({ key: 'abstracts', label: 'Abstract deadline', value: abs.dateText ?? '', sub: absNote })
  } else if (abs.kind === 'open-undated') {
    out.push({ key: 'abstracts', label: 'Abstracts', value: 'Open', sub: abs.note })
  } else if (abs.kind === 'call-listed' && !abs.noteIsGeneric) {
    // A call that only says "see page" adds nothing to the summary; a specific note does.
    out.push({ key: 'abstracts', label: 'Abstracts', value: 'Call for abstracts', sub: abs.note })
  }

  if (event.nextEarlyBirdDeadline && event.nextEarlyBirdDeadline.slice(0, 10) >= today) {
    const d = event.nextEarlyBirdDeadline.slice(0, 10)
    out.push({ key: 'earlybird', label: 'Early bird ends', value: formatDateRange(d, null), sub: deadlineCountdown(d, today) })
  }

  return out
}

/** Venue and city, or a course's locations ("N locations · e.g. …", "Run at N local centres"); null for online. */
export function summaryPlace(event: DirectoryEvent): string | null {
  if (event.scheduleType === 'local_centres') {
    return event.locationCount && event.locationCount > 0
      ? `Run at ${plural(event.locationCount, 'local centre', 'local centres')}`
      : 'Run at local centres'
  }
  if (isMultiLocation({ schedule_type: event.scheduleType, location_count: event.locationCount }) && event.locationCount) {
    return multiLocationLine(event.locationCount, event.locationSample)
  }
  return locationLine(event)
}

/** Only http(s) organiser links are rendered. */
function safeExternalUrl(url: string | null | undefined): string | null {
  return url && /^https?:\/\//i.test(url.trim()) ? url.trim() : null
}

function icsName(event: DirectoryEvent): string {
  const slug = event.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60)
  return `${slug || 'event'}.ics`
}
