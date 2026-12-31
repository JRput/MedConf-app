import { describe, expect, it } from 'vitest'
import { metadata as login } from '../login/layout'
import { metadata as signup } from '../signup/layout'
import { metadata as forgot } from '../forgot-password/layout'
import { metadata as reset } from '../reset-password/layout'
import { metadata as verify } from '../verify/layout'
import { generateMetadata as terms } from '../../terms/page'
import { generateMetadata as privacy } from '../../privacy/page'
import { generateMetadata as cookies } from '../../cookies/page'

// Search Console, Dec 2026: every /auth/login?next=... address was reported as "Duplicate without user-selected canonical".
describe('search details of the account and legal pages', () => {
  it('names one main address for sign in and sign up, whatever ?next= says', () => {
    expect(login.alternates?.canonical).toBe('/auth/login')
    expect(signup.alternates?.canonical).toBe('/auth/signup')
    expect(login.robots).toBeUndefined()
    expect(signup.robots).toBeUndefined()
  })
  it('keeps the email-flow pages out of search', () => {
    for (const m of [forgot, reset, verify]) expect(m.robots).toMatchObject({ index: false })
  })
  it('gives each account page its own title', () => {
    expect(new Set([login, signup, forgot, reset, verify].map((m) => m.title)).size).toBe(5)
  })
  it('names the main address of the legal pages', () => {
    expect([terms, privacy, cookies].map((m) => m().alternates?.canonical)).toEqual(['/terms', '/privacy', '/cookies'])
  })
})
