// Brief D §2 — the subscribable feed route. The RPC is mocked; the body is parsed by a minimal
// iCalendar validator (BEGIN/END pairing, required properties, CRLF, folding <= 75 octets).
import { beforeEach, describe, expect, it, vi } from 'vitest'

const rpc = vi.fn()
vi.mock('@/lib/supabase-server', () => ({ createSupabaseServerClient: () => ({ rpc }) }))

import { GET } from '../[file]/route'

const TOKEN = '123e4567-e89b-42d3-a456-426614174000'
const call = (file: string) => GET(new Request(`https://x.test/api/calendar/${file}`), { params: Promise.resolve({ file }) })

const row = (over: Record<string, unknown> = {}) => ({
  id: 7,
  conference_name: 'ESMO Congress, 2027; Berlin',
  start_date: '2027-10-01',
  end_date: '2027-10-04',
  city: 'Berlin',
  region: null,
  event_format: 'in_person',
  abstract_deadline: '2027-05-01',
  next_early_bird_deadline: '2027-07-01',
  ...over,
})

/** Minimal RFC 5545 structure check; returns unfolded lines. */
export function validateIcs(body: string): string[] {
  expect(body.startsWith('BEGIN:VCALENDAR\r\n')).toBe(true)
  expect(/(^|[^\r])\n/.test(body)).toBe(false) // CRLF only
  const physical = body.replace(/\r\n$/, '').split('\r\n')
  for (const l of physical) expect(new TextEncoder().encode(l).length).toBeLessThanOrEqual(75)
  const lines: string[] = []
  for (const l of physical) {
    if (l.startsWith(' ')) lines[lines.length - 1] += l.slice(1)
    else lines.push(l)
  }
  const stack: string[] = []
  for (const l of lines) {
    if (l.startsWith('BEGIN:')) stack.push(l.slice(6))
    else if (l.startsWith('END:')) expect(stack.pop()).toBe(l.slice(4))
  }
  expect(stack).toEqual([])
  expect(lines).toContain('VERSION:2.0')
  expect(lines.some((l) => l.startsWith('PRODID:'))).toBe(true)
  let ev: string[] | null = null
  for (const l of lines) {
    if (l === 'BEGIN:VEVENT') ev = []
    else if (l === 'END:VEVENT') {
      for (const p of ['UID:', 'DTSTAMP:', 'DTSTART', 'SUMMARY:']) expect(ev!.some((x) => x.startsWith(p))).toBe(true)
      ev = null
    } else ev?.push(l)
  }
  return lines
}

beforeEach(() => rpc.mockReset())

describe('GET /api/calendar/<token>.ics', () => {
  it('serves a valid calendar for a known token, only the returned rows', async () => {
    rpc.mockResolvedValue({ data: [row(), row({ id: 8, conference_name: 'Other', abstract_deadline: null, next_early_bird_deadline: null })], error: null })
    const res = await call(`${TOKEN}.ics`)
    expect(res.status).toBe(200)
    expect(res.headers.get('Content-Type')).toBe('text/calendar; charset=utf-8')
    expect(res.headers.get('Cache-Control')).toBe('private, max-age=3600')
    expect(rpc).toHaveBeenCalledWith('calendar_feed_events', { p_token: TOKEN })
    const body = await res.text()
    const lines = validateIcs(body)
    const uids = lines.filter((l) => l.startsWith('UID:'))
    expect(uids).toEqual([
      'UID:medconf-7@medconf',
      'UID:medconf-7-abstract@medconf',
      'UID:medconf-7-earlybird@medconf',
      'UID:medconf-8@medconf',
    ])
    expect(lines).toContain('SUMMARY:ESMO Congress\\, 2027\\; Berlin')
    expect(lines).toContain('URL:https://www.medi-con.co.uk/conferences/7')
  })

  it('has no price, fee, user or email text', async () => {
    rpc.mockResolvedValue({ data: [row()], error: null })
    const body = await (await call(`${TOKEN}.ics`)).text()
    expect(body).not.toMatch(/[£$€]|\b(GBP|USD|EUR|HKD|SGD)\b|\d+\.\d{2}|user_id|e-?mail|@(gmail|hotmail)/i)
    // The only "price" text is the early-bird marker, which carries a date and no amount.
    expect(body.match(/SUMMARY:.*/g)).toContain('SUMMARY:Early-bird price ends — ESMO Congress\\, 2027\\; Berlin')
  })

  // M1: zero rows -> a second definer lookup tells a valid token with nothing saved from an unknown one.
  const byFn = (feed: unknown, exists: unknown) =>
    rpc.mockImplementation(async (fn: string) => (fn === 'calendar_feed_events' ? feed : exists))

  it('answers 404 with no body for an unknown token (zero rows, token does not exist)', async () => {
    byFn({ data: [], error: null }, { data: false, error: null })
    const res = await call(`${TOKEN}.ics`)
    expect(res.status).toBe(404)
    expect(await res.text()).toBe('')
    expect(rpc).toHaveBeenCalledWith('calendar_feed_token_exists', { p_token: TOKEN })
  })

  it('answers 200 with an empty, valid calendar for a valid token with no saved live events', async () => {
    byFn({ data: [], error: null }, { data: true, error: null })
    const res = await call(`${TOKEN}.ics`)
    expect(res.status).toBe(200)
    expect(res.headers.get('Content-Type')).toBe('text/calendar; charset=utf-8')
    expect(res.headers.get('Cache-Control')).toBe('private, max-age=3600')
    const lines = validateIcs(await res.text())
    expect(lines).not.toContain('BEGIN:VEVENT')
    expect(lines[lines.length - 1]).toBe('END:VCALENDAR')
  })

  it('does not look the token up again when the feed has rows', async () => {
    byFn({ data: [row()], error: null }, { data: false, error: null })
    expect((await call(`${TOKEN}.ics`)).status).toBe(200)
    expect(rpc).toHaveBeenCalledTimes(1)
  })

  it('anything but a literal true from the lookup is 404', async () => {
    for (const data of [null, [], 'true', 1, {}]) {
      byFn({ data: [], error: null }, { data, error: null })
      expect((await call(`${TOKEN}.ics`)).status).toBe(404)
    }
  })

  it('a failed lookup answers 503 without detail (never a guessable 200)', async () => {
    byFn({ data: [], error: null }, { data: null, error: { message: `boom ${TOKEN}` } })
    const res = await call(`${TOKEN}.ics`)
    expect(res.status).toBe(503)
    expect(await res.text()).toBe('')
  })

  it.each(['not-a-uuid.ics', `${TOKEN}`, `${TOKEN}.txt`, `${TOKEN}.ics.ics`, '../etc.ics'])('404 without calling the database for %s', async (f) => {
    const res = await call(f)
    expect(res.status).toBe(404)
    expect(rpc).not.toHaveBeenCalled()
  })

  it('never leaks a database error', async () => {
    rpc.mockResolvedValue({ data: null, error: { message: `boom ${TOKEN}` } })
    const res = await call(`${TOKEN}.ics`)
    expect(res.status).toBe(503)
    expect(await res.text()).toBe('')
  })

  it('folds long non-ASCII names at 75 octets', async () => {
    rpc.mockResolvedValue({ data: [row({ conference_name: 'Congrès européen de médecine générale et de cardiologie interventionnelle — édition 2027 à Zürich' })], error: null })
    const body = await (await call(`${TOKEN}.ics`)).text()
    validateIcs(body)
  })
})
