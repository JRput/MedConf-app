import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { AbstractsBlock } from '@/components/event/AbstractsBlock'
import { DeadlineBadge } from '@/components/domain/DeadlineBadge'
import { EventPanelBody } from '@/components/calendar/EventPanel'
import { summaryKeyDates } from '@/components/directory/EventSummaryCard'
import { EventStatus } from '@/components/domain/EventStatus'
import type { Conference } from '@/lib/types'
import type { DirectoryEvent } from '@/lib/directory'

const iso = (n: number) => {
  const d = new Date()
  d.setDate(d.getDate() + n)
  const p = (x: number) => String(x).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}
const text = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/&#x27;|&#39;/g, "'").replace(/\s+/g, ' ')

const conf = (over: Partial<Conference> = {}) =>
  ({ id: 1, name: 'X', abstract_open: false, abstract_deadline: null, abstract_deadline_note: null, ...over }) as unknown as Conference
const block = (over: Partial<Conference>) => text(renderToStaticMarkup(<AbstractsBlock conference={conf(over)} />))

describe('AbstractsBlock', () => {
  it('open call far away shows the deadline date (the owner screenshot case)', () => {
    const t = block({ abstract_open: true, abstract_deadline: iso(90) })
    expect(t).toContain('Open')
    expect(t).toMatch(/Deadline \d{1,2} [A-Z][a-z]{2} \d{4}/)
    expect(t).toContain('Abstracts open')
    expect(t).not.toContain('Closed')
  })
  it('never shows Closed next to an open pill, for any flag/date/note combination', () => {
    for (const open of [true, false]) for (const d of [null, iso(-3), iso(0), iso(5), iso(90)]) for (const note of [null, 'Some note']) {
      const t = block({ abstract_open: open, abstract_deadline: d, abstract_deadline_note: note })
      expect(t.includes('Closed') && t.includes('Abstracts open'), `${open} ${d} ${note}`).toBe(false)
    }
  })
  it('closed shows when the deadline was', () => {
    const t = block({ abstract_open: true, abstract_deadline: iso(-10) })
    expect(t).toContain('Closed')
    expect(t).toContain('Deadline was')
    expect(t).toContain('Abstracts closed')
    expect(t).not.toContain('Abstracts open')
  })
  it('a "closed" note without a date reads as closed, not as a call with no deadline yet', () => {
    const t = block({ abstract_deadline_note: 'Abstract submission — closed' })
    expect(t).toContain('Closed')
    expect(t).toContain('Abstracts closed')
    expect(t).not.toContain('Call for abstracts')
    expect(t).not.toContain('not published yet')
    expect(t).not.toContain('— closed')
    expect(block({ abstract_deadline_note: 'Poster submissions — closed' })).toContain('Poster submissions — closed')
  })
  it('flag false with a future date: no open pill, no Open word, hint shown', () => {
    const t = block({ abstract_open: false, abstract_deadline: iso(40), abstract_deadline_note: 'Submission opens 1 January 2027' })
    expect(t).not.toContain('Abstracts open')
    expect(t).not.toMatch(/\bOpen\b/)
    expect(t).not.toContain('Closed')
    expect(t).toContain('Submission opens 1 January 2027')
    expect(t).toContain("Check the organiser's site for when submissions open.")
  })
  it('call listed with no date', () => {
    const t = block({ abstract_open: false, abstract_deadline_note: 'Poster call, see programme' })
    expect(t).toContain('Call for abstracts')
    expect(t).toContain('Deadline not published yet')
    expect(t).toContain('Poster call, see programme')
    expect(t).not.toContain('Abstracts open')
  })
  it('generic note is skipped next to a dated line; renders nothing without info', () => {
    expect(block({ abstract_open: true, abstract_deadline: iso(40), abstract_deadline_note: 'See event page for details' })).not.toContain('See event page')
    expect(block({ abstract_open: true })).toBe('')
  })
  it('no em dash in the rendered block', () => {
    expect(renderToStaticMarkup(<AbstractsBlock conference={conf({ abstract_open: true, abstract_deadline: iso(5) })} />)).not.toContain('\u2014')
  })
})

