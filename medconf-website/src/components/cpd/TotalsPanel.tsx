import type { CpdBreakdownRow, CpdTotals } from '@/lib/cpd/totals'
import { formatPoints } from '@/lib/cpd/totals'
import { AnimatedNumber } from '@/components/motion/AnimatedNumber'

/** A total that rolls only when it changes (first paint shows the final value). `points` keeps one decimal like formatPoints. */
/** The label stays one short mono line on every tile so the numbers line up across the row; anything longer (the period)
 *  goes on a caption line under the number. */
function Stat({ label, caption, value, tone }: { label: string; caption?: string; value: number; tone?: 'warn' }) {
  return (
    <div className="rounded-lg border border-border bg-surface px-4 py-3">
      <p className="type-mono-label text-fg-muted">{label}</p>
      <p className={`mt-1.5 type-numeric text-2xl font-semibold ${tone === 'warn' ? 'text-warn-text' : 'text-fg-strong'}`}><AnimatedNumber
          value={value}
          format={Number.isInteger(value) ? undefined : { minimumFractionDigits: 1, maximumFractionDigits: 1 }}
        />
      </p>
      {caption && <p className="mt-1 type-caption text-fg-muted">{caption}</p>}
    </div>
  )
}

function Breakdown({ title, rows }: { title: string; rows: CpdBreakdownRow[] }) {
  if (rows.length === 0) return null
  return (
    <div>
      <h3 className="mb-2 type-mono-label text-fg-muted">{title}</h3>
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
        <Stat label="CPD points" caption={periodLabel} value={totals.points} />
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
