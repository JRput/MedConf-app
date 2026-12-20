'use client'

import { useEffect, useRef, useState } from 'react'
import { Check, Download, FileText } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { downloadCpdCsv } from '@/lib/cpd/csv'
import type { CpdPeriod } from '@/lib/cpd/period'
import type { CpdEntry } from '@/lib/cpd/types'

/** CSV and PDF of the entries in the selected period. The PDF library is loaded only when the button is used. */
export function ExportBar({
  entries, period, userName,
}: {
  entries: CpdEntry[]
  period: CpdPeriod
  userName: string | null
}) {
  const [includeReflections, setIncludeReflections] = useState(true)
  const [busy, setBusy] = useState<'pdf' | null>(null)
  const [error, setError] = useState<string | null>(null)
  // "Downloaded" (with a check icon) for 2 s after a file is made.
  const [done, setDone] = useState<'csv' | 'pdf' | null>(null)
  const doneTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  useEffect(() => () => { if (doneTimer.current) clearTimeout(doneTimer.current) }, [])
  function flashDone(kind: 'csv' | 'pdf') {
    setDone(kind)
    if (doneTimer.current) clearTimeout(doneTimer.current)
    doneTimer.current = setTimeout(() => setDone(null), 2000)
  }
  const disabled = entries.length === 0

  function csv() {
    setError(null)
    try {
      downloadCpdCsv(entries, period)
      flashDone('csv')
    } catch {
      setError('We could not create the CSV file. Try again.')
    }
  }

  async function pdf() {
    setError(null)
    setBusy('pdf')
    try {
      const { exportCpdPdf } = await import('@/lib/cpd/pdf')
      await exportCpdPdf(entries, { label: period.label, start: period.start, end: period.end }, { userName, includeReflections })
      toast.success('PDF downloaded')
      flashDone('pdf')
    } catch {
      setError('We could not create the PDF. Try again.')
    } finally {
      setBusy(null)
    }
  }

  return (
    <section aria-label="Export" className="rounded-lg border border-border bg-surface p-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <p className="text-[0.875rem] font-medium text-fg">Export {period.label}</p>
        <Button variant="outline" size="sm" className="press w-36 max-lg:h-11" onClick={csv} disabled={disabled}>
          <span key={done === 'csv' ? 'done' : 'idle'} className="inline-flex animate-in items-center gap-2 duration-150 ease-(--ease-out) fade-in-0 zoom-in-95">
            {done === 'csv' ? <Check className="size-4" aria-hidden /> : <Download className="size-4" aria-hidden />}
            {done === 'csv' ? 'Downloaded' : 'CSV'}
          </span>
        </Button>
        <Button variant="outline" size="sm" className="press w-40 max-lg:h-11" onClick={pdf} disabled={disabled || busy === 'pdf'}>
          <span key={busy === 'pdf' ? 'busy' : done === 'pdf' ? 'done' : 'idle'} className="inline-flex animate-in items-center gap-2 duration-150 ease-(--ease-out) fade-in-0 zoom-in-95">
            {done === 'pdf' ? <Check className="size-4" aria-hidden /> : <FileText className="size-4" aria-hidden />}
            {busy === 'pdf' ? 'Preparing PDF…' : done === 'pdf' ? 'Downloaded' : 'PDF'}
          </span>
        </Button>
        <label className="flex min-h-9 items-center gap-2 text-[0.875rem] text-fg">
          <input type="checkbox" className="size-4 accent-[var(--brand)]" checked={includeReflections} onChange={e => setIncludeReflections(e.target.checked)} />
          Include reflections
        </label>
      </div>
      <p className="mt-2 type-small text-fg-muted">Files are made on your device. The “Include reflections” option applies to the PDF; the CSV always has them.</p>
      {/* One announcement per action: the PDF has a toast; the CSV has no toast, so this status line speaks for it. */}
      <span role="status" className="sr-only">{done === 'csv' ? 'CSV downloaded' : ''}</span>
      {error && <p role="alert" className="mt-2 type-small text-danger-text">{error}</p>}
    </section>
  )
}
