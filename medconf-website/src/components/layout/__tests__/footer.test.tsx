import { describe, it, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { Footer } from '@/components/layout/Footer'
import { CONTACT_EMAIL, SITE_NAME } from '@/lib/site'

const html = renderToStaticMarkup(<Footer />)

describe('Footer (ink band)', () => {
  it('is an ink band in both themes', () => {
    expect(html).toContain('<footer class="band-ink')
  })
  it('keeps every link, in the same columns', () => {
    for (const href of ['/conferences', '/societies', '/mediconnect', '/submit', '/saved', '/cpd', '/settings', '/about', '/faq', '/privacy', '/terms', '/cookies']) {
      expect(html).toContain(`href="${href}"`)
    }
    expect(html).toContain(`href="mailto:${CONTACT_EMAIL}"`)
    for (const label of ['Contact us', 'Platform', 'Legal', 'Privacy policy', 'Terms of service', 'Cookie policy', 'Submit an event']) {
      expect(html).toContain(label)
    }
    expect(html).toContain(SITE_NAME)
    expect(html).toContain(`© ${new Date().getFullYear()}`)
  })
  it('has no em or en dash in its copy', () => {
    const text = html.replace(/<[^>]+>/g, ' ')
    expect(text).not.toMatch(/[\u2014\u2013]/)
    expect(text).toContain('We don&#x27;t take bookings.')
  })
  it('uses hover only through the hover-fine variant', () => {
    const classes = [...html.matchAll(/class="([^"]*)"/g)].map((m) => m[1]).join(' ')
    expect(classes).toContain('hover-fine:hover:')
    expect(classes.replace(/hover-fine:hover:/g, '')).not.toMatch(/(^|\s)hover:/)
  })
  it('keeps the 44 px tap targets on touch', () => {
    expect(html).toContain('min-h-11')
    expect(html).toContain('lg:min-h-0')
  })
})
