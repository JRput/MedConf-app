// src/components/conferences/PricingTable.tsx
'use client'

import { useMemo, useState } from 'react'
import type { PricingTier } from '@/lib/types'
import { Clock, ChevronDown, ChevronRight, ArrowUpRight } from 'lucide-react'
import { formatMoney } from '@/lib/format'
import type { Conference } from '@/lib/types'
import { AddInfoTrigger } from '@/components/community/AddInfoTrigger'
import { CommunityTag } from '@/components/community/CommunityTag'
import { cn } from '@/lib/utils'
import { matchEventTiers, toGrade } from '@/lib/grade-pricing'
import { YourGradeBadge } from './YourGradeBadge'
import Link from 'next/link'

/** A tier as displayed: scraped, or mapped from a published community tier. */
type DisplayTier = PricingTier & { fromCommunity?: boolean }

interface PricingTableProps {
  tiers: DisplayTier[]
  /** When given (and the event is not a course), an empty table offers "Know the fees? Add them". */
  conference?: Conference
  /** Organiser's site; powers the "Visit organiser site" prompts. */
  organiserUrl?: string | null
  /** Set (string or null) for a local-centres course: fees are set by each centre. Link = the course page. */
  localCentresHref?: string | null
  /**
   * UX Brief E §2: the signed-in user's grade (user_profiles.role). Rows whose ticket matches it get a "Your grade"
   * badge (lib/grade-pricing.ts); nothing is hidden or reordered. Absent / "Other" / no match = no badge.
   */
  grade?: string | null
}

/** The one URL every displayed tier was published at, or null when absent or mixed. */
function sharedEvidenceUrl(tiers: DisplayTier[]): string | null {
  if (tiers.length === 0) return null
  const first = tiers[0].evidence_url
  if (!first || !tiers.every((t) => t.evidence_url === first)) return null
  try {
    const u = new URL(first)
    if (u.protocol !== 'http:' && u.protocol !== 'https:') return null
  } catch {
    return null
  }
  return first
}

function evidenceLabel(url: string): string {
  const u = new URL(url)
  const path = u.pathname === '/' ? '' : u.pathname.replace(/\/$/, '')
  return u.hostname.replace(/^www\./, '') + path
}

function OrganiserLink({ href, className }: { href: string; className?: string }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={cn('inline-flex items-center gap-1 font-medium text-brand-text hover:underline', className)}
    >
      Visit organiser site
      <ArrowUpRight className="size-3.5" aria-hidden />
    </a>
  )
}

// When extractors emit composite labels like
//   "Super early bird · Face-to-face · Member · Consultant · 2 days"
// we split on " · " and use the leading piece as the band (tab), the second
// piece as the in-tab sub-filter (Face-to-face / Virtual), and the rest as
// the row label. Events with short flat labels (the common case) just
// render as a single flat table.
const SEP = ' · '
const GROUP_THRESHOLD = 12 // below this, no point in tabbing — show everything

// Tokens that mean a tier is an optional add-on (lunch, dinner, workshop,
// etc.) rather than a core registration fee. When >=2 tiers match, we
// collapse them into a "Optional add-ons" section below the main table.
const ADD_ON_TOKEN_RE = /\b(?:lunch|dinner|reception|banquet|gala|workshop|masterclass|networking|add[-\s]?on|extras?|social)\b|\(optional\)/i

/** One price cell for the main table and the add-ons table: a zero amount reads "Free", never "£0" / "£0.00". */
export function tierPriceText(tier: Pick<PricingTier, 'price_gbp' | 'currency'>): string {
  return Number(tier.price_gbp) === 0 ? 'Free' : formatMoney(Number(tier.price_gbp), tier.currency)
}

function isAddOn(label: string): boolean {
  return ADD_ON_TOKEN_RE.test(label)
}

