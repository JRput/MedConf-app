// src/components/conferences/SessionsTable.tsx
'use client'

import { useId, useMemo, useState } from 'react'
import type { CourseSession, PricingTier } from '@/lib/types'
import { Calendar, Building2, Globe, AlertCircle, Check, ExternalLink, Search } from 'lucide-react'
import {
  SESSION_FILTER_THRESHOLD,
  SESSION_PAGE_SIZE,
  filterSessions,
  nextSessionInRegion,
  sessionRegions,
  visibleSessions,
} from '@/lib/courses/session-filter'
import { upcomingSessions } from '@/lib/conference-helpers'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'

interface Props {
  sessions: CourseSession[]
  pricingTiers: PricingTier[]   // all tiers for the course; we map by session_id
  parentBookingUrl: string | null
  /** The course's own page on the organiser's site: "See every date" link under a long list. */
  courseUrl?: string | null
  /** Region carried from the directory filter (?region=); used only when it is one of the course's session regions. */
  initialRegion?: string | null
}

function formatDate(iso: string | null): string | null {
  if (!iso) return null
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

function priceForSession(tiers: PricingTier[], sessionId: string): number | null {
  const scoped = tiers.find(t => t.session_id === sessionId)
  if (scoped) return scoped.price_gbp
  // Fall back to a flat (session_id = null) tier if the course uses flat pricing
  const flat = tiers.find(t => !t.session_id)
  return flat ? flat.price_gbp : null
}

export function SessionsTable({ sessions, pricingTiers, parentBookingUrl, courseUrl = null, initialRegion = null }: Props) {
  const upcoming = useMemo(() => upcomingSessions(sessions), [sessions])
  const regions = useMemo(() => sessionRegions(upcoming), [upcoming])
  const longList = upcoming.length > SESSION_FILTER_THRESHOLD

  const [region, setRegion] = useState<string>(() =>
    initialRegion && regions.some((r) => r.toLowerCase() === initialRegion.toLowerCase())
      ? (regions.find((r) => r.toLowerCase() === initialRegion.toLowerCase()) as string)
      : ''
  )
  const [town, setTown] = useState('')
  const [shown, setShown] = useState(SESSION_PAGE_SIZE)
  const regionId = useId()
  const townId = useId()

  if (upcoming.length === 0) {
    return (
      <div className="rounded-lg border border-border bg-surface-muted p-5 type-small text-fg-subtle">
        No scheduled dates yet. This course may be on-demand or have run-dates
        published soon — we&apos;ll surface them automatically when they appear.
      </div>
    )
  }

  const matching = longList ? filterSessions(upcoming, { region: region || null, town }) : upcoming
  const rows = longList ? visibleSessions(matching, shown) : matching
  const next = longList && region ? nextSessionInRegion(upcoming, region) : null
  const filtering = longList && (region !== '' || town.trim() !== '')

  return (
    <div className="space-y-2">
      {longList && (
        <div className="space-y-3 pb-1">
          <div className="grid gap-3 sm:grid-cols-2">
            {regions.length > 0 && (
              <div className="space-y-1">
                <label htmlFor={regionId} className="type-caption text-fg-muted">Region</label>
                <select
                  id={regionId}
                  value={region}
                  onChange={(e) => { setRegion(e.target.value); setShown(SESSION_PAGE_SIZE) }}
                  className="h-11 w-full rounded-md border border-border bg-surface px-3 text-base text-fg shadow-xs outline-none focus-visible:border-brand focus-visible:ring-2 focus-visible:ring-ring/35 md:text-sm"
                >
                  <option value="">All regions</option>
                  {regions.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
              </div>
            )}
            <div className="space-y-1">
              <label htmlFor={townId} className="type-caption text-fg-muted">Town or city</label>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-fg-subtle" aria-hidden />
                <input
                  id={townId}
                  type="search"
                  value={town}
                  onChange={(e) => { setTown(e.target.value); setShown(SESSION_PAGE_SIZE) }}
                  placeholder="e.g. Leeds"
                  autoComplete="off"
                  className="h-11 w-full rounded-md border border-border bg-surface pl-9 pr-3 text-base text-fg shadow-xs outline-none placeholder:text-fg-subtle focus-visible:border-brand focus-visible:ring-2 focus-visible:ring-ring/35 md:text-sm"
                />
              </div>
            </div>
          </div>

          {region && (
            <p className="type-small text-fg-strong" data-testid="next-in-region">
              {next
                ? <>Next session in {region}: <span className="font-medium">{formatDate(next.start_date)}</span>{next.city ? ` · ${next.city}` : ''}</>
                : <>No upcoming sessions in {region}.</>}
            </p>
          )}

          <p className="type-caption text-fg-subtle" aria-live="polite">
            {filtering
              ? `${matching.length} of ${upcoming.length} sessions`
              : `${upcoming.length} upcoming sessions`}
          </p>
        </div>
      )}

      {longList && matching.length === 0 && (
        <div className="rounded-lg border border-border bg-surface-muted p-4 type-small text-fg-subtle">
          No sessions match. Clear the region or town to see them all.
        </div>
      )}

      {rows.map(s => {
        const isSold = s.availability_status === 'sold_out'
        const isLimited = s.availability_status === 'limited'
        const price = priceForSession(pricingTiers, s.id)
        const href = s.booking_url ?? parentBookingUrl

        return (
          <div
            key={s.id}
            className={cn(
              'flex items-start gap-4 rounded-lg border border-border bg-surface px-4 py-3',
              isSold && 'opacity-60'
            )}
          >
            <div className="grid min-w-0 flex-1 grid-cols-1 items-center gap-3 sm:grid-cols-4">
              <div className="flex items-center gap-2 type-small">
                <Calendar className="size-4 shrink-0 text-fg-subtle" aria-hidden />
                <div>
                  <p className="font-medium leading-tight text-fg-strong">
                    {formatDate(s.start_date)}
                  </p>
                  {s.end_date && s.end_date !== s.start_date && (
                    <p className="type-caption text-fg-subtle">to {formatDate(s.end_date)}</p>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-2 type-small sm:col-span-2">
                {s.city ? (
                  <Building2 className="size-4 shrink-0 text-fg-subtle" aria-hidden />
                ) : (
                  <Globe className="size-4 shrink-0 text-fg-subtle" aria-hidden />
                )}
                <div className="min-w-0">
                  <p className="truncate text-fg">
                    {s.city ?? 'Online'}
                  </p>
                  {s.venue_name && (
                    <p className="type-caption truncate text-fg-subtle">{s.venue_name}</p>
                  )}
                </div>
              </div>

              <div className="type-small">
                <p className="type-numeric font-medium text-fg-strong">
                  {price !== null ? `£${price}` : href ? (
                    <a
                      href={href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-0.5 font-normal text-fg-subtle hover:text-brand-text hover:underline"
                    >
                      See organiser site
                      <ExternalLink className="size-3" aria-hidden />
                    </a>
                  ) : (
                    <span className="font-normal text-fg-subtle">See organiser site</span>
                  )}
                </p>
                {s.spots_left !== null && s.spots_left !== undefined && (
                  <p className="type-caption text-warn-text">{s.spots_left} spots left</p>
                )}
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-2">
              {isSold ? (
                <Badge variant="danger">
                  <AlertCircle className="size-3" aria-hidden />
                  Sold out
                </Badge>
              ) : isLimited ? (
                <Badge variant="warning">
                  <AlertCircle className="size-3" aria-hidden />
                  Limited
                </Badge>
              ) : (
                <Badge variant="success">
                  <Check className="size-3" aria-hidden />
                  Available
                </Badge>
              )}

              {!isSold && href && (
                <a
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1 rounded-sm border border-border px-2.5 py-1 type-caption font-medium text-fg transition-colors duration-150 hover:border-border-strong hover:bg-surface-hover"
                >
                  Book
                  <ExternalLink className="size-3" aria-hidden />
                </a>
              )}
            </div>
          </div>
        )
      })}

      {longList && matching.length > rows.length && (
        <button
          type="button"
          onClick={() => setShown((n) => n + SESSION_PAGE_SIZE)}
          className="inline-flex h-11 w-full cursor-pointer items-center justify-center rounded-md border border-border bg-surface px-4 text-sm font-medium text-fg shadow-xs outline-none transition-colors hover:border-border-strong hover:bg-surface-hover focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
        >
          Show more ({matching.length - rows.length} more)
        </button>
      )}

      {longList && courseUrl && (
        <p className="pt-1">
          <a
            href={courseUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center gap-1 type-small font-medium text-brand-text underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
          >
            See every date on the organiser&apos;s site
            <ExternalLink className="size-3.5" aria-hidden />
          </a>
        </p>
      )}
    </div>
  )
}
