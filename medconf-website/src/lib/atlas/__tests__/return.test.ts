import { describe, it, expect } from 'vitest'
import { atlasReturnHref, isAtlasPath, rememberAtlasReturn } from '@/lib/atlas/return'

describe('atlas return link', () => {
  it('falls back to /atlas before the Atlas has been seen', () => {
    expect(atlasReturnHref()).toBe('/atlas')
  })
  it('remembers the last Atlas address', () => {
    rememberAtlasReturn('/atlas?city=London~United+Kingdom&at=-0.13,51.51,6')
    expect(atlasReturnHref()).toBe('/atlas?city=London~United+Kingdom&at=-0.13,51.51,6')
  })
  it('ignores anything that is not an /atlas path on this site', () => {
    for (const bad of ['https://evil.example/atlas', '//evil.example/atlas', '/conferences', '/atlasx', '/atlas/../x', '/atlas#x'])
      expect(isAtlasPath(bad)).toBe(false)
    rememberAtlasReturn('/conferences')
    expect(atlasReturnHref()).toBe('/atlas?city=London~United+Kingdom&at=-0.13,51.51,6')
  })
})
