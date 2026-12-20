import type { CpdBreakdownRow, CpdTotals } from '@/lib/cpd/totals'
import { formatPoints } from '@/lib/cpd/totals'
import { AnimatedNumber } from '@/components/motion/AnimatedNumber'

/** A total that rolls only when it changes (first paint shows the final value). `points` keeps one decimal like formatPoints. */
function Stat({ label, value, tone }: { label: string; value: number; tone?: 'warn' }) {
  return (
    <div className="rounded-lg border border-border bg-surface px-4 py-3">
      <p className="type-small text-fg-muted">{label}</p>
      <p className={`mt-0.5 text-2xl font-semibold tabular-nums ${tone === 'warn' ? 'text-warn-text' : 'text-fg-strong'}`}><AnimatedNumber
          value={value}
          format={Number.isInteger(value) ? undefined : { minimumFractionDigits: 1, maximumFractionDigits: 1 }}
        />
      </p>
    </div>
  )
}

function Breakdown({ title, rows }: { title: string; rows: CpdBreakdownRow[] }) {
  if (rows.length === 0) return null
  return (
    <div>
      <h3 className="mb-1.5 text-[0.8125rem] font-medium text-fg">{title}</h3>
      <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
        {rows.map(r => (
          <li key={r.key} className="flex items-baseline justify-between gap-3 px-3 py-2 type-small">
            <span className="min-w-0 text-fg [overflow-wrap:anywhere]">{r.label}</span>
            <span className="shrink-0 text-fg-muted tabular-nums">
              {r.events} {r.events === 1 ? 'event' : 'events'} · {formatPoints(r.points)} pts
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function TotalsPanel({ totals, periodLabel }: { totals: CpdTotals; periodLabel: string }) {
  return (
    <section aria-label={`Totals for ${periodLabel}`} className="space-y-4">
      <div className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-3">
        <Stat label={`CPD points, ${periodLabel}`} value={totals.points} />
        <Stat label="Events" value={totals.events} />
        <Stat label="Needing points" value={totals.needingPoints} tone={totals.needingPoints > 0 ? 'warn' : undefined} />
      </div>
      {totals.needingPoints > 0 && (
        <p className="type-small text-fg-muted">Events needing points are not counted in the total until you add them.</p>
      )}
      {totals.events > 0 && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Breakdown title="By specialty" rows={totals.bySpecialty} />
          <Breakdown title="By type" rows={totals.byType} />
        </div>
      )}
    </section>
  )
}
