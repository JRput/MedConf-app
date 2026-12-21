'use client'

import { SITE_NAME } from '@/lib/site'
import { useState } from 'react'
import Link from 'next/link'
import { ChevronDown, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { CATEGORY_LABELS, FORMAT_LABELS } from '@/lib/cpd/csv'
import { buildEditPatch, formatEntryDates, formFromEntry, parsePoints, pointsPatch, saveFeedback, validateCpdForm, type CpdFormErrors, type CpdFormValues, type CpdSaveResult } from '@/lib/cpd/entries'
import { EVENT_TYPE_LABELS, formatPoints } from '@/lib/cpd/totals'
import type { CpdEntry, CpdEntryInput } from '@/lib/cpd/types'
import { EntryFields } from './EntryFields'
import { ReflectionBox } from './ReflectionBox'
import { inputClass } from './fields'

export const NEEDS_POINTS_MESSAGE = 'Add your CPD points — check your certificate'

/** Shown on an entry whose points are still missing; entering a value confirms it (source: you). */
export function NeedsPointsPrompt({ id, onSubmit }: { id: string; onSubmit: (text: string) => Promise<boolean> }) {
  const [value, setValue] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    const n = parsePoints(value)
    if (n === null || n === 'invalid') {
      setError(n === 'invalid' ? 'Enter points between 0 and 999.9, to one decimal place.' : 'Enter the points from your certificate.')
      return
    }
    setError(null)
    setSaving(true)
    const ok = await onSubmit(value)
    setSaving(false)
    if (!ok) setError('We could not save the points. Try again.')
  }

  return (
    <form onSubmit={submit} noValidate className="mt-3 rounded-md border border-warn-border bg-warn-subtle p-3" aria-labelledby={`np-${id}`}>
      <p id={`np-${id}`} className="text-[0.875rem] font-medium text-warn-text">{NEEDS_POINTS_MESSAGE}</p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <label htmlFor={`np-in-${id}`} className="sr-only">CPD points</label>
        <input
          id={`np-in-${id}`} type="number" inputMode="decimal" min={0} max={999.9} step={0.5}
          className={`${inputClass} !w-28`} value={value} placeholder="Points"
          aria-invalid={error ? true : undefined} aria-describedby={error ? `np-err-${id}` : undefined}
          onChange={e => setValue(e.target.value)}
        />
        <Button type="submit" size="sm" disabled={saving}>{saving ? 'Saving…' : 'Save points'}</Button>
      </div>
      {error && <p id={`np-err-${id}`} role="alert" className="mt-2 type-small text-danger-text">{error}</p>}
    </form>
  )
}

/**
 * The details form state when the panel opens: always rebuilt from the CURRENT entry (points entered through the
 * needs-points prompt since the card mounted included), errors cleared, and a baseline copy that the save diffs
 * against — so an untouched points box is never sent.
 */
export function openPanelState(entry: CpdEntry): { values: CpdFormValues; baseline: CpdFormValues; errors: CpdFormErrors } {
  const values = formFromEntry(entry)
  return { values, baseline: { ...values }, errors: {} }
}

