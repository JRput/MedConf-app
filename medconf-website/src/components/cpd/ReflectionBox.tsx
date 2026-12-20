'use client'

import { Check } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { CPD_LIMITS, REFLECTION_PROMPTS } from '@/lib/cpd/types'
import { textareaClass } from './fields'

export const REFLECTION_AUTOSAVE_MS = 1000

export type SaveState = 'idle' | 'dirty' | 'saving' | 'saved' | 'error'

export function saveStateLabel(s: SaveState): string {
  switch (s) {
    case 'dirty': return 'Unsaved changes'
    case 'saving': return 'Saving…'
    case 'saved': return 'Saved'
    case 'error': return 'Could not save your changes.'
    default: return ''
  }
}

/**
 * One free-text reflection per entry. Autosaves after a pause in typing (and on
 * blur / when the tab is hidden), with a visible Saving / Saved / error state.
 */
export function ReflectionBox({
  id, initial, onSave,
}: {
  id: string
  initial: string | null
  onSave: (text: string | null) => Promise<boolean>
}) {
  const [text, setText] = useState(initial ?? '')
  const [state, setState] = useState<SaveState>('idle')
  const textRef = useRef(text)
  const savedRef = useRef(initial ?? '')
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const inFlight = useRef(false)
  const onSaveRef = useRef(onSave)
  useEffect(() => { onSaveRef.current = onSave }, [onSave])

  const flush = useCallback(async () => {
    if (timer.current) { clearTimeout(timer.current); timer.current = null }
    if (inFlight.current) return
    inFlight.current = true
    let ok = true
    // Typing while a request is in flight: loop to save the newer text too.
    while (ok && textRef.current !== savedRef.current) {
      const value = textRef.current
      setState('saving')
      ok = await onSaveRef.current(value.trim() === '' ? null : value)
      if (ok) savedRef.current = value
    }
    inFlight.current = false
    if (!ok) setState('error')
    else if (savedRef.current !== '' || textRef.current !== '') setState('saved')
  }, [])

  useEffect(() => {
    const onHide = () => { if (document.visibilityState === 'hidden') void flush() }
    document.addEventListener('visibilitychange', onHide)
    return () => {
      document.removeEventListener('visibilitychange', onHide)
      void flush()
    }
  }, [flush])

  function onChange(next: string) {
    setText(next)
    textRef.current = next
    setState(next === savedRef.current ? 'idle' : 'dirty')
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => { void flush() }, REFLECTION_AUTOSAVE_MS)
  }

  return (
    <div className="space-y-1.5">
      <label htmlFor={`refl-${id}`} className="block text-[0.8125rem] font-medium text-fg">Reflection</label>
      <textarea
        id={`refl-${id}`}
        rows={4}
        className={textareaClass}
        value={text}
        maxLength={CPD_LIMITS.reflection}
        placeholder={REFLECTION_PROMPTS.join('\n')}
        aria-describedby={`refl-${id}-status`}
        onChange={e => onChange(e.target.value)}
        onBlur={() => { void flush() }}
      />
      <div className="flex items-center justify-between gap-3">
        <p
          id={`refl-${id}-status`}
          role={state === 'error' ? 'alert' : 'status'}
          aria-live="polite"
          // min-h reserves the line, so "Saving…" -> "Saved ✓" never moves the box below
          className={`flex min-h-5 items-center gap-1 ${state === 'error' ? 'type-small text-danger-text' : 'type-small text-fg-muted'}`}
        >
          {saveStateLabel(state)}
          {state === 'saved' && <Check key="saved" className="size-3.5 animate-in text-ok-text duration-150 fade-in-0 zoom-in-90" aria-hidden />}
          {state === 'error' && (
            <button type="button" className="ml-2 underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring" onClick={() => { void flush() }}>
              Retry
            </button>
          )}
        </p>
        <p className="type-small text-fg-subtle tabular-nums">{text.length.toLocaleString('en-GB')} / {CPD_LIMITS.reflection.toLocaleString('en-GB')}</p>
      </div>
    </div>
  )
}
