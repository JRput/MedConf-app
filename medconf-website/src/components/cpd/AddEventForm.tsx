'use client'

import { SITE_NAME } from '@/lib/site'
import { useState } from 'react'
import { Plus } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { buildManualEntry, emptyForm, saveFeedback, validateCpdForm, type CpdFormErrors, type CpdFormValues, type CpdSaveResult } from '@/lib/cpd/entries'
import type { CpdEntryInput } from '@/lib/cpd/types'
import { EntryFields } from './EntryFields'

/** "Add an event" for something not on MedConf: saved with no conference link (conference_id null). */
export function AddEventForm({ onAdd }: { onAdd: (input: CpdEntryInput) => Promise<CpdSaveResult> }) {
  const [open, setOpen] = useState(false)
  const [values, setValues] = useState<CpdFormValues>(() => emptyForm())
  const [errors, setErrors] = useState<CpdFormErrors>({})
  const [saving, setSaving] = useState(false)
  const [failed, setFailed] = useState(false)

  const onChange = <K extends keyof CpdFormValues>(key: K, value: CpdFormValues[K]) => {
    setValues(v => ({ ...v, [key]: value }))
    if (errors[key]) setErrors(e => ({ ...e, [key]: undefined }))
  }

  async function submit(ev: React.FormEvent) {
    ev.preventDefault()
    const found = validateCpdForm(values)
    setErrors(found)
    setFailed(false)
    if (Object.keys(found).length > 0) return
    setSaving(true)
    const ok = await onAdd(buildManualEntry(values))
    setSaving(false)
    if (ok !== true) {
      const fb = saveFeedback(ok)   // a date the database refused shows the date message on the field
      if (fb.errors) setErrors(fb.errors)
      setFailed(fb.failed)
      return
    }
    toast.success('Added to your CPD log')
    setValues(emptyForm())
    setOpen(false)
  }

  if (!open) {
    return (
      <Button variant="outline" className="press" onClick={() => setOpen(true)}>
        <Plus className="size-4" aria-hidden /> Add an event
      </Button>
    )
  }

  return (
    <form onSubmit={submit} noValidate aria-labelledby="cpd-add-heading" className="origin-top-left animate-in rounded-lg border border-border bg-surface p-4 duration-200 ease-(--ease-out) fade-in-0 zoom-in-[0.96] sm:p-5">
      <h2 id="cpd-add-heading" className="type-heading text-fg-strong">Add an event</h2>
      <p className="mt-1 mb-4 type-small text-fg-muted">For something you attended that is not listed on {SITE_NAME}. It stays in your log only.</p>
      <EntryFields idPrefix="cpd-add" values={values} errors={errors} onChange={onChange} withReflection />
      {failed && <p role="alert" className="mt-3 type-small text-danger-text">We could not save this. Check your connection and try again.</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        <Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Add to log'}</Button>
        <Button type="button" variant="ghost" onClick={() => { setOpen(false); setErrors({}); setFailed(false) }}>Cancel</Button>
      </div>
    </form>
  )
}
