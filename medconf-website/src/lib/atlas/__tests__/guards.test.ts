// Atlas guards: the map engine stays on the Atlas, the tile source lives in one setting, the page is signed-in only.
import { describe, expect, it } from 'vitest'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { isGatedPath, isProfileGatedPath, loginRedirectFor } from '@/lib/auth/gate'

const SRC = join(__dirname, '..', '..', '..')

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name)
    if (statSync(full).isDirectory()) return name === '__tests__' || name === 'node_modules' ? [] : files(full)
    return /\.(tsx?|css|mjs|js)$/.test(name) ? [full] : []
  })
}

const ALL = files(SRC).map((f) => ({ path: relative(SRC, f).split('\\').join('/'), text: readFileSync(f, 'utf8') }))
const ATLAS_DIRS = ['app/atlas/', 'components/atlas/']

describe('maplibre-gl stays on the Atlas', () => {
  it('nothing outside src/app/atlas and src/components/atlas mentions maplibre-gl', () => {
    const outside = ALL.filter((f) => /maplibre-gl/.test(f.text) && !ATLAS_DIRS.some((d) => f.path.startsWith(d)))
    expect(outside.map((f) => f.path)).toEqual([])
  })

  it('the engine itself is only ever loaded with a dynamic import (type imports and its stylesheet aside)', () => {
    for (const f of ALL.filter((x) => ATLAS_DIRS.some((d) => x.path.startsWith(d)))) {
      const staticValueImports = [...f.text.matchAll(/^\s*import\s+(?!type\b)[^'"\n]*?from\s+['"]maplibre-gl['"]/gm)]
      const sideEffect = [...f.text.matchAll(/^\s*import\s+['"]maplibre-gl['"]/gm)]
      expect([f.path, staticValueImports.length + sideEffect.length]).toEqual([f.path, 0])
    }
    const engine = ALL.find((f) => f.path === 'components/atlas/AtlasMap.tsx')!
    expect(engine.text).toContain("await import('maplibre-gl')")
  })

  it('the Atlas page is the only route that renders the Atlas', () => {
    const users = ALL.filter((f) => /components\/atlas\/AtlasApp/.test(f.text)).map((f) => f.path)
    expect(users).toEqual(['app/atlas/page.tsx'])
  })
})

describe('one tile source', () => {
  it('the tile host is named only in lib/atlas/config.ts', () => {
    const named = ALL.filter((f) => f.text.includes('tiles.openfreemap.org')).map((f) => f.path)
    expect(named).toEqual(['lib/atlas/config.ts'])
  })
})

describe('sign-in gate', () => {
  it('/atlas needs a signed-in user but not a completed profile', () => {
    expect(isGatedPath('/atlas')).toBe(true)
    expect(isGatedPath('/atlas/')).toBe(true)
    expect(isProfileGatedPath('/atlas')).toBe(false)
    expect(isGatedPath('/atlases')).toBe(false)
  })

  it('a signed-out visitor is sent to log in with ?next= kept', () => {
    const to = loginRedirectFor(new URL('https://www.medi-con.co.uk/atlas?view=x'))
    expect(to.pathname).toBe('/auth/login')
    expect(to.searchParams.get('next')).toBe('/atlas?view=x')
  })

  it('the page re-checks the session itself and renders nothing from atlas_data', () => {
    const page = ALL.find((f) => f.path === 'app/atlas/page.tsx')!.text
    expect(page).toMatch(/if \(!user\) redirect\(loginHrefFor\('\/atlas'/)
    expect(page).not.toMatch(/\.rpc\(|atlasData|decodeAtlas/) // no event data is read or rendered on the server
  })
})

describe('the build emits only the minified map worker (F-ATLAS finding 7)', () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const loader = require('../../../components/atlas/maplibre-build-loader.cjs') as ((source: string) => string) & { FROM: string; TO: string }
  const engine = readFileSync(join(SRC, '..', 'node_modules', 'maplibre-gl', 'dist', 'maplibre-gl.mjs'), 'utf8')

  it('the installed maplibre-gl still has the one default-worker lookup the loader neutralises (fails on an upgrade that changes it)', () => {
    expect(engine.split(loader.FROM).length - 1).toBe(1)
    const out = loader(engine)
    expect(out).not.toContain(loader.FROM)
    expect(out.split(loader.TO).length - 1).toBe(1)
    expect(out.length - engine.length).toBe(loader.TO.length - loader.FROM.length)
  })

  it('next.config.ts runs the loader on maplibre-gl.mjs only', async () => {
    const { default: config } = await import('../../../../next.config')
    expect(config.turbopack?.rules).toEqual({ 'maplibre-gl.mjs': { loaders: ['./src/components/atlas/maplibre-build-loader.cjs'] } })
    expect(statSync(join(SRC, 'components', 'atlas', 'maplibre-build-loader.cjs')).isFile()).toBe(true)
  })
})
