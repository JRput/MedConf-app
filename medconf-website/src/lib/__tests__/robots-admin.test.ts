import { describe, expect, it } from 'vitest'
import robots from '../../app/robots'

describe('robots', () => {
  it('disallows /admin (covers /admin/sources and /admin/moderation)', () => {
    const rules = robots().rules
    const first = Array.isArray(rules) ? rules[0] : rules
    const disallow = ([] as string[]).concat(first.disallow ?? [])
    expect(disallow).toContain('/admin')
  })
})
