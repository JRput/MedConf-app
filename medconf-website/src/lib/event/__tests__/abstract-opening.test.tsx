import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { AbstractsBlock } from '@/components/event/AbstractsBlock'
import { EventStatus } from '@/components/domain/EventStatus'
import { hasAbstractSection } from '@/lib/conference-helpers'
import type { DirectoryEvent } from '@/lib/directory'
import { directoryFilterSpec } from '@/lib/directory-filter-spec'
import { DEFAULT_FILTERS } from '@/lib/directory-query'
import { abstractStatus } from '@/lib/event/abstract-status'
import { selectKeyDates } from '@/lib/event/key-dates'
import type { Conference } from '@/lib/types'

const TODAY = '2026-12-31'
const s = (x: Partial<Parameters<typeof abstractStatus>[0]>) =>
  abstractStatus({ open: false, deadline: null, note: null, ...x }, TODAY)

describe('when abstracts open', () => {
  it('shows both dates before the call opens', () => {
    const r = s({ deadline: '2027-05-10', opens: '2027-03-01' })
    expect([r.word, r.opening, r.deadlineLine, r.openingSoon, r.hint, r.pill]).toEqual([
      'Not open yet', 'Opens 1 Mar 2027', 'Closes 10 May 2027', true, null, null,
    ])
  })
  it("uses the organiser's words without an exact day", () => {
    expect(s({ opensText: 'in June 2027' }).opening).toBe('Opens in June 2027')
    expect(s({ opensText: 'soon' }).opening).toBe('Opening soon')
    expect(s({ opensText: 'later' }).opening).toBe('Opening date to be announced')
    expect(s({ opensText: 'soon' }).kind).toBe('opening')
  })
  it('never claims an unconfirmed call is open', () => {
    expect(s({ opens: TODAY }).opening).toBe('Due to open today')
    const late = s({ opens: '2026-12-20', deadline: '2027-02-01' })
    expect([late.opening, late.openingSoon, late.word]).toEqual(['Was due to open on 20 Dec 2026', false, null])
    expect(late.hint).toMatch(/organiser's site/)
  })
  it('an open call keeps its wording and adds the day it opened; a closed one says nothing', () => {
    const open = s({ open: true, deadline: '2027-02-01', opens: '2026-12-01' })
    expect([open.word, open.opening, open.deadlineLine]).toEqual(['Open', 'Opened 1 Dec 2026', 'Deadline 1 Feb 2027'])
    expect(s({ open: true, deadline: '2027-02-01', opens: '2027-01-20' }).opening).toBeNull()
    expect(s({ deadline: '2026-12-01', opens: '2026-10-01' }).opening).toBeNull()
  })
  it('without opening facts nothing changes', () => {
    const r = s({ deadline: '2027-05-10' })
    expect([r.kind, r.deadlineLine, r.opening, r.openingSoon]).toEqual(['dated-unconfirmed', 'Deadline 10 May 2027', null, false])
  })
  it('drops the old note that repeated the opening date', () => {
    expect(s({ note: 'Abstract submission opens 1 March 2027', opens: '2027-03-01' }).note).toBeNull()
  })
})

describe('where it shows', () => {
  const conf = { abstract_open: false, abstract_deadline: null, abstract_deadline_note: null, abstract_opens_text: 'in early 2099' } as unknown as Conference
  it('renders the abstracts section from the opening alone', () => {
    expect(hasAbstractSection(conf)).toBe(true)
    const html = renderToStaticMarkup(<AbstractsBlock conference={conf} />)
    expect(html).toContain('Not open yet')
    expect(html).toContain('Opens in early 2099')
  })
  it('adds "Abstracts open" and the closing date to the key dates', () => {
    const k = selectKeyDates({ today: TODAY, abstractOpens: '2027-03-01', abstractDeadline: '2027-05-10', abstractOpen: false, startsOn: '2027-09-01' })
    expect(k.map((x) => x.label)).toEqual(['Today', 'Abstracts open', 'Abstracts close', 'Starts'])
    // a call that is not open and has no opening day ahead stays off the timeline, as before
    expect(selectKeyDates({ today: TODAY, abstractDeadline: '2027-05-10', abstractOpen: false, startsOn: '2027-09-01' }).map((x) => x.label)).toEqual(['Today', 'Starts'])
  })
  it('labels a list row, but never one whose abstracts are open', () => {
    const ev = { startDate: '2099-09-01', endDate: null, abstractDeadline: null, abstractDeadlineNote: null, abstractOpen: false } as unknown as DirectoryEvent
    expect(renderToStaticMarkup(<EventStatus event={{ ...ev, abstractOpens: '2099-03-01' }} />)).toContain('Abstracts: opens 1 Mar 2099')
    expect(renderToStaticMarkup(<EventStatus event={{ ...ev, abstractOpensText: 'soon' }} />)).toContain('Abstracts opening soon')
    expect(renderToStaticMarkup(<EventStatus event={ev} />)).toBe('')
  })
  it('filters on the view column', () => {
    expect(directoryFilterSpec({ ...DEFAULT_FILTERS, abstractsOpening: true })).toContainEqual(['eq', 'abstract_opening_soon', true])
  })
})
