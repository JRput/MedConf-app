// src/app/cpd/page.tsx
'use client'

import { SITE_NAME } from '@/lib/site'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import { AccountContainer } from '@/components/account/AccountLayout'
import { PageHeading } from '@/components/account/PageHeading'
import { FadeSwap } from '@/components/dashboard/FadeSwap'
import { EmptyState } from '@/components/feedback/EmptyState'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { AddEventForm } from '@/components/cpd/AddEventForm'
import { EntryCard } from '@/components/cpd/EntryCard'
import { ExportBar } from '@/components/cpd/ExportBar'
import { PeriodBar } from '@/components/cpd/PeriodBar'
import { TotalsPanel } from '@/components/cpd/TotalsPanel'
import { useCpdLog } from '@/components/cpd/useCpdLog'
import { groupByMonth } from '@/lib/cpd/entries'
import { entriesInPeriod, listPeriods, periodContaining, type CpdPeriodMode } from '@/lib/cpd/period'
import { computeTotals } from '@/lib/cpd/totals'

function todayIso(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export default function CpdPage() {
  const log = useCpdLog()
  const [mode, setMode] = useState<CpdPeriodMode>('appraisal')
  const [chosenKey, setChosenKey] = useState<string | null>(null)
  const [monthError, setMonthError] = useState<string | null>(null)
  const [today] = useState(todayIso)

  const periods = useMemo(() => listPeriods(log.entries, mode, log.startMonth, today), [log.entries, mode, log.startMonth, today])
  const current = periodContaining(today, mode, log.startMonth)
  // A stale choice (mode or start month changed) falls back to the current period.
  const period = periods.find(p => p.key === chosenKey) ?? periods.find(p => p.key === current.key) ?? periods[0]
  const inPeriod = useMemo(() => entriesInPeriod(log.entries, period), [log.entries, period])
  const totals = useMemo(() => computeTotals(inPeriod), [inPeriod])
  const groups = useMemo(() => groupByMonth(inPeriod), [inPeriod])

  async function changeStartMonth(m: number) {
    setMonthError(null)
    setChosenKey(null)
    const ok = await log.setStartMonth(m)
    if (!ok) setMonthError('We could not save your year start month. It will reset when you reload.')
    else toast.success('Appraisal year updated')
  }

  if (log.authLoading || (log.signedIn && log.state === 'loading')) {
    return (
      <AccountContainer>
        <PageHeading title="CPD log" subtitle="Loading your log…" />
        <div className="space-y-3" aria-busy="true">
          <Skeleton className="h-10 w-72" />
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      </AccountContainer>
    )
  }

  if (!log.signedIn) {
    return (
      <AccountContainer>
        <PageHeading title="CPD log" />
        <EmptyState art="list" title="Sign in to see your CPD log" description="Your log is private to your account." action={<Button asChild><a href="/auth/login?next=%2Fcpd">Sign in</a></Button>} />
      </AccountContainer>
    )
  }

  if (log.state === 'error') {
    return (
      <AccountContainer>
        <PageHeading title="CPD log" />
        <div role="alert" className="rounded-lg border border-danger-border bg-danger-subtle px-6 py-8 text-center">
          <p className="type-heading text-danger-text">We could not load your CPD log</p>
          <p className="mt-1.5 type-small text-fg-muted">Check your connection and try again. Nothing has been lost.</p>
          <Button className="mt-4" variant="outline" onClick={log.reload}>Try again</Button>
        </div>
      </AccountContainer>
    )
  }

  return (
    <AccountContainer>
      <PageHeading
        title="CPD log"
        suffix={period.label}
        subtitle="Events you have attended, your points and reflections, ready for appraisal."
      />

      <FadeSwap loading={false}>
      <div className="space-y-6">
        <div><AddEventForm onAdd={log.add} /></div>

        <PeriodBar
          mode={mode}
          onMode={(m) => { setMode(m); setChosenKey(null) }}
          startMonth={log.startMonth}
          onStartMonth={changeStartMonth}
          periods={periods}
          periodKey={period.key}
          onPeriod={setChosenKey}
          monthError={monthError}
        />

        <TotalsPanel totals={totals} periodLabel={period.label} />

        <ExportBar entries={inPeriod} period={period} userName={log.fullName} />

        {groups.length === 0 ? (
          <EmptyState
            art="list"
            caption={log.entries.length === 0 ? 'Log empty' : 'Nothing in this year'}
            title={log.entries.length === 0 ? 'Your CPD log is empty' : `Nothing logged for ${period.label}`}
            description={
              log.entries.length === 0
                ? `After an event, log it from your Saved events (“Did you attend?”), or add one that is not on ${SITE_NAME}.`
                : 'Choose another year above, or add an event.'
            }
          />
        ) : (
          groups.map(g => (
            <section key={g.key} aria-labelledby={`month-${g.key}`}>
              <h2 id={`month-${g.key}`} className="mb-2 type-heading text-fg-strong">{g.label}</h2>
              <ul className="space-y-3">
                {g.entries.map(e => <EntryCard key={e.id} entry={e} onPatch={log.patch} onDelete={log.remove} />)}
              </ul>
            </section>
          ))
        )}
      </div>
      </FadeSwap>
    </AccountContainer>
  )
}
