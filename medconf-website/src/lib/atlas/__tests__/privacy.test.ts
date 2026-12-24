// Near me privacy guards: the location is asked for only after a tap, kept coarse, never stored, never in the URL.
// Also: the Permissions-Policy header allows geolocation for this site only and only on /atlas (F-ATLAS finding 4) and
// the directory list at exactly /conferences (ATLAS-P2-T2, the Nearest sort).
import { describe, expect, it } from 'vitest'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import nextConfig from '../../../../next.config'
// eslint-disable-next-line @typescript-eslint/no-require-imports
const { buildCustomRoute } = require('next/dist/lib/build-custom-route') as { buildCustomRoute: (type: 'header', route: { source: string }) => { regex: string } }

const SRC = join(__dirname, '..', '..', '..')
const ATLAS_DIRS = ['app/atlas', 'components/atlas', 'lib/atlas', 'app/api/atlas']

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name)
    if (statSync(full).isDirectory()) return name === '__tests__' ? [] : files(full)
    return /\.(tsx?|css)$/.test(name) ? [full] : []
  })
}
const ATLAS = ATLAS_DIRS.flatMap((d) => files(join(SRC, d))).map((f) => ({ path: relative(SRC, f), text: readFileSync(f, 'utf8') }))

describe('Near me never stores or sends a location', () => {
  it('no Atlas file touches browser storage or cookies', () => {
    const hits = ATLAS.filter((f) => /localStorage|sessionStorage|indexedDB|document\.cookie|cookies\(\)\.set/.test(f.text)).map((f) => f.path)
    expect(hits).toEqual([])
  })

  const nearMeHandler = () => {
    const text = ATLAS.find((f) => f.path === 'components/atlas/AtlasNearMe.tsx')!.text
    const start = text.indexOf('const locate = (fromKeyboard: boolean) => {')
    expect(start).toBeGreaterThan(0)
    return { text, handler: text.slice(start, text.indexOf('return (\n', start)) }
  }

  it('geolocation is read in one place only, inside the "Use my location" handler, coarse, with a timeout', () => {
    const users = ATLAS.filter((f) => /navigator\.geolocation/.test(f.text)).map((f) => f.path)
    expect(users).toEqual(['components/atlas/AtlasNearMe.tsx'])
    const { text, handler } = nearMeHandler()
    expect(handler).toContain('navigator.geolocation.getCurrentPosition')
    expect(handler).toContain('enableHighAccuracy: false')
    expect(handler).toMatch(/timeout: \d/)
    expect(handler).toContain('coarse(')
    expect(handler).toContain("'geolocation' in navigator")
    // nowhere else in the file (never on page load)
    expect(text.split('geolocation').length).toBe(handler.split('geolocation').length)
  })

  it('the location is never sent anywhere: the Atlas makes one request, for its data, and history writes carry only the URL state', () => {
    const fetches = ATLAS.flatMap((f) => [...f.text.matchAll(/fetch\(\s*['"`]([^'"`]+)/g)].map((m) => `${f.path}:${m[1]}`))
    expect(fetches).toEqual(['components/atlas/AtlasApp.tsx:/api/atlas'])
    // the only other thing loaded is the bundled town list, from the site itself (no outside lookup)
    const imports = ATLAS.flatMap((f) => [...f.text.matchAll(/import\(\s*['"`]([^'"`]+)/g)].map((m) => `${f.path}:${m[1]}`))
    expect(imports.filter((i) => !i.endsWith(':maplibre-gl'))).toEqual(['lib/atlas/uk-towns.ts:./uk-towns.json'])
    const app = ATLAS.find((f) => f.path === 'components/atlas/AtlasApp.tsx')!.text
    expect(app).not.toMatch(/pushState/)
    const writer = app.slice(app.indexOf('function replaceUrl('), app.indexOf('function distinctEvents('))
    expect(writer).toContain('serializeAtlasUrl(state)')
    expect(writer).toContain('replaceState')
  })

  it('"Use my location" reloads once into an /atlas document when this one\'s policy blocks location, else says so and offers a town (F-A8 M4)', () => {
    const { handler } = nearMeHandler()
    expect(handler).toContain('locationAction(policyAllowsLocation(), loadedDocumentUrl())')
    expect(handler).toMatch(/if \(action === 'reload'\) return onNeedsReload\(\)/)
    expect(handler).toMatch(/if \(action === 'town'\) return townMode\("Location isn't available on this page right now\. Choose a town instead\."\)/)
    expect(handler.indexOf('locationAction(')).toBeLessThan(handler.indexOf('getCurrentPosition'))
  })

  it('nothing reloads on entry: the only reload is the "Use my location" one, to this address plus the one-shot near=ask (F-A8 M4)', () => {
    const app = ATLAS.find((f) => f.path === 'components/atlas/AtlasApp.tsx')!.text
    expect(app).not.toMatch(/location\.reload\(/)
    expect(app).not.toMatch(/shouldReloadForLocation/)
    const reloads = [...app.matchAll(/window\.location\.(replace|assign|reload)\(/g)].length
    // one for the location reload, one for the signed-out redirect to sign in
    expect(reloads).toBe(2)
    expect(app).toContain('window.location.replace(withNearAsk(window.location.pathname + window.location.search))')
    // the flag is read and removed with replaceState straight away
    expect(app).toMatch(/takeNearAsk\(window\.location\.search\)[\s\S]{0,200}replaceState/)
  })

  it('a location fix that arrives after the card closed is ignored (F-A8 L2)', () => {
    const { text, handler } = nearMeHandler()
    expect(handler).toMatch(/const id = \+\+request\.current/)
    expect(handler.match(/if \(id !== request\.current\) return/g)).toHaveLength(2)
    expect(text).toMatch(/if \(!open\) request\.current\+\+/)
  })

  it('the bundled UK towns load only when the town picker opens, as their own file (F-A8 L3)', () => {
    const importers = ATLAS.concat(
      ['app', 'components', 'lib'].flatMap((d) => files(join(SRC, d))).map((f) => ({ path: relative(SRC, f), text: readFileSync(f, 'utf8') }))
    ).filter((f) => /uk-towns\.json/.test(f.text))
    expect([...new Set(importers.map((f) => f.path))]).toEqual(['lib/atlas/uk-towns.ts'])
    const lib = importers[0].text
    // a dynamic import only, never a static one
    expect(lib).toMatch(/import\('\.\/uk-towns\.json'\)/)
    expect(lib).not.toMatch(/^import [^\n]*uk-towns\.json/m)
    const card = ATLAS.find((f) => f.path === 'components/atlas/AtlasNearMe.tsx')!.text
    expect(card).toMatch(/if \(mode !== 'town' \|\| ukTowns\.length\) return[\s\S]{0,80}loadUkTowns\(\)/)
  })

  it('the consent card says exactly what the owner approved', () => {
    const text = ATLAS.find((f) => f.path === 'components/atlas/AtlasNearMe.tsx')!.text
    expect(text).toContain("Use your location to sort events by distance. It's used on this device only and never stored or sent to MediCon.")
  })
})

describe('Permissions-Policy (F-ATLAS finding 4)', () => {
  // The rules as Next.js compiles them for production (the same compiler the routes manifest uses).
  async function resolved(pathname: string) {
    const rules = await nextConfig.headers!()
    const matching = rules.filter((r) => new RegExp(buildCustomRoute('header', r).regex).test(pathname))
    const headers = new Map<string, string[]>()
    for (const r of matching) for (const h of r.headers) headers.set(h.key, [...(headers.get(h.key) ?? []), h.value])
    return { matching: matching.length, headers }
  }

  it.each([
    ['/', '()'],
    // ATLAS-P2-T2: the directory list's "Nearest" sort asks for location too, at exactly /conferences
    ['/conferences', '(self)'],
    ['/conferences/', '(self)'],
    ['/conferences/123', '()'],
    ['/conferencesx', '()'],
    ['/saved', '()'],
    ['/privacy', '()'],
    ['/api/atlas', '()'],
    ['/atlases', '()'],
    ['/atlas', '(self)'],
    ['/atlas/', '(self)'],
  ])('%s → geolocation=%s, set by exactly one rule; camera and microphone off; the other security headers once', async (path, geo) => {
    const { matching, headers } = await resolved(path)
    expect(matching).toBe(1)
    expect(headers.get('Permissions-Policy')).toEqual([`camera=(), microphone=(), geolocation=${geo}`])
    expect(headers.get('X-Frame-Options')).toEqual(['DENY'])
    expect(headers.get('Content-Security-Policy')).toEqual(["frame-ancestors 'none'"])
    expect(headers.get('X-Content-Type-Options')).toEqual(['nosniff'])
    expect(headers.get('Referrer-Policy')).toEqual(['strict-origin-when-cross-origin'])
  })
})

describe('Near me camera and copy (F-ATLAS findings 1 and 3)', () => {
  it('reset flies to the home view\'s own longitude, never the current one', () => {
    const map = ATLAS.find((f) => f.path === 'components/atlas/AtlasMap.tsx')!.text
    const reset = map.slice(map.indexOf('resetView() {'), map.indexOf('flyTo({ lng, lat, zoom }) {'))
    expect(reset).toContain('center: HOME_CENTER')
    expect(reset).not.toContain('getCenter()')
  })

  it('Near me flies to the rounded grid point, not the device position', () => {
    const map = ATLAS.find((f) => f.path === 'components/atlas/AtlasMap.tsx')!.text
    const fit = map.slice(map.indexOf('fitNear() {'), map.indexOf('focusCity(key, opts = {}) {'))
    expect(fit).toContain('nearCameraTarget(near')
    expect(fit).not.toMatch(/center: \[near\.lon, near\.lat\]/)
  })

  it('the card adds the map-service sentence after the owner\'s wording; the privacy notice says the same', () => {
    const card = ATLAS.find((f) => f.path === 'components/atlas/AtlasNearMe.tsx')!.text
    const sentence = 'The map service loads the general area shown, as with any online map.'
    expect(card).toContain(`export const NEAR_ME_TILES = '${sentence}'`)
    expect(card).toContain('{NEAR_ME_CONSENT} {NEAR_ME_TILES}')
    const notice = readFileSync(join(SRC, '..', 'legal', 'privacy.md'), 'utf8')
    const bullet = notice.split('\n').find((l) => l.startsWith('- **Near me**'))
    expect(bullet).toContain(sentence)
  })
})

describe('Atlas links to event pages are never prefetched and send no Referer (F-A8 H1)', () => {
  // Every <Link …> opening tag in components/atlas/**, read with a small JSX-aware scanner (braces and strings).
  function linkTags(text: string): string[] {
    const tags: string[] = []
    let i = text.indexOf('<Link')
    while (i >= 0) {
      if (/[\s/>]/.test(text[i + 5] ?? '')) {
        let depth = 0
        let quote: string | null = null
        let j = i + 5
        for (; j < text.length; j++) {
          const c = text[j]
          if (quote) {
            if (c === quote && text[j - 1] !== '\\') quote = null
          } else if (c === '"' || c === "'" || c === '`') quote = c
          else if (c === '{') depth++
          else if (c === '}') depth--
          else if (c === '>' && depth === 0) break
        }
        tags.push(text.slice(i, j + 1))
      }
      i = text.indexOf('<Link', i + 5)
    }
    return tags
  }
  function hrefOf(tag: string): string {
    const at = tag.indexOf('href=')
    if (at < 0) return ''
    const rest = tag.slice(at + 5)
    if (rest[0] === '"' || rest[0] === "'") return rest.slice(0, rest.indexOf(rest[0], 1) + 1)
    let depth = 0
    for (let k = 0; k < rest.length; k++) {
      if (rest[k] === '{') depth++
      else if (rest[k] === '}' && --depth === 0) return rest.slice(1, k).trim()
    }
    return rest
  }
  // Hrefs that can only ever be the directory list (/conferences?…), a sign-in page or the homepage — never an event
  // page. Anything else (eventHref(…), a variable, a template) must say prefetch={false}: fail closed.
  const SAFE_HREF = [/^"\/"$/, /^directoryHref(\(|$)/, /^onlineHref$/, /^signInHref$/, /^signUpHref$/, /^teaserSignInHref\(/, /^teaserSignUpHref\(/]

  const COMPONENTS = ATLAS.filter((f) => f.path.startsWith('components/atlas/') && f.path.endsWith('.tsx'))

  it('finds the Atlas links (the scanner works)', () => {
    const all = COMPONENTS.flatMap((f) => linkTags(f.text))
    expect(all.length).toBeGreaterThanOrEqual(8)
    expect(all.some((t) => hrefOf(t).startsWith('eventHref('))).toBe(true)
  })

  it('every next/link whose href could reach /conferences/<id> has prefetch={false}', () => {
    const bad: string[] = []
    for (const f of COMPONENTS) {
      for (const tag of linkTags(f.text)) {
        const href = hrefOf(tag)
        if (/prefetch=\{false\}/.test(tag)) continue
        const literal = /^["']/.test(href)
        if (literal ? !href.includes('/conferences/') : SAFE_HREF.some((r) => r.test(href))) continue
        bad.push(`${f.path}: ${href}`)
      }
    }
    expect(bad).toEqual([])
  })

  it('event-page links also send no Referer', () => {
    const eventLinks = COMPONENTS.flatMap((f) => linkTags(f.text).filter((t) => /eventHref\(|\/conferences\//.test(hrefOf(t))))
    expect(eventLinks.length).toBeGreaterThan(0)
    for (const t of eventLinks) expect(t).toMatch(/referrerPolicy="no-referrer"/)
  })

  it('the "safe" hrefs really never point at an event page', async () => {
    const { directoryHref } = await import('@/lib/atlas/url')
    const { teaserSignInHref, teaserSignUpHref } = await import('@/lib/atlas/teaser')
    const { DEFAULT_FILTERS } = await import('@/lib/directory-query')
    for (const href of [
      directoryHref(DEFAULT_FILTERS),
      directoryHref({ ...DEFAULT_FILTERS, q: '/conferences/1', region: ['London'] }, { format: ['online'] }, '2027-03'),
    ])
      expect(href).toMatch(/^\/conferences(\?|$)/)
    expect(teaserSignInHref('London', 'United Kingdom')).toMatch(/^\/auth\//)
    expect(teaserSignUpHref('London', 'United Kingdom')).toMatch(/^\/auth\//)
    // onlineHref is always a directoryHref (AtlasApp); signInHref / signUpHref are the page's sign-in links
    const app = ATLAS.find((f) => f.path === 'components/atlas/AtlasApp.tsx')!.text
    expect(app).toMatch(/onlineHref=\{directoryHref\(/)
  })
})
