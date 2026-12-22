'use client'

// Desktop (>= 1024 px) signed-in menu: one round button -> grouped pop-out.
// Radix DropdownMenu gives focus-first-item on keyboard open, Esc, focus return to the
// trigger and arrow-key movement. Motion lives in ui/dropdown-menu.tsx (grows from the
// trigger, 180 ms in / 120 ms out); a keyboard open sets data-instant so it does not animate.

import Link from 'next/link'
import { useId, useState } from 'react'
import { LogOut, Menu } from 'lucide-react'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import type { Menu as MenuModel } from '@/lib/nav/menu'
import { InitialsAvatar } from './Avatar'
import { linkContent } from './MenuLinkList'
import { ThemeMenuItem } from './ThemeSwitch'

const ITEM = 'press min-h-11 gap-2.5 rounded-md px-2.5 text-[0.875rem] text-fg focus:bg-surface-muted focus:text-fg'

export interface AccountMenuProps {
  menu: MenuModel
  initials: string
  displayName: string
  role: string | null
  pendingCount: number | null
  onSignOut: () => void
}

export function AccountMenu({ menu, initials, displayName, role, pendingCount, onSignOut }: AccountMenuProps) {
  // True while the menu was opened with the keyboard (Enter / Space / ArrowDown on the
  // trigger). Pointer opens reset it. Read as `data-instant` by the content classes.
  const whoId = useId()
  const [instant, setInstant] = useState(false)

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          aria-label="Open menu"
          onPointerDown={() => setInstant(false)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown') setInstant(true)
          }}
          className="press inline-flex h-11 shrink-0 items-center gap-2 rounded-full border border-border bg-surface py-0 pr-2.5 pl-1 text-fg-muted hover-fine:hover:border-border-strong hover-fine:hover:text-fg focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg focus-visible:outline-none data-[state=open]:border-brand-border"
        >
          <InitialsAvatar initials={initials} />
          <Menu className="size-[18px]" strokeWidth={1.75} aria-hidden />
        </button>
      </DropdownMenuTrigger>

      <DropdownMenuContent
        align="end"
        sideOffset={8}
        collisionPadding={8}
        data-instant={instant}
        aria-label="Main menu"
        aria-describedby={whoId}
        className="w-[300px] rounded-xl border-border bg-surface p-1.5"
      >
        {/* Who is signed in. Linked to the menu (aria-describedby above), so a screen reader announces the name and grade when the menu opens. */}
        <DropdownMenuLabel id={whoId} className="flex items-center gap-2.5 border-b border-border-subtle px-2.5 pt-2 pb-3 font-normal">
          <InitialsAvatar initials={initials} className="size-9 text-[0.8125rem]" />
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[0.875rem] font-semibold text-fg-strong">{displayName}</span>
            {role && <span className="block truncate type-caption text-fg-subtle">{role}</span>}
          </span>
        </DropdownMenuLabel>

        {menu.groups.map((g) => (
          <DropdownMenuGroup key={g.id} aria-labelledby={`account-menu-${g.id}`}>
            <DropdownMenuLabel id={`account-menu-${g.id}`} className="type-mono-label px-2.5 pt-3 pb-1.5 font-medium text-fg-subtle">{g.label}</DropdownMenuLabel>
            {g.links.map((l) => (
              <DropdownMenuItem key={l.href} asChild className={ITEM}>
                <Link href={l.href}>{linkContent(l, pendingCount)}</Link>
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
        ))}

        <DropdownMenuSeparator className="mx-0 bg-border-subtle" />
        <div className="flex gap-1">
          {menu.footer.map((l) => (
            <DropdownMenuItem key={l.href} asChild className={`${ITEM} flex-1`}>
              <Link href={l.href}>{linkContent(l, null)}</Link>
            </DropdownMenuItem>
          ))}
          <ThemeMenuItem />
          <DropdownMenuItem
            onSelect={() => onSignOut()}
            className={`${ITEM} flex-1 text-danger-text focus:bg-danger-subtle focus:text-danger-text`}
          >
            <LogOut className="size-4" aria-hidden />
            Sign out
          </DropdownMenuItem>
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
