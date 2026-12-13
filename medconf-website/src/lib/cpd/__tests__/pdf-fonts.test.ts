import { readFileSync } from 'node:fs'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { buildCpdPdf } from '../pdf'
import { fontNeeds, hasCjk, needsExtendedFont, type FontLoader } from '../pdf-fonts'
import type { CpdEntry } from '../types'

const dir = path.resolve(__dirname, '../../../../public/fonts')
const requested: string[] = []
const disk: FontLoader = async (f) => {
  requested.push(f)
  return new Uint8Array(readFileSync(path.join(dir, f)))
}
const period = { label: '2026/27', start: '2026-04-01', end: '2027-03-31' }
function entry(title: string, reflection: string | null = null): CpdEntry {
  return {
    id: title, user_id: 'u', conference_id: null, title, organiser: null, start_date: '2026-06-01', end_date: null,
    location: null, format: null, event_type: 'conference', specialty: null, cpd_points: 6, points_source: 'event',
    points_status: 'confirmed', cpd_category: 'clinical', reflection, certificate_note: null,
    created_at: '2026-06-02T00:00:00Z', updated_at: '2026-06-02T00:00:00Z',
  } as CpdEntry
}

describe('font detection', () => {
  it('plain Latin-1 needs nothing', () => {
    expect(fontNeeds(['Café résumé – “quoted” … £5'])).toEqual({ noto: false, cjk: false })
  })
  it('Latin Extended / Greek need Noto Sans only', () => {
    expect(needsExtendedFont('Łódź')).toBe(true)
    expect(fontNeeds(['Łódź', 'Ελληνικά'])).toEqual({ noto: true, cjk: false })
  })
  it('CJK needs the SC font as well', () => {
    expect(hasCjk('中文 医学会议')).toBe(true)
    expect(fontNeeds(['中文 医学会议'])).toEqual({ noto: true, cjk: true })
  })
})

describe('buildCpdPdf with embedded fonts', () => {
  it('fetches no font for Latin-1 text', async () => {
    requested.length = 0
    await buildCpdPdf([entry('Cafe Resume')], period, { userName: null, includeReflections: true }, disk)
    expect(requested).toEqual([])
  })
  it('loads Noto Sans only (no CJK) for Polish + Greek, with no ? substitution', async () => {
    requested.length = 0
    const doc = await buildCpdPdf([entry('Łódź Ελληνικά', 'Ελληνικά Łódź')], period, { userName: null, includeReflections: true }, disk)
    expect(requested.sort()).toEqual(['NotoSans-Bold.ttf', 'NotoSans-Regular.ttf'])
    const pdf = Buffer.from(doc.output('arraybuffer')).toString('latin1')
    expect(pdf).toContain('NotoSans')
    expect(pdf).not.toContain('NotoSansSC')
  })
  it('loads the SC font only when CJK is present', async () => {
    requested.length = 0
    const doc = await buildCpdPdf([entry('中文 医学会议', '中文 reflection')], period, { userName: null, includeReflections: true }, disk)
    expect(requested).toContain('NotoSansSC-Regular.ttf')
    expect(Buffer.from(doc.output('arraybuffer')).toString('latin1')).toContain('NotoSansSC')
  })
  it('falls back to pdfSafe when a font fails to load', async () => {
    const fail: FontLoader = async () => {
      throw new Error('offline')
    }
    const doc = await buildCpdPdf([entry('Łódź')], period, { userName: null, includeReflections: false }, fail)
    expect(doc.getNumberOfPages()).toBe(1)
  })
})
