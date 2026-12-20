import * as React from 'react'
import { cn } from '@/lib/utils'

/**
 * Line-art illustrations in the house style: 1.5px round strokes in --fg-subtle with ONE clay
 * accent stroke. Decorative (aria-hidden); the caption/title carry the meaning.
 */
const ART = {
  calendar: (
    <>
      <rect x="14" y="22" width="92" height="76" rx="9" />
      <path d="M14 44h92M38 12v18M82 12v18" />
      <path d="M32 62h12M54 62h12M76 62h12M32 80h12M54 80h12" />
      <circle className="acc" cx="82" cy="80" r="7" />
    </>
  ),
  bookmark: (
    <>
      <path d="M34 14h52a6 6 0 0 1 6 6v86l-32-22-32 22V20a6 6 0 0 1 6-6z" />
      <path d="M46 40h28M46 54h18" />
      <path className="acc" d="M82 8l4 8 8 4-8 4-4 8-4-8-8-4 8-4z" />
    </>
  ),
  list: (
    <>
      <rect x="18" y="16" width="84" height="88" rx="9" />
      <path d="M34 40h52M34 60h52M34 80h30" />
      <path className="acc" d="M28 40h.01M28 60h.01M28 80h.01" strokeWidth="4" />
    </>
  ),
  search: (
    <>
      <circle cx="52" cy="52" r="30" />
      <path d="M36 44c4-8 12-12 20-10" />
      <path className="acc" d="M75 75l26 26" strokeWidth="3" />
    </>
  ),
} satisfies Record<string, React.ReactNode>

export type EmptyStateArt = keyof typeof ART

/**
 * Empty state: a small line drawing, a mono caption ("00 / Nothing saved yet"), a title, one
 * sentence and up to two actions. Server-safe (no client JS): pass links/buttons as nodes, e.g.
 * `action={<Button asChild><Link href="/conferences">Browse the directory</Link></Button>}`.
 */
export function EmptyState({
  art = 'list',
  illustration,
  caption,
  title,
  description,
  action,
  secondaryAction,
  className,
}: {
  /** One of the built-in drawings. */
  art?: EmptyStateArt
  /** Replaces the built-in drawing (render your own SVG, 120px wide). */
  illustration?: React.ReactNode
  /** Mono label, e.g. "00 / Nothing saved yet". */
  caption?: string
  title: string
  description?: React.ReactNode
  action?: React.ReactNode
  secondaryAction?: React.ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        'grid items-center gap-5 rounded-xl border border-dashed border-border-strong bg-surface p-6 sm:grid-cols-[7.5rem_minmax(0,1fr)] sm:gap-6',
        className
      )}
    >
      <div aria-hidden className="mx-auto w-24 text-fg-subtle sm:w-full">
        {illustration ?? (
          <svg
            viewBox="0 0 120 120"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="h-auto w-full [&_.acc]:stroke-clay"
          >
            {ART[art]}
          </svg>
        )}
      </div>
      <div className="text-center sm:text-left">
        {caption && <p className="type-mono-label text-fg-subtle">{caption}</p>}
        <h3 className="type-h3 mt-1.5 text-fg-strong">{title}</h3>
        {description && <p className="mt-1 text-[0.875rem] leading-relaxed text-fg-muted">{description}</p>}
        {(action || secondaryAction) && (
          <div className="mt-4 flex flex-wrap items-center justify-center gap-2 sm:justify-start">
            {action}
            {secondaryAction}
          </div>
        )}
      </div>
    </div>
  )
}
