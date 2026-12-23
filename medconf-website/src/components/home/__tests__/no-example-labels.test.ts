import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

// The homepage demos show the real features with invented events, so the only label is "Illustration".
// The globe has its own ticket and is excluded.
const dir = join(__dirname, '..')
const GLOBE = /Globe|HomeHero/
const stripComments = (src: string) => src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')

const files = readdirSync(dir).filter((f) => f.endsWith('.tsx') && !GLOBE.test(f))

describe('homepage demo labels', () => {
  it('finds the demo components', () => {
    for (const f of ['HowDemo.tsx', 'HowFrames.tsx', 'HowStage.tsx', 'FreeAccountBento.tsx', 'FollowTile.tsx']) expect(files).toContain(f)
  })

  it.each(files)('%s has no visible or aria "Example" text', (f) => {
    expect(stripComments(readFileSync(join(dir, f), 'utf8'))).not.toMatch(/example/i)
  })

  it('the CPD tile counts points, not hours, and says Illustration', () => {
    const src = readFileSync(join(dir, 'FreeAccountBento.tsx'), 'utf8')
    expect(src).toContain('CPD points this year')
    expect(src).toContain('6.0 pts')
    expect(src).not.toMatch(/hours|\d h</)
    expect(src).toContain('Illustration')
  })

  it('no demo says the old hint, season filter or subscribe-in-event-menu', () => {
    const all = files.map((f) => stripComments(readFileSync(join(dir, f), 'utf8'))).join('\n')
    expect(all).not.toMatch(/Save it to add its dates|Spring|Subscribe to calendar feed|in 3 weeks|in 2 months|38 of/)
  })
})
