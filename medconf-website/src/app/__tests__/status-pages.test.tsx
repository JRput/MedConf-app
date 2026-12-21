import { describe, it, expect, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import NotFound from '@/app/not-found'
import EventNotFound from '@/app/conferences/[id]/not-found'
import ErrorPage from '@/app/error'
import GlobalError from '@/app/global-error'
import Loading from '@/app/conferences/loading'

vi.mock('@/app/globals.css', () => ({}))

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
  it('is delayed, token based and has no spinner', () => {
    const html = renderToStaticMarkup(<Loading />)
    expect(html).toContain('loading-delay')
    expect(html).toContain('bg-surface-muted')
    expect(html).not.toContain('animate-spin')
    expect(html).not.toContain('animate-pulse')
  })
})
