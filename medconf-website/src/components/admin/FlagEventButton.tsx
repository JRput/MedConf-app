'use client'

import Link from 'next/link'
import { useState } from 'react'
import { Flag } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { flagStore } from '@/lib/admin/flag-store'
import { canFlagSociety } from '@/lib/admin/flags'
import { FlagForm } from './FlagForm'
import { useFlagStore } from './FlagIcon'

type Target = { kind: 'event'; conferenceId: number } | { kind: 'society'; society: string }

/**
 * Admin-only "Flag for review" button (event page header, society page header). Renders nothing for anyone
 * who is not an admin, and nothing on the server; the table's RLS refuses non-admins as well.
 */
export function FlagEventButton({ conferenceId, conferenceName }: { conferenceId: number; conferenceName: string }) {
  return <FlagButton target={{ kind: 'event', conferenceId }} name={conferenceName} label="Flag for review" />
}

export function FlagSocietyButton({ society, name }: { society: string; name: string }) {
  if (!canFlagSociety(society)) return null
  return <FlagButton target={{ kind: 'society', society }} name={name} label="Flag whole society" />
}

function FlagButton({ target, name, label }: { target: Target; name: string; label: string }) {
  const s = useFlagStore()
  const [open, setOpen] = useState(false)
  if (s.isAdmin !== true) return null
  const flagged = target.kind === 'event' ? s.flaggedEvents.has(target.conferenceId) : s.flaggedSocieties.has(target.society)
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button type="button" variant="outline" size="xs" onClick={() => setOpen(true)} aria-haspopup="dialog">
        <Flag aria-hidden />
        {label}
      </Button>
      {flagged && (
        <Link href="/admin/flags" prefetch={false} className="type-caption text-warn-text hover:underline">
          Has an open flag
        </Link>
      )}
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="gap-4 bg-surface p-5 sm:max-w-md sm:p-6">
          {open && (
            <FlagForm
              title={label}
              subject={name}
              hint={target.kind === 'society' ? 'The review checks every scraped source of this society.' : undefined}
              submit={(d) => flagStore.submit(target, d)}
              onDone={() => setOpen(false)}
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  )
}
