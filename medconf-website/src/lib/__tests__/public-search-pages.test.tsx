// The public pages for search visitors (owner, 30 Dec 2026): abstract dates, the locked list, browse pages.
import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

vi.mock('@/hooks/useAuth', () => ({ useAuth: () => ({ user: null, loading: false }) }))

import { AbstractDates, abstractDateRows } from '@/components/event/AbstractDates'
import { lockedEventItems } from '@/components/event/EventTeaser'
import { LockedPanel } from '@/components/auth/LockedPanel'
import { PublicDirectory } from '@/components/directory/PublicDirectory'
import { publicSocietyItems } from '@/components/societies/PublicSocieties'
import { daysLeftLabel, deadlinesByMonth, deadlinesYear, moreDeadlinesText } from '@/lib/abstract-deadlines'
import type { HomePreview, PublicDeadline } from '@/lib/preview'

const T = '2026-12-30'
const dates = (d: Partial<Parameters<typeof abstractDateRows>[0]>) => abstractDateRows({ abstract_deadline: null, abstract_opens: null, abstract_opens_text: null, ...d }, T)

describe('abstract dates on the event page', () => {
  it('open call: opens and closes, reminder before it closes', () => {
    expect(dates({ abstract_opens: '2027-01-01', abstract_deadline: '2027-02-28' })).toEqual({
      rows: [{ label: 'Opens', value: '1 Jan 2027' }, { label: 'Closes', value: '28 Feb 2027' }],
      remind: 'closes',
    })
    expect(dates({ abstract_opens: '2026-11-01', abstract_deadline: T })!.rows.map((r) => r.label)).toEqual(['Opened', 'Closes'])
  })
  it('a past deadline is closed, with no reminder', () => {
    expect(dates({ abstract_opens: '2026-10-01', abstract_deadline: '2026-12-29' })).toEqual({ rows: [{ label: 'Closed', value: '29 Dec 2026' }], remind: null })
  })
  it('only an opening date or words', () => {
    expect(dates({ abstract_opens: '2027-03-01' })).toMatchObject({ remind: 'opens' })
    expect(dates({ abstract_opens_text: 'in early March' })).toEqual({ rows: [{ label: 'Opens', value: 'Early March' }], remind: null })
    expect(dates({ abstract_opens_text: 'later' })!.rows[0].value).toBe('To be announced')
  })
  it('nothing known, or an opening day already past with no deadline: no card', () => {
    expect(dates({})).toBeNull()
    expect(dates({ abstract_opens: '2026-10-01' })).toBeNull()
  })
  it('the reminder leads to sign-up and back to the event', () => {
    const html = renderToStaticMarkup(<AbstractDates today={T} event={{ id: 7, abstract_deadline: '2027-02-28', abstract_opens: null, abstract_opens_text: null }} />)
    expect(html).toContain('Remind me before this closes')
    expect(html).toContain('href="/auth/signup?next=%2Fconferences%2F7"')
  })
})

describe('the locked list', () => {
  it('names the venue and abstracts only when the event has them, and never sessions', () => {
    expect(lockedEventItems({})).toEqual(['Fees and early-bird prices', 'CPD points', 'Booking and organiser links'])
    expect(lockedEventItems({ has_venue: true, abstract_opens_text: 'soon' })).toContain('Venue and map link')
    const html = renderToStaticMarkup(<LockedPanel items={lockedEventItems({ has_venue: true })} next="/conferences/1" />)
    for (const t of ['For this event', 'With your account', 'Atlas map', 'export your CPD points', 'MediConnect', 'Coming soon']) expect(html).toContain(t)
    expect(html).not.toMatch(/sessions and programme/i)
  })
})

describe('the abstract deadlines page', () => {
  const row = (id: number, abstract_deadline: string) => ({ id, abstract_deadline }) as PublicDeadline
  it('groups by month, soonest first; days left; the year people search for', () => {
    expect(deadlinesByMonth([row(1, '2026-12-31'), row(2, '2027-01-04'), row(3, '2027-01-09')]).map((g) => [g.label, g.rows.length])).toEqual([['December 2026', 1], ['January 2027', 2]])
    expect([T, '2026-12-31', '2027-01-04'].map((d) => daysLeftLabel(d, T))).toEqual(['Closes today', 'Closes tomorrow', '5 days left'])
    expect(['2026-08-31', '2026-09-01', T, '2027-01-01'].map(deadlinesYear)).toEqual([2026, 2027, 2027, 2027])
    expect(moreDeadlinesText(1)).toMatch(/^1 more abstract deadline —/)
  })
})

describe('the public browse pages', () => {
  const preview = { landing_specialties: [{ specialty: 'Oncology', count: 5 }], landing_societies: [{ society: 'RCGP', count: 4 }, { society: 'Community', count: 9 }, { society: 'NotACode', count: 1 }] } as unknown as HomePreview
  it('directory: specialty pages with counts, search opens sign-up, nothing leads to the members’ list directly', () => {
    const html = renderToStaticMarkup(<PublicDirectory preview={preview} today={T} />)
    expect(html).toContain('href="/specialties/oncology"')
    expect(html).not.toContain('href="/specialties/cardiology"')
    expect(html).toContain('href="/abstract-deadlines"')
    expect(html).toContain('href="/societies"')
    expect(html).not.toMatch(/href="\/conferences/)
    // Numbers unavailable: every specialty is still linked.
    expect(renderToStaticMarkup(<PublicDirectory preview={null} today={T} />)).toContain('href="/specialties/cardiology"')
  })
  it('societies: known codes only, each to its public page', () => {
    expect(publicSocietyItems(preview).map((s) => [s.short, s.href, s.count])).toEqual([['RCGP', '/societies/RCGP', 4]])
    expect(publicSocietyItems(null)).toEqual([])
  })
})
