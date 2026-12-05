'use client'

import { cn } from '@/lib/utils'
import { EMAIL_COLUMNS, EMAIL_LABELS, emailSwitchState, type EmailColumn, type EmailPrefs, type EmailStatus } from '@/lib/email/status'

export function EmailToggles({
  prefs,
  status,
  isAdmin,
  busy,
  onChange,
  error,
}: {
  prefs: EmailPrefs
  status: EmailStatus
  isAdmin: boolean | null
  busy?: boolean
  onChange: (column: EmailColumn, next: boolean) => void
  error?: string | null
}) {
  const { disabled: locked, note } = emailSwitchState(status, isAdmin)
  const disabled = locked || busy
  return (
    <div className="space-y-3" role="group" aria-labelledby="email-heading">
      <div>
        <p id="email-heading" className="text-[0.9375rem] font-medium text-fg">
          Email
        </p>
        <p className="type-small text-fg-muted">
          Off unless you switch it on. Every email has an unsubscribe link.
        </p>
      </div>
      <ul className="space-y-2.5">
        {EMAIL_COLUMNS.map((col) => {
          const checked = prefs[col]
          const id = `${col}-label`
          return (
            <li key={col} className="flex items-center justify-between gap-4">
              <span id={id} className="type-small text-fg">
                {EMAIL_LABELS[col]}
              </span>
              <div className="flex items-center gap-3">
                {locked && <span className="type-caption text-fg-subtle">{note}</span>}
                <button
                  type="button"
                  role="switch"
                  aria-checked={checked}
                  aria-labelledby={id}
                  disabled={disabled}
                  onClick={() => onChange(col, !checked)}
                  className={cn(
                    'relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border border-border transition-colors',
                    'outline-none focus-visible:ring-2 focus-visible:ring-ring/35 disabled:cursor-not-allowed disabled:opacity-50',
                    checked ? 'bg-brand' : 'bg-surface-muted'
                  )}
                >
                  <span className={cn('inline-block size-4 rounded-full bg-white shadow-xs transition-transform', checked ? 'translate-x-6' : 'translate-x-1')} />
                </button>
              </div>
            </li>
          )
        })}
      </ul>
      {!locked && note && <p className="type-small text-fg-muted">{note}</p>}
      {error && (
        <p role="alert" className="type-small text-danger-text">
          {error}
        </p>
      )}
    </div>
  )
}
