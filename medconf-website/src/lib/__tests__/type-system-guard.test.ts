// Ticket S1 (UX_ROADMAP/SITEWIDE_THEME_PLAN.md §2): one type system, four levels.
//   poster  = Barlow Condensed 700 UPPERCASE (type-poster / type-poster-sm)
//   title   = Barlow Condensed 700 as written (type-title / type-title-sm): never text-transformed, the owner wants
//             sentence case with the string's own capitals and punctuation
//   heading = Inter 600 (type-heading)
//   label   = JetBrains Mono (type-mono-label)
// These checks keep Figtree out, keep the title level un-transformed and stop hand-rolled heading fonts creeping back.
import { describe, expect, it } from 'vitest'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, sep } from 'node:path'

const SRC = join(__dirname, '..', '..')
const GLOBALS = readFileSync(join(SRC, 'app', 'globals.css'), 'utf8')

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name)
    if (statSync(full).isDirectory()) return name === '__tests__' || name === 'node_modules' ? [] : files(full)
    return /\.(tsx?|css)$/.test(name) ? [full] : []
  })
}

const rel = (f: string) => f.slice(SRC.length + 1).split(sep).join('/')
const ALL = files(SRC)
const isHome = (f: string) => rel(f).startsWith('components/home/')
// ImageResponse icons draw with a system font and are not page headings.
const IMAGE_ROUTES = /^app\/(.*\/)?(icon|apple-icon|opengraph-image|twitter-image)\.tsx$/

/** The declarations inside `@utility <name> { … }` in globals.css. */
function utility(name: string): string {
  const m = GLOBALS.match(new RegExp(`@utility ${name} \\{([^}]*)\\}`))
  if (!m) throw new Error(`@utility ${name} not found in globals.css`)
  return m[1]
}

describe('type system (S1)', () => {
  it('Figtree is gone: no next/font import, no --font-figtree variable', () => {
    const offenders: string[] = []
    for (const f of ALL) {
      readFileSync(f, 'utf8')
        .split('\n')
        .forEach((line, i) => {
          if (/font-figtree/.test(line) || /\bFigtree\s*\(/.test(line) || /import[^\n]*\bFigtree\b/.test(line)) {
            offenders.push(`${rel(f)}:${i + 1}`)
          }
        })
    }
    expect(offenders).toEqual([])
  })

  it('--font-display is Barlow Condensed and the base h1-h4 rule is Inter', () => {
    expect(GLOBALS).toMatch(/--font-display:\s*var\(--font-barlow\)/)
    const base = GLOBALS.match(/h1, h2, h3, h4 \{([^}]*)\}/)
    expect(base?.[1]).toMatch(/font-family:\s*var\(--font-sans\)/)
    expect(base?.[1]).toMatch(/font-weight:\s*600/)
  })

  it('poster is uppercase Barlow; title is Barlow with no text-transform; heading is Inter 600', () => {
    for (const name of ['type-poster', 'type-poster-sm']) {
      expect(utility(name)).toMatch(/font-family:\s*var\(--font-display\)/)
      expect(utility(name)).toMatch(/text-transform:\s*uppercase/)
      expect(utility(name)).toMatch(/font-weight:\s*700/)
    }
    for (const name of ['type-title', 'type-title-sm']) {
      expect(utility(name)).toMatch(/font-family:\s*var\(--font-display\)/)
      expect(utility(name)).not.toMatch(/text-transform/)
      expect(utility(name)).toMatch(/font-weight:\s*700/)
    }
    expect(utility('type-heading')).toMatch(/font-family:\s*var\(--font-sans\)/)
    expect(utility('type-heading')).toMatch(/font-weight:\s*600/)
    expect(utility('type-heading')).not.toMatch(/text-transform/)
  })

  it('no class forces lowercase or capitalize on a title-level element', () => {
    const offenders: string[] = []
    for (const f of ALL.filter((x) => x.endsWith('.tsx'))) {
      readFileSync(f, 'utf8')
        .split('\n')
        .forEach((line, i) => {
          if (/type-title/.test(line) && /\b(lowercase|capitalize|uppercase)\b/.test(line)) offenders.push(`${rel(f)}:${i + 1}`)
        })
    }
    expect(offenders).toEqual([])
  })

  it('the pre-S1 heading utilities are gone (type-display, type-h1, type-h2, type-h3)', () => {
    const offenders: string[] = []
    for (const f of ALL) {
      readFileSync(f, 'utf8')
        .split('\n')
        .forEach((line, i) => {
          if (/\btype-(display|h1|h2|h3)\b/.test(line)) offenders.push(`${rel(f)}:${i + 1}`)
        })
    }
    expect(offenders).toEqual([])
  })

  it('outside components/home no component sets a heading font inline (fontFamily, CSS-in-string, raw font-display)', () => {
    const offenders: string[] = []
    for (const f of ALL.filter((x) => x.endsWith('.tsx') && !isHome(x) && !IMAGE_ROUTES.test(rel(x)))) {
      const text = readFileSync(f, 'utf8')
      text.split('\n').forEach((line, i) => {
        if (/fontFamily\s*:/.test(line)) offenders.push(`${rel(f)}:${i + 1} fontFamily`)
        if (/\bh[1-6][^{\n]*\{[^}\n]*font-family/.test(line)) offenders.push(`${rel(f)}:${i + 1} heading font-family in CSS string`)
        if (/className=[^\n]*\bfont-display\b/.test(line)) offenders.push(`${rel(f)}:${i + 1} raw font-display`)
      })
    }
    expect(offenders).toEqual([])
  })
})
