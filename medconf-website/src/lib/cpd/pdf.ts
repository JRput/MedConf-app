// CPD log PDF export (Brief D §1). Generated in the browser: no server, no processor.
// The data-building half is pure (buildPdfModel) and unit-tested; exportCpdPdf draws it with jsPDF +
// jspdf-autotable, both imported dynamically so they exist only in the chunk /cpd loads on click.
import { SITE_NAME } from '@/lib/site'
import type { CpdEntry, CpdEventType } from './types'
import { coverText, familyFor, fetchFont, fontNeeds, registerFonts, styleFor, type FontLoader, type PdfFamily } from './pdf-fonts'

export interface PdfPeriod {
  label: string
  start: string
  end: string
}
export interface PdfOptions {
  userName: string | null
  includeReflections: boolean
}

export interface PdfRow {
  date: string
  title: string
  organiser: string
  type: string
  points: string
  status: string
}
export interface PdfModel {
  heading: string
  subheading: string
  totals: { points: number; events: number; needingPoints: number }
  rows: PdfRow[]
  /** Only entries with a non-empty reflection, and only when the toggle is on. */
  reflections: { heading: string; text: string }[]
}

const TYPE_LABEL: Record<CpdEventType, string> = {
  conference: 'Conference',
  course: 'Course',
  workshop: 'Workshop',
  webinar: 'Webinar',
  other: 'Other',
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export function formatPdfDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso)
  if (!m) return iso
  return `${Number(m[3])} ${MONTHS[Number(m[2]) - 1] ?? m[2]} ${m[1]}`
}

function formatPoints(n: number): string {
  return Number.isInteger(n) ? String(n) : n.toFixed(1)
}

/** Entries in the period, oldest first, as table rows + totals. An entry still needing points counts as "needing points", not as zero. */
export function buildPdfModel(entries: readonly CpdEntry[], period: PdfPeriod, opts: PdfOptions): PdfModel {
  const inRange = entries
    .filter((e) => e.start_date >= period.start && e.start_date <= period.end)
    .sort((a, b) => a.start_date.localeCompare(b.start_date) || a.title.localeCompare(b.title))

  let points = 0
  let needing = 0
  for (const e of inRange) {
    if (e.points_status === 'needs_input') needing++
    else if (e.cpd_points != null) points += Number(e.cpd_points)
  }

  const rows: PdfRow[] = inRange.map((e) => ({
    date: formatPdfDate(e.start_date),
    title: e.title,
    organiser: e.organiser ?? '',
    type: e.event_type ? TYPE_LABEL[e.event_type] : '',
    points: e.points_status === 'needs_input' || e.cpd_points == null ? '' : formatPoints(Number(e.cpd_points)),
    status: e.points_status === 'needs_input' ? 'Points needed' : 'Confirmed',
  }))

  const reflections = opts.includeReflections
    ? inRange
        .filter((e) => e.reflection && e.reflection.trim())
        .map((e) => ({ heading: `${formatPdfDate(e.start_date)} - ${e.title}`, text: (e.reflection as string).trim() }))
    : []

  const name = opts.userName?.trim()
  return {
    heading: name ? `CPD log - ${name}` : 'CPD log',
    subheading: `${period.label} (${formatPdfDate(period.start)} to ${formatPdfDate(period.end)})`,
    totals: { points: Math.round(points * 10) / 10, events: inRange.length, needingPoints: needing },
    rows,
    reflections,
  }
}

export function pdfFilename(period: PdfPeriod): string {
  const slug = period.label.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'period'
  return `medconf-cpd-log-${slug}.pdf`
}

/** Latin-1-safe text: jsPDF's built-in fonts lack most Unicode; map the common punctuation, replace the rest. */
export function pdfSafe(s: string): string {
  return s
    .replace(/[‘’]/g, "'")
    .replace(/[“”]/g, '"')
    .replace(/[–—]/g, '-')
    .replace(/…/g, '...')
    .replace(/[^\n\x20-\x7E -ÿ]/g, '?')
}

/** Characters no loaded font covers are the only ones still replaced, via pdfSafe. */
function printable(s: string, family: PdfFamily, doc: unknown): string {
  if (family === 'helvetica') return pdfSafe(s)
  const clean = s.replace(/[^\S\n]/g, ' ').replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, '')
  return coverText(doc, family, clean)
}

