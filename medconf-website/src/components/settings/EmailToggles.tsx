'use client'

import { SettingsSwitch } from './SettingsSwitch'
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
        <p id="email-heading" className="text-[0.9375rem] font-semibold text-fg-strong">
          Email
        </p>
        <p className="type-small text-fg-muted">
          On by default. You can turn these off here any time, or with the unsubscribe link in every email.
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
                <SettingsSwitch checked={checked} disabled={disabled} onChange={(next) => onChange(col, next)} labelledBy={id} />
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
