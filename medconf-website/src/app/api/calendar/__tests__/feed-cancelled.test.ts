// D4-FEED — a may-be-cancelled event carries the notice in the feed (SUMMARY of every entry + DESCRIPTION of the
// main entry); unflagged output is unchanged; a missing may_be_cancelled key (column not yet migrated) = unflagged.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { CANCEL_NOTICE_TEXT } from '@/lib/cancel-notice'

const rpc = vi.fn()
vi.mock('@/lib/supabase-server', () => ({ createSupabaseServerClient: () => ({ rpc }) }))

import { GET } from '../[file]/route'

const TOKEN = '123e4567-e89b-42d3-a456-426614174000'
const call = () =>
  GET(new Request(`https://x.test/api/calendar/${TOKEN}.ics`), { params: Promise.resolve({ file: `${TOKEN}.ics` }) })

const row = (over: Record<string, unknown> = {}) => ({
  id: 7,
  conference_name: 'ESMO Congress',
  start_date: '2027-10-01',
  end_date: '2027-10-04',
  city: 'Berlin',
  region: null,
  event_format: 'in_person',
  abstract_deadline: '2027-05-01',
  next_early_bird_deadline: '2027-07-01',
  ...over,
})

const unfold = (body: string) => body.replace(/\r\n /g, '').split('\r\n')
// DTSTAMP is the generation time; drop it so two renders compare byte-for-byte
const stable = (body: string) => body.replace(/DTSTAMP:\S+/g, 'DTSTAMP:X')

beforeEach(() => rpc.mockReset())

describe('calendar feed: may be cancelled (D4-FEED)', () => {
  it('flagged event: every SUMMARY gets the suffix and the main entry opens its DESCRIPTION with the notice', async () => {
    rpc.mockResolvedValue({ data: [row({ may_be_cancelled: true })], error: null })
    const lines = unfold(await (await call()).text())
    expect(lines).toContain('SUMMARY:ESMO Congress (may be cancelled)')
    expect(lines).toContain('SUMMARY:Abstract deadline: ESMO Congress (may be cancelled)')
    expect(lines).toContain('SUMMARY:Early-bird price ends — ESMO Congress (may be cancelled)')
    // RFC 5545 escapes the comma; the sentence is the website's constant plus a full stop
    const desc = lines.filter((l) => l.startsWith('DESCRIPTION:'))
    expect(desc).toEqual([`DESCRIPTION:${(CANCEL_NOTICE_TEXT + '.').replace(/,/g, '\\,')}`])
    expect(CANCEL_NOTICE_TEXT).toBe("This event may have been cancelled — check the organiser's site")
  })

  it('unflagged (false), null and missing key all give byte-identical output to the old feed', async () => {
    const out: string[] = []
    for (const extra of [{}, { may_be_cancelled: false }, { may_be_cancelled: null }]) {
      rpc.mockResolvedValue({ data: [row(extra)], error: null })
      out.push(stable(await (await call()).text()))
    }
    expect(out[1]).toBe(out[0])
    expect(out[2]).toBe(out[0])
    expect(out[0]).not.toContain('cancelled')
    expect(out[0]).not.toContain('DESCRIPTION')
  })

  it('only the flagged event of several is marked', async () => {
    rpc.mockResolvedValue({
      data: [row({ may_be_cancelled: true }), row({ id: 8, conference_name: 'Other', may_be_cancelled: false })],
      error: null,
    })
    const lines = unfold(await (await call()).text())
    expect(lines).toContain('SUMMARY:Other')
    expect(lines).toContain('SUMMARY:ESMO Congress (may be cancelled)')
    expect(lines.filter((l) => l.includes('cancelled'))).toHaveLength(4) // 3 summaries + 1 description
  })
})
