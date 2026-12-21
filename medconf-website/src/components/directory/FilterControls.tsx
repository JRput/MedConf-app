'use client'

import * as React from 'react'
import { Check } from 'lucide-react'
import { cn } from '@/lib/utils'
import { countActiveFilters, type DatePreset, type DirectoryFacets, type DirectoryFilters, type DirectoryFormat, type DirectoryType, type PriceFilter, type ScopeFilter } from '@/lib/directory-query'
import { PRICE_BANDS } from '@/lib/price-bands'
import { UK_REGIONS } from '@/lib/taxonomy/regions'
import { SPECIALTY_PARENTS } from '@/lib/taxonomy/specialties'
import { societiesByKind, type SocietyKind } from '@/lib/taxonomy/societies'
import { Button } from '@/components/ui/button'
import { CHIP_TYPE } from '@/components/ui/badge'
import { Separator } from '@/components/ui/separator'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Calendar } from '@/components/ui/calendar'
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from '@/components/ui/command'

const FORMAT_OPTIONS: { value: DirectoryFormat; label: string }[] = [
  { value: 'in_person', label: 'In person' },
  { value: 'online', label: 'Online' },
  { value: 'hybrid', label: 'Hybrid' },
]
const TYPE_OPTIONS: { value: DirectoryType; label: string; help?: string }[] = [
  { value: 'conference', label: 'Conference' },
  { value: 'course', label: 'Course' },
  { value: 'workshop', label: 'Workshop' },
  { value: 'degree', label: 'Degree', help: 'Degree programmes (MSc, PgDip, PgCert, Diploma)' },
]
const DATE_PRESETS: { value: DatePreset; label: string }[] = [
  { value: 'this-month', label: 'This month' },
  { value: 'next-3-months', label: 'Next 3 months' },
  { value: 'this-year', label: 'This year' },
]
const PRICE_OPTIONS: { value: PriceFilter; label: string }[] = [{ value: 'any', label: 'Any' }, ...PRICE_BANDS]
const SCOPE_OPTIONS: { value: 'all' | ScopeFilter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'uk', label: 'UK' },
  { value: 'international', label: 'International' },
  { value: 'online', label: 'Online' },
]
const UK_REGION_SET = new Set<string>(UK_REGIONS)
const SOCIETY_KIND_LABEL: Record<SocietyKind, string> = {
  'royal-college': 'Royal Colleges & Faculties',
  faculty: 'Royal Colleges & Faculties',
  specialist: 'Specialist societies',
  international: 'International societies',
  defence: 'Medical defence',
  other: 'Other',
}
const SOCIETY_KIND_ORDER: SocietyKind[] = ['royal-college', 'international', 'specialist', 'defence', 'other']

export type FilterPatch = Partial<DirectoryFilters>

/**
 * The single filter surface — shared verbatim between the desktop sticky
 * sidebar and the mobile bottom sheet (see FilterSidebar.tsx / FilterSheet.tsx)
 * so the two can never drift into "two places to set the same filter", the
 * #2 finding in the UX audit this mission is fixing.
 *
 * No Checkbox/Switch/RadioGroup primitive exists yet in the W1 kit, so the
 * checkbox-row and switch-row controls below are built from Button/div +
 * existing tokens rather than introducing new colours or components.
 */
