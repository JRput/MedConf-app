import { describe, it, expect, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { toSaveResult, saveFeedback, updateEntry, insertEntry, CPD_DATE_RANGE_MESSAGE } from '../entries'
import { registerFonts, familyFor, type FontDoc, type FontLoader } from '../pdf-fonts'
import { SessionAttendPicker, dedupeSessions } from '@/components/event/SessionAttendPicker'
import type { AttendableSession } from '../from-event'

const sess = (o: Partial<AttendableSession> = {}): AttendableSession => ({
  session_key: 'k1', start_date: '2026-11-12', end_date: null, start_time: '09:00', venue_name: 'Leeds Centre', city: 'Leeds', region: null, country: 'GB', ...o,
})

describe('L1 date_range reaches the forms', () => {
  const dateErr = { code: '23514', message: 'violates check constraint "cpd_entries_end_date_range_check"' }
  it('insert / update date refusals map to the date_range save result and the form message', async () => {
    const insDb = { from: () => ({ insert: () => ({ select: () => ({ single: async () => ({ data: null, error: dateErr }) }) }) }) }
    const updDb = { from: () => ({ update: () => ({ eq: () => ({ select: () => ({ single: async () => ({ data: null, error: dateErr }) }) }) }) }) }
    expect(toSaveResult(await insertEntry(insDb as never, {} as never))).toBe('date_range')
    expect(toSaveResult(await updateEntry(updDb as never, 'x', {}))).toBe('date_range')
    expect(saveFeedback('date_range')).toEqual({ errors: { start_date: CPD_DATE_RANGE_MESSAGE }, failed: false })
    expect(CPD_DATE_RANGE_MESSAGE).toBe('Enter a valid date between 1990 and 2100.')
  })
  it('other results keep the generic behaviour', () => {
    expect(toSaveResult({ ok: true, data: {} })).toBe(true)
    expect(toSaveResult({ ok: false })).toBe(false)
    expect(toSaveResult({ ok: true })).toBe(false)
    expect(saveFeedback(false)).toEqual({ failed: true })
    expect(saveFeedback(true)).toEqual({ failed: false })
  })
})

describe('L2 registerFonts without Bold', () => {
  const doc = () => {
    const added: string[] = []
    const d: FontDoc = { addFileToVFS: vi.fn(), addFont: (file, id, style) => { added.push(`${file}|${id}|${style}`) } }
    return { d, added }
  }
  const only = (missing: string): FontLoader => async (f) => {
    if (f === missing) throw new Error('404')
    return new Uint8Array([1, 2, 3])
  }
  it('Bold missing: Regular is registered under both styles, family loaded', async () => {
    const { d, added } = doc()
    const loaded = await registerFonts(d, { noto: true, cjk: false }, only('NotoSans-Bold.ttf'))
    expect(loaded.has('NotoSans')).toBe(true)
    expect(added).toEqual(['NotoSans-Regular.ttf|NotoSans|normal', 'NotoSans-Regular.ttf|NotoSans|bold'])
    expect(familyFor('Ωmega', loaded)).toBe('NotoSans')
  })
  it('Regular missing: family not loaded even though Bold loaded', async () => {
    const { d, added } = doc()
    const loaded = await registerFonts(d, { noto: true, cjk: false }, only('NotoSans-Regular.ttf'))
    expect(loaded.has('NotoSans')).toBe(false)
    expect(added).toEqual([])
    expect(familyFor('Ωmega', loaded)).toBe('helvetica')
  })
  it('both present: Regular and Bold registered', async () => {
    const { d, added } = doc()
    await registerFonts(d, { noto: true, cjk: false }, async () => new Uint8Array([1]))
    expect(added).toEqual(['NotoSans-Regular.ttf|NotoSans|normal', 'NotoSans-Bold.ttf|NotoSans|bold'])
  })
})

describe('L3 session picker', () => {
  it('no default selection and the add button is disabled until a session is chosen', () => {
    const html = renderToStaticMarkup(<SessionAttendPicker sessions={[sess(), sess({ session_key: 'k2', start_date: '2026-10-01' })]} />)
    expect(html).not.toMatch(/checked/)
    expect(html).toMatch(/<button[^>]*disabled[^>]*data-testid="attended-session-button"|data-testid="attended-session-button"[^>]*disabled/)
  })
  it('dedupes exact repeats only (date, time, venue, city); different venues stay separate; null and empty time are the same', () => {
    const rows = [
      sess({ session_key: 'new', venue_name: 'Leeds Centre' }),
      sess({ session_key: 'old', venue_name: 'Leeds Centre' }),
      sess({ session_key: 'other-time', start_time: '14:00' }),
      sess({ session_key: 'n1', start_date: '2026-10-01', start_time: null }),
      sess({ session_key: 'n2', start_date: '2026-10-01', start_time: '' }),
    ]
    expect(dedupeSessions(rows).map((r) => r.session_key)).toEqual(['new', 'other-time', 'n1'])
    const html = renderToStaticMarkup(<SessionAttendPicker sessions={rows} />)
    expect(html.match(/type="radio"/g)).toHaveLength(3)
  })
})

describe('D2-R2: multi-centre sessions', () => {
  it('keeps two sessions at the same date and time in different places', () => {
    const rows = [sess({ session_key: 'a', venue_name: 'Leeds Centre', city: 'Leeds' }),
                  sess({ session_key: 'b', venue_name: 'York Hall', city: 'York' })]
    expect(dedupeSessions(rows).map((r) => r.session_key)).toEqual(['a', 'b'])
  })
})
