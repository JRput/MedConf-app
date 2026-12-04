'use client'

import { cn } from '@/lib/utils'
import { AUTO_REMIND_COLUMNS, AUTO_REMIND_HELP, AUTO_REMIND_LABELS, type AutoRemindColumn, type AutoRemindPrefs } from '@/lib/reminders/prefs'

export function AutoReminderToggles({
  prefs,
  busy,
  onChange,
  error,
}: {
  prefs: AutoRemindPrefs
  busy?: boolean
  onChange: (column: AutoRemindColumn, next: boolean) => void
  error?: string | null
}) {
  return (
    <div className="space-y-3" role="group" aria-labelledby="auto-remind-heading">
      <div>
        <p id="auto-remind-heading" className="text-[0.9375rem] font-medium text-fg">
          Automatic reminders when you save an event
        </p>
        <p className="type-small text-fg-muted">Remind me…</p>
      </div>
      <ul className="space-y-2.5">
        {AUTO_REMIND_COLUMNS.map((col) => {
          const checked = prefs[col]
          const id = `${col}-label`
          return (
            <li key={col} className="flex items-center justify-between gap-4">
              <span id={id} className="type-small text-fg">
                {AUTO_REMIND_LABELS[col]}
              </span>
              <button
                type="button"
                role="switch"
                aria-checked={checked}
                aria-labelledby={id}
                disabled={busy}
                onClick={() => onChange(col, !checked)}
                className={cn(
                  'relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border border-border transition-colors',
                  'outline-none focus-visible:ring-2 focus-visible:ring-ring/35 disabled:cursor-not-allowed disabled:opacity-50',
                  checked ? 'bg-brand' : 'bg-surface-muted'
                )}
              >
                <span className={cn('inline-block size-4 rounded-full bg-white shadow-xs transition-transform', checked ? 'translate-x-6' : 'translate-x-1')} />
              </button>
            </li>
          )
        })}
      </ul>
      <p className="type-small text-fg-muted">{AUTO_REMIND_HELP}</p>
      {error && (
        <p role="alert" className="type-small text-danger-text">
          {error}
        </p>
      )}
    </div>
  )
}
