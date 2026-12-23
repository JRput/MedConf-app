import { describe, expect, it } from 'vitest'
import { PALETTE, PIN_COLOURS, paletteOps, type PaletteOp } from '@/lib/atlas/palette'
import { BEST_STATUS_EXPR, iconImageExpr, iconSizeExpr, parsePinId, pinImageId } from '@/lib/atlas/pins'
import { basePadding, fitGlobeZoom, frameLonLats, projectedRadius } from '@/lib/atlas/camera'
import { COUNTRY_FADE, COUNTRY_ZOOM } from '@/lib/atlas/config'

const LAYERS = [
  { id: 'background', type: 'background' },
  { id: 'water', type: 'fill', 'source-layer': 'water' },
  { id: 'park', type: 'fill', 'source-layer': 'park' },
  { id: 'building', type: 'fill', 'source-layer': 'building' },
  { id: 'boundary_2', type: 'line', 'source-layer': 'boundary' },
  { id: 'railway_dashline', type: 'line', 'source-layer': 'transportation' },
  { id: 'highway-shield-us-interstate', type: 'symbol', 'source-layer': 'transportation_name' },
  { id: 'label_city', type: 'symbol', 'source-layer': 'place' },
  { id: 'label_country_1', type: 'symbol', 'source-layer': 'place' },
  { id: 'water_name_point_label', type: 'symbol', 'source-layer': 'water_name' },
  { id: 'mc-pins', type: 'symbol' },
]

const find = (ops: PaletteOp[], id: string, prop: string) =>
  ops.find((o) => o.id === id && 'prop' in o && o.prop === prop) as { value: unknown } | undefined

describe('MediCon map palette', () => {
  it('paints the approved light (Linen) and dark (teal-grey) land, sea and borders', () => {
    const light = paletteOps(LAYERS, 'light')
    const dark = paletteOps(LAYERS, 'dark')
    expect(find(light, 'background', 'background-color')?.value).toBe('#FBF8F2')
    expect(find(dark, 'background', 'background-color')?.value).toBe('#22302D')
    expect(find(dark, 'water', 'fill-color')?.value).toBe('#0E1312')
    expect(find(dark, 'boundary_2', 'line-color')?.value).toBe('#3A4C49')
    expect(find(dark, 'label_country_1', 'text-color')?.value).toBe('#A6BAB5')
    expect(find(dark, 'label_city', 'text-color')?.value).toBe('#C9D6D2')
    expect(find(light, 'label_city', 'text-color')?.value).toBe(PALETTE.light.cityStrong)
  })

  it('hides shields and dashed rail, never touches our own layers, shows English names', () => {
    const ops = paletteOps(LAYERS, 'light')
    expect(find(ops, 'highway-shield-us-interstate', 'visibility')?.value).toBe('none')
    expect(find(ops, 'railway_dashline', 'visibility')?.value).toBe('none')
    expect(ops.some((o) => o.id === 'mc-pins')).toBe(false)
    expect(find(ops, 'label_city', 'text-field')?.value).toEqual(['coalesce', ['get', 'name_en'], ['get', 'name:latin'], ['get', 'name']])
    expect(ops).toContainEqual({ op: 'zoomRange', id: 'water_name_point_label', min: 3.5, max: 24 })
  })

  it('pin colours keep the mark readable (fill, mark) for every status in both themes', () => {
    for (const t of ['light', 'dark'] as const) {
      for (const s of ['closing', 'open', 'none', 'closed'] as const) expect(PIN_COLOURS[t][s]).toHaveLength(2)
    }
    expect(PIN_COLOURS.light.closing[0]).toBe('#C2410C')
    expect(PIN_COLOURS.dark.open[0]).toBe('#67BDB2')
  })
})

describe('pin ids and expressions', () => {
  it('round-trips a pin id and refuses anything else', () => {
    const id = { theme: 'dark', status: 'closing', total: 548, kind: 'c' } as const
    expect(pinImageId(id)).toBe('pin|dark|closing|548|c')
    expect(parsePinId('pin|dark|closing|548|c')).toEqual(id)
    for (const bad of ['marker', 'pin|blue|open|1|s', 'pin|light|maybe|1|s', 'pin|light|open|x|s', 'pin|light|open|1|z']) {
      expect(parsePinId(bad)).toBeNull()
    }
  })

  it('the icon picks the best status from summed counts and shows the events total (not the city count)', () => {
    const expr = iconImageExpr('light')
    expect(expr).toContain(BEST_STATUS_EXPR)
    expect(JSON.stringify(expr)).toContain('["to-string",["get","total"]]')
    expect(JSON.stringify(expr)).not.toContain('point_count"]]]')
    expect(BEST_STATUS_EXPR.filter((x) => typeof x === 'string')).toEqual(['case', 'closing', 'open', 'none', 'closed'])
  })

  it('the hovered pin grows 8 %', () => {
    expect(JSON.stringify(iconSizeExpr('p3'))).toContain('"p3"],1.08,1]')
  })
})

describe('camera maths', () => {
  it('fits the start globe inside the free area', () => {
    const pad = basePadding(1440)
    const z = fitGlobeZoom(1440, 900, pad, 33, 36.87)
    const r = projectedRadius(z, 33, 900, 36.87)
    expect(r).toBeLessThanOrEqual((900 - pad.top - pad.bottom) / 2 + 0.5)
    expect(r).toBeGreaterThan((900 - pad.top - pad.bottom) / 2 - 5)
    expect(basePadding(390).top).toBeGreaterThan(pad.top) // the phone bar wraps to two rows
  })

  it('frames a country just past the country→city hand-over, never deeper than zoom 6', () => {
    const pad = basePadding(1440)
    const uk = frameLonLats([{ lat: 51.5, lon: -0.13 }, { lat: 57.15, lon: -2.1 }, { lat: 50.37, lon: -4.14 }], 1440, 900, pad)!
    expect(uk.zoom).toBeGreaterThanOrEqual(COUNTRY_ZOOM + COUNTRY_FADE)
    expect(uk.zoom).toBeLessThanOrEqual(6)
    expect(uk.center[0]).toBeCloseTo(-2.135, 2)
    const one = frameLonLats([{ lat: 48.86, lon: 2.35 }], 1440, 900, pad)!
    expect(one.zoom).toBe(6)
    expect(frameLonLats([], 1440, 900, pad)).toBeNull()
  })
})
