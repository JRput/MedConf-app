'use client'

import { useState, useSyncExternalStore } from 'react'
import Link from 'next/link'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'

const KEY = 'medconf:name-prompt-dismissed'

/** Dismissible nudge for existing users with no name. Dismissal is a per-viewer
 *  convenience in localStorage (see legal/cookies.md). */
const subscribe = () => () => {}
function readDismissed(): boolean {
  try {
    return localStorage.getItem(KEY) === '1'
  } catch {
    return false
  }
}

export function NamePrompt() {
  // Server snapshot is "dismissed" so nothing flashes before storage is read.
  const storedDismissed = useSyncExternalStore(subscribe, readDismissed, () => true)
  const [dismissedNow, setDismissedNow] = useState(false)
  if (storedDismissed || dismissedNow) return null

  const dismiss = () => {
    setDismissedNow(true)
    try {
      localStorage.setItem(KEY, '1')
    } catch {
      // storage unavailable: hidden for this visit only
    }
  }

  return (
    <div className="mb-6 flex items-start justify-between gap-3 rounded-lg border border-border bg-surface px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <p className="type-small text-fg-muted">Add your name so we can greet you properly.</p>
        <Button variant="outline" size="sm" className="h-11 sm:h-8" asChild>
          <Link href="/settings">Add your name</Link>
        </Button>
      </div>
      <button
        type="button"
        onClick={dismiss}
        aria-label="Dismiss"
        className="-m-3 rounded p-3 text-fg-subtle hover:text-fg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
      >
        <X className="size-4" />
      </button>
    </div>
  )
}
