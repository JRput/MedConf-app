// What an Atlas event card shows (pure). Built ONLY from the Atlas payload already in memory: no fetch per card.
// The card's actions reuse the site's own helpers, which take a DirectoryEvent: toDirectoryEvent() maps the Atlas
// event to that shape (fields the Atlas does not carry are left empty, never guessed).

import { FROM_ATLAS } from './return'
import type { DirectoryEvent } from '@/lib/directory'
import { abstractStatus } from '@/lib/event/abstract-status'
import { formatDateRange } from '@/lib/format'
import type { AtlasData, AtlasEvent } from '@/lib/atlas/data'
import { STATUS_WORDS, type PinStatus } from '@/lib/atlas/status'

export function eventHref(e: Pick<AtlasEvent, 'id'>): string {
  return `/conferences/${e.id}?from=${FROM_ATLAS}`
}

export function toDirectoryEvent(e: AtlasEvent, data: AtlasData): DirectoryEvent {
  const place = e.place !== null ? data.places[e.place] : null
  return {
    id: e.id,
    name: e.name,
    href: eventHref(e),
    specialty: e.specialty,
    eventType: (e.type ?? 'conference') as DirectoryEvent['eventType'],
    isFlagship: e.flagship,
    isOnDemand: e.onDemand,
    isSoldOut: false,
    startDate: e.start,
    endDate: e.end,
    format: (e.format ?? null) as DirectoryEvent['format'],
    city: place?.city ?? null,
    region: null,
    society: e.society,
    priceMin: e.priceFrom,
    priceMax: null,
    currency: e.priceCurrency ?? 'GBP',
    cpdAccredited: e.cpd,
    cpdPoints: e.cpdPoints,
    abstractDeadline: e.abstractDeadline,
    abstractDeadlineNote: null,
    abstractOpen: e.abstractOpen,
    nextEarlyBirdDeadline: e.nextEarlyBird,
    scheduleType: (e.scheduleType ?? null) as DirectoryEvent['scheduleType'],
    locationCount: e.locationCount,
    mayBeCancelled: e.mayBeCancelled,
  }
}

/**
 * The dates a card shows. A course placed at a town because of its sessions shows its next session THERE
 * ("Next session here"), so a London card never shows a Leeds date.
 */
export function cardDates(e: AtlasEvent, data: AtlasData, placeKey: string | null): { start: string | null; end: string | null; sessionHere: boolean } {
  if (placeKey && e.sessions.length) {
    const here = e.sessions
      .map((si) => data.sessions[si])
      .filter((s) => s && data.places[s.place]?.key === placeKey)
      .sort((a, b) => a.start.localeCompare(b.start))
    if (here.length) return { start: here[0].start, end: here[0].end, sessionHere: true }
  }
  return { start: e.start, end: e.end, sessionHere: false }
}

export function dateLine(d: { start: string | null; end: string | null; sessionHere: boolean }): string {
  if (!d.start) return 'Dates to be confirmed'
  const range = formatDateRange(d.start, d.end)
  return d.sessionHere ? `Next session here ${range}` : range
}

export type BadgeTone = 'danger' | 'warning' | 'info' | 'neutral'

/**
 * The abstract status in words for a card. Dated calls are read with the site's ONE rule (abstractStatus) so the
 * wording matches the event page ("Abstracts close in 7 days"); an undated reading uses the pin status words.
 */
export function abstractBadge(e: Pick<AtlasEvent, 'status' | 'abstractOpen' | 'abstractDeadline'>, today?: string): { text: string; tone: BadgeTone; status: PinStatus } {
  if (e.abstractDeadline) {
    const s = abstractStatus({ open: e.abstractOpen, deadline: e.abstractDeadline, note: null }, today)
    if (s.kind === 'open-dated' && s.pill && s.days !== null) {
      if (e.status === 'closing') return { text: s.pill.text, tone: s.pill.variant === 'danger' ? 'danger' : 'warning', status: 'closing' }
      const d = new Date(`${e.abstractDeadline.slice(0, 10)}T00:00:00Z`)
      const short = d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })
      return { text: `Abstracts open · closes ${short}`, tone: 'info', status: 'open' }
    }
  }
  const tone: BadgeTone = e.status === 'closing' ? 'warning' : e.status === 'open' ? 'info' : 'neutral'
  return { text: STATUS_WORDS[e.status], tone, status: e.status }
}

export function icsFileName(name: string): string {
  const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60)
  return `${slug || 'event'}.ics`
}
