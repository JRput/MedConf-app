import { describe, it, expect } from 'vitest'
import { menuGroups, initialsFor } from '@/lib/nav/menu'

const hrefs = (m: ReturnType<typeof menuGroups>) => [...m.groups.flatMap((g) => g.links), ...m.footer].map((l) => l.href)

// The full set of destinations the old header exposed (desktop + phone lists).
const TODAY = ['/conferences', '/atlas', '/societies', '/dashboard', '/calendar', '/saved', '/cpd', '/settings', '/submit', '/admin/moderation', '/admin/sources', '/admin/flags']

describe('menuGroups', () => {
  it('signed out: Directory, Abstract deadlines, Atlas, Societies and MediConnect only, no footer', () => {
    const m = menuGroups({ signedIn: false, isAdmin: false })
    expect(hrefs(m)).toEqual(['/conferences', '/abstract-deadlines', '/atlas', '/societies', '/mediconnect'])
    expect(m.groups.map((g) => g.id)).toEqual(['explore'])
    expect(m.groups[0].links.map((l) => l.label)).toEqual(['Directory', 'Abstract deadlines', 'Atlas', 'Societies', 'MediConnect'])
    expect(m.footer).toEqual([])
  })
  it('signed out never shows admin, even if the flag is true', () => {
    expect(hrefs(menuGroups({ signedIn: false, isAdmin: true }))).not.toContain('/admin/moderation')
  })
  it('signed in: Explore, Yours, Contribute in order, Settings in the footer', () => {
    const m = menuGroups({ signedIn: true, isAdmin: false })
    expect(m.groups.map((g) => g.id)).toEqual(['explore', 'yours', 'contribute'])
    expect(m.groups[0].links.map((l) => l.label)).toEqual(['Directory', 'Atlas', 'Societies', 'Calendar', 'MediConnect'])
    expect(m.groups[1].links.map((l) => l.label)).toEqual(['Dashboard', 'Saved', 'CPD log', 'Notifications'])
    expect(m.groups[2].links.map((l) => l.label)).toEqual(['Submit an event'])
    expect(m.footer.map((l) => l.href)).toEqual(['/settings'])
  })
  it('admin group appears only for admins, with the pending badge on Moderation', () => {
    expect(menuGroups({ signedIn: true, isAdmin: false }).groups.some((g) => g.id === 'admin')).toBe(false)
    const m = menuGroups({ signedIn: true, isAdmin: true })
    const admin = m.groups.find((g) => g.id === 'admin')
    expect(admin?.links.map((l) => l.href)).toEqual(['/admin/moderation', '/admin/sources', '/admin/flags'])
    expect(admin?.links[0].badge).toBe('pending')
    expect(m.groups[m.groups.length - 1].id).toBe('admin')
  })
  it('MediConnect is the only link tagged Soon, signed in and signed out', () => {
    for (const signedIn of [true, false]) {
      const links = menuGroups({ signedIn, isAdmin: false }).groups.flatMap((g) => g.links)
      expect(links.filter((l) => l.tag).map((l) => [l.href, l.tag])).toEqual([['/mediconnect', 'Soon']])
    }
  })
  it('every href is one the old header already linked to (plus notifications and the MediConnect page)', () => {
    const all = hrefs(menuGroups({ signedIn: true, isAdmin: true }))
    for (const h of TODAY) expect(all).toContain(h)
    const extra = all.filter((h) => !TODAY.includes(h))
    expect(extra).toEqual(['/mediconnect', '/dashboard/notifications'])
    expect(new Set(all).size).toBe(all.length)
  })
})

describe('initialsFor', () => {
  it('two letters from a full name, ignoring a title', () => {
    expect(initialsFor('Rai Jones', 'a@b.c')).toBe('RJ')
    expect(initialsFor('Dr Jai Kishan Rajput', null)).toBe('JR')
  })
  it('falls back to one word, then the email letter, then U', () => {
    expect(initialsFor('Madonna', null)).toBe('MA')
    expect(initialsFor('', 'sam@x.org')).toBe('S')
    expect(initialsFor(null, null)).toBe('U')
  })
})
