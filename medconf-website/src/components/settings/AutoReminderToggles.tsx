'use client'

import { SettingsSwitch } from './SettingsSwitch'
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
        <p id="auto-remind-heading" className="text-[0.9375rem] font-semibold text-fg-strong">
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
              <SettingsSwitch checked={checked} disabled={busy} onChange={(next) => onChange(col, next)} labelledBy={id} />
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
