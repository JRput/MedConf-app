// Font selection for the CPD PDF (D2-T2). jsPDF's built-in fonts only cover Latin-1, so text with other
// characters needs an embedded font. Self-hosted, open-licence (SIL OFL 1.1) static files under /fonts/,
// fetched only at export time and only when the text needs them. No third-party host is contacted.
//
//   helvetica          built-in, used when every character fits Latin-1 (nothing is fetched)
//   NotoSans           Regular + Bold, subset: Latin, Latin Extended, Greek (+ polytonic), Cyrillic,
//                      general punctuation. Used for the WHOLE document once any text is beyond Latin-1.
//   NotoSansSC         Regular only, subset to the GB2312 set (7,445 characters) + CJK punctuation,
//                      full-width forms, Latin/Latin-Ext/Greek/Cyrillic. Fetched only when CJK characters are present, and
//                      used for the strings that contain them (no bold: such strings print in regular).

export type PdfFamily = 'helvetica' | 'NotoSans' | 'NotoSansSC'

export const FONT_FILES = {
  'NotoSans:normal': 'NotoSans-Regular.ttf',
  'NotoSans:bold': 'NotoSans-Bold.ttf',
  'NotoSansSC:normal': 'NotoSansSC-Regular.ttf',
} as const
export type FontKey = keyof typeof FONT_FILES

/** Han, kana, CJK punctuation, full-width forms. */
const CJK_RE = /[⺀-鿿豈-﫿＀-￯]/
/** Anything outside the characters jsPDF's built-in Latin-1 fonts print (after pdfSafe punctuation mapping). */
const BEYOND_LATIN1_RE = /[^\n\x20-\x7E\xA0-\xFF‘’“”–—…]/

export function hasCjk(s: string): boolean {
  return CJK_RE.test(s)
}
export function needsExtendedFont(s: string): boolean {
  return BEYOND_LATIN1_RE.test(s)
}

export interface FontNeeds {
  noto: boolean
  cjk: boolean
}
export function fontNeeds(texts: readonly string[]): FontNeeds {
  let noto = false
  let cjk = false
  for (const t of texts) {
    if (!cjk && hasCjk(t)) cjk = true
    if (!noto && needsExtendedFont(t)) noto = true
    if (noto && cjk) break
  }
  return { noto, cjk }
}

/** Minimal view of a jsPDF document that the font helpers use. */
export interface FontDoc {
  addFileToVFS(name: string, data: string): unknown
  addFont(file: string, id: string, style: string): unknown
}

export type FontLoader = (file: string) => Promise<Uint8Array>

/** Browser loader: same-origin static file. Throws on any non-200 so the caller can fall back. */
export const fetchFont: FontLoader = async (file) => {
  const res = await fetch(`/fonts/${file}`, { credentials: 'omit', cache: 'force-cache' })
  if (!res.ok) throw new Error(`font ${file}: ${res.status}`)
  return new Uint8Array(await res.arrayBuffer())
}

function toBase64(bytes: Uint8Array): string {
  let bin = ''
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(bin)
}

/**
 * Registers the fonts the text needs. Returns the families that actually loaded; a failed fetch just leaves that family out.
 * NotoSans needs its Regular file (without it the family is not loaded at all). A missing Bold is not fatal: Regular is
 * registered under the bold style too, so jsPDF never falls back to another family (Times) for bold text.
 */
export async function registerFonts(doc: FontDoc, needs: FontNeeds, load: FontLoader): Promise<Set<PdfFamily>> {
  const wanted: FontKey[] = []
  if (needs.noto || needs.cjk) wanted.push('NotoSans:normal', 'NotoSans:bold')
  if (needs.cjk) wanted.push('NotoSansSC:normal')
  const loaded = new Set<PdfFamily>()
  const data = new Map<FontKey, string>()
  await Promise.all(
    wanted.map(async (key) => {
      try {
        data.set(key, toBase64(await load(FONT_FILES[key])))
      } catch {
        /* this file stays unloaded; pdfSafe is the last resort */
      }
    }),
  )
  const add = (key: FontKey, style: string) => {
    const file = FONT_FILES[key]
    doc.addFileToVFS(file, data.get(key) as string)
    doc.addFont(file, key.split(':')[0], style)
    loaded.add(key.split(':')[0] as PdfFamily)
  }
  if (data.has('NotoSans:normal')) {
    add('NotoSans:normal', 'normal')
    if (data.has('NotoSans:bold')) add('NotoSans:bold', 'bold')
    else doc.addFont(FONT_FILES['NotoSans:normal'], 'NotoSans', 'bold') // Bold missing: Regular also serves the bold style (never a silent fall back to Times)
  }
  if (data.has('NotoSansSC:normal')) add('NotoSansSC:normal', 'normal')
  return loaded
}

/** Which family prints this string. Falls back to helvetica when the wanted family did not load. */
export function familyFor(text: string, loaded: ReadonlySet<PdfFamily>): PdfFamily {
  if (loaded.has('NotoSansSC') && hasCjk(text)) return 'NotoSansSC'
  if (loaded.has('NotoSans')) return 'NotoSans'
  return 'helvetica'
}

/** Style that exists for the family (SC ships regular only). */
export function styleFor(family: PdfFamily, wanted: 'normal' | 'bold'): 'normal' | 'bold' {
  return family === 'NotoSansSC' ? 'normal' : wanted
}

/** Replaces characters the family's embedded font has no glyph for (the last resort); newlines are kept. */
export function coverText(doc: unknown, family: PdfFamily, text: string): string {
  const get = (doc as { internal?: { getFont?: (n: string, s: string) => { metadata?: { cmap?: { unicode?: { codeMap?: Record<number, number> } } } } } }).internal?.getFont
  let map: Record<number, number> | undefined
  try {
    map = get?.call((doc as { internal: object }).internal, family, 'normal')?.metadata?.cmap?.unicode?.codeMap
  } catch {
    map = undefined
  }
  if (!map) return text
  let out = ''
  for (const ch of text) {
    const cp = ch.codePointAt(0) as number
    out += ch === '\n' || cp === 0x20 || map[cp] ? ch : '?'
  }
  return out
}
