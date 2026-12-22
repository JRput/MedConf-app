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
import { formatDateRange } from '@/lib/format'
import { isMultiLocation, multiLocationLine, teaserScheduleNotice } from '@/lib/courses/schedule'
import { ScheduleNoticeBlock } from '@/components/conferences/ScheduleNoticeBlock'
import { CancelNotice } from '@/components/event/CancelNotice'
import { societyInfo } from '@/lib/taxonomy/societies'
import Link from 'next/link'
import { societyPageFor, specialtyPageForRaw } from '@/lib/landing'
import type { PublicEventFields } from '@/lib/event-public'

export const LOCKED_EVENT_ITEMS = [
  'Fees and early-bird prices',
  'CPD points',
  'Abstract deadline and submission details',
  'Venue and map',
  'Booking and organiser links',
  'Sessions and programme',
  'Save, reminders and calendar export',
]

// inline-flex + min-h-11: a 44 px tap target for the society and specialty links (the text itself stays small).
const CHIP_LINK =
  'inline-flex min-h-11 items-center rounded-sm underline decoration-border-strong underline-offset-2 outline-none focus-visible:ring-2 focus-visible:ring-ring [@media(hover:hover)_and_(pointer:fine)]:hover:text-brand-text'

export function EventTeaser({ event }: { event: PublicEventFields }) {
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

      {isBlankDescription(event.description_excerpt) ? (
        <NoSummary />
      ) : (
        <section className="space-y-2">
          <h2 className="type-poster-xs text-fg-strong">About this event</h2>
          <p className="type-body text-fg-muted">{event.description_excerpt}</p>
        </section>
      )}

      <LockedPanelFx>
        <LockedPanel items={LOCKED_EVENT_ITEMS} next={next} />
      </LockedPanelFx>
    </div>
  )
}
