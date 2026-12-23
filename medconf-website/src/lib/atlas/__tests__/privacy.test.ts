// Near me privacy guards: the location is asked for only after a tap, kept coarse, never stored, never in the URL.
// Also: the Permissions-Policy header allows geolocation for this site only, every other directive unchanged.
import { describe, expect, it } from 'vitest'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import nextConfig from '../../../../next.config'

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

  it('the consent card says exactly what the owner approved', () => {
    const text = ATLAS.find((f) => f.path === 'components/atlas/AtlasNearMe.tsx')!.text
    expect(text).toContain("Use your location to sort events by distance. It's used on this device only and never stored or sent to MediCon.")
  })
})

describe('Permissions-Policy', () => {
  it('allows geolocation for this site only; camera and microphone stay off', async () => {
    const rules = await nextConfig.headers!()
    const all = rules.flatMap((r) => r.headers)
    const pp = all.find((h) => h.key === 'Permissions-Policy')
    expect(pp?.value).toBe('camera=(), microphone=(), geolocation=(self)')
    // the other security headers are untouched
    expect(all.find((h) => h.key === 'X-Frame-Options')?.value).toBe('DENY')
    expect(all.find((h) => h.key === 'Content-Security-Policy')?.value).toBe("frame-ancestors 'none'")
  })
})
