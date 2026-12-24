'use client'

// The Atlas's own compact top bar (the site header is not shown on this full-screen page): logo + "Atlas" chip, back
// to the directory (with the same filters), Specialty (canonical parents, counts under the other filters), Country
// (multi-select with search, largest first; picking frames the map), Abstracts open, More filters (the directory's
// own filter panel) and "Search a city or event". Filters apply instantly and the camera stays where it is.
// Phones (as the approved mockup): row 1 back · logo · search · More filters; row 2 Specialty · Country · Abstracts.
// "List" (ATLAS-P2-T2, the partner of the directory's "Map" button) sits after the search from 640 px up and opens the
// directory list with the same filters (no month, city, event or camera); on phones the back arrow is that link.

import * as React from 'react'
import Link from 'next/link'
import { ArrowLeft, Check, ChevronDown, List, SlidersHorizontal } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { cn } from '@/lib/utils'
import { SPECIALTY_PARENTS } from '@/lib/taxonomy/specialties'
import type { DirectoryFilters } from '@/lib/directory-query'
import type { AtlasFacets } from '@/lib/atlas/filters'
import { COUNT, FILTER_INPUT, Option, useListNav } from '@/components/atlas/listbox'

const control =
  'press inline-flex h-9 items-center gap-2 rounded-[10px] border border-border bg-surface px-3 text-sm text-fg whitespace-nowrap ' +
  'transition-[background-color,border-color,color] duration-150 ease-out pointer-coarse:h-11 hover-fine:hover:bg-surface-hover ' +
  'outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-surface ' +
  'aria-expanded:bg-brand-subtle aria-expanded:border-border-strong'
const isSet = 'border-brand text-brand-text'
const MENU = 'w-[300px] max-w-[calc(100vw-16px)] rounded-xl p-1.5 shadow-[var(--atlas-shadow-lg)]'

const fmt = (n: number) => n.toLocaleString('en-GB')
const SPECIALTY_LABEL = new Map(SPECIALTY_PARENTS.map((p) => [p.slug, p.label]))

