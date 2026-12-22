import { describe, expect, it } from 'vitest'
import {
  abstractStatus,
  informativeNote,
  isGenericAbstractNote,
  localTodayIso,
  type AbstractInput,
} from '@/lib/event/abstract-status'

const TODAY = '2027-01-10'
const st = (i: Partial<AbstractInput>, today = TODAY) =>
  abstractStatus({ open: false, deadline: null, note: null, ...i }, today)

describe('abstractStatus: every state', () => {
  it('open-dated: Open, dated line, countdown pill', () => {
    const s = st({ open: true, deadline: '2027-03-01' })
    expect(s).toMatchObject({ kind: 'open-dated', word: 'Open', deadlineLine: 'Deadline 1 Mar 2027' })
    expect(s.pill).toMatchObject({ text: 'Abstracts open', variant: 'info', struck: false })
  })
  it('open-undated: Open, not published yet, open pill', () => {
    const s = st({ open: true, note: 'Rolling submissions' })
    expect(s).toMatchObject({ kind: 'open-undated', word: 'Open', deadlineLine: 'Deadline not published yet' })
    expect(s.pill?.text).toBe('Abstracts open')
  })
  it('closed: whatever the flag, past deadline reads Closed with the date', () => {
    for (const open of [true, false]) {
      const s = st({ open, deadline: '2027-01-05' })
      expect(s).toMatchObject({ kind: 'closed', word: 'Closed', deadlineLine: 'Deadline was 5 Jan 2027' })
      expect(s.pill).toMatchObject({ text: 'Abstracts closed', struck: true })
    }
  })
  it('dated-unconfirmed: no word, no pill, hint', () => {
    const s = st({ open: false, deadline: '2027-02-01', note: 'Submission opens 1 January 2027' })
    expect(s).toMatchObject({ kind: 'dated-unconfirmed', word: null, pill: null, deadlineLine: 'Deadline 1 Feb 2027' })
    expect(s.hint).toBe("Check the organiser's site for when submissions open.")
    expect(informativeNote(s)).toBe('Submission opens 1 January 2027')
  })
  it('call-listed: Call for abstracts, no pill', () => {
    const s = st({ open: false, note: 'Call for papers \u2014 see page for submission date' })
    expect(s).toMatchObject({ kind: 'call-listed', word: 'Call for abstracts', pill: null, deadlineLine: 'Deadline not published yet' })
  })
  it('none: no deadline and no note, or a blank note', () => {
    expect(st({ open: true }).kind).toBe('none')
    expect(st({ open: false, note: '   ' }).kind).toBe('none')
    expect(st({ open: true, deadline: 'not a date' }).kind).toBe('none')
  })
})

describe('abstractStatus: boundaries and the invariant', () => {
  it('today is open, yesterday is closed, tomorrow is open', () => {
    expect(st({ open: true, deadline: TODAY })).toMatchObject({ kind: 'open-dated', pill: { text: 'Abstracts close today', variant: 'danger' } })
    expect(st({ open: true, deadline: '2027-01-09' }).kind).toBe('closed')
    expect(st({ open: true, deadline: '2027-01-11' })).toMatchObject({ kind: 'open-dated', pill: { text: 'Abstracts close tomorrow', variant: 'danger' } })
  })
  it('14 days is a warning countdown, 15 days is plain open', () => {
    expect(st({ open: true, deadline: '2027-01-24' }).pill).toMatchObject({ text: 'Abstracts close in 14 days', variant: 'warning' })
    expect(st({ open: true, deadline: '2027-01-25' }).pill).toMatchObject({ text: 'Abstracts open', variant: 'info' })
    expect(st({ open: true, deadline: '2027-01-13' }).pill).toMatchObject({ text: 'Abstracts close in 3 days', variant: 'danger' })
    expect(st({ open: true, deadline: '2027-01-14' }).pill).toMatchObject({ text: 'Abstracts close in 4 days', variant: 'warning' })
  })
  it('the word and the pill never disagree, across the whole input grid', () => {
    const deadlines = [null, '2026-12-01', '2027-01-09', TODAY, '2027-01-11', '2027-01-25', '2027-06-01']
    for (const open of [true, false]) for (const deadline of deadlines) for (const note of [null, 'a note']) {
      const s = st({ open, deadline, note })
      if (s.word === 'Closed') expect(s.pill?.text).toBe('Abstracts closed')
      if (s.word !== 'Closed' && s.pill) expect(s.pill.text).not.toMatch(/closed/i)
      if (s.pill && !s.pill.struck) expect(s.word).toBe('Open')
      if (s.word === 'Open') expect(s.pill?.struck).toBe(false)
      if (!open && s.kind !== 'closed') expect(s.pill).toBeNull()
    }
  })
  it('localTodayIso is the local calendar date', () => {
    expect(localTodayIso(new Date(2027, 0, 5, 23, 59))).toBe('2027-01-05')
  })
})

describe('generic notes', () => {
  it('exact match after trim, case and full stop, plus two narrow boilerplate shapes', () => {
    expect(isGenericAbstractNote('  See event page for details. ')).toBe(true)
    expect(isGenericAbstractNote('Abstract submission \u2014 closed')).toBe(false)
    expect(isGenericAbstractNote('See event page for details and the poster rules')).toBe(false)
  })
  it('is dropped next to a dated line, kept when it is the only information', () => {
    const generic = 'See event page for details'
    expect(informativeNote(st({ open: true, deadline: '2027-03-01', note: generic }))).toBeNull()
    expect(informativeNote(st({ open: true, note: generic }))).toBe(generic)
    expect(informativeNote(st({ open: false, note: generic }))).toBe(generic)
  })
})

describe('isGenericAbstractNote — live boilerplate shapes', () => {
  it.each([
    'Abstract submission — see page for submission date',
    'Poster submissions — see page for submission date',
    'Presentation proposals — see page for submission date',
    'Call for posters — see page for submission date',
    'Deadline from call for papers (www.acpgbi.org.uk)',
  ])('treats %s as generic', (n) => {
    expect(isGenericAbstractNote(n)).toBe(true)
  })
  it.each([
    'Abstract submissions — closed',
    'Submission opens 1 January 2027; Late-breaking abstracts close 6 May 2027',
    'Abstract submission not yet announced',
  ])('keeps %s', (n) => {
    expect(isGenericAbstractNote(n)).toBe(false)
  })
})
