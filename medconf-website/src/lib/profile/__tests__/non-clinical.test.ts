import { describe, it, expect } from 'vitest'
import { shouldHideNonClinical } from '../non-clinical'

describe('shouldHideNonClinical', () => {
  it('hides non-clinical events for clinical specialties', () => {
    expect(shouldHideNonClinical('oncology')).toBe(true)
    expect(shouldHideNonClinical('cardiology')).toBe(true)
  })
  it('shows them for Leadership & Management', () => {
    expect(shouldHideNonClinical('leadership-management')).toBe(false)
  })
  it('hides them when the specialty is unknown', () => {
    expect(shouldHideNonClinical(null)).toBe(true)
    expect(shouldHideNonClinical(undefined)).toBe(true)
  })
})
