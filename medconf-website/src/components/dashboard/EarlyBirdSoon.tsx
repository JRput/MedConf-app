'use client'

import { useMemo } from 'react'
import { EmptyState } from '@/components/feedback/EmptyState'
import { EventRowList } from '@/components/account/EventRowList'
import type { DirectoryEvent } from '@/lib/directory'
import { earlyBirdEndsLabel, soonestEarlyBirdDays } from '@/lib/profile/dashboard-home'
import { CountSuffix, DashSection } from './DashSection'
import { FadeSwap } from './FadeSwap'

export const EARLY_BIRD_EMPTY = 'No early-bird deadlines in the next two weeks.'

/** Dashboard section "Early-bird prices ending soon": saved events first, then the user's specialty (max 5, 14 days). */
export function EarlyBirdSoon({
  events,
  savedIds,
  onToggleSave,
  loading,
}: {
  events: DirectoryEvent[]
  savedIds: Set<number>
  onToggleSave: (id: number) => void
  loading: boolean
}) {
  // The soonest end, as a clay marker beside the heading (clay = highlight, never urgency: it is not red).
  const soonest = useMemo(() => (loading ? null : soonestEarlyBirdDays(events, new Date())), [events, loading])
  return (
    <DashSection
      title="Early-bird prices ending soon"
      suffix={loading ? null : <CountSuffix count={events.length} noun={events.length === 1 ? 'event' : 'events'} />}
      action={
        soonest === null ? undefined : (
          <span className="type-mono-label shrink-0 rounded-sm border border-clay-border bg-clay-subtle px-2 py-1 text-clay-text">
            First one {earlyBirdEndsLabel(soonest)}
          </span>
        )
      }
    >
      <FadeSwap loading={loading}>
        <EventRowList
          events={events}
          savedIds={savedIds}
          onToggleSave={(id) => onToggleSave(id)}
          loading={loading}
          emptyState={
            <EmptyState
              art="calendar"
              caption="00 / Nothing ending soon"
              title="Nothing ending soon"
              description={EARLY_BIRD_EMPTY}
              className="p-5"
            />
          }
        />
      </FadeSwap>
    </DashSection>
  )
}
