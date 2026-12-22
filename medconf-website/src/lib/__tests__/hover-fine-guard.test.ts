// The `hover-fine` variant (globals.css) is a media query only: "(hover: hover) and (pointer: fine)". On its own it
// does NOT add :hover, so `hover-fine:bg-x` paints permanently on every mouse device. It must always be chained:
// `hover-fine:hover:…`, `hover-fine:group-hover:…`, `hover-fine:peer-hover:…` or `hover-fine:focus…`.
import { describe, expect, it } from 'vitest'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

const SRC = join(__dirname, '..', '..')

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name)
    if (statSync(full).isDirectory()) return name === '__tests__' || name === 'node_modules' ? [] : files(full)
    return /\.(tsx?|css|mdx?)$/.test(name) ? [full] : []
  })
}

const BARE_HOVER_FINE = /hover-fine:(?!hover:|group-hover:|peer-hover:|focus)/g

describe('hover-fine variant', () => {
  it('is never used bare (it must be followed by hover:, group-hover:, peer-hover: or focus)', () => {
    const offenders: string[] = []
    for (const file of files(SRC)) {
      readFileSync(file, 'utf8')
        .split('\n')
        .forEach((line, i) => {
          if (line.includes('@custom-variant')) return
          if (BARE_HOVER_FINE.test(line)) offenders.push(`${file.slice(SRC.length + 1)}:${i + 1}`)
          BARE_HOVER_FINE.lastIndex = 0
        })
    }
    expect(offenders).toEqual([])
  })

  it('the pattern flags the bug and accepts the chained forms', () => {
    const flags = (s: string) => ((BARE_HOVER_FINE.lastIndex = 0), BARE_HOVER_FINE.test(s))
    expect(flags('hover-fine:bg-surface-hover')).toBe(true)
    expect(flags('hover-fine:hover:bg-surface-hover')).toBe(false)
    expect(flags('hover-fine:group-hover:translate-x-1')).toBe(false)
    expect(flags('hover-fine:peer-hover:opacity-100')).toBe(false)
  })
})