export function AtlasTopBar({
  filters,
  facets,
  directoryHref,
  search,
  onPatch,
  onCountriesChanged,
  onOpenDrawer,
  drawerCount,
}: {
  filters: DirectoryFilters
  facets: AtlasFacets | null
  directoryHref: string
  search: React.ReactNode
  onPatch: (patch: Partial<DirectoryFilters>) => void
  /** a country was added/removed in the menu: frame the map on the chosen countries */
  onCountriesChanged: (countries: string[]) => void
  onOpenDrawer: () => void
  drawerCount: number
}) {
  const specialtyText =
    filters.specialty.length === 0 ? 'All' : filters.specialty.length === 1 ? (SPECIALTY_LABEL.get(filters.specialty[0]) ?? filters.specialty[0]) : `${filters.specialty.length} specialties`
  const countryText = filters.countryName.length === 0 ? 'All' : filters.countryName.length === 1 ? filters.countryName[0] : `${filters.countryName.length} countries`

  return (
    <header className="absolute inset-x-2 top-2 z-20 flex flex-wrap items-center gap-1.5 rounded-[14px] border border-border bg-surface p-1.5 shadow-[var(--atlas-shadow)] sm:inset-x-3 sm:top-3 sm:flex-nowrap sm:gap-2 sm:py-[7px] sm:pr-2 sm:pl-3.5">
      <Link
        href="/"
        aria-label="MediCon home"
        className="order-1 flex shrink-0 items-center rounded-md px-1 outline-none focus-visible:ring-2 focus-visible:ring-ring [&_.logo-word]:max-lg:hidden"
      >
        <Logo size="sm" />
      </Link>
      <span className="order-1 hidden rounded-full border border-border px-2 py-1 font-mono text-[11px] tracking-[0.06em] text-fg-muted uppercase xl:inline">
        Atlas
      </span>
      <span aria-hidden className="order-1 mx-1 hidden h-[26px] w-px shrink-0 bg-border sm:block" />
      <Link
        href={directoryHref}
        className={cn(
          'order-0 flex h-9 shrink-0 items-center gap-2 rounded-[10px] px-2 text-sm font-medium text-fg-muted outline-none sm:order-1 sm:px-3',
          'press transition-colors duration-150 hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg pointer-coarse:h-11',
          'focus-visible:ring-2 focus-visible:ring-ring'
        )}
      >
        <ArrowLeft className="size-4" aria-hidden />
        <span className="max-sm:sr-only">Directory</span>
      </Link>

      <span aria-hidden className="order-4 hidden h-0 basis-full max-sm:block" />
      <div role="group" aria-label="Filters" className="order-1 flex items-center gap-1.5 max-sm:contents">
        <SpecialtyMenu filters={filters} facets={facets} onPatch={onPatch} text={specialtyText} />
        <CountryMenu filters={filters} facets={facets} onPatch={onPatch} onCountriesChanged={onCountriesChanged} text={countryText} />
        <button
          type="button"
          role="switch"
          aria-checked={filters.abstractsOpen}
          onClick={() => onPatch({ abstractsOpen: !filters.abstractsOpen })}
          className={cn(control, 'max-sm:order-5 max-sm:px-2.5', filters.abstractsOpen && 'text-brand-text max-sm:border-brand max-sm:bg-brand-subtle')}
        >
          <span aria-hidden className={cn('relative h-[18px] w-[30px] shrink-0 rounded-full transition-colors duration-150 max-md:hidden', filters.abstractsOpen ? 'bg-brand' : 'bg-border-strong')}>
            <span
              className={cn(
                'absolute top-0.5 left-0.5 size-3.5 rounded-full bg-surface shadow-[0_1px_2px_rgb(0_0_0/0.25)] transition-transform duration-150 ease-(--ease-out)',
                filters.abstractsOpen && 'translate-x-3'
              )}
            />
          </span>
          <span className="whitespace-nowrap">Abstracts open</span>
        </button>
        <button
          type="button"
          aria-haspopup="dialog"
          onClick={onOpenDrawer}
          aria-label={drawerCount ? `More filters, ${drawerCount} on` : 'More filters'}
          className={cn(control, 'relative max-sm:order-3 max-sm:size-11 max-sm:justify-center max-sm:px-0')}
        >
          <SlidersHorizontal className="size-4" aria-hidden />
          <span className="max-lg:hidden">More filters</span>
          {drawerCount > 0 && (
            <span aria-hidden className="grid h-[18px] min-w-[18px] place-items-center rounded-full bg-brand px-1 font-mono text-[10px] font-semibold text-fg-onbrand max-sm:absolute max-sm:-top-1 max-sm:-right-1">
              {drawerCount}
            </span>
          )}
        </button>
      </div>

      <div className="order-2 min-w-0 flex-1 sm:ml-auto sm:max-w-[330px] sm:flex-[0_1_330px]">{search}</div>
      <Link href={directoryHref} className={cn(control, 'order-3 shrink-0 max-sm:hidden')}>
        <List className="size-4" aria-hidden />
        List
      </Link>
    </header>
  )
}

/* ------------------------------------------------------------------ Specialty (single choice, like the mockup) */

