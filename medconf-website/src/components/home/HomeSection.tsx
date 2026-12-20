// src/components/home/HomeSection.tsx
//
// One homepage band. Every section uses this so the rhythm is identical: a thin rule, a big heading with a mono
// suffix (BigHeading) on the left, an optional "see all" link on the right, then the content (a max-w-5xl column).
// The "see all" link always points at a members-only page, so it is a GatedLink. The rule is the ONLY divider on
// the page between cream sections; the ink band (InkBand) is the one deliberate change of background.

import { ArrowRight } from 'lucide-react'
import { GatedLink } from '@/components/auth/GatedLink'
import { BigHeading } from '@/components/home/BigHeading'

export function HomeSection({
  title,
  note,
  link,
  bare = false,
  children,
}: {
  title: string
  /** Honest, countable context for the heading, shown as the mono suffix, e.g. "30 specialties". */
  note?: string
  link?: { href: string; label: string }
  /** No top rule: the section follows a full-bleed band or strip that already marks the change. */
  bare?: boolean
  children: React.ReactNode
}) {
  return (
    <section className={bare ? 'py-16 sm:py-20' : 'border-t border-border py-16 sm:py-20'}>
      <div className="max-w-5xl">
        <div className="mb-7 flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
          <BigHeading title={title} suffix={note} />
          {link && (
            <GatedLink
              href={link.href}
              className="group inline-flex min-h-11 items-center gap-1.5 rounded-sm text-[0.8125rem] font-medium text-brand-text focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none focus-visible:underline hover-fine:hover:underline"
            >
              {link.label}
              <ArrowRight className="size-3.5 transition-transform duration-200 ease-[var(--ease-out)] hover-fine:group-hover:translate-x-1" aria-hidden />
            </GatedLink>
          )}
        </div>
        {children}
      </div>
    </section>
  )
}
