// The public "MediConnect, coming soon" page: the facts it must state, what it must never hold, its metadata, its place
// in the sitemap, the homepage link to it, and a guard that it stays static (no database, session, storage or form).

import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'

vi.mock('@supabase/ssr', () => ({
  createServerClient: () => ({
    rpc: () => Object.assign(Promise.resolve({ data: [], error: null }), { range: () => Promise.resolve({ data: [], error: null }) }),
  }),
}))

import MediConnectPage, { dynamic, metadata } from '@/app/mediconnect/page'
import sitemap from '@/app/sitemap'
import robots from '@/app/robots'
import { HowStage } from '@/components/home/HowStage'
import { HOW_STOPS } from '@/lib/home/how'
import { isGatedPath } from '@/lib/auth/gate'
import { signUpHref } from '@/lib/auth/urls'
import { SITE_NAME } from '@/lib/site'
import { COLLEAGUES, DRIFT_MAX, PEOPLE, SEATS, driftOf, faceOffsets } from '../seating'

const html = renderToStaticMarkup(<MediConnectPage />)
const text = html
  .replace(/<[^>]+>/g, ' ')
  .replace(/&#x27;/g, '’')
  .replace(/\s+/g, ' ')

describe('what the page says', () => {
  it.each([
    'MediConnect',
    'Coming soon',
    'mark Going or Interested',
    'Filter the list by specialty and grade',
    'one connect request, with a short note',
    'your profile will start private and stay private until you choose',
    'never shown to signed-out visitors or search engines',
    'Totals from 3 people',
    'Hide yourself from any one event',
    'Block or report anyone',
    'Your email address, CPD log and saved events are never shown to other members',
    'No chat',
    'Features may change before launch',
    '12 colleagues going',
    'Sam accepted',
    'You’ll need a free account. Already a member? There’s nothing to do until it opens.',
    'People you’ve already connected with can still see you',
    'Visible members can still appear by name',
    '13 going',
  ])('%s', (fact) => expect(text).toContain(fact))

  it('has one h1, then headings without a skipped level', () => {
    const levels = [...html.matchAll(/<h([1-6])/g)].map((m) => Number(m[1]))
    expect(levels[0]).toBe(1)
    expect(levels.filter((l) => l === 1)).toHaveLength(1)
    levels.slice(1).forEach((l, i) => expect(l - levels[i]).toBeLessThanOrEqual(1))
  })

  it('is titled MediConnect, with Coming soon beside it and the invitation underneath', () => {
    expect(html.match(/<h1[^>]*>(.*?)<\/h1>/)?.[1].replace(/<[^>]+>/g, '')).toBe('MediConnect')
    const [title, soon, line] = ['<h1', 'Coming soon', 'before you get there</span>'].map((x) => html.indexOf(x))
    expect(title).toBeGreaterThan(-1)
    expect(soon).toBeGreaterThan(title)
    expect(line).toBeGreaterThan(soon)
    expect(html).not.toContain('chip-bracket')
  })

  it('links to sign up and the Atlas', () => {
    expect(html).toContain(`href="${signUpHref()}"`)
    expect(html).toContain('href="/atlas"')
  })

  it('promises no date, claims no identity check, and uses no long dashes', () => {
    expect(text).not.toMatch(/launch(es|ing)? (in|on|by)|next (week|month|year)|20\d\d|early access|waitlist/i)
    expect(text).not.toMatch(/verif|vetted|identity|GMC|trusted by|members already/i)
    expect(text).not.toMatch(/[\u2014\u2013!]/)
  })
})

describe('what the page must not hold', () => {
  it('has no form, field, button, image, frame or outside address', () => {
    expect(html).not.toMatch(/<(form|input|select|textarea|img|iframe|script|video)\b/i)
    expect(html).not.toMatch(/<button\b/)
    expect(html).not.toMatch(/https?:\/\/(?!www\.w3\.org)/)
    expect(html).not.toMatch(/role="button"|tabindex/i)
  })

  it('hides every picture from assistive tech and gives one text alternative', () => {
    expect(html.match(/data-beat=/g)).toHaveLength(5)
    // Drop every aria-hidden block: no face, seat or card may be left, and the sentence appears once.
    expect(text.match(/Illustration, with invented people and an invented event/g)).toHaveLength(1)
    const hosts = html.match(/<div class="[^"]*"(?: data-(?:still|live)="")? aria-hidden="true">/g) ?? []
    expect(hosts).toHaveLength(6) // hero, four stills, the pinned hall
  })

  it('makes no database, session, storage or network call', () => {
    const dirs = [join(__dirname, '..'), join(__dirname, '../../../app/mediconnect')]
    const files = dirs.flatMap((d) => readdirSync(d).filter((f) => /\.tsx?$/.test(f)).map((f) => join(d, f)))
    expect(files.length).toBeGreaterThanOrEqual(6)
    for (const f of files) {
      const src = readFileSync(f, 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
      expect(src, f).not.toMatch(/supabase|useAuth|useGate|GatedLink|getUser|next\/headers|cookies\(|fetch\(|localStorage|sessionStorage|document\.cookie|gtag|process\.env/i)
    }
    expect(dynamic).toBe('force-static')
  })
})

describe('metadata and routes', () => {
  it('has a title, canonical and share data, and can be indexed', () => {
    expect(metadata.title).toBe(`MediConnect, coming soon — ${SITE_NAME}`)
    expect(metadata.alternates?.canonical).toBe('/mediconnect')
    expect(metadata.robots).toEqual({ index: true, follow: true })
    expect(metadata.openGraph).toMatchObject({ url: '/mediconnect', siteName: SITE_NAME, title: metadata.title })
    expect(String(metadata.description).length).toBeLessThanOrEqual(160)
  })
  it('is public, in the sitemap and not disallowed', async () => {
    expect(isGatedPath('/mediconnect')).toBe(false)
    expect((await sitemap()).filter((e) => e.url.endsWith('/mediconnect'))).toHaveLength(1)
    for (const p of ['/about', '/faq', '/cpd-log']) expect((await sitemap()).filter((e) => e.url.endsWith(p))).toHaveLength(1)
    const rules = robots().rules
    const disallow = ([] as string[]).concat((Array.isArray(rules) ? rules[0] : rules).disallow ?? [])
    expect(disallow.some((d) => '/mediconnect'.startsWith(d))).toBe(false)
  })
  it('the homepage’s Connect stop links here once and keeps its Coming soon badge', () => {
    const home = renderToStaticMarkup(<HowStage stops={HOW_STOPS} frames={[]} eventCount={1857} societyCount={147} />)
    expect(home.match(/href="\/mediconnect"/g)).toHaveLength(1)
    expect(home).toContain('See what’s coming')
    expect(home).toContain('Coming soon')
  })
})

describe('the hall', () => {
  it('seats you and the 12 colleagues in different seats', () => {
    expect(COLLEAGUES).toHaveLength(12)
    expect(new Set(PEOPLE.map((p) => p.initials)).size).toBe(13)
    expect(new Set(PEOPLE.map((p) => p.key)).size).toBe(13)
    for (const p of PEOPLE) expect(SEATS.some((s) => s.key === p.key && s.x === p.x && s.y === p.y)).toBe(true)
  })
  it('the filters keep the three people the card counts, one of them the person you meet', () => {
    const kept = COLLEAGUES.filter((p) => p.match)
    expect(kept).toHaveLength(3)
    expect(kept.filter((p) => p.role === 'met').map((p) => p.initials)).toEqual(['SO'])
    expect(text).toMatch(/3 of 12/)
  })
  it('no two seats overlap at the largest seat size, and only two people leave their seats to meet', () => {
    for (const a of SEATS) for (const b of SEATS) if (a !== b) expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(10.8)
    const movers = PEOPLE.filter((p) => faceOffsets(p).meetX !== 0)
    expect(movers.map((p) => p.initials)).toEqual(['You', 'SO'])
  })
  it('the hero moves each person a little, never far enough to touch a neighbour, and no two in step', () => {
    const moves = PEOPLE.map((_, i) => driftOf(i))
    for (const m of moves) {
      expect(Math.abs(m.x)).toBeGreaterThan(0.5)
      expect(Math.max(Math.abs(m.x), Math.abs(m.y))).toBeLessThanOrEqual(DRIFT_MAX)
      expect(m.startSeconds).toBeLessThanOrEqual(0)
    }
    expect(new Set(moves.map((m) => `${m.xSeconds}/${m.ySeconds}/${m.startSeconds}`)).size).toBe(PEOPLE.length)
  })
  it('the hero picture stays whole: no fade, nothing tied to scrolling, still off screen and for reduced motion', () => {
    const css = readFileSync(join(process.cwd(), 'src/components/mediconnect-teaser/teaser.module.css'), 'utf8')
    expect(css).not.toMatch(/animation-timeline|view-timeline|headOut|fadeOut/)
    expect(css).toMatch(/\[data-off\] \.face \{\s*animation-play-state: paused/)
    expect(css).toMatch(/prefers-reduced-motion: no-preference\) \{\s*\.heroHall \.face \{/)
  })
})