function SpecialtyMenu({ filters, facets, onPatch, text }: { filters: DirectoryFilters; facets: AtlasFacets | null; onPatch: (p: Partial<DirectoryFilters>) => void; text: string }) {
  const [open, setOpen] = React.useState(false)
  const [q, setQ] = React.useState('')
  const counts = facets?.specialty ?? {}
  const query = q.trim().toLowerCase()
  const all = [...SPECIALTY_PARENTS].sort((a, b) => (counts[b.slug] ?? 0) - (counts[a.slug] ?? 0) || a.order - b.order)
  const shown = all.filter((p) => (!query || p.label.toLowerCase().includes(query)) && ((counts[p.slug] ?? 0) > 0 || filters.specialty.includes(p.slug)))
  const hidden = all.filter((p) => !(counts[p.slug] > 0) && !filters.specialty.includes(p.slug)).length
  const options: { slug: string | null; label: string; n: number }[] = [
    ...(query ? [] : [{ slug: null, label: 'All specialties', n: facets?.specialtyAll ?? 0 }]),
    ...shown.map((p) => ({ slug: p.slug, label: p.label, n: counts[p.slug] ?? 0 })),
  ]
  const pick = (i: number) => {
    const o = options[i]
    if (!o) return
    onPatch({ specialty: o.slug ? [o.slug] : [] })
    setOpen(false)
  }
  const nav = useListNav('atlas-spec', options.length, pick, `${open}|${query}`)
  const set = filters.specialty.length > 0

  return (
    <Popover open={open} onOpenChange={(o) => { setOpen(o); if (o) setQ('') }}>
      <PopoverTrigger asChild>
        <button type="button" aria-haspopup="listbox" className={cn(control, set && isSet, 'max-sm:order-5 max-sm:min-w-0 max-sm:flex-1 max-sm:justify-between')}>
          <span className={cn(set && 'max-sm:hidden')}>Specialty</span>
          <b className={cn('max-w-[170px] truncate font-semibold', !set && 'max-sm:hidden')}>{text}</b>
          <ChevronDown className="size-4 text-fg-muted" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" sideOffset={8} className={MENU} onOpenAutoFocus={(e) => e.preventDefault()}>
        <input
          autoFocus
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={nav.onKeyDown}
          placeholder="Filter specialties"
          aria-label="Filter specialties"
          role="combobox"
          aria-expanded="true"
          aria-controls="atlas-spec-list"
          aria-activedescendant={options.length ? `atlas-spec-${nav.active}` : undefined}
          autoComplete="off"
          className={FILTER_INPUT}
        />
        <ul id="atlas-spec-list" role="listbox" aria-label="Specialties" data-lenis-prevent className="scroll-quiet mt-1.5 max-h-[360px] overflow-y-auto overscroll-contain">
          {options.map((o, i) => {
            const current = o.slug ? filters.specialty.includes(o.slug) : !set
            return (
              <Option key={o.slug ?? 'all'} id={`atlas-spec-${i}`} index={i} active={nav.active === i} selected={current} onPick={() => pick(i)} onHover={() => nav.setActive(i)} className={cn(current && 'font-semibold text-brand-text')}>
                <span className="truncate">{o.label}</span>
                <span className={COUNT}>{fmt(o.n)}</span>
              </Option>
            )
          })}
          {!options.length && <li className="px-2.5 py-2 text-sm text-fg-muted">No specialty matches “{q.trim()}”.</li>}
        </ul>
        <p className="mt-1.5 border-t border-border px-2.5 pt-2 pb-1 text-[0.75rem] text-fg-muted">
          {hidden ? `${fmt(hidden)} ${hidden === 1 ? 'specialty' : 'specialties'} with no events under the other filters are hidden.` : 'Counts respect your other filters.'}
        </p>
      </PopoverContent>
    </Popover>
  )
}

/* ------------------------------------------------------------------ Country (multi-select) */

