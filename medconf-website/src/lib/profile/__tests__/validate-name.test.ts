import { describe, expect, it } from 'vitest'
import { validateFullName } from '../validate-name'

describe('validateFullName', () => {
  it('rejects empty, whitespace and nullish input', () => {
    expect(validateFullName('')).not.toBeNull()
    expect(validateFullName('   \t ')).not.toBeNull()
    expect(validateFullName(null)).not.toBeNull()
    expect(validateFullName(undefined)).not.toBeNull()
  })
  it('accepts 1 and 100 characters', () => {
    expect(validateFullName('J')).toBeNull()
    expect(validateFullName('a'.repeat(100))).toBeNull()
  })
  it('rejects 101 characters', () => {
    expect(validateFullName('a'.repeat(101))).not.toBeNull()
  })
  it('trims before counting', () => {
    expect(validateFullName('  ' + 'a'.repeat(100) + '  ')).toBeNull()
    expect(validateFullName(' ' + 'a'.repeat(101) + ' ')).not.toBeNull()
  })
})
