// src/components/layout/nav/MenuLinkList.tsx
//
// Presentational pieces shared by the desktop pop-out and the phone sheet. Pure
// props in, markup out (no hooks), so it renders in unit tests.

import type { ComponentType } from 'react'
import {
  Activity,
  Bell,
  Bookmark,
  Building2,
  Calendar,
  CalendarClock,
  CalendarDays,
  Earth,
  Handshake,
  ClipboardList,
  Flag,
  LayoutDashboard,
  PlusCircle,
  Settings,
  ShieldCheck,
} from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import type { MenuGroup, MenuIcon, MenuLink } from '@/lib/nav/menu'

const ICONS: Record<MenuIcon, ComponentType<{ className?: string; 'aria-hidden'?: boolean }>> = {
  directory: Calendar,
  atlas: Earth,
  deadlines: CalendarClock,
  societies: Building2,
  calendar: CalendarDays,
  mediconnect: Handshake,
  dashboard: LayoutDashboard,
  saved: Bookmark,
  cpd: ClipboardList,
  notifications: Bell,
  submit: PlusCircle,
  moderation: ShieldCheck,
  sources: Activity,
  flags: Flag,
  settings: Settings,
}

export function MenuIconGlyph({ name }: { name: MenuIcon }) {
  const Icon = ICONS[name]
  return <Icon className="size-4 text-fg-subtle" aria-hidden />
}

/** Pending-review count next to the admin Moderation link. Hidden at zero or while loading. */
export function PendingBadge({ count }: { count: number | null }) {
  if (!count) return null
  return (
    <Badge variant="warning" className="ml-auto font-mono">
      {count > 99 ? '99+' : count}
      <span className="sr-only"> pending review</span>
    </Badge>
  )
}

/** "Soon", outlined like the site's other "Coming soon" labels. */
function SoonTag({ children }: { children: string }) {
  return (
    <span className="ml-auto inline-flex h-5 items-center rounded-full border border-current px-2 type-mono-label text-clay-text">
      <span className="sr-only"> coming </span>
      {children}
    </span>
  )
}

/** Mono group label, in the same style as the site's other section labels. */
export function GroupLabel({ children, id }: { children: React.ReactNode; id?: string }) {
  return (
    <div id={id} className="type-mono-label px-2.5 pt-3 pb-1.5 text-fg-subtle">
      {children}
    </div>
  )
}

export function linkContent(link: MenuLink, pendingCount: number | null) {
  return (
    <>
      <MenuIconGlyph name={link.icon} />
      <span>{link.label}</span>
      {link.tag && <SoonTag>{link.tag}</SoonTag>}
      {link.badge === 'pending' && <PendingBadge count={pendingCount} />}
    </>
  )
}

/** Static list of groups as plain links; the sheet wraps each link in SheetClose. */
export function MenuGroupsView({
  groups,
  pendingCount,
  renderLink,
}: {
  groups: MenuGroup[]
  pendingCount: number | null
  renderLink: (link: MenuLink, content: React.ReactNode) => React.ReactNode
}) {
  return (
    <>
      {groups.map((g) => (
        <section key={g.id} aria-label={g.label}>
          <GroupLabel>{g.label}</GroupLabel>
          <ul className="flex flex-col gap-0.5">
            {g.links.map((l) => (
              <li key={l.href}>{renderLink(l, linkContent(l, pendingCount))}</li>
            ))}
          </ul>
        </section>
      ))}
    </>
  )
}
