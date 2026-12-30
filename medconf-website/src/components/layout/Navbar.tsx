// src/components/layout/Navbar.tsx
'use client'

import { useAuth } from '@/hooks/useAuth'
import { useIsAdmin } from '@/hooks/useIsAdmin'
import { usePendingCount } from '@/hooks/useModeration'
import { useProfileSummary } from '@/hooks/useProfileSummary'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useMemo, useState } from 'react'
import { Search } from 'lucide-react'
import { NotificationBell } from './NotificationBell'
import { ThemeToggle } from '@/components/theme/ThemeToggle'
import { Button } from '@/components/ui/button'
import { Logo } from '@/components/brand/Logo'
import { menuGroups, initialsFor } from '@/lib/nav/menu'
import { cn } from '@/lib/utils'
import { AccountMenu } from './nav/AccountMenu'
import { MobileMenu } from './nav/MobileMenu'
import { HeaderSearch } from './nav/HeaderSearch'
import { signUpHref } from '@/lib/auth/urls'
import { SITE_NAME } from '@/lib/site'

const ICON_BTN =
  'press inline-flex size-11 shrink-0 items-center justify-center rounded-md text-fg-muted hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none'

export function Navbar() {
  const { user, signOut, loading } = useAuth()
  const router = useRouter()
  const isAdmin = useIsAdmin()
  const pendingCount = usePendingCount(isAdmin === true)
  const profile = useProfileSummary()
  const [searchOpen, setSearchOpen] = useState(false)

  const signedIn = !loading && !!user
  const menu = useMemo(() => menuGroups({ signedIn, isAdmin: isAdmin === true }), [signedIn, isAdmin])
  const initials = initialsFor(profile.fullName, user?.email)
  const displayName = profile.fullName ?? user?.email ?? 'Your account'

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
    <nav aria-label="Primary" className="sticky top-0 z-40 border-b border-border bg-bg">
      <div className="mx-auto max-w-[1320px] px-4 sm:px-6">
        <div className="flex h-16 items-center gap-2">
          <Link
            href="/"
            aria-label={`${SITE_NAME} home`}
            className="press flex min-h-11 shrink-0 items-center rounded-md focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg focus-visible:outline-none"
          >
            <Logo />
          </Link>

          {/* Desktop links: Directory always; Atlas and MediConnect for everyone once auth has resolved (signed out,
              Atlas is the public teaser; MediConnect is a public "coming soon" page); Abstract deadlines and Societies only while signed out (signed in, it lives in the menu). */}
          <div className="ml-4 hidden items-center gap-1 lg:flex">
            <HeaderLink href="/conferences">Directory</HeaderLink>
            {!loading && !user && <HeaderLink href="/abstract-deadlines">Abstract deadlines</HeaderLink>}
            {!loading && <HeaderLink href="/atlas">Atlas</HeaderLink>}
            {!loading && <HeaderLink href="/mediconnect">MediConnect</HeaderLink>}
            {!loading && !user && <HeaderLink href="/societies">Societies</HeaderLink>}
          </div>

          <div className="flex-1" />

          {/* Right side: one bell instance (it polls), shown at every width; the rest swaps at 1024 px. */}
          {signedIn ? (
            <>
              <HeaderSearch className="hidden w-[300px] lg:block" />
              <button type="button" aria-label={searchOpen ? 'Close search' : 'Search'} aria-expanded={searchOpen} onClick={() => setSearchOpen((o) => !o)} className={cn(ICON_BTN, 'lg:hidden')}>
                <Search className="size-5" strokeWidth={1.75} aria-hidden />
              </button>
              <NotificationBell />
            </>
          ) : (
            !loading && (
              <Link href={signUpHref('/conferences')} aria-label="Search the directory (free account needed)" className={cn(ICON_BTN, 'lg:hidden')}>
                <Search className="size-5" strokeWidth={1.75} aria-hidden />
              </Link>
            )
          )}

          {signedIn && (
            <div className="hidden lg:block">
              <AccountMenu menu={menu} initials={initials} displayName={displayName} role={profile.role} pendingCount={pendingCount} onSignOut={handleSignOut} />
            </div>
          )}
          {!signedIn && !loading && (
            <div className="hidden items-center gap-2 lg:flex">
              <ThemeToggle />
              <Button variant="ghost" size="sm" asChild>
                <Link href="/auth/login">Sign in</Link>
              </Button>
              <Button size="sm" asChild>
                <Link href="/auth/signup">Create a free account</Link>
              </Button>
            </div>
          )}

          <div className="lg:hidden">
            <MobileMenu
              menu={menu}
              signedIn={signedIn}
              ready={!loading}
              initials={initials}
              displayName={displayName}
              role={profile.role}
              pendingCount={pendingCount}
              onSignOut={handleSignOut}
            />
          </div>
        </div>
      </div>

      {/* Phone search row: opens instantly (frequent action, no motion). */}
      {signedIn && searchOpen && (
        <div className="border-t border-border bg-bg px-4 py-2 lg:hidden">
          <HeaderSearch compact autoFocus onDone={() => setSearchOpen(false)} />
        </div>
      )}
    </nav>
  )
}

function HeaderLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      className={cn(
        'press whitespace-nowrap rounded-md px-3 py-2 text-[0.875rem] font-medium text-fg-muted',
        'transition-colors duration-150 hover-fine:hover:bg-surface-hover hover-fine:hover:text-fg',
        'focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none'
      )}
    >
      {children}
    </Link>
  )
}
