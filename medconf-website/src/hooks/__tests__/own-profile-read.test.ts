import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/lib/supabase', () => ({ createSupabaseClient: () => ({}) }))
vi.mock('@/hooks/useAuth', () => ({ useAuth: () => ({ user: null, loading: false }) }))

import { readOwnProfile, resetOwnProfileCache } from '../useProfileSummary'

function fakeClient(results: Array<{ data: unknown; error: unknown }>) {
  const selects: string[] = []
  const client = {
    from: () => ({
      select: (cols: string) => {
        selects.push(cols)
        const r = results.shift() ?? { data: null, error: { message: 'none left' } }
        return { eq: () => ({ maybeSingle: () => Promise.resolve(r) }) }
      },
    }),
  }
  return { client: client as unknown as Parameters<typeof readOwnProfile>[0], selects }
}

describe('readOwnProfile (shared by useProfileSummary and useIsAdmin)', () => {
  beforeEach(() => resetOwnProfileCache())

  it('reads the own row once for any number of callers', async () => {
    const { client, selects } = fakeClient([{ data: { full_name: ' Dr A ', role: 'Registrar', is_admin: true }, error: null }])
    const [a, b] = await Promise.all([readOwnProfile(client, 'u1'), readOwnProfile(client, 'u1')])
    expect(selects).toEqual(['full_name, role, is_admin'])
    expect(a).toBe(b)
    expect(a).toEqual({ fullName: 'Dr A', role: 'Registrar', isAdmin: true, ok: true })
  })

  it('a different user is a new read', async () => {
    const { client, selects } = fakeClient([
      { data: { full_name: 'A', role: null, is_admin: false }, error: null },
      { data: { full_name: 'B', role: null, is_admin: false }, error: null },
    ])
    await readOwnProfile(client, 'u1')
    const b = await readOwnProfile(client, 'u2')
    expect(selects).toHaveLength(2)
    expect(b.fullName).toBe('B')
  })

  it('falls back to name and role, and says not-admin, when is_admin cannot be read', async () => {
    const { client, selects } = fakeClient([
      { data: null, error: { message: 'column is_admin does not exist' } },
      { data: { full_name: 'Sam', role: 'GP' }, error: null },
    ])
    const p = await readOwnProfile(client, 'u1')
    expect(selects).toEqual(['full_name, role, is_admin', 'full_name, role'])
    expect(p).toEqual({ fullName: 'Sam', role: 'GP', isAdmin: false, ok: false })
  })

  it('only an explicit true is admin', async () => {
    const { client } = fakeClient([{ data: { full_name: null, role: null, is_admin: null }, error: null }])
    expect((await readOwnProfile(client, 'u1')).isAdmin).toBe(false)
  })
})
