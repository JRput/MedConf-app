import { describe, expect, it } from 'vitest'
import { matchTierLabel } from '../grade-pricing'

// E2-R3 (blind re-verify of 57edde8): two coverage-only vetoes.
describe('E2-R3', () => {
  it('BSCCP 2931 "Any other student" (colposcopy course audience) is not a medical student', () => {
    for (const label of ['Any other student', 'charge Any other student', 'Any other participant', 'Other trainees']) {
      expect(matchTierLabel('Medical Student', label).match).toBe(false)
      expect(matchTierLabel('Registrar', label).match).toBe(false)
    }
  })
  it('a bracketed "only" gloss naming two families matches nothing', () => {
    const label = 'SFO (Student Foundation Doctors Only) Member fee'
    for (const g of ['Medical Student', 'Foundation Doctor', 'Core Trainee'] as const) expect(matchTierLabel(g, label).match).toBe(false)
  })
  it('single-family only-glosses still narrow as before', () => {
    expect(matchTierLabel('Medical Student', 'SFO (Medical Students Only) Member/Non-Member Trainee fee').match).toBe(true)
    expect(matchTierLabel('Foundation Doctor', 'SFO (Foundation Doctors only) Trainee fee').match).toBe(true)
    expect(matchTierLabel('Medical Student', 'Medical students').match).toBe(true)
  })
})
