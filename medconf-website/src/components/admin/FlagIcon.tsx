'use client'

import { useState, useSyncExternalStore } from 'react'
import { Flag } from 'lucide-react'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { flagStore } from '@/lib/admin/flag-store'
import { canFlagSociety } from '@/lib/admin/flags'
import { cn } from '@/lib/utils'
import { FlagForm } from './FlagForm'

/** Shared admin state for every flag icon on the page (one lookup, not one per row). */
export function useFlagStore() {
  return useSyncExternalStore(flagStore.subscribe, flagStore.getSnapshot, flagStore.getServerSnapshot)
}

type Props =
  | { kind: 'event'; conferenceId: number; name: string; className?: string }
  | { kind: 'society'; society: string; name: string; className?: string }

/**
 * Admin-only flag icon for list rows and society cards. Renders nothing unless the signed-in user is an admin
 * (and nothing on the server). Sits above a row-wide link, so it stops the click from opening the row.
 * Filled when the event / society already has an open flag.
 */
export function FlagIcon(props: Props) {
  const s = useFlagStore()
  const [open, setOpen] = useState(false)
  if (s.isAdmin !== true) return null
  if (props.kind === 'society' && !canFlagSociety(props.society)) return null
  const flagged = props.kind === 'event' ? s.flaggedEvents.has(props.conferenceId) : s.flaggedSocieties.has(props.society)
  const what = props.kind === 'society' ? `whole society ${props.name}` : props.name
  return (
    <>
      <button
        type="button"
        aria-haspopup="dialog"
        aria-label={`${flagged ? 'Flagged. Flag again' : 'Flag'}: ${what}`}
        title={flagged ? 'Has an open flag. Click to add another' : props.kind === 'society' ? 'Flag whole society for review' : 'Flag for review'}
        data-flagged={flagged || undefined}
        onClick={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setOpen(true)
        }}
        className={cn(
          'relative z-10 inline-flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-md',
          'text-fg-subtle transition-colors duration-150 hover:bg-surface-active hover:text-fg',
          'focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg focus-visible:outline-none',
          'after:absolute after:top-1/2 after:left-1/2 after:size-11 after:-translate-x-1/2 after:-translate-y-1/2 after:content-[""]',
          flagged && 'text-warn-text hover:text-warn-text',
          props.className
        )}
      >
        <Flag className="size-[17px]" strokeWidth={1.75} fill={flagged ? 'currentColor' : 'none'} aria-hidden />
      </button>
      {open && (
        <Dialog open={open} onOpenChange={setOpen}>
          {/* Keep clicks inside the dialog from reaching the row link underneath (React portals bubble). */}
          <DialogContent className="gap-4 bg-surface p-5 sm:max-w-md sm:p-6" onClick={(e) => e.stopPropagation()}>
            <FlagForm
              title={props.kind === 'society' ? 'Flag whole society' : 'Flag for review'}
              subject={props.name}
              hint={props.kind === 'society' ? 'The review checks every scraped source of this society.' : undefined}
              submit={(d) =>
                flagStore.submit(props.kind === 'society' ? { kind: 'society', society: props.society } : { kind: 'event', conferenceId: props.conferenceId }, d)
              }
              onDone={() => setOpen(false)}
            />
          </DialogContent>
        </Dialog>
      )}
    </>
  )
}
