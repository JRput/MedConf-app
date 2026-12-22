'use client'

// Phone / tablet (< 1024 px): a full-height sheet from the right (~86 % wide, max 360 px).
// Radix Dialog under the hood: focus trap, Esc, overlay tap, focus return to the button.
// Motion (drawer curve, 300 ms in / 200 ms out) lives in ui/sheet.tsx.

import Link from 'next/link'
import { LogOut, Menu } from 'lucide-react'
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import type { Menu as MenuModel } from '@/lib/nav/menu'
import { InitialsAvatar } from './Avatar'
import { MenuGroupsView } from './MenuLinkList'
import { ThemeSheetRow } from './ThemeSwitch'

const ROW =
  'press flex min-h-11 w-full items-center gap-3 rounded-md px-2.5 text-[0.9375rem] text-fg hover-fine:hover:bg-surface-hover focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none'

export interface MobileMenuProps {
  menu: MenuModel
  signedIn: boolean
  /** False while the session lookup is in flight: no account rows yet. */
  ready: boolean
  initials: string
  displayName: string
  role: string | null
  pendingCount: number | null
  onSignOut: () => void
}

export function MobileMenu({ menu, signedIn, ready, initials, displayName, role, pendingCount, onSignOut }: MobileMenuProps) {
  return (
    <Sheet>
      <SheetTrigger asChild>
        <button
          type="button"
          aria-label="Open menu"
          className="press inline-flex size-11 shrink-0 items-center justify-center rounded-md text-fg-muted hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <Menu className="size-[22px]" strokeWidth={1.75} aria-hidden />
        </button>
      </SheetTrigger>

      <SheetContent side="right" showCloseButton={false} className="w-[86%] max-w-[360px] gap-0 overflow-y-auto border-border bg-surface p-2 sm:max-w-[360px]">
        <SheetHeader className="p-0">
          <SheetTitle className="sr-only">Main menu</SheetTitle>
          <SheetDescription className="sr-only">Site navigation, theme and account</SheetDescription>
        </SheetHeader>

        <div className="flex items-center gap-2.5 border-b border-border-subtle px-2.5 pt-2 pb-3">
          {signedIn ? (
            <>
              <InitialsAvatar initials={initials} className="size-9 text-[0.8125rem]" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-[0.9375rem] font-semibold text-fg-strong">{displayName}</p>
                {role && <p className="truncate type-caption text-fg-subtle">{role}</p>}
              </div>
            </>
          ) : (
            <p className="min-w-0 flex-1 text-[0.9375rem] font-semibold text-fg-strong">Menu</p>
          )}
          <ThemeSheetRow />
        </div>

        <nav aria-label="Main menu" className="flex-1">
          <MenuGroupsView
            groups={menu.groups}
            pendingCount={pendingCount}
            renderLink={(l, content) => (
              <SheetClose asChild>
                <Link href={l.href} className={ROW}>
                  {content}
                </Link>
              </SheetClose>
            )}
          />
        </nav>

        <div className="mt-2 flex flex-col gap-1 border-t border-border-subtle pt-2">
          {signedIn ? (
            <>
              {menu.footer.map((l) => (
                <SheetClose asChild key={l.href}>
                  <Link href={l.href} className={ROW}>
                    {l.label}
                  </Link>
                </SheetClose>
              ))}
              <SheetClose asChild>
                <button type="button" onClick={onSignOut} className={`${ROW} text-danger-text`}>
                  <LogOut className="size-4" aria-hidden />
                  Sign out
                </button>
              </SheetClose>
            </>
          ) : ready ? (
            <>
              <SheetClose asChild>
                <Link href="/auth/login" className={ROW}>
                  Sign in
                </Link>
              </SheetClose>
              <SheetClose asChild>
                <Link
                  href="/auth/signup"
                  className="press flex min-h-11 items-center justify-center rounded-md bg-brand px-3 text-center text-[0.9375rem] font-medium text-fg-onbrand focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                >
                  Create a free account
                </Link>
              </SheetClose>
            </>
          ) : null}
        </div>
      </SheetContent>
    </Sheet>
  )
}
