// About, FAQ and the CPD log's public page: what they say, where they link, and that they stay static and public.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, it, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { AboutPage } from '@/components/about/AboutPage'
import { CpdIntroPage } from '@/components/cpd-intro/CpdIntroPage'
import { FaqPage } from '@/components/faq/FaqPage'
import { FAQ_GROUPS } from '@/components/faq/content'
import { metadata as about } from '@/app/about/page'
import { metadata as cpd } from '@/app/cpd-log/page'
import { metadata as faq } from '@/app/faq/page'
import robots from '@/app/robots'
import { isGatedPath } from '@/lib/auth/gate'
import { SITE_NAME } from '@/lib/site'

const PAGES = [
  { path: '/about', html: renderToStaticMarkup(<AboutPage />), meta: about },
  { path: '/faq', html: renderToStaticMarkup(<FaqPage />), meta: faq },
  { path: '/cpd-log', html: renderToStaticMarkup(<CpdIntroPage />), meta: cpd },
]

describe.each(PAGES)('$path', ({ path, html, meta }) => {
  it('is public, with its own title, description and address', () => {
    expect(isGatedPath(path)).toBe(false)
    expect((robots().rules as { disallow: string[] }).disallow.some((d) => path === d || path.startsWith(`${d}/`))).toBe(false)
    expect(meta.alternates?.canonical).toBe(path)
    expect(String(meta.title)).toContain(SITE_NAME)
    expect(String(meta.description).length).toBeLessThanOrEqual(170)
  })
  it('has one main heading and no form', () => {
    expect(html.match(/<h1/g)).toHaveLength(1)
    expect(html).not.toMatch(/<(form|input|textarea)/)
  })
  it('reads no session, cookie, storage or database', () => {
    const file = path === '/about' ? 'about/page.tsx' : path === '/faq' ? 'faq/page.tsx' : 'cpd-log/page.tsx'
    expect(readFileSync(join(process.cwd(), 'src/app', file), 'utf8')).not.toMatch(/supabase|cookies\(|headers\(|localStorage/)
  })
})

describe('FAQ', () => {
  const html = PAGES[1].html
  it('has unique questions and group ids', () => {
    const qs = FAQ_GROUPS.flatMap((g) => g.items.map((i) => i.q))
    expect(new Set(qs).size).toBe(qs.length)
    expect(new Set(FAQ_GROUPS.map((g) => g.id)).size).toBe(FAQ_GROUPS.length)
  })
  it('answers what people search for', () => {
    for (const q of [
      'How do I find medical conferences in the UK?', 'How do I find conferences accepting abstracts or posters?',
      'Are there free medical conferences and CPD courses?', 'Can I use study leave for a conference?', 'How many CPD points do doctors need each year?',
    ]) expect(html).toContain(q)
  })
  it('sends people to the open specialty page, or through sign-up to the filtered directory', () => {
    expect(html).toContain('href="/specialties/haematology"')
    expect(html).toContain(`href="/auth/signup?next=${encodeURIComponent('/conferences?abstractsOpen=1')}"`)
    expect(html).toContain(`href="/auth/signup?next=${encodeURIComponent('/conferences?price=free')}"`)
    // never straight to a members-only list
    expect(html).not.toMatch(/href="\/(conferences|societies)"/)
  })
})

describe('CPD log page', () => {
  it('takes people to their log once they have signed in or up', () => {
    expect(PAGES[2].html).toContain('href="/auth/login?next=%2Fcpd"')
    expect(PAGES[2].html).toContain('href="/auth/signup?next=%2Fcpd"')
  })
})
