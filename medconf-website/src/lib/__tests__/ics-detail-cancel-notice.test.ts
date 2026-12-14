// D4-BRK fix wave 1 (L3): the detail page's single-event "Export .ics" (generateIcs / fromConference) carries the
// same "(may be cancelled)" SUMMARY suffix and notice DESCRIPTION as the saved-events feed (fromDirectoryEvent) while
// conferences.cancel_notice is set. Unflagged output is byte-identical.
import { describe, expect, it } from 'vitest'
import { generateIcs, generateIcsFeed } from '../ics'
import { CANCEL_NOTICE_TEXT } from '../cancel-notice'
import type { Conference } from '../types'
import type { DirectoryEvent } from '../directory'

const conf = (over: Partial<Conference> = {}) =>
  ({
    id: 42,
    conference_name: 'Winter Meeting',
    event_type: 'conference',
    start_date: '2099-03-02',
    end_date: '2099-03-03',
    abstract_deadline: '2099-01-15',
    venue_name: 'Hall',
    city: 'Leeds',
    region: null,
    event_format: 'in_person',
    description: 'Two days of talks.',
    booking_url: 'https://example.org/winter',
    ...over,
  }) as unknown as Conference

const strip = (ics: string) => ics.replace(/DTSTAMP:\S+/g, 'DTSTAMP:X')
const unfold = (ics: string) => ics.replace(/\r\n /g, '')

describe('generateIcs with a cancellation notice', () => {
  it('adds the (may be cancelled) suffix to every SUMMARY and the notice to DESCRIPTION', () => {
    const ics = unfold(generateIcs(conf({ cancel_notice: 'This event has been cancelled' })))
    expect(ics).toContain('SUMMARY:Winter Meeting (may be cancelled)')
    expect(ics).toContain('SUMMARY:Abstract deadline: Winter Meeting (may be cancelled)')
    expect(ics).toContain(`DESCRIPTION:${CANCEL_NOTICE_TEXT.replace(/,/g, '\\,')}.\\n\\nTwo days of talks.`)
  })

  it('matches the feed wording for the same event', () => {
    const feed = unfold(
      generateIcsFeed([
        {
          id: 42,
          name: 'Winter Meeting',
          startDate: '2099-03-02',
          endDate: '2099-03-03',
          abstractDeadline: null,
          city: 'Leeds',
          region: null,
          format: 'in_person',
          href: '/conferences/42',
          mayBeCancelled: true,
        } as unknown as DirectoryEvent,
      ], 'x', { siteUrl: 'https://medconf.example' }),
    )
    const single = unfold(generateIcs(conf({ cancel_notice: 'Cancelled', description: null })))
    const summary = (s: string) => s.split('\r\n').find((l) => l.startsWith('SUMMARY:Winter'))
    const desc = (s: string) => s.split('\r\n').find((l) => l.startsWith('DESCRIPTION:'))
    expect(summary(single)).toBe(summary(feed))
    expect(desc(single)).toBe(desc(feed))
  })

  it('is byte-identical when there is no notice (null, missing or blank)', () => {
    const plain = strip(generateIcs(conf()))
    expect(strip(generateIcs(conf({ cancel_notice: null })))).toBe(plain)
    expect(strip(generateIcs(conf({ cancel_notice: '   ' })))).toBe(plain)
    expect(plain).toContain('SUMMARY:Winter Meeting\r\n')
    expect(plain).toContain('DESCRIPTION:Two days of talks.')
    expect(plain).not.toContain('may be cancelled')
  })
})