export function PricingTable({ tiers, organiserUrl, conference, localCentresHref, grade }: PricingTableProps) {
  const fromCommunity = tiers.length > 0 && tiers.every((t) => t.fromCommunity)
  const evidenceUrl = sharedEvidenceUrl(tiers)
  const userGrade = toGrade(grade)
  // Only scraped tiers are matched: community-reported labels are unconfirmed free text.
  const gradeMatches = useMemo(() => {
    const out = new Map<DisplayTier, { reason: string }>()
    if (!userGrade || userGrade === 'Other') return out
    const scraped = tiers.filter((t) => !t.fromCommunity)
    for (const [i, m] of matchEventTiers(userGrade, scraped)) out.set(scraped[i], m)
    return out
  }, [tiers, userGrade])
  // Separate optional add-ons (lunch, dinner, workshop) from core
  // registration tiers. Only bucket if there are >=2 add-ons — a single
  // one is noise not worth its own section.
  const { mainTiers, addOnTiers } = useMemo(() => {
    const addOns: PricingTier[] = []
    const main: PricingTier[] = []
    for (const t of tiers) {
      if (isAddOn(t.tier_label)) addOns.push(t)
      else main.push(t)
    }
    if (addOns.length < 2) {
      return { mainTiers: tiers, addOnTiers: [] as PricingTier[] }
    }
    return { mainTiers: main, addOnTiers: addOns }
  }, [tiers])

  const { groups, useTabs } = useMemo(() => {
    const parsed = mainTiers.map(t => {
      const parts = t.tier_label.includes(SEP)
        ? t.tier_label.split(SEP).map(p => p.trim()).filter(Boolean)
        : [t.tier_label]
      return { tier: t, parts }
    })
    const allHaveBand = parsed.length > 0 && parsed.every(p => p.parts.length >= 2)
    const enable = mainTiers.length >= GROUP_THRESHOLD && allHaveBand

    // group by leading piece preserving original order
    const seen = new Set<string>()
    const order: string[] = []
    const map: Record<string, typeof parsed> = {}
    for (const p of parsed) {
      const band = enable ? p.parts[0] : 'All'
      if (!seen.has(band)) {
        seen.add(band)
        order.push(band)
        map[band] = []
      }
      map[band].push(p)
    }
    const groupList = order.map(name => ({ name, rows: map[name] }))
    return { groups: groupList, useTabs: enable }
  }, [mainTiers])

  const [addOnsExpanded, setAddOnsExpanded] = useState(false)

  const [activeBand, setActiveBand] = useState<string>(groups[0]?.name ?? '')
  const active = groups.find(g => g.name === activeBand) ?? groups[0]

  // Optional in-tab sub-filter (second " · " piece — typically Face-to-face / Virtual)
  const subOptions = useMemo(() => {
    if (!useTabs || !active) return [] as string[]
    const set = new Set<string>()
    for (const r of active.rows) {
      if (r.parts.length >= 3) set.add(r.parts[1])
    }
    return [...set]
  }, [useTabs, active])
  const [activeSub, setActiveSub] = useState<string>('All')

  if (tiers.length === 0 && localCentresHref !== undefined) {
    return (
      <div className="space-y-2 rounded-lg border border-border bg-surface-muted p-4 type-small">
        <p className="text-fg-muted">Fees are set by each course centre — contact a centre for the price.</p>
        {localCentresHref && (
          <a
            href={localCentresHref}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 font-medium text-brand-text hover:underline"
          >
            Find a centre near you
            <ArrowUpRight className="size-3.5" aria-hidden />
          </a>
        )}
      </div>
    )
  }

  if (tiers.length === 0) {
    return (
      <div className="space-y-2 rounded-lg border border-border bg-surface-muted p-4 type-small">
        <p className="text-fg-muted">Registration fees are listed on the organiser&apos;s site.</p>
        {organiserUrl ? (
          <OrganiserLink href={organiserUrl} />
        ) : (
          <p className="text-fg-subtle">Visit the organiser&apos;s site to register.</p>
        )}
        {conference && conference.event_type !== 'course' && (
          <div className="border-t border-border-subtle pt-1">
            <AddInfoTrigger conference={conference} tiers={tiers} section="fees" variant="link">
              Know the fees? Add them
            </AddInfoTrigger>
          </div>
        )}
      </div>
    )
  }

  const rowsForRender = (() => {
    if (!active) return [] as { tier: PricingTier; parts: string[] }[]
    if (!useTabs) return active.rows
    if (activeSub === 'All' || subOptions.length === 0) return active.rows
    return active.rows.filter(r => r.parts[1] === activeSub)
  })()

  // The Notes column only ever carries an early-bird deadline — when none of
  // the currently visible rows have one, a column of bare "—" dashes is pure
  // noise, so drop the column entirely rather than render it empty.
  const hasNotes = rowsForRender.some(r => r.tier.is_early_bird && r.tier.early_bird_deadline)

  return (
    <div className="space-y-3">
      {fromCommunity && (
        <p className="flex items-center gap-2 type-caption text-fg-muted">
          <CommunityTag /> Fees added by the community
        </p>
      )}

      {/* Band tabs — only rendered when grouping kicks in */}
      {useTabs && groups.length > 1 && (
        <div className="flex flex-wrap gap-1.5">
          {groups.map(g => (
            <button
              key={g.name}
              onClick={() => { setActiveBand(g.name); setActiveSub('All') }}
              className={cn(
                'rounded-sm border px-3 py-1.5 type-small font-medium transition-colors duration-150',
                activeBand === g.name
                  ? 'border-brand-border bg-brand-subtle text-brand-text'
                  : 'border-border bg-surface text-fg-muted hover:border-border-strong hover:text-fg'
              )}
            >
              {g.name}
              <span className="ml-1.5 text-fg-subtle">· {g.rows.length}</span>
              {g.rows.some((r) => gradeMatches.has(r.tier)) && (
                <span className="ml-1.5 text-brand-text">· your grade</span>
              )}
            </button>
          ))}
        </div>
      )}

      {/* Optional Face-to-face / Virtual sub-toggle */}
      {useTabs && subOptions.length > 1 && (
        <div className="flex flex-wrap gap-1.5">
          {(['All', ...subOptions]).map(opt => (
            <button
              key={opt}
              onClick={() => setActiveSub(opt)}
              className={cn(
                'rounded-sm border px-2.5 py-1 type-caption transition-colors duration-150',
                activeSub === opt
                  ? 'border-border-strong bg-surface-active text-fg'
                  : 'border-border bg-transparent text-fg-muted hover:text-fg'
              )}
            >
              {opt}
            </button>
          ))}
        </div>
      )}

      {gradeMatches.size > 0 && userGrade && (
        <p className="type-caption text-fg-muted">
          Rows marked <span className="font-medium text-brand-text">Your grade</span> match the grade in your profile
          ({userGrade}). Check eligibility with the organiser before booking.{' '}
          <Link href="/settings" className="font-medium text-brand-text hover:underline">
            Change grade
          </Link>
        </p>
      )}

      <div className="overflow-hidden rounded-lg border border-border">
        <table className="w-full type-small">
          <thead className="bg-surface-muted">
            <tr>
              <th className="px-4 py-3 text-left font-semibold text-fg-muted">
                {useTabs ? 'Tier' : 'Professional level'}
              </th>
              <th className="px-4 py-3 text-right font-semibold text-fg-muted">Price</th>
              {hasNotes && <th className="px-4 py-3 text-left font-semibold text-fg-muted">Notes</th>}
            </tr>
          </thead>
          <tbody>
            {rowsForRender.map(({ tier, parts }, i) => {
              // For tabbed display, the row label is everything AFTER the
              // band (and the sub-filter when active). For flat display it
              // stays as the original full label.
              const startIdx = useTabs
                ? (activeSub !== 'All' && parts.length >= 3 ? 2 : 1)
                : 0
              const rowLabel = useTabs
                ? parts.slice(startIdx).join(' · ') || parts.join(' · ')
                : tier.tier_label
              const match = gradeMatches.get(tier)
              return (
                <tr
                  key={tier.id}
                  className={cn('border-t border-border-subtle', match ? 'bg-brand-subtle' : i % 2 === 1 && 'bg-surface-muted/50')}
                  data-your-grade={match ? 'true' : undefined}
                >
                  <td className="px-4 py-3 font-medium text-fg">
                    {match ? (
                      <span className="flex flex-wrap items-start gap-x-2 gap-y-1">
                        <span>{rowLabel}</span>
                        <YourGradeBadge reason={match.reason} />
                      </span>
                    ) : (
                      rowLabel
                    )}
                  </td>
                  <td className="px-4 py-3 text-right type-numeric font-semibold text-fg-strong">
                    {tierPriceText(tier)}
                  </td>
                  {hasNotes && (
                    <td className="px-4 py-3">
                      {tier.is_early_bird && tier.early_bird_deadline ? (
                        <span className="inline-flex items-center gap-1.5 rounded-sm border border-warn-border bg-warn-subtle px-2 py-0.5 type-caption font-medium text-warn-text">
                          <Clock className="size-3" aria-hidden />
                          Ends {new Date(tier.early_bird_deadline).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}
                        </span>
                      ) : (
                        <span className="text-fg-subtle">—</span>
                      )}
                    </td>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {addOnTiers.length >= 2 && (
        <div className="rounded-lg border border-border bg-surface-muted">
          <button
            onClick={() => setAddOnsExpanded(v => !v)}
            className="flex w-full items-center justify-between px-4 py-2.5 text-left transition-colors duration-150 hover:bg-surface-hover"
            aria-expanded={addOnsExpanded}
          >
            <span className="type-small text-fg">
              Optional add-ons
              <span className="ml-2 type-caption text-fg-subtle">
                · {addOnTiers.length} option{addOnTiers.length === 1 ? '' : 's'}
              </span>
            </span>
            {addOnsExpanded
              ? <ChevronDown className="size-4 text-fg-muted" aria-hidden />
              : <ChevronRight className="size-4 text-fg-muted" aria-hidden />}
          </button>
          {addOnsExpanded && (
            <table className="w-full type-small border-t border-border-subtle">
              <tbody>
                {addOnTiers.map((tier, i) => (
                  <tr key={tier.id} className={cn(i % 2 === 1 && 'bg-surface-hover')}>
                    <td className="px-4 py-2.5 text-fg">{tier.tier_label}</td>
                    <td className="px-4 py-2.5 text-right type-numeric font-semibold text-fg-strong">
                      {tierPriceText(tier)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {evidenceUrl && (
        <p className="text-[0.8125rem] text-fg-subtle">
          <a
            href={evidenceUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 hover:underline"
          >
            Fees as published on {evidenceLabel(evidenceUrl)}
            <ArrowUpRight className="size-3.5" aria-hidden />
          </a>
        </p>
      )}

      <p className="type-caption text-fg-subtle">
        {fromCommunity
          ? 'Reported by MedConf members and not yet confirmed by the organiser — check before booking.'
          : "Fees are taken from the organiser's site and may change — confirm before booking."}
        {organiserUrl && <> <OrganiserLink href={organiserUrl} className="type-caption" /></>}
      </p>
    </div>
  )
}
