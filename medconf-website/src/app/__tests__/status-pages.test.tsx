import { describe, it, expect, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import NotFound from '@/app/not-found'
import EventNotFound from '@/app/conferences/[id]/not-found'
import ErrorPage from '@/app/error'
import GlobalError from '@/app/global-error'
import Loading from '@/app/conferences/loading'
import EventLoading from '@/app/conferences/[id]/loading'
import { metadata as notFoundMetadata } from '@/app/not-found'
import { SHARE_IMAGE_ALT, SHARE_OG_IMAGES, SHARE_TWITTER_IMAGES } from '@/app/share-image'
import { SITE_NAME } from '@/lib/site'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

vi.mock('@/app/globals.css', () => ({}))

const APP = join(__dirname, '..')
const GLOBALS = readFileSync(join(APP, 'globals.css'), 'utf8')

const text = (html: string) => html.replace(/<[^>]+>/g, ' ')

describe('404 pages', () => {
  it('root 404: poster title, sentence, Home and specialty links, no gated link', () => {
    const html = renderToStaticMarkup(<NotFound />)
    expect(html).toContain('type-poster')
    expect(text(html)).toContain('Page not found')
    expect(html).toContain('href="/"')
    expect(html).toContain('href="/#specialties"')
    expect(html).not.toContain('href="/conferences')
    expect(text(html)).not.toMatch(/[\u2014\u2013]/)
  })
  it('event 404 has the same look and links', () => {
    const html = renderToStaticMarkup(<EventNotFound />)
    expect(text(html)).toContain('Event not found')
    expect(html).toContain('href="/#specialties"')
    expect(html).not.toContain('href="/conferences')
    expect(text(html)).not.toMatch(/[\u2014\u2013]/)
  })
})

describe('error pages never show the error', () => {
  const error = Object.assign(new Error('SECRET connection string postgres://user:pw@host'), { digest: 'abc123' })
  it('error.tsx', () => {
    const html = renderToStaticMarkup(<ErrorPage error={error} reset={() => {}} />)
    expect(text(html)).toContain('Something went wrong')
    expect(text(html)).toContain('Try again')
    expect(html).toContain('href="/"')
    expect(html).not.toContain('SECRET')
    expect(html).not.toContain('postgres')
    expect(html).not.toContain('abc123')
    expect(text(html)).not.toMatch(/[\u2014\u2013]/)
  })
  it('global-error.tsx', () => {
    const html = renderToStaticMarkup(<GlobalError error={error} reset={() => {}} />)
    expect(html).toContain('<html')
    expect(text(html)).toContain('Something went wrong')
    expect(html).not.toContain('SECRET')
    expect(html).not.toContain('abc123')
    expect(html).toContain('prefers-color-scheme: dark')
  })
})

describe('loading', () => {
  it.each([
    ['directory', Loading],
    ['event page', EventLoading],
  ])('%s: delayed, token based, no spinner or pulse, announces "Loading…"', (_name, Component) => {
    const html = renderToStaticMarkup(<Component />)
    expect(html).toContain('loading-delay')
    expect(html).toContain('bg-surface-muted')
    expect(html).not.toContain('animate-spin')
    expect(html).not.toContain('animate-pulse')
    expect(html).toContain('Loading\u2026')
  })

  it('reduced motion keeps the 300 ms hold (the * rule would otherwise zero the delay)', () => {
    const reduce = GLOBALS.slice(GLOBALS.indexOf('@media (prefers-reduced-motion: reduce) {\n  html { scroll-behavior'))
    const block = reduce.slice(0, reduce.indexOf('\n}\n'))
    expect(block).toMatch(/animation-delay: 0ms !important/)
    expect(block).toMatch(/\.loading-delay \{\s*animation-delay: 300ms !important;\s*animation-duration: 1ms !important;/)
  })
})

describe('metadata', () => {
  it('root 404 has the title "Page not found"', () => {
    expect(notFoundMetadata.title).toBe('Page not found')
  })

  it('the share image names the site through SITE_NAME', () => {
    expect(SHARE_IMAGE_ALT.startsWith(`${SITE_NAME}:`)).toBe(true)
    const og = readFileSync(join(APP, 'opengraph-image.tsx'), 'utf8')
    expect(og).not.toContain("'MediCon")
    expect(og).not.toMatch(/>\s*MediCon\s*</)
    expect(og).toContain('{SITE_NAME}')
  })

  it('specialty and society pages keep the large share image', () => {
    for (const f of ['specialties/[slug]/page.tsx', 'societies/[code]/page.tsx']) {
      const src = readFileSync(join(APP, f), 'utf8')
      expect(src, f).toContain("card: 'summary_large_image'")
      expect(src, f).toContain('images: SHARE_OG_IMAGES')
      expect(src, f).toContain('images: SHARE_TWITTER_IMAGES')
    }
    expect(SHARE_OG_IMAGES[0]).toMatchObject({ url: '/opengraph-image', width: 1200, height: 630 })
    expect(SHARE_TWITTER_IMAGES[0]).toMatchObject({ url: '/twitter-image', width: 1200, height: 630 })
  })

  it('global-error sets the dark class on a client mount too (layout effect, not only the inline script)', () => {
    const src = readFileSync(join(APP, 'global-error.tsx'), 'utf8')
    expect(src).toMatch(/useLayoutEffect\(\(\) => \{[\s\S]*classList\.toggle\('dark', mq\.matches\)/)
  })
})
