// Location permission is per document: reload once when the Atlas is shown inside a document loaded elsewhere
// (F-ATLAS re-check MEDIUM), never when the document was loaded at /atlas, never twice.
import { describe, expect, it } from 'vitest'
import { isAtlasPath, policyAllowsLocation, shouldReloadForLocation } from '@/lib/atlas/policy'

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
