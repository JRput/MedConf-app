'use client'

import { SITE_NAME } from '@/lib/site'
import Link from 'next/link'
import { useState } from 'react'
import { AlertTriangle } from 'lucide-react'
import { AccountContainer, AccountEmptyState } from '@/components/account/AccountLayout'
import { PageHeading } from '@/components/account/PageHeading'
import { useFlagStore } from '@/components/admin/FlagIcon'
import { RestrictedSourceList } from '@/components/admin/RestrictedSourceList'
import { SourceHealthTable } from '@/components/admin/SourceHealthTable'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useIsAdmin } from '@/hooks/useIsAdmin'
import { useSourceHealth } from '@/hooks/useSourceHealth'
import { RESTRICTED_SOURCES } from '@/lib/admin/restricted-sources'

// Admin-only, gated exactly like /admin/moderation: middleware sends signed-out visitors to login and
// non-admins to /dashboard (everything under /admin); this page re-checks with useIsAdmin as a UI
// gate, and the data function itself refuses non-admins.
export default function SourceHealthPage() {
  const isAdmin = useIsAdmin()

  if (isAdmin === null) {
    return (
      <AccountContainer>
        <Skeleton className="h-10 w-64" />
      </AccountContainer>
    )
  }
  if (!isAdmin) {
    return (
      <AccountContainer className="max-w-[640px]">
        <AccountEmptyState title="Admins only" description={`This area is for ${SITE_NAME} moderators. If you should have access, ask the site owner to flag your account.`} />
      </AccountContainer>
    )
  }
  return <Sources />
}

function Sources() {
  const { rows, loading, error, refresh } = useSourceHealth(true)
  const { restricted } = useFlagStore()
  const [tab, setTab] = useState<'health' | 'restricted'>(() =>
    // Client-only (this mounts after the admin check). "#not-allowed" is the link behind the icon on event rows.
    typeof window !== 'undefined' && window.location.hash === '#not-allowed' ? 'restricted' : 'health'
  )

  return (
    <AccountContainer>
      <PageHeading
        title="Source health"
        subtitle="How each source is doing after the latest nightly run: red needs attention today."
        action={
          <div className="flex shrink-0 items-center gap-2">
            <Button variant="ghost" size="sm" asChild>
              <Link href="/admin/moderation" prefetch={false}>Moderation</Link>
            </Button>
            <Button variant="ghost" size="sm" asChild>
              <Link href="/admin/flags" prefetch={false}>Flags</Link>
            </Button>
            <Button variant="outline" size="sm" onClick={refresh} disabled={loading}>
              Refresh
            </Button>
          </div>
        }
      />
      <Tabs value={tab} onValueChange={(v) => setTab(v as typeof tab)} className="mb-5 min-w-0">
        <TabsList variant="line" className="h-11 w-max justify-start gap-1 border-b border-border pb-0" aria-label="Source lists">
          {([['health', 'Health'], ['restricted', `Site rules (${RESTRICTED_SOURCES.length + restricted.size})`]] as const).map(([value, label]) => (
            <TabsTrigger
              key={value}
              value={value}
              className="h-11 flex-none rounded-none px-3 text-fg-muted data-[state=active]:text-fg-strong group-data-[orientation=horizontal]/tabs:after:bottom-0"
            >
              {label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      {tab === 'restricted' ? (
        <RestrictedSourceList rows={rows} />
      ) : error ? (
        <div role="alert" className="flex items-start gap-3 rounded-lg border border-danger-border bg-danger-subtle px-4 py-3 type-small text-danger-text">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <p>{error}</p>
        </div>
      ) : loading && rows.length === 0 ? (
        <div className="space-y-2" aria-busy aria-label="Loading source health">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <AccountEmptyState title="No health data yet" description="The nightly run writes one row per source. Check back after the next run." />
      ) : (
        <div className={loading ? 'opacity-60 transition-opacity duration-150' : 'transition-opacity duration-150'}>
          <SourceHealthTable rows={rows} />
        </div>
      )}
    </AccountContainer>
  )
}
