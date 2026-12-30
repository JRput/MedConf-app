'use client'

import * as React from 'react'
import { ChevronDown } from 'lucide-react'
import { cn } from '@/lib/utils'
import { CHIP_TYPE } from '@/components/ui/badge'
import type { DirectoryFilters } from '@/lib/directory-query'
import { DATE_PRESET_LABEL, FORMAT_LABEL, PRICE_LABEL, TYPE_LABEL, SPECIALTY_LABEL } from './ActiveFilterChips'
import { societyInfo } from '@/lib/taxonomy/societies'

/* ------------------------------------------------------------------ summaries */

export type SectionId = 'date' | 'format' | 'type' | 'specialty' | 'location' | 'price' | 'society' | 'other'

/** Sections that start open (a section holding an active filter also starts open). Everything else starts folded. */
export const DEFAULT_OPEN: Record<SectionId, boolean> = {
  date: true,
  format: false,
  type: true,
  specialty: true,
  location: false,
  price: false,
  society: false,
  other: false,
}

export interface SectionState {
  /** The current choice in a few words, shown on the right of the folded header ("Any" when nothing is chosen). */
  summary: string
  active: boolean
}

function pick(values: string[], labelOf: (v: string) => string): string {
  if (values.length === 0) return 'Any'
  if (values.length === 1) return labelOf(values[0])
  return `${values.length} selected`
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`
}

const SCOPE_SHORT: Record<string, string> = { uk: 'UK', international: 'International', online: 'Online' }

function locationSummary(f: DirectoryFilters): string {
  const scope = f.scope ? (SCOPE_SHORT[f.scope] ?? f.scope) : null
  const sub = f.region.length ? plural(f.region.length, 'region', 'regions') : f.countryName.length ? plural(f.countryName.length, 'country', 'countries') : null
  if (scope && sub) return `${scope}, ${sub}`
  return scope ?? sub ?? 'Any'
}

/** One entry per filter section: what the folded header says and whether the section holds an active filter. */
export function sectionStates(f: DirectoryFilters): Record<SectionId, SectionState> {
  const dateActive = !!(f.datePreset || f.dateFrom || f.dateTo)
  const otherOn = [f.cpd && 'CPD accredited', f.abstractsOpen && 'Abstracts open', f.abstractsOpening && 'Abstracts opening soon', f.nonClinical && 'Non-clinical'].filter(Boolean) as string[]
  return {
    date: { summary: f.datePreset ? (DATE_PRESET_LABEL[f.datePreset] ?? 'Any') : dateActive ? 'Custom dates' : 'Any', active: dateActive },
    format: { summary: pick(f.format, (v) => FORMAT_LABEL[v] ?? v), active: f.format.length > 0 },
    type: { summary: pick(f.type, (v) => TYPE_LABEL[v] ?? v), active: f.type.length > 0 },
    specialty: { summary: pick(f.specialty, (v) => SPECIALTY_LABEL.get(v) ?? v), active: f.specialty.length > 0 },
    location: { summary: locationSummary(f), active: !!(f.scope || f.region.length || f.countryName.length) },
    price: { summary: f.price === 'any' ? 'Any' : (PRICE_LABEL[f.price] ?? f.price), active: f.price !== 'any' },
    society: { summary: pick(f.society, (v) => societyInfo(v)?.name ?? v), active: f.society.length > 0 },
    other: { summary: pick(otherOn, (v) => v), active: otherOn.length > 0 },
  }
}

/* ------------------------------------------------- open/closed memory (session) */

/**
 * Which sections the visitor opened or folded, remembered for the browser session only (sessionStorage; cleared
 * when the tab closes, never sent anywhere). A tiny external store so the desktop panel and the phone sheet share
 * it and so the server render (everything at its default) hydrates without a mismatch.
 */
export const FILTER_SECTIONS_KEY = 'medconf:filter-sections'

export function parseStored(raw: string): Record<string, boolean> {
  if (!raw) return {}
  try {
    const data: unknown = JSON.parse(raw)
    if (!data || typeof data !== 'object' || Array.isArray(data)) return {}
    const out: Record<string, boolean> = {}
    for (const [k, v] of Object.entries(data)) if (typeof v === 'boolean') out[k] = v
    return out
  } catch {
    return {}
  }
}

let memory: string | null = null
const listeners = new Set<() => void>()

function getSnapshot(): string {
  if (memory === null) {
    try {
      memory = window.sessionStorage.getItem(FILTER_SECTIONS_KEY) ?? ''
    } catch {
      memory = ''
    }
  }
  return memory
}
const getServerSnapshot = () => ''
function subscribe(cb: () => void) {
  listeners.add(cb)
  return () => {
    listeners.delete(cb)
  }
}

function writeSection(id: string, open: boolean) {
  const next = JSON.stringify({ ...parseStored(getSnapshot()), [id]: open })
  memory = next
  try {
    window.sessionStorage.setItem(FILTER_SECTIONS_KEY, next)
  } catch {
    /* storage blocked: the choice still lasts until the page is reloaded */
  }
  listeners.forEach((l) => l())
}

/** Test hook: forget what was remembered. */
export function resetSectionMemory() {
  memory = null
  listeners.forEach((l) => l())
}

/* ------------------------------------------------------------------ component */

/**
 * One collapsible filter section: a header button (mono label left, current choice right, chevron; a small brand
 * dot when the section holds an active filter) over a body that opens with a grid-template-rows 0fr to 1fr transition.
 * The body is `inert` while folded so its controls leave the tab order and the accessibility tree.
 * Motion: pointer clicks animate (200 ms open, 150 ms close, --ease-out); a keyboard toggle (Enter/Space gives
 * click.detail 0) and any change that did not come from a click on this header (session restore, a filter chip
 * opening a section) is instant. Reduced motion: the global rule in globals.css cuts the transition.
 */
export function FilterSection({
  id,
  title,
  summary,
  active,
  children,
}: {
  id: SectionId
  title: string
  summary: string
  active: boolean
  children: React.ReactNode
}) {
  const uid = React.useId()
  const bodyId = `${uid}-body`
  const stored = parseStored(React.useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot))[id]
  const open = stored ?? (DEFAULT_OPEN[id] || active)
  const [animate, setAnimate] = React.useState(false)

  return (
    <div className="border-t border-border first:border-t-0" data-section={id}>
      <h3 className="m-0">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={bodyId}
          onClick={(e) => {
            setAnimate(e.detail > 0)
            writeSection(id, !open)
          }}
          className="flex min-h-11 w-full items-center gap-2 rounded-sm py-2 text-left text-fg transition-[scale] duration-150 ease-(--ease-out) active:scale-[0.99] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset pointer-fine:lg:min-h-9 lg:py-1.5"
        >
          <span className="type-mono-label shrink-0">{title}</span>
          {active && (
            <>
              <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-brand" />
              <span className="sr-only">(filter on)</span>
            </>
          )}
          <span className={cn(CHIP_TYPE, 'ml-auto min-w-0 truncate text-fg-muted')}>{summary}</span>
          <ChevronDown
            aria-hidden
            className={cn(
              'size-4 shrink-0 text-fg-muted transition-transform duration-200 ease-(--ease-out)',
              open && 'rotate-180'
            )}
            style={animate ? undefined : { transitionDuration: '0ms' }}
          />
        </button>
      </h3>
      <div
        id={bodyId}
        data-open={open}
        className="grid grid-rows-[0fr] transition-[grid-template-rows] duration-150 ease-(--ease-out) data-[open=true]:grid-rows-[1fr] data-[open=true]:duration-200"
        style={animate ? undefined : { transitionDuration: '0ms' }}
      >
        <div className="-mx-1 min-h-0 overflow-hidden">
          <div className="px-1 pb-4 pt-1" inert={!open}>
            {children}
          </div>
        </div>
      </div>
    </div>
  )
}
