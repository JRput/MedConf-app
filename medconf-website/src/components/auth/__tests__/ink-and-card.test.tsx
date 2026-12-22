import { describe, it, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { AuthCard } from '@/components/auth/AuthCard'
import { LockedPanel } from '@/components/auth/LockedPanel'

describe('auth card and locked panel (ticket S3)', () => {
  it('AuthCard title is the one h1, under a bracketed mono label', () => {
    const html = renderToStaticMarkup(<AuthCard title="Sign in" label="Your account"><span /></AuthCard>)
    expect(html.match(/<h1/g)).toHaveLength(1)
    expect(html).not.toContain('<h2')
    expect(html).toMatch(/<h1[^>]*type-poster-sm[^>]*>Sign in<\/h1>/)
    expect(html).toContain('chip-bracket')
    expect(html).toContain('Your account')
  })
  it('LockedPanel is an ink panel and still lists only the item names', () => {
    const html = renderToStaticMarkup(<LockedPanel items={['Fees and early-bird prices']} next="/conferences/1" />)
    expect(html).toContain('band-ink')
    expect(html).toContain('Unlock with a free account')
    expect(html).toContain('Fees and early-bird prices')
    // F-SITE S3-L5: no bracketed "Free account" label repeating the heading.
    expect(html).not.toContain('chip-bracket')
    expect(html).not.toContain('>Free account<')
  })
})
