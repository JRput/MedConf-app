// src/components/event/EventTeaser.tsx
//
// The anonymous event page body. Built ONLY from PublicEventFields (see
// lib/event-public.ts): header, a short description excerpt and a LockedPanel
// naming what a free account unlocks. Server component, no hooks.

import { Calendar, MapPin, Globe, MonitorSmartphone, Building2 } from 'lucide-react'
import { EventTypeBadge } from '@/components/domain/EventTypeBadge'
import { FormatBadge } from '@/components/domain/FormatBadge'
import { LockedPanel } from '@/components/auth/LockedPanel'
import { LockedPanelFx } from '@/components/event/LockedPanelFx'
import { NoSummary, isBlankDescription } from '@/components/event/NoSummary'
import { AbstractDates } from '@/components/event/AbstractDates'
import { todayIso } from '@/lib/calendar'
import { formatDateRange } from '@/lib/format'
import { isMultiLocation, multiLocationLine, teaserScheduleNotice } from '@/lib/courses/schedule'
import { ScheduleNoticeBlock } from '@/components/conferences/ScheduleNoticeBlock'
import { CancelNotice } from '@/components/event/CancelNotice'
import { canonicalSpecialty } from '@/lib/taxonomy/specialties'
import { societyInfo } from '@/lib/taxonomy/societies'
import Link from 'next/link'
import { societyPageFor, specialtyPageForRaw } from '@/lib/landing'
import type { PublicEventFields } from '@/lib/event-public'

/** What the panel names: the abstract and venue lines only when the event has them (owner, 30 Dec 2026). */
export function lockedEventItems(event: Pick<PublicEventFields, 'has_venue' | 'abstract_deadline' | 'abstract_opens' | 'abstract_opens_text'>): string[] {
  const abstracts = event.abstract_deadline || event.abstract_opens || event.abstract_opens_text
  return [
    'Fees and early-bird prices',
    'CPD points',
    ...(abstracts ? ['How to submit an abstract, with links'] : []),
    ...(event.has_venue ? ['Venue and map link'] : []),
    'Booking and organiser links',
  ]
}

// inline-flex + min-h-11: a 44 px tap target for the society and specialty links (the text itself stays small).
const CHIP_LINK =
  'inline-flex min-h-11 items-center rounded-sm underline decoration-border-strong underline-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-ring [@media(hover:hover)_and_(pointer:fine)]:hover:text-brand-text'

export function EventTeaser({ event, today = todayIso() }: { event: PublicEventFields; today?: string }) {
  const regionDistinct =
    event.region && event.region.trim().toLowerCase() !== (event.city ?? '').trim().toLowerCase() ? event.region : null
  const place =
    event.event_format === 'online' ? 'Online' : [event.city, regionDistinct].filter(Boolean).join(', ') || 'Location TBC'
  const PlaceIcon = event.event_format === 'online' ? Globe : event.event_format === 'hybrid' ? MonitorSmartphone : event.event_format === 'in_person' ? Building2 : MapPin
  const societyName = event.society ? (societyInfo(event.society)?.name ?? event.society) : null
  const next = `/conferences/${event.id}`
  const notice = teaserScheduleNotice(event)
  const multi = isMultiLocation(event) && event.location_count ? multiLocationLine(event.location_count, event.location_sample) : null
  // Public specialty / society pages (UX Brief E §5): the chips link there when a page exists.
  const societyHref = societyPageFor(event.society)
  const specialtyHref = specialtyPageForRaw(event.specialty)

  return (
    <div className="max-w-3xl space-y-8">
      <header className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <EventTypeBadge type={event.event_type} isFlagship={event.is_flagship} isOnDemand={event.is_on_demand} />
          {event.event_format && <FormatBadge format={event.event_format} />}
          {societyName &&
            (societyHref ? (
              <Link href={societyHref} className={`type-mono-label text-fg ${CHIP_LINK}`}>
                {societyName}
              </Link>
            ) : (
              <span className="type-mono-label text-fg">{societyName}</span>
            ))}
        </div>
        <h1 className="type-title text-fg-strong">{event.conference_name}</h1>
        {/* D3-T2: flag only (no notice text, no link: organiser links are locked on the teaser). */}
        {event.may_be_cancelled === true && <CancelNotice />}
        <ul className="flex flex-wrap items-center gap-x-6 gap-y-2 text-[0.9375rem] text-fg-muted">
          {notice ? (
            <li className="w-full">
              <ScheduleNoticeBlock notice={notice} />
            </li>
          ) : (
            <>
              <li className="inline-flex items-center gap-2">
                <Calendar className="size-4 text-fg-subtle" strokeWidth={1.75} aria-hidden />
                {formatDateRange(event.start_date, event.end_date)}
              </li>
              <li className="inline-flex items-center gap-2">
                <PlaceIcon className="size-4 text-fg-subtle" strokeWidth={1.75} aria-hidden />
                {multi ?? place}
              </li>
            </>
          )}
          {event.specialty && (
            <li>
              {specialtyHref ? (
                <Link href={specialtyHref} className={CHIP_LINK}>
                  {event.specialty}
                </Link>
              ) : (
                event.specialty
              )}
            </li>
          )}
        </ul>
      </header>

      <AbstractDates event={event} today={today} />

      {isBlankDescription(event.description_excerpt) ? (
        <NoSummary />
      ) : (
        <section className="space-y-2">
          <h2 className="type-poster-xs text-fg-strong">About this event</h2>
          <p className="type-body text-fg-muted">{event.description_excerpt}</p>
        </section>
      )}

      <LockedPanelFx>
        <LockedPanel items={lockedEventItems(event)} next={next} />
      </LockedPanelFx>

      {(specialtyHref || societyHref) && (
        <nav aria-label="More events" className="space-y-3 border-t border-border-subtle pt-6">
          <h2 className="chip-bracket">More events</h2>
          <ul className="flex flex-wrap gap-2">
            {specialtyHref && (
              <MoreLink href={specialtyHref}>More in {canonicalSpecialty(event.specialty).label}</MoreLink>
            )}
            {societyHref && <MoreLink href={societyHref}>More from {societyInfo(event.society!)?.short ?? event.society}</MoreLink>}
            <MoreLink href="/abstract-deadlines">Abstract deadlines</MoreLink>
          </ul>
        </nav>
      )}
    </div>
  )
}

function MoreLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <li>
      <Link
        href={href}
        className="inline-flex min-h-11 items-center rounded-full border border-border-strong bg-surface px-4 type-small text-fg outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring hover-fine:hover:bg-surface-hover"
      >
        {children}
      </Link>
    </li>
  )
}
