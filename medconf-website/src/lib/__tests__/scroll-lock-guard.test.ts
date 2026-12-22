import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

// Owner report 21 Dec 2026: opening the header menu from a scrolled page sent the sticky header and the menu off screen.
// Cause: `.lenis-stopped { overflow: clip }` on <html> while Radix's scroll lock sets `overflow: hidden` on <body>.
describe('scroll lock guard', () => {
  it('never clips <html> while Lenis is stopped', () => {
    const css = readFileSync(join(__dirname, '../../app/globals.css'), 'utf8')
    const rules = css.replace(/\/\*[\s\S]*?\*\//g, '')
    expect(rules).not.toMatch(/lenis-stopped[^{]*\{[^}]*overflow\s*:\s*clip/)
  })

  it('releases the html overflow while Radix locks the body', () => {
    const css = readFileSync(join(__dirname, '../../app/globals.css'), 'utf8')
    expect(css).toMatch(/html:has\(> body\[data-scroll-locked\]\)\s*\{\s*overflow-y:\s*visible;/)
  })
})
