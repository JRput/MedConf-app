'use client'

import { useState } from 'react'
import { Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { FLAG_FIELDS, FLAG_FIELD_LABEL, NOTE_MAX, flagDraftError, type FlagDraft, type FlagField } from '@/lib/admin/flags'

const TEXTAREA =
  'w-full min-w-0 rounded-md border border-border bg-surface px-3 py-2.5 text-base md:text-sm text-fg shadow-xs placeholder:text-fg-subtle outline-none transition-[border-color,box-shadow] duration-150 focus-visible:border-brand focus-visible:ring-2 focus-visible:ring-ring/35 aria-invalid:border-danger'

/** The flag form shared by the event page button and the list icons. Render inside a DialogContent. */
export function FlagForm({
  title,
  subject,
  hint,
  submit,
  onDone,
}: {
  title: string
  /** event or society name */
  subject: string
  /** extra line under the subject, e.g. what a society flag covers */
  hint?: string
  submit: (d: FlagDraft) => Promise<string | null>
  onDone: () => void
}) {
  const [fields, setFields] = useState<FlagField[]>([])
  const [note, setNote] = useState('')
  const [tried, setTried] = useState(false)
  const [busy, setBusy] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const problem = flagDraftError({ fields, note })
  const toggle = (f: FlagField) => setFields((prev) => (prev.includes(f) ? prev.filter((x) => x !== f) : [...prev, f]))

  return (
    <form
      noValidate
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault()
        setTried(true)
        if (problem || busy) return
        setBusy(true)
        setSaveError(null)
        const err = await submit({ fields, note })
        setBusy(false)
        if (err) {
          setSaveError(err)
          return
        }
        toast.success('Flagged for review.')
        onDone()
      }}
    >
      <DialogHeader>
        <DialogTitle className="type-title-sm text-fg-strong">{title}</DialogTitle>
        <DialogDescription className="type-small text-fg-muted">
          {subject}. Only admins see flags.{hint ? ` ${hint}` : ''}
        </DialogDescription>
      </DialogHeader>
      <fieldset className="space-y-1">
        <legend className="mb-1 type-caption font-medium text-fg-muted">What is wrong?</legend>
        <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
          {FLAG_FIELDS.map((f) => (
            <label key={f} className="flex min-h-11 cursor-pointer items-center gap-2.5 type-small text-fg sm:min-h-9">
              <input type="checkbox" className="size-4 shrink-0 cursor-pointer accent-brand" checked={fields.includes(f)} onChange={() => toggle(f)} />
              {FLAG_FIELD_LABEL[f]}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="space-y-1.5">
        <label htmlFor="flag-note" className="block type-caption font-medium text-fg-muted">
          Notes (optional)
        </label>
        <textarea
          id="flag-note"
          rows={4}
          maxLength={NOTE_MAX}
          className={TEXTAREA}
          placeholder="What it should say, or where you saw the right details, e.g. 'Standard fee is £450 on the registration page'"
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </div>
      {((tried && problem) || saveError) && (
        <p role="alert" className="type-caption text-danger-text">
          {saveError ?? problem}
        </p>
      )}
      <DialogFooter className="gap-2">
        <Button type="button" variant="ghost" size="lg" onClick={onDone} disabled={busy}>
          Cancel
        </Button>
        <Button type="submit" size="lg" disabled={busy} aria-busy={busy}>
          {busy && <Loader2 className="animate-spin motion-reduce:animate-none" aria-hidden />}
          Save flag
        </Button>
      </DialogFooter>
    </form>
  )
}
