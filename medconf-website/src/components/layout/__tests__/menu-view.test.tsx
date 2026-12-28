import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, it, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { MenuGroupsView } from '@/components/layout/nav/MenuLinkList'
import { menuGroups } from '@/lib/nav/menu'

const render = (isAdmin: boolean, pending: number | null) =>
  renderToStaticMarkup(
    <MenuGroupsView
      groups={menuGroups({ signedIn: true, isAdmin }).groups}
      pendingCount={pending}
      renderLink={(l, content) => <a href={l.href}>{content}</a>}
    />
  )

describe('menu groups view', () => {
  it('renders group labels and every link as a real anchor', () => {
    const html = render(false, null)
    for (const label of ['Explore', 'Yours', 'Contribute']) expect(html).toContain(label)
    expect(html).toContain('href="/cpd"')
    expect(html).toContain('href="/submit"')
    expect(html).not.toContain('Admin')
    expect(html).not.toContain('/admin/')
  })
  it('admin group and the pending badge show only for admins', () => {
    const html = render(true, 3)
    expect(html).toContain('Admin')
    expect(html).toContain('href="/admin/moderation"')
    expect(html).toContain('href="/admin/sources"')
    expect(html).toContain('href="/admin/flags"')
    expect(html).toContain('pending review')
  })
  it('MediConnect says it is coming soon', () => {
    const html = render(false, null)
    const link = html.match(/<a href="\/mediconnect">.*?<\/a>/)?.[0] ?? ''
    expect(link.replace(/<[^>]+>/g, '')).toBe('MediConnect coming Soon')
    expect(html.match(/>Soon</g)).toHaveLength(1)
  })
  it('hides the badge at zero', () => {
    expect(render(true, 0)).not.toContain('pending review')
  })
  it('the desktop header lists MediConnect straight after the Atlas, for visitors and members', () => {
    const src = readFileSync(join(process.cwd(), 'src/components/layout/Navbar.tsx'), 'utf8')
    expect(src).toMatch(/\{!loading && <HeaderLink href="\/atlas">Atlas<\/HeaderLink>\}\s*\{!loading && <HeaderLink href="\/mediconnect">MediConnect<\/HeaderLink>\}/)
  })
})
