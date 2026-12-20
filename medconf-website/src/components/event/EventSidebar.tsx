'use client'

import { useState } from 'react'
import { yourGradePrice } from '@/lib/event/your-grade'
import { gradeShortName } from '@/lib/grade-pricing'
import { Calendar, MapPin, Building2, Globe, MonitorSmartphone, ExternalLink, Download, Share2, Check, Clock, Bookmark } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { CpdLabel } from '@/components/domain/CpdLabel'
import { PriceLabel, gradePriceCaption, gradePriceNote } from '@/components/domain/PriceLabel'
import type { Conference, CourseSession, PricingTier } from '@/lib/types'
import type { FactField } from '@/lib/community/types'
import { CommunityTag } from '@/components/community/CommunityTag'
import { AddInfoTrigger } from '@/components/community/AddInfoTrigger'
import { ScheduleNoticeBlock } from '@/components/conferences/ScheduleNoticeBlock'
import type { ScheduleNotice } from '@/lib/courses/schedule'
import { formatDateRange } from '@/lib/format'
import { summarisePrices } from '@/lib/conference-helpers'
import { downloadIcs } from '@/lib/ics'
import { useAuth } from '@/hooks/useAuth'
import { useSaved } from '@/hooks/useSaved'
import { cn } from '@/lib/utils'
import { formatVenue } from '@/lib/venue-display'
import { todayIso } from '@/lib/calendar'

/**
 * The sticky right panel on desktop / summary card on mobile — everything a
 * reader needs to decide "is this worth registering for" without scrolling
 * into the body copy. Client component: Save/calendar/share all need the
 * browser, and Save additionally needs auth state.
 */
export function EventSidebar({
  conference,
  tiers,
  communityFields = [],
  sessions,
  scheduleNotice = null,
  locationOverride = null,
  grade = null,
  today,
  className,
}: {
  conference: Conference
  /** Course sessions: the .ics export is the NEXT session, not the whole schedule. */
  sessions?: readonly CourseSession[]
  tiers: (PricingTier & { fromCommunity?: boolean })[]
  /** Fields whose displayed value came from the community overlay. */
  communityFields?: readonly FactField[]
  /** Course hubs without an ordinary date: replaces the date and location rows (and the book button). */
  scheduleNotice?: ScheduleNotice | null
  /** Multi-location course: "{N} locations · e.g. …" in place of one venue/city. */
  locationOverride?: string | null
  /** The signed-in user's grade: powers the "Your price" line (same matcher as the fee table). */
  grade?: string | null
  /** Today (YYYY-MM-DD) from the page, so an expired early-bird price is left out of "Your price". */
  today?: string
  className?: string
}) {
  const c = conference
  const fromCommunity = (...fields: FactField[]) => fields.some((f) => communityFields.includes(f))
  const priceFromCommunity = tiers.length > 0 && tiers.every((t) => t.fromCommunity)
  const { user } = useAuth()
  const { isSaved, toggleSave } = useSaved()
  const saved = isSaved(c.id)

  const { min: priceMin, max: priceMax, currency, otherCount } = summarisePrices(tiers)

  const venue = formatVenue(c)
  const yours = yourGradePrice(grade, tiers, today ?? todayIso())

  const mapHref =
    c.event_format !== 'online' && (c.venue_name || c.city)
      ? `https://www.google.com/maps/search/${encodeURIComponent([c.venue_name, c.venue_address, c.city, c.region].filter(Boolean).join(', '))}`
      : null

  return (
    <aside
      className={cn(
        'space-y-5 rounded-lg border border-border bg-surface p-5 shadow-xs',
        className
      )}
    >
      {scheduleNotice ? (
        <ScheduleNoticeBlock notice={scheduleNotice} />
      ) : (
        <>
      {/* Date */}
      <div className="flex items-start gap-3">
        <Calendar className="mt-0.5 size-4 shrink-0 text-fg-subtle" strokeWidth={1.75} aria-hidden />
        <div>
          <p className="type-body font-medium text-fg-strong">
            {formatDateRange(c.start_date, c.end_date)}
            {fromCommunity('start_date', 'end_date') && <CommunityTag className="ml-2" />}
          </p>
          {c.start_time && (
            <p className="type-small text-fg-muted">
              <Clock className="mr-1 inline size-3.5 -translate-y-px" strokeWidth={1.75} aria-hidden />
              {c.start_time.slice(0, 5)}
            </p>
          )}
        </div>
      </div>

      {/* Format + location */}
      <div className="flex items-start gap-3 border-t border-border-subtle pt-4">
        <FormatIcon format={c.event_format} />
        <div className="min-w-0">
          {c.event_format === 'online' ? (
            <p className="type-body font-medium text-fg-strong">
              Online
              {fromCommunity('event_format') && <CommunityTag className="ml-2" />}
            </p>
          ) : locationOverride ? (
            <p className="type-body font-medium text-fg-strong">{locationOverride}</p>
          ) : (c.venue_name || c.city) ? (
            <>
              <p className="type-body font-medium text-fg-strong">
                {venue.name && venue.detail ? (
                  <>{venue.name}<span className="font-normal text-fg-muted"> · {venue.detail}</span></>
                ) : (
                  venue.text
                )}
                {fromCommunity('venue_name', 'city', 'region') && <CommunityTag className="ml-2" />}
              </p>
              {c.region && <p className="type-small text-fg-muted">{c.region}</p>}
              {mapHref && (
                <a
                  href={mapHref}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="type-small mt-1 inline-flex items-center gap-1 text-brand-text hover:underline"
                >
                  View on map <ExternalLink className="size-3" aria-hidden />
                </a>
              )}
            </>
          ) : (
            <div>
              <p className="type-body text-fg-subtle italic">Location TBC</p>
              <AddInfoTrigger conference={c} tiers={tiers} section="venue" variant="link">
                Know the venue? Add it
              </AddInfoTrigger>
            </div>
          )}
        </div>
      </div>
        </>
      )}

      {/* CPD + price */}
      {(c.cpd_accredited || priceMin !== null) && (
        <div className="flex items-center justify-between gap-3 border-t border-border-subtle pt-4">
          <span className="inline-flex items-center gap-1.5">
            <CpdLabel accredited={c.cpd_accredited} points={c.cpd_points} size="md" />
            {fromCommunity('cpd_accredited', 'cpd_points') && <CommunityTag />}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <SidebarPrice min={priceMin} max={priceMax} currency={currency} otherCount={otherCount} href={c.organiser_url ?? c.booking_url} />
            {priceFromCommunity && <CommunityTag />}
          </span>
        </div>
      )}

      {/* Your price: the user's grade price under the site's price-for-grade rules (display only; nothing when no price) */}
      {yours && (
        <div className="flex items-start justify-between gap-3 border-t border-border-subtle pt-4" data-testid="your-price">
          <span className="type-small min-w-0 text-fg-muted">
            <span className="font-medium text-brand-text">Your price</span>
            <span className="block">Check eligibility with the organiser</span>
          </span>
          <PriceLabel
            min={yours.min}
            max={yours.max}
            currency={yours.currency}
            forGrade={gradeShortName(yours.grade)}
            gradeNote={gradePriceNote(yours)}
            gradeCaption={gradePriceCaption(yours)}
            gradeMembersOnly={!!yours.membersOnly}
            size="md"
            className="shrink-0"
          />
        </div>
      )}

      {/* Primary actions */}
      <div className="space-y-2 border-t border-border-subtle pt-4">
        {scheduleNotice?.cta ? null : c.organiser_url ? (
          <Button asChild className="h-11 w-full xl:h-9">
            <a href={c.organiser_url} target="_blank" rel="noopener noreferrer">
              Book on organiser&apos;s site
              <ExternalLink className="size-4" aria-hidden />
            </a>
          </Button>
        ) : (
          <p className="type-small text-fg-subtle">Booking link coming soon.</p>
        )}

        <div className="grid grid-cols-2 gap-2">
          <Button
            variant="outline"
            onClick={() => {
              if (!user) {
                window.location.href = '/auth/login'
                return
              }
              toggleSave(c.id)
            }}
            aria-pressed={saved}
            className={cn('h-11 xl:h-9', saved && 'text-brand-text')}
          >
            <Bookmark className="size-4" strokeWidth={1.75} fill={saved ? 'currentColor' : 'none'} aria-hidden />
            {saved ? 'Saved' : 'Save'}
          </Button>
          <CalendarButton conference={c} sessions={sessions} />
        </div>
        <ShareButton conference={c} />
        <AddInfoTrigger conference={c} tiers={tiers} />
      </div>
    </aside>
  )
}

