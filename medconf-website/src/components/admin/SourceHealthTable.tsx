'use client'

import { Fragment, useMemo, useState } from 'react'
import Link from 'next/link'
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronDown, ChevronRight } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import {
  DEFAULT_DIR,
  RAG_LABEL,
  SORT_LABEL,
  count,
  days,
  flagSince,
  flagsText,
  pct,
  ragCounts,
  sortSources,
  sourceEventsHref,
  type Rag,
  type SortDir,
  type SortKey,
  type SourceHealthRow,
} from '@/lib/admin/source-health'

const RAG_VARIANT = { red: 'danger', amber: 'warning', green: 'success', grey: 'neutral' } as const
const RAG_FILTERS: Rag[] = ['red', 'amber', 'green', 'grey']

export function RagBadge({ rag, className }: { rag: Rag; className?: string }) {
  return (
    <Badge variant={RAG_VARIANT[rag]} className={className} data-rag={rag}>
      <span
        aria-hidden
        className={cn(
          'size-1.5 rounded-full',
          rag === 'red' && 'bg-danger',
          rag === 'amber' && 'bg-warn',
          rag === 'green' && 'bg-ok',
          rag === 'grey' && 'bg-fg-subtle'
        )}
      />
      {RAG_LABEL[rag]}
    </Badge>
  )
}

type Col = { key: SortKey; label: string; align?: 'right' }
const COLUMNS: Col[] = [
  { key: 'rag', label: 'Health' },
  { key: 'live', label: 'Live', align: 'right' },
  { key: 'freshness', label: 'Oldest read', align: 'right' },
  { key: 'accuracy', label: 'Accuracy 7 d', align: 'right' },
  { key: 'contradictions', label: 'Contradictions', align: 'right' },
  { key: 'flags', label: 'Flagged 7 d+ / open', align: 'right' },
  { key: 'descriptions', label: 'Good descriptions', align: 'right' },
  { key: 'ai', label: 'AI due / done / deferred', align: 'right' },
]

