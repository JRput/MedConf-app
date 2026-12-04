'use client'

import { AccountEmptyState, AccountSection } from '@/components/account/AccountPageHeader'
import { EventRowList } from '@/components/account/EventRowList'
import type { DirectoryEvent } from '@/lib/directory'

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
  return (
    <AccountSection title="Early-bird prices ending soon">
      <EventRowList
        events={events}
        savedIds={savedIds}
        onToggleSave={(id) => onToggleSave(id)}
        loading={loading}
        emptyState={<AccountEmptyState title="Nothing ending soon" description={EARLY_BIRD_EMPTY} />}
      />
    </AccountSection>
  )
}
