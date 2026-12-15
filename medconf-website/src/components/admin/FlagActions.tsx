'use client'

import { useState } from 'react'
import { Button } from '@/components/ui/button'
import type { FlagStatus } from '@/lib/admin/flags'

/** Close / reopen buttons for one flag. Disabled while a change is saving. */
export function FlagStatusButtons({ status, onMove }: { status: FlagStatus; onMove: (s: FlagStatus) => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const go = async (s: FlagStatus) => {
    setBusy(true)
    try {
      await onMove(s)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="flex shrink-0 gap-2">
      {status === 'open' ? (
        <>
          <Button type="button" variant="outline" size="sm" disabled={busy} onClick={() => go('fixed')}>
            Mark fixed
          </Button>
          <Button type="button" variant="ghost" size="sm" disabled={busy} onClick={() => go('dismissed')}>
            Dismiss
          </Button>
        </>
      ) : (
        <Button type="button" variant="ghost" size="sm" disabled={busy} onClick={() => go('open')}>
          Reopen
        </Button>
      )}
    </div>
  )
}