export function SourceHealthTable({ rows }: { rows: SourceHealthRow[] }) {
  const [sortKey, setSortKey] = useState<SortKey>('rag')
  const [dir, setDir] = useState<SortDir>('asc')
  const [filter, setFilter] = useState<Rag | null>(null)
  const [open, setOpen] = useState<Set<number>>(() => new Set())

  const counts = useMemo(() => ragCounts(rows), [rows])
  const visible = useMemo(() => sortSources(filter ? rows.filter((r) => r.rag === filter) : rows, sortKey, dir), [rows, filter, sortKey, dir])

  const choose = (key: SortKey) => {
    if (key === sortKey) setDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    else {
      setSortKey(key)
      setDir(DEFAULT_DIR[key])
    }
  }
  const toggle = (id: number) =>
    setOpen((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  const runDate = rows.reduce<string | null>((latest, r) => (r.runDate && (!latest || r.runDate > latest) ? r.runDate : latest), null)

  return (
    <div className="space-y-4">
      {/* Summary + filter chips */}
      <div className="flex flex-wrap items-center gap-2">
        {RAG_FILTERS.map((rag) => (
          <button
            key={rag}
            type="button"
            aria-pressed={filter === rag}
            onClick={() => setFilter((f) => (f === rag ? null : rag))}
            className={cn(
              'inline-flex min-h-9 items-center gap-2 rounded-md border px-3 type-small transition-colors duration-150',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
              filter === rag ? 'border-brand-border bg-brand-subtle text-brand-text' : 'border-border bg-surface text-fg-muted hover:text-fg'
            )}
          >
            <RagBadge rag={rag} />
            <span className="type-numeric font-semibold text-fg-strong">{counts[rag]}</span>
          </button>
        ))}
        <span className="ml-auto type-caption text-fg-subtle">
          {runDate ? `Latest run ${runDate}` : 'No run date'} · {visible.length} of {rows.length} sources
        </span>
      </div>

      {/* Mobile: sort control + cards */}
      <div className="flex items-center gap-2 md:hidden">
        <label htmlFor="source-sort" className="type-small text-fg-muted">Sort by</label>
        <select
          id="source-sort"
          value={sortKey}
          onChange={(e) => choose(e.target.value as SortKey)}
          className="min-h-9 min-w-0 flex-1 rounded-md border border-border bg-surface px-2 type-small text-fg"
        >
          {(Object.keys(SORT_LABEL) as SortKey[]).map((k) => (
            <option key={k} value={k}>{SORT_LABEL[k]}</option>
          ))}
        </select>
        <button
          type="button"
          onClick={() => setDir((d) => (d === 'asc' ? 'desc' : 'asc'))}
          className="inline-flex min-h-9 items-center gap-1 rounded-md border border-border bg-surface px-3 type-small text-fg-muted"
          aria-label={`Sort direction: ${dir === 'asc' ? 'ascending' : 'descending'}. Tap to reverse.`}
        >
          {dir === 'asc' ? <ArrowUp className="size-3.5" aria-hidden /> : <ArrowDown className="size-3.5" aria-hidden />}
          {dir === 'asc' ? 'Asc' : 'Desc'}
        </button>
      </div>

      <ul className="space-y-2.5 md:hidden" aria-label="Sources">
        {visible.map((r) => (
          <li key={r.sourceId} className="rounded-lg border border-border bg-surface p-3">
            <div className="flex items-start justify-between gap-2">
              <SourceName row={r} />
              <RagBadge rag={r.rag} />
            </div>
            <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 type-small">
              <Stat label="Last run" value={r.lastRunStatus ?? '—'} />
              <Stat label="Live events" value={count(r.liveEvents)} />
              <Stat label="Oldest read" value={days(r.freshnessMaxDays)} />
              <Stat label="Accuracy 7 d" value={pct(r.accuracyPct7d)} />
              <Stat label="Contradictions" value={count(r.openContradictions)} />
              <Stat label="Flagged 7 d+ / open" value={flagsText(r)} />
              <Stat label="Good descriptions" value={pct(r.descGoodPct)} />
              <Stat label="AI due / done / deferred" value={aiText(r)} wide />
            </dl>
            <Details row={r} />
          </li>
        ))}
      </ul>

      {/* md+: table, scrolls inside its own container only */}
      <div className="hidden overflow-x-auto rounded-lg border border-border bg-surface md:block">
        <table className="w-full min-w-[66rem] type-small">
          <thead className="bg-surface-muted">
            <tr>
              <th scope="col" aria-sort={ariaSort(sortKey === 'name', dir)} className="px-3 py-2.5 text-left">
                <SortButton label="Source" active={sortKey === 'name'} dir={dir} onClick={() => choose('name')} />
              </th>
              {COLUMNS.map((c) => (
                <th key={c.key} scope="col" aria-sort={ariaSort(sortKey === c.key, dir)} className={cn('px-3 py-2.5', c.align === 'right' ? 'text-right' : 'text-left')}>
                  <SortButton label={c.label} active={sortKey === c.key} dir={dir} onClick={() => choose(c.key)} align={c.align} />
                </th>
              ))}
              <th scope="col" className="px-3 py-2.5 text-left font-semibold text-fg-muted">
                <span className="sr-only">Details</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {visible.map((r) => {
              const expanded = open.has(r.sourceId)
              return (
                <Fragment key={r.sourceId}>
                  <tr className="border-t border-border-subtle align-top hover:bg-surface-hover">
                    <td className="px-3 py-2.5"><SourceName row={r} /></td>
                    <td className="px-3 py-2.5">
                      <RagBadge rag={r.rag} />
                      {r.lastRunStatus && <span className="mt-1 block type-caption text-fg-subtle">{r.lastRunStatus}</span>}
                    </td>
                    <td className="px-3 py-2.5 text-right type-numeric">{count(r.liveEvents)}</td>
                    <td className="px-3 py-2.5 text-right type-numeric">
                      {days(r.freshnessMaxDays)}
                      {r.freshnessMedianDays !== null && <span className="block type-caption text-fg-subtle">median {days(r.freshnessMedianDays)}</span>}
                    </td>
                    <td className="px-3 py-2.5 text-right type-numeric">{pct(r.accuracyPct7d)}</td>
                    <td className="px-3 py-2.5 text-right type-numeric">{count(r.openContradictions)}</td>
                    <td className={cn('px-3 py-2.5 text-right type-numeric', (r.flagsOver7d ?? 0) > 0 && 'font-semibold text-warn-text')}>{flagsText(r)}</td>
                    <td className="px-3 py-2.5 text-right type-numeric">{pct(r.descGoodPct)}</td>
                    <td className="px-3 py-2.5 text-right type-numeric">{aiText(r)}</td>
                    <td className="px-3 py-2.5">
                      <button
                        type="button"
                        onClick={() => toggle(r.sourceId)}
                        aria-expanded={expanded}
                        aria-controls={`source-detail-${r.sourceId}`}
                        className="inline-flex min-h-9 items-center gap-1 rounded-sm px-1 text-fg-muted hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        {expanded ? <ChevronDown className="size-4" aria-hidden /> : <ChevronRight className="size-4" aria-hidden />}
                        <span className="sr-only">{expanded ? 'Hide' : 'Show'} details for {r.name}</span>
                      </button>
                    </td>
                  </tr>
                  {expanded && (
                    <tr id={`source-detail-${r.sourceId}`} className="bg-surface-muted/50">
                      <td colSpan={COLUMNS.length + 2} className="px-3 py-3">
                        <DetailBody row={r} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function ariaSort(active: boolean, dir: SortDir): 'ascending' | 'descending' | 'none' {
  return active ? (dir === 'asc' ? 'ascending' : 'descending') : 'none'
}

function aiText(r: SourceHealthRow): string {
  if (r.aiDue === null && r.aiDone === null && r.aiDeferred === null) return '—'
  return `${count(r.aiDue)} / ${count(r.aiDone)} / ${count(r.aiDeferred)}`
}

function SortButton({ label, active, dir, onClick, align }: { label: string; active: boolean; dir: SortDir; onClick: () => void; align?: 'right' }) {
  const Icon = !active ? ArrowUpDown : dir === 'asc' ? ArrowUp : ArrowDown
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'inline-flex min-h-9 items-center gap-1 rounded-sm font-semibold text-fg-muted hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
        align === 'right' && 'flex-row-reverse',
        active && 'text-fg-strong'
      )}
    >
      {label}
      <Icon className="size-3.5 shrink-0" aria-hidden />
    </button>
  )
}

function SourceName({ row }: { row: SourceHealthRow }) {
  const href = sourceEventsHref(row)
  return (
    <div className="min-w-0">
      {href ? (
        <Link href={href} className="font-medium text-fg-strong underline-offset-2 hover:text-brand-text hover:underline" prefetch={false}>
          {row.name}
        </Link>
      ) : (
        <span className="font-medium text-fg-strong">{row.name}</span>
      )}
      <span className="mt-0.5 flex flex-wrap items-center gap-x-2 type-caption text-fg-subtle">
        <span>#{row.sourceId}</span>
        {row.society && <span>{row.society}</span>}
        {!row.isActive && <Badge variant="outline">Inactive</Badge>}
      </span>
    </div>
  )
}

function Stat({ label, value, wide }: { label: string; value: string; wide?: boolean }) {
  return (
    <div className={cn('min-w-0', wide && 'col-span-2')}>
      <dt className="type-caption text-fg-subtle">{label}</dt>
      <dd className="type-numeric text-fg">{value}</dd>
    </div>
  )
}

function Details({ row }: { row: SourceHealthRow }) {
  const [shown, setShown] = useState(false)
  return (
    <div className="mt-2 border-t border-border-subtle pt-2">
      <button
        type="button"
        onClick={() => setShown((s) => !s)}
        aria-expanded={shown}
        className="inline-flex min-h-9 items-center gap-1 type-small font-medium text-brand-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {shown ? <ChevronDown className="size-4" aria-hidden /> : <ChevronRight className="size-4" aria-hidden />}
        {shown ? 'Hide details' : 'Show details'}
      </button>
      {shown && <div className="mt-2"><DetailBody row={row} /></div>}
    </div>
  )
}

function MetricMap({ title, values }: { title: string; values: Record<string, number> }) {
  const entries = Object.entries(values).sort((a, b) => a[1] - b[1])
  return (
    <div className="min-w-0">
      <p className="type-mono-label text-fg-subtle">{title}</p>
      {entries.length === 0 ? (
        <p className="type-small text-fg-subtle">No data</p>
      ) : (
        <ul className="mt-1 space-y-0.5 type-small">
          {entries.map(([k, v]) => (
            <li key={k} className="flex justify-between gap-3">
              <span className="min-w-0 truncate text-fg-muted">{k.replace(/_pct$/, '').replace(/_/g, ' ')}</span>
              <span className="type-numeric text-fg">{pct(v)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function DetailBody({ row }: { row: SourceHealthRow }) {
  const eventsHref = sourceEventsHref(row)
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <MetricMap title="Accuracy by field" values={row.fieldAccuracy} />
      <MetricMap title="Coverage" values={row.coverage} />
      <div className="min-w-0 space-y-1 type-small">
        <p className="type-mono-label text-fg-subtle">Reads and alarms</p>
        <p className="text-fg-muted">Median / oldest read: <span className="type-numeric text-fg">{days(row.freshnessMedianDays)} / {days(row.freshnessMaxDays)}</span></p>
        <p className="text-fg-muted">
          Oldest unchecked event:{' '}
          {row.oldestUncheckedId !== null ? (
            <Link href={`/conferences/${row.oldestUncheckedId}`} prefetch={false} className="type-numeric text-brand-text hover:underline">#{row.oldestUncheckedId}</Link>
          ) : (
            '—'
          )}
        </p>
        <p className="text-fg-muted">Last structural alarm: <span className="text-fg">{row.lastStructuralAlarm ?? 'none'}</span></p>
        <p className="text-fg-muted">Sessions: <span className="type-numeric text-fg">{count(row.sessions)}</span></p>
        {row.ragReasons.length > 0 && <p className="text-fg-muted">Why: <span className="text-fg">{row.ragReasons.slice(0, 3).join('; ')}</span></p>}
      </div>
      <div className="min-w-0 space-y-1 type-small">
        <p className="type-mono-label text-fg-subtle">Descriptions (AI)</p>
        <p className="text-fg-muted">Due <span className="type-numeric text-fg">{count(row.aiDue)}</span>, done <span className="type-numeric text-fg">{count(row.aiDone)}</span>, deferred <span className="type-numeric text-fg">{count(row.aiDeferred)}</span></p>
        {eventsHref && (
          <Link href={eventsHref} prefetch={false} className="inline-block font-medium text-brand-text hover:underline">See this source&apos;s events →</Link>
        )}
      </div>
      <FlagList row={row} />
    </div>
  )
}

/** Stored values kept unconfirmed: the oldest few, each linking to its event. Spans the full detail width. */
function FlagList({ row }: { row: SourceHealthRow }) {
  if (row.flagsNote === null && (row.flagsOpen ?? 0) === 0) return null
  return (
    <div className="min-w-0 space-y-1 type-small sm:col-span-2 lg:col-span-4" data-testid="flag-list">
      <p className="type-mono-label text-fg-subtle">Values kept unconfirmed</p>
      <p className="text-fg-muted">
        <span className="type-numeric text-fg">{count(row.flagsOver7d ?? 0)}</span> flagged for 7+ days,{' '}
        <span className="type-numeric text-fg">{count(row.flagsOpen ?? 0)}</span> open
        {row.flagsNote && <span className="text-fg-subtle"> · {row.flagsNote}</span>}
      </p>
      {row.flagExamples.length > 0 && (
        <ul className="space-y-0.5">
          {row.flagExamples.map((f) => (
            <li key={`${f.conferenceId}-${f.field}`} className="flex flex-wrap items-baseline gap-x-2 text-fg-muted">
              <Link href={`/conferences/${f.conferenceId}`} prefetch={false} className="type-numeric text-brand-text hover:underline">#{f.conferenceId}</Link>
              <span className="text-fg">{f.field}</span>
              {f.reasonCode && <span className="type-caption text-fg-subtle">{f.reasonCode.replace(/_/g, ' ')}</span>}
              <span className="type-caption text-fg-subtle">since {flagSince(f.since)}</span>
            </li>
          ))}
        </ul>
      )}
      {(row.flagsOpen ?? 0) > row.flagExamples.length && (
        <p className="type-caption text-fg-subtle">Showing the oldest {row.flagExamples.length} of {count(row.flagsOpen)}.</p>
      )}
    </div>
  )
}