export function EntryCard({
  entry, onPatch, onDelete,
}: {
  entry: CpdEntry
  onPatch: (id: string, patch: Partial<CpdEntryInput>) => Promise<CpdSaveResult>
  onDelete: (id: string) => Promise<boolean>
}) {
  const [open, setOpen] = useState(false)
  const [values, setValues] = useState<CpdFormValues>(() => formFromEntry(entry))
  const [baseline, setBaseline] = useState<CpdFormValues>(() => formFromEntry(entry))
  const [errors, setErrors] = useState<CpdFormErrors>({})
  const [saving, setSaving] = useState(false)
  const [saveFailed, setSaveFailed] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteFailed, setDeleteFailed] = useState(false)

  const needsPoints = entry.points_status === 'needs_input'

  function openPanel() {
    const next = openPanelState(entry)
    setValues(next.values)
    setBaseline(next.baseline)
    setErrors(next.errors)
    setSaveFailed(false)
    setOpen(true)
  }
  const onChange = <K extends keyof CpdFormValues>(key: K, value: CpdFormValues[K]) => {
    setValues(v => ({ ...v, [key]: value }))
    if (errors[key]) setErrors(e => ({ ...e, [key]: undefined }))
  }

  async function saveDetails(ev: React.FormEvent) {
    ev.preventDefault()
    const found = validateCpdForm({ ...values, reflection: '' })
    setErrors(found)
    setSaveFailed(false)
    if (Object.keys(found).length > 0) return
    setSaving(true)
    const ok = await onPatch(entry.id, buildEditPatch(entry, values, baseline))
    setSaving(false)
    if (ok !== true) {
      const fb = saveFeedback(ok)   // a date the database refused shows the date message on the field
      if (fb.errors) setErrors(fb.errors)
      setSaveFailed(fb.failed)
      return
    }
    toast.success('Entry updated')
    setOpen(false)
  }

  async function doDelete() {
    setDeleting(true)
    setDeleteFailed(false)
    const ok = await onDelete(entry.id)
    setDeleting(false)
    if (!ok) { setDeleteFailed(true); return }
    setConfirmDelete(false)
    toast.success('Entry deleted')
  }

  const meta = [entry.organiser, entry.location].filter(Boolean).join(' · ')

  return (
    <li className="rounded-lg border border-border bg-surface p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="type-heading text-fg-strong [overflow-wrap:anywhere]">
            {entry.conference_id != null ? (
              <Link href={`/conferences/${entry.conference_id}`} className="underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">{entry.title}</Link>
            ) : entry.title}
          </h3>
          <p className="mt-0.5 type-small text-fg-muted">{formatEntryDates(entry.start_date, entry.end_date)}</p>
          {meta && <p className="type-small text-fg-muted [overflow-wrap:anywhere]">{meta}</p>}
        </div>
        <div className="shrink-0 text-right">
          {needsPoints ? (
            <Badge variant="warning">Points needed</Badge>
          ) : (
            <p className="type-numeric text-[1.0625rem] font-semibold text-fg-strong">
              {formatPoints(Number(entry.cpd_points ?? 0))} <span className="type-small font-normal text-fg-muted">pts</span>
            </p>
          )}
        </div>
      </div>

      <div className="mt-2 flex flex-wrap gap-1.5">
        {entry.event_type && <Badge variant="neutral">{EVENT_TYPE_LABELS[entry.event_type]}</Badge>}
        {entry.format && <Badge variant="outline">{FORMAT_LABELS[entry.format]}</Badge>}
        {entry.cpd_category && <Badge variant="outline" caps={false}>{CATEGORY_LABELS[entry.cpd_category]}</Badge>}
        {entry.specialty && <Badge variant="outline" caps={false}>{entry.specialty}</Badge>}
        {entry.conference_id == null && <Badge variant="outline" caps={false}>Not on {SITE_NAME}</Badge>}
        {!needsPoints && entry.points_source === 'user' && <Badge variant="outline" caps={false}>Points entered by you</Badge>}
      </div>

      {/* While the details panel is open its own points field is the one place to enter points. */}
      {needsPoints && !open && (
        <NeedsPointsPrompt id={entry.id} onSubmit={async (text) => {
          const ok = (await onPatch(entry.id, pointsPatch(text))) === true
          if (ok) toast.success('Points saved')
          return ok
        }} />
      )}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button variant="outline" size="sm" aria-expanded={open} aria-controls={`entry-panel-${entry.id}`} onClick={() => (open ? setOpen(false) : openPanel())}>
          Details and reflection
          <ChevronDown className={`size-4 transition-transform duration-150 ease-(--ease-out) ${open ? 'rotate-180' : ''}`} aria-hidden />
        </Button>
        <Button variant="ghost" size="sm" className="text-danger-text" onClick={() => { setDeleteFailed(false); setConfirmDelete(true) }}>
          <Trash2 className="size-4" aria-hidden /> Delete
        </Button>
      </div>

      {open && (
        <div id={`entry-panel-${entry.id}`} className="mt-4 animate-in space-y-5 border-t border-border pt-4 duration-200 ease-(--ease-out) fade-in-0 slide-in-from-top-1 motion-reduce:slide-in-from-top-0">
          <form onSubmit={saveDetails} noValidate className="space-y-4" aria-label={`Details for ${entry.title}`}>
            <EntryFields idPrefix={`e-${entry.id}`} values={values} errors={errors} onChange={onChange} />
            {saveFailed && <p role="alert" className="type-small text-danger-text">We could not save this. Check your connection and try again.</p>}
            <div className="flex gap-2">
              <Button type="submit" size="sm" disabled={saving}>{saving ? 'Saving…' : 'Save details'}</Button>
              <Button type="button" variant="ghost" size="sm" onClick={() => setOpen(false)}>Cancel</Button>
            </div>
          </form>
          <ReflectionBox id={entry.id} initial={entry.reflection} onSave={async (text) => (await onPatch(entry.id, { reflection: text })) === true} />
        </div>
      )}

      <Dialog open={confirmDelete} onOpenChange={(o) => { if (!deleting) setConfirmDelete(o) }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete this entry?</DialogTitle>
            <DialogDescription>
              “{entry.title}” and its reflection will be removed from your CPD log. This cannot be undone.
            </DialogDescription>
          </DialogHeader>
          {deleteFailed && <p role="alert" className="type-small text-danger-text">We could not delete it. Try again.</p>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirmDelete(false)} disabled={deleting}>Keep it</Button>
            <Button variant="destructive" onClick={doDelete} disabled={deleting}>{deleting ? 'Deleting…' : 'Delete entry'}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </li>
  )
}