function CountryMenu({
  filters,
  facets,
  onPatch,
  onCountriesChanged,
  text,
}: {
  filters: DirectoryFilters
  facets: AtlasFacets | null
  onPatch: (p: Partial<DirectoryFilters>) => void
  onCountriesChanged: (countries: string[]) => void
  text: string
}) {
  const [open, setOpen] = React.useState(false)
  const [q, setQ] = React.useState('')
  const counts = new Map(facets?.countries ?? [])
  const query = q.trim().toLowerCase()
  const selected = new Set(filters.countryName)
  const all = [...new Set([...counts.keys(), ...filters.countryName])].sort((a, b) => (counts.get(b) ?? 0) - (counts.get(a) ?? 0) || a.localeCompare(b))
  const shown = all.filter((c) => (!query || c.toLowerCase().includes(query)) && ((counts.get(c) ?? 0) > 0 || selected.has(c)))
  const toggle = (c: string) => {
    const next = selected.has(c) ? filters.countryName.filter((x) => x !== c) : [...filters.countryName, c]
    onPatch({ countryName: next })
    onCountriesChanged(next)
  }
  const nav = useListNav('atlas-ctry', shown.length, (i) => shown[i] && toggle(shown[i]), `${open}|${query}`)
  const set = selected.size > 0

  return (
    <Popover open={open} onOpenChange={(o) => { setOpen(o); if (o) setQ('') }}>
      <PopoverTrigger asChild>
        <button type="button" aria-haspopup="listbox" className={cn(control, set && isSet, 'max-sm:order-5 max-sm:min-w-0 max-sm:flex-1 max-sm:justify-between')}>
          <span className={cn(set && 'max-sm:hidden')}>Country</span>
          <b className={cn('max-w-[170px] truncate font-semibold', !set && 'max-sm:hidden')}>{text}</b>
          <ChevronDown className="size-4 text-fg-muted" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" sideOffset={8} className={MENU} onOpenAutoFocus={(e) => e.preventDefault()}>
        <input
          autoFocus
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={nav.onKeyDown}
          placeholder="Search countries"
          aria-label="Search countries"
          role="combobox"
          aria-expanded="true"
          aria-controls="atlas-ctry-list"
          aria-activedescendant={shown.length ? `atlas-ctry-${nav.active}` : undefined}
          autoComplete="off"
          className={FILTER_INPUT}
        />
        <ul id="atlas-ctry-list" role="listbox" aria-multiselectable="true" aria-label="Countries" data-lenis-prevent className="scroll-quiet mt-1.5 max-h-[360px] overflow-y-auto overscroll-contain">
          {shown.map((c, i) => (
            <Option key={c} id={`atlas-ctry-${i}`} index={i} active={nav.active === i} selected={selected.has(c)} onPick={() => toggle(c)} onHover={() => nav.setActive(i)}>
              <span className="flex min-w-0 items-center gap-2.5">
                <span
                  aria-hidden
                  className={cn(
                    'grid size-4 shrink-0 place-items-center rounded-[4px] border-[1.5px] transition-colors duration-150',
                    selected.has(c) ? 'border-brand bg-brand text-fg-onbrand' : 'border-border-strong'
                  )}
                >
                  {selected.has(c) && <Check className="size-3" strokeWidth={3} />}
                </span>
                <span className="truncate">{c}</span>
              </span>
              <span className={COUNT}>{fmt(counts.get(c) ?? 0)}</span>
            </Option>
          ))}
          {!shown.length && <li className="px-2.5 py-2 text-sm text-fg-muted">No country matches “{q.trim()}”.</li>}
        </ul>
        <div className="mt-1.5 flex items-center gap-1.5 border-t border-border pt-2 pl-2.5 text-[0.75rem] text-fg-muted">
          <span className="mr-auto">{set ? `${selected.size} selected` : 'Counts respect your other filters'}</span>
          {set && (
            <button
              type="button"
              onClick={() => {
                onPatch({ countryName: [] })
                onCountriesChanged([])
              }}
              className="press h-11 rounded-md px-3 text-sm font-medium text-fg hover-fine:hover:bg-surface-hover pointer-fine:h-8"
            >
              Clear
            </button>
          )}
          <button type="button" onClick={() => setOpen(false)} className="press h-11 rounded-md bg-brand px-3 text-sm font-semibold text-fg-onbrand hover-fine:hover:bg-brand-hover pointer-fine:h-8">
            Done
          </button>
        </div>
      </PopoverContent>
    </Popover>
  )
}
