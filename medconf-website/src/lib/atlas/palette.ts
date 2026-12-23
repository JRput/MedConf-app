// MediCon map palettes, exactly as approved in the mockup (atlas-mockup/index.html PALETTE / PIN_COLORS, v2 after the
// owner asked for a lighter, teal-tinted dark land). paletteOps() turns the stock Positron layers into a list of
// property changes; the engine applies them, so a theme switch restyles the map without reloading it.

export type AtlasTheme = 'light' | 'dark'

export interface MapPalette {
  land: string
  land2: string
  land3: string
  water: string
  waterLine: string
  waterText: string
  road: string
  roadCasing: string
  roadInner: string
  boundary: string
  grat: string
  city: string
  cityStrong: string
  country: string
  halo: string
}

export const PALETTE: Record<AtlasTheme, MapPalette> = {
  // Linen: land is the card cream, sea a soft grey-green, hairline borders.
  light: {
    land: '#FBF8F2', land2: '#F3EEE3', land3: '#EEE8DC', water: '#DCE2DC', waterLine: '#C9D3CD', waterText: '#7f948e',
    road: '#EFE9DD', roadCasing: '#E3DCCE', roadInner: '#FFFCF6', boundary: 'rgba(18,17,16,.26)', grat: 'rgba(18,17,16,.07)',
    city: '#5f5a50', cityStrong: '#3f3b35', country: '#8a8478', halo: '#FBF8F2',
  },
  // Teal-grey land, deep neutral sea, soft teal hairline borders. Label contrast (WCAG, measured): country #A6BAB5 on
  // land 6.75:1, strong city #C9D6D2 9.18:1, city #93A8A3 5.48:1, sea names #6F8A85 on sea 5.04:1. Light: city
  // 6.46:1, strong city 10.49:1, country 3.5:1 (large, spaced capitals).
  dark: {
    land: '#22302D', land2: '#263532', land3: '#2B3B38', water: '#0E1312', waterLine: '#16201E', waterText: '#6F8A85',
    road: '#2C3C39', roadCasing: '#324340', roadInner: '#384A46', boundary: '#3A4C49', grat: 'rgba(103,189,178,.07)',
    city: '#93A8A3', cityStrong: '#C9D6D2', country: '#A6BAB5', halo: '#22302D',
  },
}

/** [pin fill, MC mark] per status; plus the pin outline and the count badge. */
export interface PinColours {
  closing: [string, string]
  open: [string, string]
  none: [string, string]
  closed: [string, string]
  stroke: string
  badgeBg: string
  badgeFg: string
}

export const PIN_COLOURS: Record<AtlasTheme, PinColours> = {
  light: {
    closing: ['#C2410C', '#F6F1E7'], open: ['#0F766E', '#F6F1E7'], none: ['#121110', '#F6F1E7'], closed: ['#A29C91', '#F6F1E7'],
    stroke: '#FBF8F2', badgeBg: '#121110', badgeFg: '#F6F1E7',
  },
  dark: {
    closing: ['#E07A45', '#121110'], open: ['#67BDB2', '#121110'], none: ['#F6F1E7', '#121110'], closed: ['#8A847A', '#121110'],
    stroke: '#0E1312', badgeBg: '#F6F1E7', badgeFg: '#121110',
  },
}

/** The map canvas background behind the globe (the page colour). */
export const SPACE: Record<AtlasTheme, string> = { light: '#F6F1E7', dark: '#131211' }

export interface StyleLayerLike {
  id: string
  type: string
  'source-layer'?: string
}

export type PaletteOp =
  | { op: 'paint'; id: string; prop: string; value: unknown }
  | { op: 'layout'; id: string; prop: string; value: unknown }
  | { op: 'zoomRange'; id: string; min: number; max: number }

/** English names only: the stock style stacks a second, non-Latin name under every label. */
export const LABEL_TEXT = ['coalesce', ['get', 'name_en'], ['get', 'name:latin'], ['get', 'name']]

/** Property changes that turn Positron into the MediCon style. Our own layers ("mc-…") are left alone. */
export function paletteOps(layers: readonly StyleLayerLike[], theme: AtlasTheme): PaletteOp[] {
  const P = PALETTE[theme]
  const ops: PaletteOp[] = []
  const paint = (id: string, prop: string, value: unknown) => ops.push({ op: 'paint', id, prop, value })
  const layout = (id: string, prop: string, value: unknown) => ops.push({ op: 'layout', id, prop, value })
  for (const L of layers) {
    const { id, type: t } = L
    const sl = L['source-layer'] ?? ''
    if (id.startsWith('mc-')) continue
    if (t === 'background') paint(id, 'background-color', P.land)
    else if (t === 'fill') {
      if (id === 'water') paint(id, 'fill-color', P.water)
      else if (sl === 'building') {
        paint(id, 'fill-color', P.land3)
        paint(id, 'fill-outline-color', P.land3)
      } else if (id.includes('ice') || id.includes('glacier')) paint(id, 'fill-color', P.land)
      else paint(id, 'fill-color', P.land2)
    } else if (t === 'line') {
      if (sl === 'waterway') paint(id, 'line-color', P.waterLine)
      else if (sl === 'boundary') paint(id, 'line-color', P.boundary)
      else if (id.includes('dashline')) layout(id, 'visibility', 'none')
      else if (id.includes('casing')) paint(id, 'line-color', P.roadCasing)
      else if (id.includes('inner') || id.includes('pier')) paint(id, 'line-color', P.roadInner)
      else paint(id, 'line-color', P.road)
    } else if (t === 'raster') {
      // shaded relief would muddy the flat palette
      layout(id, 'visibility', 'none')
    } else if (t === 'symbol') {
      if (id.includes('shield') || id === 'airport' || id.startsWith('highway-name') || id === 'label_state' || id === 'label_other') {
        layout(id, 'visibility', 'none')
        continue
      }
      paint(id, 'text-halo-color', P.halo)
      paint(id, 'text-halo-width', 1.2)
      paint(id, 'text-halo-blur', 0)
      layout(id, 'text-field', LABEL_TEXT)
      if (id.startsWith('water_name')) ops.push({ op: 'zoomRange', id, min: 3.5, max: 24 })
      if (id.startsWith('water') || sl === 'waterway') paint(id, 'text-color', P.waterText)
      else if (id.startsWith('label_country')) {
        paint(id, 'text-color', P.country)
        layout(id, 'text-transform', 'uppercase')
        layout(id, 'text-letter-spacing', 0.14)
        layout(id, 'text-font', ['Noto Sans Regular'])
      } else if (id === 'label_city_capital' || id === 'label_city') paint(id, 'text-color', P.cityStrong)
      else paint(id, 'text-color', P.city)
    }
  }
  return ops
}
