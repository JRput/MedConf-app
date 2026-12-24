// Location permission is per document: reload once when the Atlas is shown inside a document loaded elsewhere
// (F-ATLAS re-check MEDIUM), never when the document was loaded at /atlas, never twice.
import { describe, expect, it } from 'vitest'
import { isAtlasPath, locationAction, policyAllowsLocation, shouldReloadForLocation, takeNearAsk, withNearAsk } from '@/lib/atlas/policy'

const doc = (allows: boolean | 'throw' | null) =>
  ({
    permissionsPolicy:
      allows === null
        ? undefined
        : { allowsFeature: (f: string) => { if (allows === 'throw') throw new Error(f); return f === 'geolocation' ? allows : true } },
  }) as unknown as Document

describe('location permission per document', () => {
  it('reads the policy where the browser can say, null where it cannot', () => {
    expect(policyAllowsLocation(doc(true))).toBe(true)
    expect(policyAllowsLocation(doc(false))).toBe(false)
    expect(policyAllowsLocation(doc(null))).toBeNull()
    expect(policyAllowsLocation(doc('throw'))).toBeNull()
    expect(policyAllowsLocation({ featurePolicy: { allowsFeature: () => false } } as unknown as Document)).toBe(false)
  })

  it('a document loaded elsewhere (even by a refresh, F5) then an in-app link to /atlas → one reload', () => {
    for (const loaded of ['https://www.medi-con.co.uk/', 'https://www.medi-con.co.uk/conferences?specialty=oncology', 'http://localhost:3000/atlases'])
      expect(shouldReloadForLocation(false, loaded)).toBe(true)
  })

  it('a document loaded at /atlas (first visit, after F5, after that one reload) → no reload', () => {
    for (const loaded of ['https://www.medi-con.co.uk/atlas', 'https://www.medi-con.co.uk/atlas?city=London~United+Kingdom', 'http://localhost:3000/atlas/'])
      expect(shouldReloadForLocation(false, loaded)).toBe(false)
  })

  it('never two reloads: the reload loads /atlas itself, so even a still-blocked policy stops there', () => {
    let doc = 'https://www.medi-con.co.uk/' // F5 here, then an in-app link to /atlas
    let reloads = 0
    for (let i = 0; i < 5; i++) {
      if (!shouldReloadForLocation(false, doc)) break
      reloads++
      doc = 'https://www.medi-con.co.uk/atlas' // location.reload() at /atlas
    }
    expect(reloads).toBe(1)
  })

  it('allowed, unknown policy or unknown load address → no reload', () => {
    expect(shouldReloadForLocation(true, 'https://www.medi-con.co.uk/')).toBe(false)
    expect(shouldReloadForLocation(null, 'https://www.medi-con.co.uk/')).toBe(false)
    expect(shouldReloadForLocation(false, null)).toBe(false)
    expect(shouldReloadForLocation(false, 'not a url')).toBe(false)
  })

  it('only /atlas and below count as the Atlas', () => {
    expect(isAtlasPath('/atlas')).toBe(true)
    expect(isAtlasPath('/atlas/x')).toBe(true)
    expect(isAtlasPath('/atlases')).toBe(false)
    expect(isAtlasPath('/api/atlas')).toBe(false)
  })
})

describe('"Use my location" decides; nothing happens on entry (F-A8 M4)', () => {
  const elsewhere = 'https://www.medi-con.co.uk/conferences?specialty=oncology'
  const atlas = 'https://www.medi-con.co.uk/atlas?city=London~United+Kingdom'

  it('allowed or unknown → ask the browser', () => {
    expect(locationAction(true, elsewhere)).toBe('ask')
    expect(locationAction(null, elsewhere)).toBe('ask')
    expect(locationAction(true, atlas)).toBe('ask')
  })

  it('blocked in a document loaded elsewhere → reload once; blocked at /atlas (after that reload) → offer a town', () => {
    expect(locationAction(false, elsewhere)).toBe('reload')
    expect(locationAction(false, atlas)).toBe('town')
    expect(locationAction(false, null)).toBe('town')
    // the reload lands on /atlas, so a second tap can never reload again
    let doc = elsewhere
    const actions: string[] = []
    for (let i = 0; i < 3; i++) {
      const a = locationAction(false, doc)
      actions.push(a)
      if (a === 'reload') doc = `https://www.medi-con.co.uk${withNearAsk('/atlas?specialty=oncology')}`
    }
    expect(actions).toEqual(['reload', 'town', 'town'])
  })

  it('the one-shot flag: added to this address, read and removed after the reload, and it never carries a position', () => {
    expect(withNearAsk('/atlas')).toBe('/atlas?near=ask')
    expect(withNearAsk('/atlas?specialty=oncology&month=2027-03')).toBe('/atlas?specialty=oncology&month=2027-03&near=ask')
    // tapping twice does not stack flags
    expect(withNearAsk('/atlas?near=ask')).toBe('/atlas?near=ask')
    expect(takeNearAsk('?specialty=oncology&near=ask')).toEqual({ ask: true, search: '?specialty=oncology' })
    expect(takeNearAsk('?near=ask')).toEqual({ ask: true, search: '' })
    // anything else under that name is removed but does nothing
    expect(takeNearAsk('?near=51.5,-0.1')).toEqual({ ask: false, search: '' })
    // no flag: the address is left exactly as it was
    expect(takeNearAsk('?city=London~United+Kingdom')).toEqual({ ask: false, search: '?city=London~United+Kingdom' })
    expect(withNearAsk('/atlas?x=1')).not.toMatch(/lat|lon|\d+\.\d+/)
  })
})