export function FilterControls({
  filters,
  facets,
  onChange,
  onClearAll,
}: {
  filters: DirectoryFilters
  facets: DirectoryFacets | null
  onChange: (patch: FilterPatch) => void
  onClearAll: () => void
}) {
  const [customRange, setCustomRange] = React.useState<{ from?: Date; to?: Date }>({})
  const [specialtyQuery, setSpecialtyQuery] = React.useState('')
  const [societyQuery, setSocietyQuery] = React.useState('')
  // cmdk auto-highlights the first item on mount and calls
  // `scrollIntoView({block:'nearest'})` on it — harmless for a palette near
  // the top of the viewport, but these two lists sit deep in a tall sidebar,
  // so that call walked all the way up to the WINDOW and yanked the whole
  // page's scroll position on first paint. Controlling `value` with a
  // sentinel that matches no real item is cmdk's documented workaround:
  // it skips the auto-select-first-item effect (and the scroll it causes)
  // entirely, while leaving click-to-select untouched (onSelect fires from
  // onClick, independent of this state).
  const [specialtyActive, setSpecialtyActive] = React.useState('__none__')
  const [societyActive, setSocietyActive] = React.useState('__none__')

  const activeCount = countActiveFilters(filters) + (filters.q ? 1 : 0)
  // Canonical UK regions only (older rows may still carry free-text values), biggest first.
  const ukRegions = React.useMemo(
    () => Object.entries(facets?.region ?? {}).filter(([r]) => UK_REGION_SET.has(r)).sort((a, b) => b[1] - a[1]),
    [facets]
  )
  const countries = React.useMemo(() => Object.entries(facets?.countryName ?? {}).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])), [facets])
  const societyGroups = React.useMemo(() => societiesByKind(Object.keys(facets?.society ?? {})), [facets])

  function toggleInArray(key: 'format' | 'type' | 'specialty' | 'region' | 'society' | 'countryName', value: string) {
    const current = filters[key] as string[]
    const next = current.includes(value) ? current.filter((v) => v !== value) : [...current, value]
    onChange({ [key]: next } as FilterPatch)
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h2 className="type-mono-label text-fg-subtle">Filters</h2>
        {activeCount > 0 && (
          <Button variant="ghost" size="xs" onClick={onClearAll}>
            Clear all
          </Button>
        )}
      </div>

      {/* --------------------------------------------------------- Date */}
      <Section title="Date">
        <ToggleGroup
          type="single"
          variant="outline"
          className="w-full flex-wrap"
          value={filters.datePreset ?? (filters.dateFrom || filters.dateTo ? 'custom' : 'any')}
          onValueChange={(v) => {
            if (!v || v === 'any') onChange({ datePreset: null, dateFrom: null, dateTo: null })
            else if (v === 'custom') onChange({ datePreset: null })
            else onChange({ datePreset: v as DatePreset, dateFrom: null, dateTo: null })
          }}
        >
          <ToggleGroupItem value="any" className={cn(CHIP_TYPE, 'h-11 lg:h-9')}>Any</ToggleGroupItem>
          {DATE_PRESETS.map((p) => (
            <ToggleGroupItem key={p.value} value={p.value} className={cn(CHIP_TYPE, 'h-11 lg:h-9')}>
              {p.label}
            </ToggleGroupItem>
          ))}
          <Popover>
            <PopoverTrigger asChild>
              <ToggleGroupItem value="custom" className={CHIP_TYPE}>Custom</ToggleGroupItem>
            </PopoverTrigger>
            <PopoverContent className="w-auto p-0" align="start">
              <Calendar
                mode="range"
                selected={{ from: customRange.from ?? parseIso(filters.dateFrom), to: customRange.to ?? parseIso(filters.dateTo) }}
                onSelect={(range) => {
                  setCustomRange({ from: range?.from, to: range?.to })
                  onChange({
                    datePreset: null,
                    dateFrom: range?.from ? toIso(range.from) : null,
                    dateTo: range?.to ? toIso(range.to) : null,
                  })
                }}
              />
            </PopoverContent>
          </Popover>
        </ToggleGroup>
      </Section>

      <Separator />

      {/* ------------------------------------------------------- Format */}
      <Section title="Format">
        <ToggleGroup
          type="multiple"
          variant="outline"
          className="w-full flex-wrap"
          value={filters.format}
          onValueChange={(v) => onChange({ format: v as DirectoryFormat[] })}
        >
          {FORMAT_OPTIONS.map((o) => (
            <ToggleGroupItem key={o.value} value={o.value} className={cn(CHIP_TYPE, 'h-11 lg:h-9')}>
              {o.label}
              <FacetCount n={facets?.format[o.value]} />
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </Section>

      <Separator />

      {/* --------------------------------------------------------- Type */}
      <Section title="Type">
        <ToggleGroup
          type="multiple"
          variant="outline"
          className="w-full flex-wrap"
          value={filters.type}
          onValueChange={(v) => onChange({ type: v as DirectoryType[] })}
        >
          {TYPE_OPTIONS.map((o) => (
            <ToggleGroupItem key={o.value} value={o.value} title={o.help} className={CHIP_TYPE}>
              {o.label}
              <FacetCount n={facets?.type[o.value]} />
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </Section>

      <Separator />

      {/* ---------------------------------------------------- Specialty */}
      <Section title="Specialty">
        <Command className="rounded-md border border-border" shouldFilter value={specialtyActive} onValueChange={setSpecialtyActive}>
          <CommandInput placeholder="Search specialties…" value={specialtyQuery} onValueChange={setSpecialtyQuery} />
          <CommandList className="max-h-56" data-lenis-prevent>
            <CommandEmpty>No matches.</CommandEmpty>
            <CommandGroup>
              {SPECIALTY_PARENTS.filter((p) => (facets ? facets.specialty[p.slug] > 0 || filters.specialty.includes(p.slug) : true)).map((p) => {
                const checked = filters.specialty.includes(p.slug)
                return (
                  <CommandItem key={p.slug} value={p.label} onSelect={() => toggleInArray('specialty', p.slug)}>
                    <CheckBox checked={checked} />
                    <span className="flex-1 truncate">{p.label}</span>
                    <FacetCount n={facets?.specialty[p.slug]} />
                  </CommandItem>
                )
              })}
            </CommandGroup>
          </CommandList>
        </Command>
      </Section>

      <Separator />

      {/* ---------------------------------------------------- Location */}
      <Section title="Location">
        <ToggleGroup
          type="single"
          variant="outline"
          className="w-full flex-wrap"
          aria-label="Location"
          value={filters.scope ?? 'all'}
          onValueChange={(v) => {
            // A radio group: clicking the selected segment keeps it. Changing scope drops the
            // sub-selection that no longer applies (regions are UK-only, countries international-only).
            if (!v) return
            const scope = v === 'all' ? null : (v as ScopeFilter)
            onChange({ scope, region: scope === 'uk' ? filters.region : [], countryName: scope === 'international' ? filters.countryName : [] })
          }}
        >
          {SCOPE_OPTIONS.map((o) => (
            <ToggleGroupItem key={o.value} value={o.value} className={cn(CHIP_TYPE, 'h-11 flex-1 px-2 lg:h-9')}>
              {o.label}
              {o.value !== 'all' && <FacetCount n={facets?.scope[o.value]} />}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>

        {filters.scope === 'uk' && ukRegions.length > 0 && (
          <div data-lenis-prevent className="mt-2 max-h-48 space-y-0.5 overflow-y-auto rounded-md border border-border p-1" role="group" aria-label="UK regions">
            {ukRegions.map(([region, count]) => (
              <CheckRow key={region} label={region} count={count} checked={filters.region.includes(region)} onToggle={() => toggleInArray('region', region)} />
            ))}
          </div>
        )}

        {filters.scope === 'international' && countries.length > 0 && (
          <div data-lenis-prevent className="mt-2 max-h-48 space-y-0.5 overflow-y-auto rounded-md border border-border p-1" role="group" aria-label="Countries">
            {countries.map(([country, count]) => (
              <CheckRow key={country} label={country} count={count} checked={filters.countryName.includes(country)} onToggle={() => toggleInArray('countryName', country)} />
            ))}
          </div>
        )}
      </Section>

      <Separator />

      {/* ------------------------------------------------------- Price */}
      <Section title="Price">
        <ToggleGroup
          type="single"
          variant="outline"
          className="w-full flex-wrap"
          aria-label="Price band"
          value={filters.price}
          onValueChange={(v) => v && onChange({ price: v as PriceFilter })}
        >
          {PRICE_OPTIONS.map((o) => (
            <ToggleGroupItem key={o.value} value={o.value} className={cn(CHIP_TYPE, 'h-11 lg:h-9')}>
              {o.label}
              {o.value !== 'any' && <FacetCount n={facets?.band[o.value]} />}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
        <p className="mt-1.5 text-[0.75rem] text-fg-subtle">Bands use the cheapest fee converted to pounds at recent exchange rates.</p>
        {typeof facets?.band.unknown === 'number' && facets.band.unknown > 0 && (
          <p className="mt-1.5 text-[0.75rem] text-fg-subtle">{facets.band.unknown} without a published price</p>
        )}
      </Section>

      <Separator />

      {/* ----------------------------------------------------- Society */}
      <Section title="Society">
        <Command className="rounded-md border border-border" shouldFilter value={societyActive} onValueChange={setSocietyActive}>
          <CommandInput placeholder="Search societies…" value={societyQuery} onValueChange={setSocietyQuery} />
          <CommandList className="max-h-64" data-lenis-prevent>
            <CommandEmpty>No matches.</CommandEmpty>
            {SOCIETY_KIND_ORDER.map((kind) => {
              const list = societyGroups[kind]
              if (!list.length) return null
              return (
                <CommandGroup key={kind} heading={SOCIETY_KIND_LABEL[kind]}>
                  {list.map((s) => {
                    const checked = filters.society.includes(s.short)
                    const count = facets?.society[s.short]
                    if (facets && !count && !checked) return null
                    return (
                      <CommandItem key={s.short} value={s.name} onSelect={() => toggleInArray('society', s.short)}>
                        <CheckBox checked={checked} />
                        <span className="flex-1 truncate">{s.name}</span>
                        <FacetCount n={count} />
                      </CommandItem>
                    )
                  })}
                </CommandGroup>
              )
            })}
          </CommandList>
        </Command>
      </Section>

      <Separator />

      {/* -------------------------------------------- CPD / abstracts */}
      <Section title="Other">
        <div className="space-y-1">
          <SwitchRow label="CPD accredited" checked={filters.cpd} onToggle={() => onChange({ cpd: !filters.cpd })} />
          <SwitchRow label="Abstracts open" checked={filters.abstractsOpen} onToggle={() => onChange({ abstractsOpen: !filters.abstractsOpen })} />
          <SwitchRow
            label={`Non-clinical${typeof facets?.nonClinical === 'number' ? ` (${facets.nonClinical.toLocaleString('en-GB')})` : ''} — leadership, management and society events`}
            checked={filters.nonClinical}
            onToggle={() => onChange({ nonClinical: !filters.nonClinical })}
          />
        </div>
      </Section>
    </div>
  )
}

function parseIso(iso: string | null): Date | undefined {
  if (!iso) return undefined
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}
function toIso(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <h3 className="type-mono-label mb-2 text-fg-subtle">{title}</h3>
      {children}
    </div>
  )
}

function FacetCount({ n }: { n?: number }) {
  if (!n) return null
  return <span className="ml-1 text-fg-subtle">{n}</span>
}

function CheckBox({ checked }: { checked: boolean }) {
  return (
    <span
      className={cn(
        'flex size-4 shrink-0 items-center justify-center rounded-xs border',
        checked ? 'border-brand bg-brand text-fg-onbrand' : 'border-border bg-surface'
      )}
    >
      {checked && <Check className="size-3" strokeWidth={2.5} />}
    </span>
  )
}

function CheckRow({ label, count, checked, onToggle }: { label: string; count?: number; checked: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={checked}
      onClick={onToggle}
      className="flex w-full items-center gap-2.5 min-h-11 rounded-sm px-2 py-1.5 text-left lg:min-h-0 text-[0.8125rem] text-fg transition-[scale,background-color] duration-150 ease-(--ease-out) active:scale-[0.99] hover-fine:hover:bg-surface-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
    >
      <CheckBox checked={checked} />
      <span className="flex-1 truncate">{label}</span>
      {typeof count === 'number' && <span className="type-mono-label text-fg-subtle">{count}</span>}
    </button>
  )
}

function SwitchRow({ label, checked, onToggle }: { label: string; checked: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={onToggle}
      className="flex w-full items-center justify-between min-h-11 rounded-sm px-2 py-2 text-[0.8125rem] lg:min-h-0 text-fg transition-[scale,background-color] duration-150 ease-(--ease-out) active:scale-[0.99] hover-fine:hover:bg-surface-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
    >
      <span className="pr-3 text-left">{label}</span>
      <span
        className={cn(
          'relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors duration-150',
          checked ? 'border-brand bg-brand' : 'border-border bg-surface-muted'
        )}
      >
        <span
          className={cn(
            'inline-block size-3.5 rounded-full shadow-xs transition-transform duration-150',
            checked ? 'translate-x-[18px] bg-fg-onbrand' : 'translate-x-0.5 bg-fg-subtle'
          )}
        />
      </span>
    </button>
  )
}
