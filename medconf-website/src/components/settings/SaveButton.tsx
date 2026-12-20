'use client'

// "Save changes" that morphs Saving… → Saved ✓ (KINETIC_PLAN §5.10). All three labels sit in ONE grid cell, so the
// button is as wide as the widest label and never changes size; the active label is shown, the others fade out with a
// 2 px blur (opacity + filter only, 200 ms, --ease-out). Saved lasts 2 s (useSavedFlash). The button is disabled while
// saving, as before. Reduced motion: the blur is dropped by the global rule, the fade stays.

import * as React from 'react'
import { Check, Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

export const SAVED_FLASH_MS = 2000

/** `[on, flash]`: `flash()` turns `on` true for 2 s. Safe to call repeatedly; the timer is cleared on unmount. */
export function useSavedFlash(ms: number = SAVED_FLASH_MS) {
  const [on, setOn] = React.useState(false)
  const timer = React.useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  React.useEffect(() => () => clearTimeout(timer.current), [])
  const flash = React.useCallback(() => {
    setOn(true)
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setOn(false), ms)
  }, [ms])
  const clear = React.useCallback(() => {
    clearTimeout(timer.current)
    setOn(false)
  }, [])
  return [on, flash, clear] as const
}

export type SaveState = 'idle' | 'saving' | 'saved'

/** Pure: which label is showing. Saving wins over saved. */
export function saveState(saving: boolean, saved: boolean): SaveState {
  return saving ? 'saving' : saved ? 'saved' : 'idle'
}

const LABEL =
  'col-start-1 row-start-1 inline-flex items-center justify-center gap-2 transition-[opacity,filter] duration-200 ease-[var(--ease-out)]'

export function SaveButton({
  onClick,
  saving,
  saved,
  label = 'Save changes',
  className,
}: {
  onClick: () => void
  saving: boolean
  /** True for the 2 s flash after a successful save (useSavedFlash). */
  saved: boolean
  label?: string
  className?: string
}) {
  const state = saveState(saving, saved)
  const show = (s: SaveState) => (state === s ? 'opacity-100' : 'pointer-events-none opacity-0 blur-[2px]')
  return (
    <>
      <Button onClick={onClick} disabled={saving} className={cn('min-w-[8.5rem]', className)} data-save-state={state}>
        <span className="inline-grid items-center justify-items-center">
          <span className={cn(LABEL, show('idle'))} aria-hidden={state !== 'idle'}>
            {label}
          </span>
          <span className={cn(LABEL, show('saving'))} aria-hidden={state !== 'saving'}>
            <Loader2 className="size-4 animate-spin" aria-hidden />
            Saving…
          </span>
          <span className={cn(LABEL, show('saved'))} aria-hidden={state !== 'saved'}>
            <Check className="size-4" aria-hidden />
            Saved
          </span>
        </span>
      </Button>
      <span role="status" className="sr-only">
        {state === 'saved' ? 'Saved' : ''}
      </span>
    </>
  )
}
