// D3-T2 (owner 2026-12-13): a cancellation notice never archives an event. While conferences.cancel_notice is set the
// event page shows "This event may have been cancelled — check the organiser's site" and list rows a small
// "May be cancelled" tag. These tests pin the render conditions, including "column absent → nothing" (deploy order).
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { CancelNotice } from '@/components/event/CancelNotice'
import { EventTeaser } from '@/components/event/EventTeaser'
import { MayBeCancelledTag } from '@/components/domain/MayBeCancelledTag'
import { EventRow } from '@/components/domain/EventRow'
import { EventCardCompact } from '@/components/domain/EventCardCompact'
import { CANCEL_NOTICE_TEXT, MAY_BE_CANCELLED_TAG, cancelNoticeHref, hasCancelNotice } from '@/lib/cancel-notice'
import { directoryEventFromRow, toDirectoryEvent, type DirectoryEvent, type DirectoryEventRow } from '@/lib/directory'
import { publicEventFields, type PublicEventFields } from '@/lib/event-public'
import { toEventPreview } from '@/lib/preview'
import type { Conference } from '@/lib/types'

const NOTICE = 'SECRET-NOTICE: the 2027 meeting has been cancelled'
const text = (html: string) => html.replace(/<[^>]+>/g, '').replace(/&#x27;|&#39;/g, "'")

const ev = (over: Partial<DirectoryEvent> = {}): DirectoryEvent => ({
  id: 1, name: 'Event', href: '/conferences/1', specialty: 'Oncology', eventType: 'conference', isFlagship: false, isOnDemand: false, isSoldOut: false,
  startDate: '2027-03-01', endDate: '2027-03-02', format: 'in_person', city: 'London', region: null, society: null, priceMin: null, priceMax: null,
  currency: 'GBP', cpdAccredited: false, cpdPoints: null, abstractDeadline: null, abstractDeadlineNote: null, abstractOpen: false, ...over,
})

const row = (over: Partial<DirectoryEventRow> = {}): DirectoryEventRow => ({
  id: 7, conference_name: 'Row event', specialty: null, event_type: 'conference', start_date: '2027-03-01', end_date: null, start_time: null,
  venue_name: null, city: null, region: null, event_format: 'in_person', is_sold_out: false, cpd_accredited: false, cpd_points: null,
  abstract_open: false, abstract_deadline: null, abstract_deadline_note: null, organiser_url: null, booking_url: null, source_url: 'https://x.example/e',
  description: null, is_on_demand: false, on_demand_original_date: null, is_flagship: false, created_at: '2026-01-01', updated_at: '2026-01-01',
  source_id: 1, society: null, source_short_name: null, price_from: null, price_currency: null, ...over,
})

const conf = (over: Partial<Conference> = {}): Conference => ({
  id: 9, source_id: 1, source_url: 'https://x.example/e', conference_name: 'Conf', specialty: null, event_type: 'conference',
  start_date: '2027-03-01', end_date: null, start_time: null, venue_name: null, city: 'Leeds', region: null, event_format: 'in_person',
  is_sold_out: false, cpd_accredited: false, cpd_points: null, abstract_open: false, abstract_deadline: null, abstract_deadline_note: null,
  organiser_url: 'https://organiser.example/event', booking_url: null, description: null, is_on_demand: false, on_demand_original_date: null,
  is_flagship: false, archived: false, created_at: '2026-01-01', updated_at: '2026-01-01', ...over,
})

describe('hasCancelNotice / cancelNoticeHref', () => {
  it('only a non-blank string is a notice; absent / null / blank are not', () => {
    expect(hasCancelNotice(undefined)).toBe(false)
    expect(hasCancelNotice(null)).toBe(false)
    expect(hasCancelNotice('')).toBe(false)
    expect(hasCancelNotice('   ')).toBe(false)
    expect(hasCancelNotice(true)).toBe(false)
    expect(hasCancelNotice('Cancelled')).toBe(true)
  })
  it('links the organiser page first, then booking; http(s) only', () => {
    expect(cancelNoticeHref({ organiser_url: 'https://org.example/a', booking_url: 'https://book.example/b' })).toBe('https://org.example/a')
    expect(cancelNoticeHref({ organiser_url: null, booking_url: 'https://book.example/b' })).toBe('https://book.example/b')
    expect(cancelNoticeHref({ organiser_url: 'javascript:alert(1)', booking_url: null })).toBeNull()
    expect(cancelNoticeHref({})).toBeNull()
  })
})

describe('CancelNotice', () => {
  it('says the owner sentence, with the action linked to the organiser when given', () => {
    const html = renderToStaticMarkup(<CancelNotice href="https://org.example/a" />)
    expect(text(html)).toContain(CANCEL_NOTICE_TEXT)
    expect(html).toContain('href="https://org.example/a"')
    expect(html).toContain('rel="noopener noreferrer"')
    expect(html).toContain('role="note"')
    expect(html).not.toContain('role="alert"')
  })
  it('without a link it is plain text (no anchor)', () => {
    const html = renderToStaticMarkup(<CancelNotice />)
    expect(text(html)).toContain(CANCEL_NOTICE_TEXT)
    expect(html).not.toContain('<a ')
  })
})

describe('MayBeCancelledTag and list rows', () => {
  it('renders only for an explicit true', () => {
    expect(text(renderToStaticMarkup(<MayBeCancelledTag show />))).toBe(MAY_BE_CANCELLED_TAG)
    for (const v of [undefined, null, false]) expect(renderToStaticMarkup(<MayBeCancelledTag show={v} />)).toBe('')
  })
  it('row and compact card show the tag only when the event is flagged', () => {
    for (const C of [EventRow, EventCardCompact]) {
      expect(renderToStaticMarkup(<C event={ev({ mayBeCancelled: true })} />)).toContain(MAY_BE_CANCELLED_TAG)
      expect(renderToStaticMarkup(<C event={ev()} />)).not.toContain(MAY_BE_CANCELLED_TAG)
      expect(renderToStaticMarkup(<C event={ev({ mayBeCancelled: false })} />)).not.toContain(MAY_BE_CANCELLED_TAG)
    }
  })
})

describe('view-model builders', () => {
  it('directoryEventFromRow: true → flagged; false or column absent → no key at all', () => {
    expect(directoryEventFromRow(row({ may_be_cancelled: true })).mayBeCancelled).toBe(true)
    expect('mayBeCancelled' in directoryEventFromRow(row({ may_be_cancelled: false }))).toBe(false)
    expect('mayBeCancelled' in directoryEventFromRow(row())).toBe(false)
    expect('mayBeCancelled' in directoryEventFromRow(row({ may_be_cancelled: null }))).toBe(false)
  })
  it('toDirectoryEvent reads conferences.cancel_notice', () => {
    expect(toDirectoryEvent(conf({ cancel_notice: NOTICE })).mayBeCancelled).toBe(true)
    expect('mayBeCancelled' in toDirectoryEvent(conf())).toBe(false)
    expect('mayBeCancelled' in toDirectoryEvent(conf({ cancel_notice: null }))).toBe(false)
  })
  it('publicEventFields carries the flag, never the notice text', () => {
    const flagged = publicEventFields(conf({ cancel_notice: NOTICE }))
    expect(flagged.may_be_cancelled).toBe(true)
    expect(JSON.stringify(flagged)).not.toContain('SECRET-NOTICE')
    expect(publicEventFields(conf()).may_be_cancelled).toBe(false)
  })
  it('toEventPreview: strictly boolean, false when the key is absent, never copies cancel_notice', () => {
    expect(toEventPreview({ id: 1, may_be_cancelled: true }).may_be_cancelled).toBe(true)
    expect(toEventPreview({ id: 1, may_be_cancelled: 'true' }).may_be_cancelled).toBe(false)
    expect(toEventPreview({ id: 1 }).may_be_cancelled).toBe(false)
    const leaky = toEventPreview({ id: 1, may_be_cancelled: true, cancel_notice: NOTICE })
    expect(JSON.stringify(leaky)).not.toContain('SECRET-NOTICE')
  })
})

describe('EventTeaser (anonymous)', () => {
  const pub = (over: Partial<PublicEventFields> = {}): PublicEventFields => ({
    ...publicEventFields(conf()),
    ...over,
  })
  it('shows the notice without any link when flagged', () => {
    const html = renderToStaticMarkup(<EventTeaser event={pub({ may_be_cancelled: true })} />)
    expect(text(html)).toContain(CANCEL_NOTICE_TEXT)
    expect(html).not.toContain('organiser.example')
  })
  it('shows nothing when not flagged or when the key is absent', () => {
    expect(text(renderToStaticMarkup(<EventTeaser event={pub({ may_be_cancelled: false })} />))).not.toContain(CANCEL_NOTICE_TEXT)
    const { may_be_cancelled: _omit, ...older } = pub()
    void _omit
    expect(text(renderToStaticMarkup(<EventTeaser event={older} />))).not.toContain(CANCEL_NOTICE_TEXT)
  })
})