/** Builds the document (no download). `load` supplies font bytes: the browser fetches /fonts/*, tests read from disk. */
export async function buildCpdPdf(entries: CpdEntry[], period: PdfPeriod, opts: PdfOptions, load: FontLoader = fetchFont) {
  const [{ jsPDF }, { default: autoTable }] = await Promise.all([import('jspdf'), import('jspdf-autotable')])
  const model = buildPdfModel(entries, period, opts)
  const doc = new jsPDF({ unit: 'pt', format: 'a4' })
  const pageW = doc.internal.pageSize.getWidth()
  const pageH = doc.internal.pageSize.getHeight()
  const margin = 40
  const generated = formatPdfDate(new Date().toISOString().slice(0, 10))

  const needs = fontNeeds([
    model.heading,
    model.subheading,
    ...model.rows.flatMap((r) => [r.title, r.organiser]),
    ...model.reflections.flatMap((r) => [r.heading, r.text]),
  ])
  const loaded = await registerFonts(doc, needs, load)
  const base: PdfFamily = loaded.has('NotoSans') ? 'NotoSans' : 'helvetica'
  /** Sets the font for one string and returns its drawable text. */
  const pick = (text: string, wanted: 'normal' | 'bold') => {
    const family = familyFor(text, loaded)
    doc.setFont(family, styleFor(family, wanted))
    return printable(text, family, doc)
  }

  const heading = pick(model.heading, 'bold')
  doc.setFontSize(18)
  doc.text(heading, margin, 54)
  const sub = pick(model.subheading, 'normal')
  doc.setFontSize(11).setTextColor(90)
  doc.text(sub, margin, 72)
  doc.setTextColor(0).setFontSize(11)
  doc.setFont(base, 'normal')
  doc.text(
    `Total CPD points: ${formatPoints(model.totals.points)}   |   Events: ${model.totals.events}   |   Needing points: ${model.totals.needingPoints}`,
    margin,
    94,
  )

  autoTable(doc, {
    startY: 108,
    margin: { left: margin, right: margin, bottom: 50 },
    head: [['Date', 'Title', 'Organiser', 'Type', 'Points', 'Status']],
    body: model.rows.map((r) => [
      r.date,
      printable(r.title, familyFor(r.title, loaded), doc),
      printable(r.organiser, familyFor(r.organiser, loaded), doc),
      r.type,
      r.points,
      r.status,
    ]),
    styles: { font: base, fontSize: 9, cellPadding: 4, overflow: 'linebreak' },
    headStyles: { fillColor: [30, 64, 120] },
    columnStyles: { 0: { cellWidth: 62 }, 3: { cellWidth: 58 }, 4: { cellWidth: 38, halign: 'right' }, 5: { cellWidth: 70 } },
    didParseCell: (d) => {
      if (d.section !== 'body') return
      const raw = (Array.isArray(d.cell.text) ? d.cell.text.join(' ') : String(d.cell.text)) as string
      const family = familyFor(raw, loaded)
      d.cell.styles.font = family
      d.cell.styles.fontStyle = styleFor(family, 'normal')
    },
  })

  if (model.reflections.length) {
    let y = ((doc as unknown as { lastAutoTable?: { finalY: number } }).lastAutoTable?.finalY ?? 108) + 28
    const maxW = pageW - margin * 2
    const ensure = (h: number) => {
      if (y + h > pageH - 50) {
        doc.addPage()
        y = 54
      }
    }
    ensure(30)
    doc.setFont(base, 'bold').setFontSize(13)
    doc.text('Reflections', margin, y)
    y += 20
    for (const r of model.reflections) {
      const headText = pick(r.heading, 'bold')
      doc.setFontSize(10)
      const head = doc.splitTextToSize(headText, maxW) as string[]
      ensure(head.length * 13 + 16)
      doc.text(head, margin, y)
      y += head.length * 13
      const bodyText = pick(r.text, 'normal')
      doc.setFontSize(10)
      for (const line of doc.splitTextToSize(bodyText, maxW) as string[]) {
        ensure(13)
        doc.text(line, margin, y)
        y += 13
      }
      y += 12
    }
  }

  const pages = doc.getNumberOfPages()
  for (let i = 1; i <= pages; i++) {
    doc.setPage(i)
    doc.setFont(base, 'normal').setFontSize(8).setTextColor(120)
    doc.text(`Generated by ${SITE_NAME} on ${generated}`, margin, pageH - 24)
    doc.text(`Page ${i} of ${pages}`, pageW - margin, pageH - 24, { align: 'right' })
  }
  return doc
}

export async function exportCpdPdf(entries: CpdEntry[], period: PdfPeriod, opts: PdfOptions): Promise<void> {
  const doc = await buildCpdPdf(entries, period, opts)
  doc.save(pdfFilename(period))
}
