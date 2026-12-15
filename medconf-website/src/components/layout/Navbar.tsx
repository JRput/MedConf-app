// src/components/layout/Navbar.tsx
'use client'

import { useAuth } from '@/hooks/useAuth'
import { useIsAdmin } from '@/hooks/useIsAdmin'
import { usePendingCount } from '@/hooks/useModeration'
import { Badge } from '@/components/ui/badge'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useState } from 'react'
import { Menu, X, Calendar, CalendarDays, Bookmark, ClipboardList, Settings, LogOut, LayoutDashboard, Building2, PlusCircle, ShieldCheck, Activity, Flag } from 'lucide-react'
import { NotificationBell } from './NotificationBell'
import { ThemeToggle } from '@/components/theme/ThemeToggle'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

export function Navbar() {
  const { user, signOut, loading } = useAuth()
  const router = useRouter()
  const isAdmin = useIsAdmin()
  const pendingCount = usePendingCount(isAdmin === true)
  const [isMenuOpen, setIsMenuOpen] = useState(false)
  // After signing out, leave the (possibly gated) page and re-render the tree.
  const handleSignOut = async () => {
    try {
      await signOut()
    } catch (err) {
      console.warn('[auth] signOut threw', (err as { name?: string })?.name)
    }
    router.push('/')
    router.refresh()
  }

  return (
    <nav className="sticky top-0 z-40 border-b border-border bg-bg">
      <div className="mx-auto max-w-[1320px] px-4 sm:px-6">
        <div className="flex h-16 items-center justify-between">
          <Link href="/" className="flex min-h-11 items-center gap-2 lg:min-h-0">
            <div className="flex size-8 items-center justify-center rounded-md bg-brand">
              <span className="text-sm font-bold text-fg-onbrand">M</span>
            </div>
            <span className="type-h3 text-fg-strong">MedConf</span>
          </Link>

          <div className="hidden items-center gap-1 xl:flex">
            <ThemeToggle />
            <NavLink href="/conferences" icon={<Calendar className="size-4" />}>
              Directory
            </NavLink>
            <NavLink href="/societies" icon={<Building2 className="size-4" />}>
              Societies
            </NavLink>
            {!loading && user ? (
              <>
                <NavLink href="/dashboard" icon={<LayoutDashboard className="size-4" />}>
                  Dashboard
                </NavLink>
                <NavLink href="/calendar" icon={<CalendarDays className="size-4" />}>
                  Calendar
                </NavLink>
                <NavLink href="/saved" icon={<Bookmark className="size-4" />}>
                  Saved
                </NavLink>
                <NavLink href="/cpd" icon={<ClipboardList className="size-4" />}>
                  CPD log
                </NavLink>
                <NavLink href="/settings" icon={<Settings className="size-4" />}>
                  Settings
                </NavLink>
                <NavLink href="/submit" icon={<PlusCircle className="size-4" />}>
                  Submit an event
                </NavLink>
                {isAdmin === true && (
                  <NavLink href="/admin/moderation" icon={<ShieldCheck className="size-4" />}>
                    Moderation
                    <PendingBadge count={pendingCount} />
                  </NavLink>
                )}
                <NotificationBell />
                <Button variant="ghost" size="sm" onClick={handleSignOut}>
                  <LogOut className="size-4" />
                  Sign out
                </Button>
              </>
            ) : !loading ? (
              <>
                <Button variant="ghost" size="sm" asChild>
                  <Link href="/auth/login">Sign in</Link>
                </Button>
                <Button size="sm" asChild>
                  <Link href="/auth/signup">Create a free account</Link>
                </Button>
              </>
            ) : null}
          </div>

          <button
            onClick={() => setIsMenuOpen((o) => !o)}
            className="flex size-11 items-center justify-center rounded-md text-fg-muted hover:bg-surface-hover hover:text-fg lg:size-auto lg:p-2 xl:hidden"
            aria-label={isMenuOpen ? 'Close menu' : 'Open menu'}
          >
            {isMenuOpen ? <X className="size-6" /> : <Menu className="size-6" />}
          </button>
        </div>
      </div>

      {isMenuOpen && (
        <div className="border-t border-border bg-bg xl:hidden">
          <div className="space-y-1 px-4 py-4">
            <MobileNavLink href="/conferences" onClick={() => setIsMenuOpen(false)}>
              Directory
            </MobileNavLink>
            <MobileNavLink href="/societies" onClick={() => setIsMenuOpen(false)}>
              Societies
            </MobileNavLink>
            {!loading && user ? (
              <>
                <MobileNavLink href="/dashboard" onClick={() => setIsMenuOpen(false)}>
                  Dashboard
                </MobileNavLink>
                <MobileNavLink href="/calendar" onClick={() => setIsMenuOpen(false)}>
                  Calendar
                </MobileNavLink>
                <MobileNavLink href="/saved" onClick={() => setIsMenuOpen(false)}>
                  Saved
                </MobileNavLink>
                <MobileNavLink href="/cpd" onClick={() => setIsMenuOpen(false)}>
                  CPD log
                </MobileNavLink>
                <MobileNavLink href="/settings" onClick={() => setIsMenuOpen(false)}>
                  Settings
                </MobileNavLink>
                <MobileNavLink href="/submit" onClick={() => setIsMenuOpen(false)}>
                  <span className="flex items-center gap-2">
                    <PlusCircle className="size-4" aria-hidden />
                    Submit an event
                  </span>
                </MobileNavLink>
                {isAdmin === true && (
                  <MobileNavLink href="/admin/moderation" onClick={() => setIsMenuOpen(false)}>
                    <span className="flex items-center gap-2">
                      <ShieldCheck className="size-4" aria-hidden />
                      Moderation
                      <PendingBadge count={pendingCount} />
                    </span>
                  </MobileNavLink>
                )}
                {isAdmin === true && (
                  <MobileNavLink href="/admin/sources" onClick={() => setIsMenuOpen(false)}>
                    <span className="flex items-center gap-2">
                      <Activity className="size-4" aria-hidden />
                      Source health
                    </span>
                  </MobileNavLink>
                )}
                {isAdmin === true && (
                  <MobileNavLink href="/admin/flags" onClick={() => setIsMenuOpen(false)}>
                    <span className="flex items-center gap-2">
                      <Flag className="size-4" aria-hidden />
                      Flagged events
                    </span>
                  </MobileNavLink>
                )}
                <button
                  onClick={() => {
                    void handleSignOut()
                    setIsMenuOpen(false)
                  }}
                  className="block min-h-11 w-full rounded-md px-3 py-2.5 text-left text-[0.9375rem] text-danger-text hover:bg-surface-hover"
                >
                  Sign out
                </button>
              </>
            ) : !loading ? (
              <>
                <MobileNavLink href="/auth/login" onClick={() => setIsMenuOpen(false)}>
                  Sign in
                </MobileNavLink>
                <Link
                  href="/auth/signup"
                  onClick={() => setIsMenuOpen(false)}
                  className="mt-1 flex min-h-11 items-center justify-center rounded-md bg-brand px-3 py-2.5 text-center text-[0.9375rem] font-medium text-fg-onbrand"
                >
                  Create a free account
                </Link>
              </>
            ) : null}
          </div>
        </div>
      )}
    </nav>
  )
}

/** Pending-review count next to the admin Moderation link. Hidden at zero or while loading. */
function PendingBadge({ count }: { count: number | null }) {
  if (!count) return null
  return (
    <Badge variant="warning" className="font-mono">
      {count > 99 ? '99+' : count}
      <span className="sr-only"> pending review</span>
    </Badge>
  )
}

function NavLink({ href, children, icon }: { href: string; children: React.ReactNode; icon?: React.ReactNode }) {
  return (
    <Link
      href={href}
      className={cn(
        'flex items-center gap-2 whitespace-nowrap rounded-md px-3 py-2 text-[0.8125rem] font-medium text-fg-muted',
        'transition-colors duration-150 hover:bg-surface-hover hover:text-fg'
      )}
    >
      {icon}
      {children}
    </Link>
  )
}

function MobileNavLink({ href, children, onClick }: { href: string; children: React.ReactNode; onClick: () => void }) {
  return (
    <Link href={href} onClick={onClick} className="flex min-h-11 items-center rounded-md px-3 py-2.5 text-[0.9375rem] text-fg hover:bg-surface-hover">
      {children}
    </Link>
  )
}
