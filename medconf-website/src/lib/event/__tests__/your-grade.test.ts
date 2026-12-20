// F5 H-1: "Your price" never shows an early bird that is expired or has no known deadline.
import { describe, expect, it } from 'vitest'
import { yourGradePrice } from '../your-grade'
import { labelUntil } from '@/lib/headline-prices'

const today = '2026-12-20'
const std = { tier_label: 'Registrar', price_gbp: 150, currency: 'GBP' }

describe('labelUntil', () => {
  it('reads the closing date written in a label', () => {
    expect(labelUntil('Registrar early bird until 14 January 2027')).toBe('2027-01-14')
    expect(labelUntil('Early bird (by 1st Dec 2026)')).toBe('2026-12-01')
    expect(labelUntil('Registrar')).toBeNull()
    expect(labelUntil(null)).toBeNull()
  })
})

describe('yourGradePrice eligibility', () => {
  it('ignores a label-dated early bird that has expired', () => {
    const t = [{ tier_label: 'Registrar early bird until 1 December 2026', price_gbp: 90, currency: 'GBP' }, std]
    expect(yourGradePrice('Registrar', t, today)).toMatchObject({ min: 150, max: 150 })
  })
  it('keeps a label-dated early bird that is still open (and on its last day)', () => {
    const open = [{ tier_label: 'Registrar early bird until 14 January 2027', price_gbp: 90, currency: 'GBP' }, std]
    expect(yourGradePrice('Registrar', open, today)).toMatchObject({ min: 90, max: 150 })
    const lastDay = [{ tier_label: 'Registrar early bird until 20 December 2026', price_gbp: 90, currency: 'GBP' }, std]
    expect(yourGradePrice('Registrar', lastDay, today)).toMatchObject({ min: 90 })
  })
  it('excludes a flag-only early bird (no deadline anywhere)', () => {
    const t = [{ tier_label: 'Registrar', price_gbp: 90, currency: 'GBP', is_early_bird: true }, { ...std, price_gbp: 150 }]
    expect(yourGradePrice('Registrar', t, today)).toMatchObject({ min: 150, max: 150 })
    expect(yourGradePrice('Registrar', [t[0]], today)).toBeNull()
  })
  it('excludes a label-only early bird with no deadline', () => {
    expect(yourGradePrice('Registrar', [{ tier_label: 'Registrar early bird', price_gbp: 90, currency: 'GBP' }], today)).toBeNull()
  })
  it('uses the deadline column over nothing: expired ignored, deadline day kept', () => {
    const eb = { tier_label: 'Registrar', price_gbp: 90, currency: 'GBP', is_early_bird: true }
    expect(yourGradePrice('Registrar', [{ ...eb, early_bird_deadline: '2026-12-19' }, std], today)).toMatchObject({ min: 150 })
    expect(yourGradePrice('Registrar', [{ ...eb, early_bird_deadline: '2026-12-20' }, std], today)).toMatchObject({ min: 90 })
  })
  it('gives nothing when only expired early birds remain', () => {
    expect(
      yourGradePrice('Registrar', [{ tier_label: 'Registrar early bird until 1 December 2026', price_gbp: 90, currency: 'GBP' }], today),
    ).toBeNull()
  })
  it('keeps the member £0 rules', () => {
    const t = [
      { tier_label: 'Registrar - Member', price_gbp: 0, currency: 'GBP' },
      { tier_label: 'Registrar - Non-member', price_gbp: 150, currency: 'GBP' },
    ]
    expect(yourGradePrice('Registrar', t, today)).toMatchObject({ min: 150, memberFree: true })
    expect(yourGradePrice('Registrar', [t[0]], today)).toMatchObject({ membersOnly: true })
  })
  it('gives nothing for mixed currencies', () => {
    const t = [std, { tier_label: 'Registrar - Non-member', price_gbp: 120, currency: 'EUR' }]
    expect(yourGradePrice('Registrar', t, today)).toBeNull()
  })
  it('does not let an unmatched early bird (another grade) matter', () => {
    const t = [{ tier_label: 'Consultant early bird', price_gbp: 200, currency: 'GBP', is_early_bird: true }, std]
    expect(yourGradePrice('Registrar', t, today)).toMatchObject({ min: 150, max: 150 })
  })
})
