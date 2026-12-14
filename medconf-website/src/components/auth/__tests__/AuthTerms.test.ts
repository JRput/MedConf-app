import { describe, it, expect } from 'vitest'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { AuthTerms } from '../AuthCard'
import { SocialSignIn } from '../SocialSignIn'
import type { ProviderKey } from '@/lib/auth/oauth'

const html = (v?: 'signup' | 'login') => renderToStaticMarkup(createElement(AuthTerms, v ? { variant: v } : {}))

describe('AuthTerms', () => {
  it('signup carries the 18+ wording and both links', () => {
    const h = html('signup')
    expect(h).toContain('you confirm you&#x27;re 18 or over')
    expect(h).toContain('href="/terms"')
    expect(h).toContain('href="/privacy"')
  })
  it('login (default) is the lighter wording with the same links', () => {
    for (const h of [html(), html('login')]) {
      expect(h).toContain('By signing in you agree to our')
      expect(h).not.toContain('18 or over')
      expect(h).toContain('href="/terms"')
      expect(h).toContain('href="/privacy"')
    }
  })
})

// UX Brief E §4: the terms notice is on screen with the Google / LinkedIn buttons too (they sit above the form).
const social = (from: 'login' | 'signup', providers: ProviderKey[]) =>
  renderToStaticMarkup(createElement(SocialSignIn, { from, next: '/saved', providers }))

describe('SocialSignIn (E4.1 + terms)', () => {
  it('renders nothing when both flags are off', () => {
    expect(social('login', [])).toBe('')
    expect(social('signup', [])).toBe('')
  })
  it('sign-up buttons carry the 18+ terms notice', () => {
    const h = social('signup', ['google', 'linkedin'])
    expect(h).toContain('Continue with Google')
    expect(h).toContain('Continue with LinkedIn')
    expect(h).toContain('you confirm you&#x27;re 18 or over')
    expect(h).toContain('href="/terms"')
    expect(h).toContain('href="/privacy"')
    // Notice comes after the buttons and before the email form divider.
    expect(h.indexOf('Continue with LinkedIn')).toBeLessThan(h.indexOf('18 or over'))
    expect(h.indexOf('18 or over')).toBeLessThan(h.indexOf('or use your email'))
  })
  it('sign-in buttons carry the sign-in notice', () => {
    const h = social('login', ['google'])
    expect(h).toContain('Continue with Google')
    expect(h).not.toContain('Continue with LinkedIn')
    expect(h).toContain('By signing in you agree to our')
  })
  it('buttons are real buttons (keyboard focus) at 44px (size lg = h-11); marks are inline SVG hidden from screen readers', () => {
    const h = social('login', ['google', 'linkedin'])
    expect(h.match(/<button[^>]*type="button"/g)).toHaveLength(2)
    expect(h).toContain('h-11')
    expect(h).toContain('focus-visible:ring-2')
    expect(h.match(/<svg[^>]*aria-hidden="true"/g)!.length).toBeGreaterThanOrEqual(2)
    expect(h).not.toContain('<script')
    expect(h).not.toContain('<img')
  })
})
