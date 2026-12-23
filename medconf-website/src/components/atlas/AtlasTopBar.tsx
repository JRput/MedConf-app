'use client'

// The Atlas's own compact top bar (the site header is hidden on this full-screen page): logo + "Atlas" chip,
// back to the directory, the filter buttons and the search field. In B1 the filters and search are visible
// placeholders (disabled); ATLAS-B2 wires them up in place.

import Link from 'next/link'
import { ArrowLeft, ChevronDown, Search, SlidersHorizontal } from 'lucide-react'
import { Logo } from '@/components/brand/Logo'
import { cn } from '@/lib/utils'

const control =
  'press inline-flex h-9 items-center gap-2 rounded-[10px] border border-border bg-surface px-3 text-sm text-fg whitespace-nowrap ' +
  'transition-[background-color,border-color] duration-150 ease-out pointer-coarse:h-11 ' +
  'outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-surface ' +
  'disabled:cursor-default disabled:opacity-60'

export function AtlasTopBar({ filtersReady = false }: { filtersReady?: boolean }) {
  return (
    <header className="absolute inset-x-2 top-2 z-20 flex flex-wrap items-center gap-1.5 rounded-[14px] border border-border bg-surface p-1.5 shadow-[0_1px_2px_rgb(18_17_16/0.06),0_6px_20px_rgb(18_17_16/0.08)] sm:inset-x-3 sm:top-3 sm:flex-nowrap sm:gap-2 sm:py-[7px] sm:pr-2 sm:pl-3.5">
      <Link
        href="/"
        aria-label="MediCon home"
        className="order-1 flex shrink-0 items-center rounded-md px-1 outline-none focus-visible:ring-2 focus-visible:ring-ring [&_.logo-word]:max-lg:hidden"
      >
        <Logo size="sm" />
      </Link>
      <span className="order-1 hidden rounded-full border border-border px-2 py-1 font-mono text-[11px] tracking-[0.06em] text-fg-muted uppercase lg:inline">
        Atlas
      </span>
      <span aria-hidden className="order-1 mx-1 hidden h-[26px] w-px shrink-0 bg-border sm:block" />
      <Link
        href="/conferences"
        className={cn(
          'order-0 flex h-9 shrink-0 items-center gap-2 rounded-[10px] px-2 text-sm font-medium text-fg-muted outline-none sm:order-1 sm:px-3',
          'press transition-colors duration-150 hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg pointer-coarse:h-11',
          'focus-visible:ring-2 focus-visible:ring-ring'
        )}
      >
        <ArrowLeft className="size-4" aria-hidden />
        <span className="max-sm:sr-only">Directory</span>
      </Link>

      {/* Filters: placeholders until ATLAS-B2. */}
      {/* Phones (as the approved mockup): row 1 back · logo · search · More filters; row 2 the three quick filters. */}
      <span aria-hidden className="order-4 hidden h-0 basis-full max-sm:block" />
      <div role="group" aria-label="Filters" className="order-1 flex items-center gap-1.5 max-sm:contents">
        <button type="button" disabled={!filtersReady} className={cn(control, 'max-sm:order-5 max-sm:min-w-0 max-sm:flex-1 max-sm:justify-between')}>
          <span>Specialty</span> <b className="font-semibold max-sm:hidden">All</b>
          <ChevronDown className="size-4 text-fg-muted" aria-hidden />
        </button>
        <button type="button" disabled={!filtersReady} className={cn(control, 'max-sm:order-5 max-sm:min-w-0 max-sm:flex-1 max-sm:justify-between')}>
          <span>Country</span> <b className="font-semibold max-sm:hidden">All</b>
          <ChevronDown className="size-4 text-fg-muted" aria-hidden />
        </button>
        <button type="button" role="switch" aria-checked="false" disabled={!filtersReady} className={cn(control, 'max-sm:order-5 max-sm:px-2.5')}>
          <span aria-hidden className="relative h-[18px] w-[30px] shrink-0 rounded-full bg-border-strong max-md:hidden">
            <span className="absolute top-0.5 left-0.5 size-3.5 rounded-full bg-surface shadow-[0_1px_2px_rgb(0_0_0/0.25)]" />
          </span>
          <span className="whitespace-nowrap">Abstracts open</span>
        </button>
        <button type="button" disabled={!filtersReady} aria-label="More filters" className={cn(control, 'max-sm:order-3 max-sm:size-11 max-sm:justify-center max-sm:px-0')}>
          <SlidersHorizontal className="size-4" aria-hidden />
          <span className="max-lg:hidden">More filters</span>
        </button>
      </div>

      <div className="order-2 min-w-0 flex-1 sm:ml-auto sm:max-w-[330px] sm:flex-[0_1_330px]">
        <label className="flex h-9 items-center gap-2 rounded-[10px] border border-border bg-bg pr-1.5 pl-[11px] text-sm pointer-coarse:h-11">
          <Search className="size-4 shrink-0 text-fg-muted" aria-hidden />
          <span className="sr-only">Search a city or event</span>
          <input
            type="search"
            disabled={!filtersReady}
            placeholder="Search a city or event"
            autoComplete="off"
            className="h-full min-w-0 flex-1 bg-transparent outline-none placeholder:text-fg-muted disabled:cursor-default"
          />
        </label>
      </div>
    </header>
  )
}
