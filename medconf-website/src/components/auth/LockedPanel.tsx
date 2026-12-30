// src/components/auth/LockedPanel.tsx
//
// Stands in for the locked sections of an event page. Server-safe. The lock
// icon and the words "Unlock with a free account" carry the meaning, never colour alone. Ink panel (InkGate) since ticket S3.
// It lists what unlocks; it is never handed the locked values themselves.

import { useId } from 'react'
import { Check, Clock, Lock } from 'lucide-react'
import { InkGate } from './InkGate'
import { SignInActions } from './SignInPrompt'

/** What the account itself gives, on every locked panel (owner, 30 Dec 2026). */
export const ACCOUNT_ITEMS = ['Search events on the Atlas map', 'Save events and get reminders', 'Track your events in a calendar', 'Log, track and export your CPD points']
const COMING_SOON = 'MediConnect: connect with colleagues'

const ITEM = 'flex items-start gap-2 text-[0.875rem] text-fg-muted'

export function LockedPanel({
  items,
  next,
  title = 'Unlock with a free account',
  className,
}: {
  /** What a free account unlocks, e.g. "Fees and early-bird prices". */
  items: string[]
  next?: string
  title?: string
  className?: string
}) {
  const titleId = useId()
  return (
    <section aria-labelledby={titleId} className={className}>
      {/* The same ink "locked" look as the landing pages' sign-in gate (InkGate). No bracketed label: the heading
          already says "free account". */}
      <InkGate className="space-y-4">
        <div className="flex items-center gap-2.5">
          <Lock className="size-5 shrink-0 text-brand-text" strokeWidth={1.75} aria-hidden />
          <h2 id={titleId} className="type-poster-sm text-fg-strong">
            {title}
          </h2>
        </div>
        <ItemGroup label="For this event" items={items} />
        <ItemGroup label="With your account" items={ACCOUNT_ITEMS}>
          <li className={`${ITEM} sm:col-span-2`}>
            <Clock className="mt-0.5 size-3.5 shrink-0" strokeWidth={2} aria-hidden />
            <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
              {COMING_SOON}
              <span className="type-mono-label inline-flex whitespace-nowrap rounded-full border border-current px-2 py-0.5 text-brand-text">Coming soon</span>
            </span>
          </li>
        </ItemGroup>
        <SignInActions next={next} />
      </InkGate>
    </section>
  )
}

function ItemGroup({ label, items, children }: { label: string; items: string[]; children?: React.ReactNode }) {
  return (
    <div className="space-y-2.5 pt-2">
      <h3 className="type-mono-label text-fg-muted">{label}</h3>
      <ul className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
        {items.map((item) => (
          <li key={item} className={ITEM}>
            <Check className="mt-0.5 size-3.5 shrink-0 text-brand-text" strokeWidth={2} aria-hidden />
            {item}
          </li>
        ))}
        {children}
      </ul>
    </div>
  )
}
