'use client'

import { Badge } from '@/components/ui/badge'
import {
  RESTRICTED_SOURCES,
  RULE_LABEL,
  SCOPE_NOTE,
  SCOPE_ORDER,
  SCOPE_TITLE,
  restrictionStatus,
} from '@/lib/admin/restricted-sources'
import { KIND_ORDER, KIND_TITLE } from '@/lib/admin/read-restrictions'
import type { SourceHealthRow } from '@/lib/admin/source-health'
import { formatDateRange } from '@/lib/format'
import { useFlagStore } from './FlagIcon'

/** Organisers whose terms or robots file do not allow automated readers, with the reason and what we do about it. */
export function RestrictedSourceList({ rows }: { rows: SourceHealthRow[] }) {
  const read = [...useFlagStore().restricted.values()].sort((a, b) => a.sourceId - b.sourceId)
  return (
    <div className="space-y-8">
      <p className="max-w-[70ch] type-small text-fg-muted">
        Organisers whose terms of use, or robots file (a site&apos;s instructions to automated readers), do not allow
        automated readers or AI tools. The last groups are read all the same, by
        your decision, and carry the same icon on their events.
      </p>
      {SCOPE_ORDER.map((scope) => {
        const entries = RESTRICTED_SOURCES.filter((e) => e.scope === scope)
        return (
          <section key={scope} aria-labelledby={`restricted-${scope}`} className="space-y-3">
            <div>
              <h2 id={`restricted-${scope}`} className="type-heading text-fg-strong">
                {SCOPE_TITLE[scope]} <span className="type-numeric text-fg-subtle">({entries.length})</span>
              </h2>
              <p className="type-small text-fg-muted">{SCOPE_NOTE[scope]}</p>
            </div>
            <ul className="divide-y divide-border-subtle rounded-lg border border-border bg-surface">
              {entries.map((e) => {
                const status = restrictionStatus(e, rows)
                return (
                  <li key={e.site} className="grid gap-x-6 gap-y-2 p-4 type-small md:grid-cols-[minmax(0,2fr)_minmax(0,5fr)]">
                    <div className="min-w-0 space-y-1.5">
                      <p className="font-medium text-fg-strong">{e.name}</p>
                      <p className="break-words type-caption text-fg-subtle">
                        {e.sourceId !== null && `#${e.sourceId} · `}
                        {e.site}
                      </p>
                      <Badge variant={status.tone}>{status.label}</Badge>
                    </div>
                    <div className="min-w-0 space-y-1">
                      <p className="text-fg">{e.reason}</p>
                      <p className="text-fg-muted">{e.action}</p>
                      <p className="type-caption text-fg-subtle">
                        {RULE_LABEL[e.rule]} · checked {formatDateRange(e.checkedOn, null)}
                      </p>
                    </div>
                  </li>
                )
              })}
            </ul>
          </section>
        )
      })}
      {KIND_ORDER.map((kind) => {
        const entries = read.filter((e) => e.kind === kind)
        if (entries.length === 0) return null
        return (
          <section key={kind} aria-labelledby={`read-${kind}`} className="space-y-3">
            <h2 id={`read-${kind}`} className="type-heading text-fg-strong">
              {KIND_TITLE[kind]} <span className="type-numeric text-fg-subtle">({entries.length})</span>
            </h2>
            <ul className="divide-y divide-border-subtle rounded-lg border border-border bg-surface">
              {entries.map((e) => (
                <li key={e.sourceId} className="grid gap-x-6 gap-y-1 p-4 type-small md:grid-cols-[minmax(0,2fr)_minmax(0,5fr)]">
                  <div className="min-w-0">
                    <p className="font-medium text-fg-strong">{e.name}</p>
                    <p className="break-words type-caption text-fg-subtle">
                      #{e.sourceId} · {e.site}
                    </p>
                  </div>
                  <div className="min-w-0 space-y-1">
                    <p className="text-fg">{e.reason}</p>
                    <p className="type-caption text-fg-subtle">
                      {e.decided && `${e.decided} · `}checked {formatDateRange(e.checkedOn, null)}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        )
      })}
    </div>
  )
}
