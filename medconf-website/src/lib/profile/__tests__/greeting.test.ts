import { describe, expect, it } from 'vitest'
import { greetingFor } from '../greeting'

describe('greetingFor', () => {
  it('greets by first name', () => {
    expect(greetingFor('Jai Rajput')).toBe('Welcome back, Jai')
    expect(greetingFor('  Jai  ')).toBe('Welcome back, Jai')
  })
  it('falls back without a name', () => {
    expect(greetingFor(null)).toBe('Welcome back')
    expect(greetingFor(undefined)).toBe('Welcome back')
    expect(greetingFor('')).toBe('Welcome back')
    expect(greetingFor('   ')).toBe('Welcome back')
  })
  it('never greets with a title', () => {
    expect(greetingFor('Dr Jai Rajput')).toBe('Welcome back, Jai')
    expect(greetingFor('Dr. Jai Rajput')).toBe('Welcome back, Jai')
    expect(greetingFor('Prof Dr Jai')).toBe('Welcome back, Jai')
    expect(greetingFor('Dr')).toBe('Welcome back')
  })
})
