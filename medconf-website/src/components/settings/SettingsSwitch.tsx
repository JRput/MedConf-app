'use client'

import { cn } from '@/lib/utils'

/**
 * The one on/off switch used on Settings. State and behaviour are exactly what the three toggle lists had
 * before (role="switch", aria-checked, aria-labelledby, disabled); only the motion is shared here: the thumb
 * glides 160 ms on --ease-out (transform only) and the track colour fades. Reduced motion: the thumb jumps,
 * the colour fade stays (globals.css limits transitions to colour/opacity).
 */
export function SettingsSwitch({
  checked,
  disabled,
  onChange,
  labelledBy,
}: {
  checked: boolean
  disabled?: boolean
  onChange: (next: boolean) => void
  labelledBy: string
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-labelledby={labelledBy}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        'relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border border-border',
        'transition-[background-color,border-color] duration-[160ms] ease-[var(--ease-out)]',
        'outline-none focus-visible:ring-2 focus-visible:ring-ring/35 disabled:cursor-not-allowed disabled:opacity-50',
        // 44px tap area without changing the visual size
        "after:absolute after:top-1/2 after:left-1/2 after:h-11 after:w-full after:min-w-11 after:-translate-x-1/2 after:-translate-y-1/2 after:content-['']",
        checked ? 'bg-brand' : 'bg-surface-muted'
      )}
    >
      <span
        aria-hidden
        className={cn(
          // Thumb tokens: on the brand track the on-brand colour, on the muted track the subtle text colour, so the
          // thumb stays visible in Linen and dark (both >= 3:1 against their track).
          'inline-block size-4 rounded-full shadow-xs',
          'transition-transform duration-[160ms] ease-[var(--ease-out)] motion-reduce:transition-none',
          checked ? 'translate-x-6 bg-fg-onbrand' : 'translate-x-1 bg-fg-subtle'
        )}
      />
    </button>
  )
}
