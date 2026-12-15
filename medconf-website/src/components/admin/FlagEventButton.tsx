'use client'

import Link from 'next/link'
import { useState } from 'react'
import { Flag, Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { useIsAdmin } from '@/hooks/useIsAdmin'
import { useFlagEvent } from '@/hooks/useEventFlags'
import { FLAG_FIELDS, FLAG_FIELD_LABEL, NOTE_MAX, flagDraftError, type FlagField } from '@/lib/admin/flags'

const TEXTAREA =
  'w-full min-w-0 rounded-md border border-border bg-surface px-3 py-2.5 text-base md:text-sm text-fg shadow-xs placeholder:text-fg-subtle outline-none transition-[border-color,box-shadow] duration-150 focus-visible:border-brand focus-visible:ring-2 focus-visible:ring-ring/35 aria-invalid:border-danger'

/**
 * Admin-only "Flag" control on the event page: tick what is wrong, add a note, save to `event_flags`.
 * Renders nothing for anyone who is not an admin (the table's RLS refuses non-admins as well).
 */
export function FlagEventButton({ conferenceId, conferenceName }: { conferenceId: number; conferenceName: string }) {
  const isAdmin = useIsAdmin()
  if (isAdmin !== true) return null
  return <AdminFlag conferenceId={conferenceId} conferenceName={conferenceName} />
}

function AdminFlag({ conferenceId, conferenceName }: { conferenceId: number; conferenceName: string }) {
  const [open, setOpen] = useState(false)
  const { openCount, submit } = useFlagEvent(conferenceId, true)
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button type="button" variant="outline" size="xs" onClick={() => setOpen(true)} aria-haspopup="dialog">
        <Flag aria-hidden />
        Flag for review
      </Button>
      {openCount !== null && openCount > 0 && (
        <Link href="/admin/flags" prefetch={false} className="type-caption text-warn-text hover:underline">
          {openCount === 1 ? '1 open flag' : `${openCount} open flags`}
        </Link>
      )}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="gap-4 bg-surface p-5 sm:max-w-md sm:p-6">
          {open && <FlagForm conferenceName={conferenceName} submit={submit} onDone={() => setOpen(false)} />}
        </DialogContent>
      </Dialog>
    </div>
  )
}

function FlagForm({
  conferenceName,
  submit,
  onDone,
}: {
  conferenceName: string
  submit: (d: { fields: FlagField[]; note: string }) => Promise<string | null>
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
        <DialogTitle className="type-h3 text-fg-strong">Flag for review</DialogTitle>
        <DialogDescription className="type-small text-fg-muted">
          {conferenceName}. Only admins see flags.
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
