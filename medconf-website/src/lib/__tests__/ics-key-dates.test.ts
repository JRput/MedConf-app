import { describe, expect, it } from 'vitest'
import { generateKeyDatesIcs } from '../ics'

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
