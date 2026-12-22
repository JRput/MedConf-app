import { cn } from '@/lib/utils'

/** Round initials chip used by the menu button and the menu header rows. */
export function InitialsAvatar({ initials, className }: { initials: string; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn('grid size-[30px] shrink-0 place-items-center rounded-full bg-brand-subtle font-sans text-xs font-semibold text-brand-text', className)}
    >
      {initials}
    </span>
  )
}
