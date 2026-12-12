'use client'

import { useState } from 'react'
import { Download, FileText } from 'lucide-react'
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
  const disabled = entries.length === 0

  function csv() {
    setError(null)
    try {
      downloadCpdCsv(entries, period)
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
        <Button variant="outline" size="sm" onClick={csv} disabled={disabled}>
          <Download className="size-4" aria-hidden /> CSV
        </Button>
        <Button variant="outline" size="sm" onClick={pdf} disabled={disabled || busy === 'pdf'}>
          <FileText className="size-4" aria-hidden /> {busy === 'pdf' ? 'Preparing PDF…' : 'PDF'}
        </Button>
        <label className="flex min-h-9 items-center gap-2 text-[0.875rem] text-fg">
          <input type="checkbox" className="size-4 accent-[var(--brand)]" checked={includeReflections} onChange={e => setIncludeReflections(e.target.checked)} />
          Include reflections
        </label>
      </div>
      <p className="mt-2 type-small text-fg-muted">Files are made on your device. The “Include reflections” option applies to the PDF; the CSV always has them.</p>
      {error && <p role="alert" className="mt-2 type-small text-danger-text">{error}</p>}
    </section>
  )
}
