'use client'

import { SettingsSwitch } from './SettingsSwitch'

export function SpecialtyAlertToggle({
  checked,
  disabled,
  onChange,
  status,
  error,
}: {
  checked: boolean
  disabled?: boolean
  onChange: (next: boolean) => void
  status?: string | null
  error?: string | null
}) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-4">
        <div>
          <p id="specialty-alerts-label" className="text-[0.9375rem] font-semibold text-fg-strong">
            In-app alerts for new events in my specialty
          </p>
          <p className="type-small text-fg-muted">A daily bell notification when new events match your specialty, the societies you follow or your saved searches.</p>
        </div>
        <SettingsSwitch checked={checked} disabled={disabled} onChange={onChange} labelledBy="specialty-alerts-label" />
      </div>
      {error ? (
        <p role="alert" className="type-small text-danger-text">{error}</p>
      ) : status ? (
        <p role="status" className="type-small text-fg-muted">{status}</p>
      ) : null}
    </div>
  )
}
