'use client'

import type { CpdPeriod, CpdPeriodMode } from '@/lib/cpd/period'
import { inputClass } from './fields'

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

export function PeriodBar({
  mode, onMode, startMonth, onStartMonth, periods, periodKey, onPeriod, monthError,
}: {
  mode: CpdPeriodMode
  onMode: (m: CpdPeriodMode) => void
  startMonth: number
  onStartMonth: (m: number) => void
  periods: CpdPeriod[]
  periodKey: string
  onPeriod: (key: string) => void
  monthError?: string | null
}) {
  const modes: { value: CpdPeriodMode; label: string }[] = [
    { value: 'appraisal', label: 'Appraisal year' },
    { value: 'calendar', label: 'Calendar year' },
  ]
  return (
    <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
      {/* Sliding selection: one indicator moves with transform (200 ms, on-screen movement curve). Two equal columns. */}
      <div role="group" aria-label="Year type" className="relative inline-grid grid-cols-2 rounded-md border border-border bg-surface-muted p-0.5">
        <span
          aria-hidden
          className={`absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] rounded-[5px] bg-surface shadow-xs transition-transform duration-200 ease-(--ease-in-out) ${
            mode === 'calendar' ? 'translate-x-full' : 'translate-x-0'
          }`}
        />
        {modes.map(m => (
          <button
            key={m.value}
            type="button"
            aria-pressed={mode === m.value}
            onClick={() => onMode(m.value)}
            className={`press relative min-h-11 rounded-[5px] px-3 text-[0.8125rem] font-medium whitespace-nowrap outline-none transition-colors duration-150 focus-visible:ring-2 focus-visible:ring-ring/50 sm:min-h-9 ${
              mode === m.value ? 'text-fg-strong' : 'text-fg-muted hover-fine:hover:text-fg'
            }`}
          >
            {m.label}
          </button>
        ))}
      </div>
      {mode === 'appraisal' && (
        <div className="space-y-1">
          <label htmlFor="cpd-start-month" className="block text-[0.8125rem] font-medium text-fg">Year starts in</label>
          <select id="cpd-start-month" className={`${inputClass} !w-auto min-w-36`} value={startMonth}
            aria-describedby={monthError ? 'cpd-start-month-error' : undefined}
            onChange={e => onStartMonth(Number(e.target.value))}>
            {MONTHS.map((name, i) => <option key={name} value={i + 1}>{name}</option>)}
          </select>
        </div>
      )}
      <div className="space-y-1">
        <label htmlFor="cpd-period" className="block text-[0.8125rem] font-medium text-fg">Showing</label>
        <select id="cpd-period" className={`${inputClass} !w-auto min-w-32`} value={periodKey} onChange={e => onPeriod(e.target.value)}>
          {periods.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
        </select>
      </div>
      {monthError && <p id="cpd-start-month-error" role="alert" className="basis-full type-small text-danger-text">{monthError}</p>}
    </div>
  )
}
