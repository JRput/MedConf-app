import { describe, expect, it } from 'vitest'
import { generateKeyDatesIcs } from '../ics'
import { CANCEL_NOTICE_TEXT } from '../cancel-notice'

const opts = {
  eventId: 42,
  eventName: 'Annual Congress, London; 2027',
  url: 'https://medconf.vercel.app/conferences/42',
  dates: [
    { kind: 'abstracts', label: 'Abstracts close', date: '2027-01-16' },
    { kind: 'earlybird', label: 'Early bird ends', date: '2027-02-06' },
    { kind: 'starts', label: 'Starts', date: '2027-03-11' },
  ],
}

describe('generateKeyDatesIcs', () => {
  const ics = generateKeyDatesIcs(opts)
  const lines = ics.split('\r\n')

  it('is one valid VCALENDAR with one VEVENT per date', () => {
    expect(lines[0]).toBe('BEGIN:VCALENDAR')
    expect(lines.at(-1)).toBe('END:VCALENDAR')
    expect(lines.filter((l) => l === 'BEGIN:VEVENT')).toHaveLength(3)
    expect(lines.filter((l) => l === 'END:VEVENT')).toHaveLength(3)
  })
  it('uses all-day dates with an exclusive end', () => {
    expect(ics).toContain('DTSTART;VALUE=DATE:20270116')
    expect(ics).toContain('DTEND;VALUE=DATE:20270117')
  })
  it('names each date and escapes the event name', () => {
    expect(ics).toContain('SUMMARY:Abstracts close: Annual Congress\\, London\\; 2027')
    expect(ics).toContain('SUMMARY:Early bird ends: ')
  })
  it('carries the event page URL', () => {
    expect(ics).toContain('URL:https://medconf.vercel.app/conferences/42')
    expect(ics.replace(/\r\n /g, '')).toContain('Event page: https://medconf.vercel.app/conferences/42')
  })
  it('has stable, distinct UIDs that differ from the single-event export', () => {
    const uids = lines.filter((l) => l.startsWith('UID:'))
    expect(new Set(uids).size).toBe(3)
    expect(uids).toContain('UID:medconf-42-keydate-starts@medconf')
    expect(uids).not.toContain('UID:medconf-42@medconf')
    expect(generateKeyDatesIcs(opts).split('\r\n').filter((l) => l.startsWith('UID:'))).toEqual(uids)
  })
  it('keeps every physical line within 75 octets', () => {
    for (const l of lines) expect(new TextEncoder().encode(l).length).toBeLessThanOrEqual(75)
  })
})

describe('generateKeyDatesIcs with a cancellation notice', () => {
  const unfold = (s: string) => s.replace(/\r\n /g, '')
  const flagged = unfold(generateKeyDatesIcs({ ...opts, mayBeCancelled: true }))
  it('adds the (may be cancelled) suffix to every SUMMARY and the notice to DESCRIPTION', () => {
    expect(flagged).toContain('SUMMARY:Abstracts close: Annual Congress\\, London\\; 2027 (may be cancelled)')
    expect(flagged.match(/\(may be cancelled\)/g)?.length).toBeGreaterThanOrEqual(3)
    expect(flagged).toContain(`DESCRIPTION:${CANCEL_NOTICE_TEXT.replace(/,/g, '\\,')}.\\n\\nAbstracts close for`)
  })
  it('is byte-identical when not flagged', () => {
    const strip = (s: string) => s.replace(/DTSTAMP:\S+|X-WR-[^\r]*/g, '')
    expect(strip(generateKeyDatesIcs({ ...opts, mayBeCancelled: false }))).toBe(strip(generateKeyDatesIcs(opts)))
    expect(generateKeyDatesIcs(opts)).not.toContain('may be cancelled')
  })
})
