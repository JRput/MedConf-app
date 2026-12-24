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

  it('geolocation is read in one place only, inside the "Use my location" handler, coarse, with a timeout', () => {
    const users = ATLAS.filter((f) => /navigator\.geolocation/.test(f.text)).map((f) => f.path)
    expect(users).toEqual(['components/atlas/AtlasNearMe.tsx'])
    const text = ATLAS.find((f) => f.path === 'components/atlas/AtlasNearMe.tsx')!.text
    const handler = text.slice(text.indexOf('const useLocation = () => {'), text.indexOf('return (\n'))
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
    const app = ATLAS.find((f) => f.path === 'components/atlas/AtlasApp.tsx')!.text
    expect(app).not.toMatch(/pushState/)
    const writer = app.slice(app.indexOf('function replaceUrl('), app.indexOf('function distinctEvents('))
    expect(writer).toContain('serializeAtlasUrl(state)')
    expect(writer).toContain('replaceState')
  })

  it('"Use my location" says so (and offers a town) when the page\'s permission policy blocks location', () => {
    const text = ATLAS.find((f) => f.path === 'components/atlas/AtlasNearMe.tsx')!.text
    const handler = text.slice(text.indexOf('const useLocation = () => {'), text.indexOf('return (\n'))
    expect(handler).toMatch(/if \(policyAllowsLocation\(\) === false\) return townMode\("Location isn't available on this page right now\. Choose a town instead\."\)/)
    expect(handler.indexOf('policyAllowsLocation()')).toBeLessThan(handler.indexOf('getCurrentPosition'))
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