/** Price range in ONE currency, with a hint when tiers in others were left out. */
export function SidebarPrice({
  min,
  max,
  currency,
  otherCount,
  href,
}: {
  min: number | null
  max: number | null
  currency: string | null
  otherCount: number
  href?: string | null
}) {
  return (
    <span className="inline-flex flex-col items-end gap-0.5">
      <PriceLabel min={min} max={max} currency={currency} href={href} size="md" />
      {otherCount > 0 && (
        <span className="type-caption text-fg-subtle">
          + {otherCount} in other {otherCount === 1 ? 'currency' : 'currencies'}
        </span>
      )}
    </span>
  )
}

function FormatIcon({ format }: { format: Conference['event_format'] }) {
  const Icon = format === 'online' ? Globe : format === 'hybrid' ? MonitorSmartphone : format === 'in_person' ? Building2 : MapPin
  return <Icon className="mt-0.5 size-4 shrink-0 text-fg-subtle" strokeWidth={1.75} aria-hidden />
}

function CalendarButton({ conference, sessions }: { conference: Conference; sessions?: readonly CourseSession[] }) {
  if (!conference.start_date && !conference.abstract_deadline) return null
  return (
    // Labelled for what it is: a file for an EXTERNAL calendar. Inside
    // MedConf, saving an event is what puts it on /calendar — there is no
    // separate "add to calendar" step to confuse this with.
    <Button variant="outline" className="h-11 xl:h-9" onClick={() => downloadIcs(conference, sessions)}>
      <Download className="size-4" aria-hidden />
      Export .ics
    </Button>
  )
}

function ShareButton({ conference }: { conference: Conference }) {
  const [copied, setCopied] = useState(false)

  const handleShare = async () => {
    const url = typeof window !== 'undefined' ? window.location.href : ''
    const title = conference.conference_name
    if (typeof navigator !== 'undefined' && navigator.share) {
      try {
        await navigator.share({ title, url })
        return
      } catch {
        // user cancelled — fall through to clipboard
      }
    }
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // most browsers allow clipboard.writeText in a user gesture; ignore otherwise
    }
  }

  return (
    <Button variant="ghost" className="h-11 w-full xl:h-9" onClick={handleShare}>
      {copied ? <Check className="size-4 text-ok-text" aria-hidden /> : <Share2 className="size-4" aria-hidden />}
      {copied ? 'Link copied' : 'Share'}
    </Button>
  )
}
