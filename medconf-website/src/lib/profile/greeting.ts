// src/lib/profile/greeting.ts
//
// Leading titles are skipped so a name typed as "Dr Jai Rajput" greets as
// "Jai", never "Dr". We never assume a title for anyone.
const TITLES = new Set(['dr', 'prof', 'professor', 'mr', 'mrs', 'ms', 'miss', 'mx', 'sir', 'dame', 'rev'])

export function firstNameOf(fullName: string | null | undefined): string | null {
  const parts = (fullName ?? '').trim().split(/\s+/).filter(Boolean)
  while (parts.length > 1 && TITLES.has(parts[0].replace(/\.$/, '').toLowerCase())) parts.shift()
  const first = parts[0] ?? ''
  if (!first || TITLES.has(first.replace(/\.$/, '').toLowerCase())) return null
  return first
}

export function greetingFor(fullName: string | null | undefined): string {
  const first = firstNameOf(fullName)
  return first ? `Welcome back, ${first}` : 'Welcome back'
}
