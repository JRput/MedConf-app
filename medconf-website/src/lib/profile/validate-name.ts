// src/lib/profile/validate-name.ts
export const FULL_NAME_MAX = 100

/** Returns an error message, or null when the (trimmed) name is acceptable. */
export function validateFullName(input: string | null | undefined): string | null {
  const name = (input ?? '').trim()
  if (name.length === 0) return 'Please enter your name'
  if (name.length > FULL_NAME_MAX) return `Please keep your name to ${FULL_NAME_MAX} characters or fewer`
  return null
}