describe('DeadlineBadge open prop', () => {
  it('note-only badge needs an explicit open', () => {
    expect(renderToStaticMarkup(<DeadlineBadge deadline={null} note="x" />)).toBe('')
    expect(renderToStaticMarkup(<DeadlineBadge deadline={null} note="x" open={false} />)).toBe('')
    expect(renderToStaticMarkup(<DeadlineBadge deadline={null} note="x" open />)).toContain('Abstracts open')
  })
  it('open=false hides a dated open pill but not the closed pill', () => {
    expect(renderToStaticMarkup(<DeadlineBadge deadline={iso(40)} open={false} />)).toBe('')
    expect(renderToStaticMarkup(<DeadlineBadge deadline={iso(-2)} open={false} showClosed />)).toContain('Abstracts closed')
  })
})

const ev = (over: Partial<DirectoryEvent> = {}): DirectoryEvent => ({
  id: 1, name: 'Congress', href: '/conferences/1', specialty: 'Cardiology', eventType: 'conference',
  isFlagship: false, isOnDemand: false, isSoldOut: false, startDate: '2099-03-11', endDate: '2099-03-12', format: 'in_person',
  city: 'Salford', venueName: null, region: null, society: 'APM', priceMin: 120, priceMax: 120, currency: 'GBP',
  cpdAccredited: false, cpdPoints: null, abstractDeadline: null, abstractDeadlineNote: null, abstractOpen: false,
  organiserUrl: null, ...over,
})

describe('EventPanel and directory surfaces', () => {
  const panel = (e: DirectoryEvent) => text(renderToStaticMarkup(<EventPanelBody event={e} />))
  it('panel: open far away has the open pill and a dated line', () => {
    const t = panel(ev({ abstractOpen: true, abstractDeadline: iso(90) }))
    expect(t).toContain('Abstracts open')
    expect(t).toMatch(/Deadline \d/)
  })
  it('panel: closed shows Deadline was and the closed pill, no open pill', () => {
    const t = panel(ev({ abstractOpen: false, abstractDeadline: iso(-4) }))
    expect(t).toContain('Deadline was')
    expect(t).toContain('Abstracts closed')
    expect(t).not.toContain('Abstracts open')
  })
  it('panel: flag false with a future date shows no open pill', () => {
    const t = panel(ev({ abstractOpen: false, abstractDeadline: iso(40), abstractDeadlineNote: 'Submission opens 1 January 2027' }))
    expect(t).not.toContain('Abstracts open')
    expect(t).toMatch(/Deadline \d/)
  })
  it('summary card key dates wording per state', () => {
    const today = iso(0)
    const label = (e: Partial<DirectoryEvent>) => summaryKeyDates(ev(e), today).filter((d) => d.key === 'abstracts')
    expect(label({ abstractOpen: true, abstractDeadline: iso(40) })[0]).toMatchObject({ label: 'Abstracts close' })
    expect(label({ abstractOpen: false, abstractDeadline: iso(-3) })[0]).toMatchObject({ label: 'Abstracts closed', sub: null })
    expect(label({ abstractOpen: false, abstractDeadline: null, abstractDeadlineNote: 'Abstract submission — closed' })[0])
      .toMatchObject({ label: 'Abstracts', value: 'Closed', sub: null })
    expect(label({ abstractOpen: false, abstractDeadline: iso(40), abstractDeadlineNote: 'Opens in March' })[0]).toMatchObject({ label: 'Abstract deadline', sub: 'Opens in March' })
    expect(label({ abstractOpen: true, abstractDeadlineNote: 'Rolling' })[0]).toMatchObject({ value: 'Open', sub: 'Rolling' })
    expect(label({ abstractOpen: false, abstractDeadlineNote: 'Call for papers \u2014 see page for submission date' })).toEqual([])
    expect(label({ abstractOpen: false, abstractDeadlineNote: 'Poster call, see programme' })[0]).toMatchObject({ value: 'Call for abstracts' })
  })
  it('row chip never shows the open pill for a flag-false row', () => {
    expect(renderToStaticMarkup(<EventStatus event={ev({ abstractOpen: false, abstractDeadlineNote: 'x' })} />)).toBe('')
  })
})
