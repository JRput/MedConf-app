// src/lib/nav/menu.ts
//
// The site menu as data: one pure source of truth for the desktop pop-out and
// the phone sheet. Same destinations as the old header; only the grouping is new.

export type MenuIcon =
  | 'directory'
  | 'atlas'
  | 'deadlines'
  | 'societies'
  | 'calendar'
  | 'mediconnect'
  | 'dashboard'
  | 'saved'
  | 'cpd'
  | 'notifications'
  | 'submit'
  | 'moderation'
  | 'sources'
  | 'flags'
  | 'settings'

export interface MenuLink {
  href: string
  label: string
  icon: MenuIcon
  /** Marks the admin Moderation link so the view can attach the pending-review badge. */
  badge?: 'pending'
  /** Small outlined word after the label, for a page about something not open yet. */
  tag?: 'Soon'
}

export interface MenuGroup {
  id: 'explore' | 'yours' | 'contribute' | 'admin'
  label: string
  links: MenuLink[]
}

export interface Menu {
  groups: MenuGroup[]
  /** Settings sits in the footer row next to Sign out (signed in only). */
  footer: MenuLink[]
}

const EXPLORE: MenuGroup = {
  id: 'explore',
  label: 'Explore',
  links: [
    { href: '/conferences', label: 'Directory', icon: 'directory' },
    { href: '/atlas', label: 'Atlas', icon: 'atlas' },
    { href: '/societies', label: 'Societies', icon: 'societies' },
    { href: '/calendar', label: 'Calendar', icon: 'calendar' },
    { href: '/mediconnect', label: 'MediConnect', icon: 'mediconnect', tag: 'Soon' },
  ],
}

const YOURS: MenuGroup = {
  id: 'yours',
  label: 'Yours',
  links: [
    { href: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
    { href: '/saved', label: 'Saved', icon: 'saved' },
    { href: '/cpd', label: 'CPD log', icon: 'cpd' },
    { href: '/dashboard/notifications', label: 'Notifications', icon: 'notifications' },
  ],
}

const CONTRIBUTE: MenuGroup = {
  id: 'contribute',
  label: 'Contribute',
  links: [{ href: '/submit', label: 'Submit an event', icon: 'submit' }],
}

const ADMIN: MenuGroup = {
  id: 'admin',
  label: 'Admin',
  links: [
    { href: '/admin/moderation', label: 'Moderation', icon: 'moderation', badge: 'pending' },
    { href: '/admin/sources', label: 'Source health', icon: 'sources' },
    { href: '/admin/flags', label: 'Flags', icon: 'flags' },
  ],
}

const SETTINGS: MenuLink = { href: '/settings', label: 'Settings', icon: 'settings' }

/**
 * Signed-out visitors get Directory, Abstract deadlines, Atlas, Societies and MediConnect, all public pages: browse
 * versions of the directory and societies, the Atlas teaser (places and counts) and MediConnect's "coming soon" page.
 * The rest are signed-in only.
 */
const SIGNED_OUT_HREFS = ['/conferences', '/atlas', '/societies', '/mediconnect']
/** The public page; signed in, the directory's "Abstracts open" filter shows the whole list instead. */
const DEADLINES: MenuLink = { href: '/abstract-deadlines', label: 'Abstract deadlines', icon: 'deadlines' }
const SIGNED_OUT_GROUPS: MenuGroup[] = [
  {
    id: 'explore',
    label: 'Explore',
    links: EXPLORE.links.filter((l) => SIGNED_OUT_HREFS.includes(l.href)).flatMap((l) => (l.href === '/conferences' ? [l, DEADLINES] : [l])),
  },
]

export function menuGroups({ signedIn, isAdmin }: { signedIn: boolean; isAdmin: boolean }): Menu {
  if (!signedIn) return { groups: SIGNED_OUT_GROUPS, footer: [] }
  const groups = [EXPLORE, YOURS, CONTRIBUTE]
  // The admin group exists only when the admin check has resolved to exactly true.
  if (isAdmin === true) groups.push(ADMIN)
  return { groups, footer: [SETTINGS] }
}

/** Initials for the round avatar: two letters from a name, else the first letter of the email. */
export function initialsFor(fullName: string | null | undefined, email: string | null | undefined): string {
  const words = (fullName ?? '')
    .replace(/^(dr|mr|mrs|ms|miss|prof)\.?\s+/i, '')
    .split(/\s+/)
    .filter(Boolean)
  if (words.length >= 2) return (words[0][0] + words[words.length - 1][0]).toUpperCase()
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase()
  const e = (email ?? '').trim()
  return e ? e[0].toUpperCase() : 'U'
}
