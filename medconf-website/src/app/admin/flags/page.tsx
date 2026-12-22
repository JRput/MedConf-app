'use client'

import { SITE_NAME } from '@/lib/site'
import Link from 'next/link'
import { useState } from 'react'
import { AlertTriangle, ExternalLink } from 'lucide-react'
import { toast } from 'sonner'
import { AccountContainer, AccountEmptyState } from '@/components/account/AccountLayout'
import { PageHeading } from '@/components/account/PageHeading'
import { FlagStatusButtons } from '@/components/admin/FlagActions'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useEventFlags } from '@/hooks/useEventFlags'
import { useIsAdmin } from '@/hooks/useIsAdmin'
import {
  FLAG_FIELD_LABEL,
  FLAG_STATUSES,
  FLAG_STATUS_LABEL,
  groupFlags,
  type EventFlag,
  type FlagField,
  type FlagStatus,
} from '@/lib/admin/flags'
import { formatDateRange } from '@/lib/format'
import { societyPageFor } from '@/lib/landing'

// Admin-only, gated like /admin/moderation and /admin/sources: the middleware sends signed-out visitors to
// login and non-admins to /dashboard; this page re-checks with useIsAdmin, and the data function and the
// table's RLS refuse non-admins.
export default function FlagsPage() {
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
  return <Flags />
}

function Flags() {
  const [tab, setTab] = useState<FlagStatus>('open')
  const { flags, loading, error, refresh, setStatus } = useEventFlags(tab)
  const groups = groupFlags(flags)

  const move = async (f: EventFlag, next: FlagStatus) => {
    const err = await setStatus(f.id, next)
    if (err) toast.error(err)
    else toast.success(next === 'open' ? 'Flag reopened.' : `Marked ${FLAG_STATUS_LABEL[next].toLowerCase()}.`)
  }

  return (
    <AccountContainer>
      <PageHeading
        title="Flagged events"
        subtitle="Events and whole societies you flagged as wrong, grouped by society. Each society's sources are reviewed and their scraping fixed, then the flags are closed."
        action={
          <div className="flex shrink-0 items-center gap-2">
            <Button variant="ghost" size="sm" asChild>
              <Link href="/admin/sources" prefetch={false}>Source health</Link>
            </Button>
            <Button variant="outline" size="sm" onClick={refresh} disabled={loading}>
              Refresh
            </Button>
          </div>
        }
      />
      <div className="space-y-5">
        <Tabs value={tab} onValueChange={(v) => setTab(v as FlagStatus)} className="min-w-0">
          <TabsList variant="line" className="h-11 w-max justify-start gap-1 border-b border-border pb-0" aria-label="Flag status">
            {FLAG_STATUSES.map((s) => (
              <TabsTrigger
                key={s}
                value={s}
                className="h-11 flex-none rounded-none px-3 text-fg-muted data-[state=active]:text-fg-strong group-data-[orientation=horizontal]/tabs:after:bottom-0"
              >
                {FLAG_STATUS_LABEL[s]}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>

        {error ? (
          <div role="alert" className="flex items-start gap-3 rounded-lg border border-danger-border bg-danger-subtle px-4 py-3 type-small text-danger-text">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
            <p>{error}</p>
          </div>
        ) : loading && flags.length === 0 ? (
          <div className="space-y-2" aria-busy aria-label="Loading flags">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-20 w-full" />
            ))}
          </div>
        ) : flags.length === 0 ? (
          <AccountEmptyState
            title={tab === 'open' ? 'No open flags' : `No ${FLAG_STATUS_LABEL[tab].toLowerCase()} flags`}
            description={tab === 'open' ? 'Use "Flag for review" on any event page to add one.' : 'Flags move here when they are closed.'}
          />
        ) : (
          <div className="space-y-6">
            <p className="type-small text-fg-muted">
              {flags.length} {flags.length === 1 ? 'flag' : 'flags'} across {groups.length} {groups.length === 1 ? 'society' : 'societies'}
            </p>
            {groups.map((g) => (
              <section key={g.society ?? g.label} className="space-y-2" aria-label={g.label}>
                <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-border-subtle pb-1.5">
                  <h2 className="type-heading text-fg-strong">{g.label}</h2>
                  <p className="type-caption text-fg-muted">
                    {g.societyFlags.length + g.eventFlags.length} {g.societyFlags.length + g.eventFlags.length === 1 ? 'flag' : 'flags'}
                    {' · '}
                    {(Object.entries(g.fieldCounts) as [FlagField, number][])
                      .sort((a, b) => b[1] - a[1])
                      .map(([f, n]) => `${FLAG_FIELD_LABEL[f]} ${n}`)
                      .join(', ')}
                  </p>
                </div>
                {g.sources.length > 0 && <p className="type-caption text-fg-subtle">Sources: {g.sources.map((x) => `#${x}`).join(' · ')}</p>}
                <ul className="divide-y divide-border-subtle">
                  {g.societyFlags.map((f) => (
                    <FlagRow key={f.id} flag={f} onMove={move} />
                  ))}
                  {g.eventFlags.map((f) => (
                    <FlagRow key={f.id} flag={f} onMove={move} />
                  ))}
                </ul>
              </section>
            ))}
          </div>
        )}
      </div>
    </AccountContainer>
  )
}

function FlagRow({ flag: f, onMove }: { flag: EventFlag; onMove: (f: EventFlag, s: FlagStatus) => Promise<void> }) {
  const flagged = f.createdAt ? new Date(f.createdAt).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : ''
  return (
    <li className="flex flex-col gap-3 py-3 sm:flex-row sm:items-start sm:justify-between">
      <div className="min-w-0 space-y-1.5">
        <div className="flex flex-wrap items-baseline gap-x-2">
          {f.kind === 'society' ? (
            <>
              <span className="rounded-sm bg-brand-subtle px-1.5 py-0.5 type-caption font-medium text-brand-text">Whole society</span>
              <Link href={societyPageFor(f.flagSociety) ?? `/conferences?society=${encodeURIComponent(f.flagSociety ?? '')}`} className="type-body font-medium text-fg-strong hover:text-brand-text hover:underline">
                {f.flagSociety}
              </Link>
            </>
          ) : (
            <Link href={`/conferences/${f.conferenceId}`} className="type-body font-medium text-fg-strong hover:text-brand-text hover:underline">
              {f.conferenceName}
            </Link>
          )}
          {f.startDate && <span className="type-caption text-fg-subtle">{formatDateRange(f.startDate, null)}</span>}
          {f.archived && <span className="rounded-sm bg-surface-muted px-1.5 type-caption text-fg-subtle">Archived</span>}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {f.fields.map((field) => (
            <span key={field} className="rounded-sm border border-warn-border bg-warn-subtle px-1.5 py-0.5 type-caption text-warn-text">
              {FLAG_FIELD_LABEL[field]}
            </span>
          ))}
        </div>
        {f.note && <p className="type-small whitespace-pre-line text-fg">{f.note}</p>}
        {f.resolutionNote && <p className="type-small text-fg-muted">Outcome: {f.resolutionNote}</p>}
        <p className="flex flex-wrap items-center gap-x-3 type-caption text-fg-subtle">
          <span>Flagged {flagged}</span>
          {f.sourceUrl && (
            <a href={f.sourceUrl} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 hover:text-brand-text hover:underline">
              Organiser page <ExternalLink className="size-3" aria-hidden />
            </a>
          )}
        </p>
      </div>
      <FlagStatusButtons status={f.status} onMove={(s) => onMove(f, s)} />
    </li>
  )
}
