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
import type { SourceHealthRow } from '@/lib/admin/source-health'
import { formatDateRange } from '@/lib/format'

/** Organisers whose terms or robots file do not allow automated readers, with the reason and what we do about it. */
export function RestrictedSourceList({ rows }: { rows: SourceHealthRow[] }) {
  return (
    <div className="space-y-8">
      <p className="max-w-[70ch] type-small text-fg-muted">
        Organisers whose terms of use, or robots file (a site&apos;s instructions to automated readers), do not allow
        automated readers or AI tools. Sites that only block us for technical reasons are not listed here.
      </p>
      {SCOPE_ORDER.map((scope) => {
        const entries = RESTRICTED_SOURCES.filter((e) => e.scope === scope)
        if (entries.length === 0) return null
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
    </div>
  )
}
