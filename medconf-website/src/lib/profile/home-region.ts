// src/lib/profile/home-region.ts
//
// Optional profile fields from UX Brief E §1 (migration 20261214000001_profile_home_region.sql):
//   user_profiles.home_region       one of the 12 canonical UK regions ("UK — London")
//   user_profiles.home_country      a country outside the UK ("Outside the UK — France")
//   user_profiles.extra_specialties up to 3 additional specialty PARENT slugs of interest
// Pure helpers + thin data functions over a structural Supabase client. Server-safe (no 'use client'), so the
// directory's "For you" query, Settings and onboarding share one reading of these columns.

import { COUNTRIES, UK_REGIONS, UNITED_KINGDOM, isCountry, isUkRegion, type Country, type UkRegion } from '../taxonomy/regions'
import { SPECIALTY_PARENTS, canonicalSpecialty } from '../taxonomy/specialties'

export const EXTRA_SPECIALTY_LIMIT = 3
export const EXTRA_SPECIALTY_LIMIT_MESSAGE = `You can add up to ${EXTRA_SPECIALTY_LIMIT} more specialties — remove one to add another.`
export const INTERESTS_SAVE_ERROR = 'Could not save your interests and location. Please try again.'
export const INTERESTS_UNAVAILABLE = 'Interests and location are not available right now. Please try again later.'
export const INTERESTS_INVALID = 'Please check your choices and try again.'

export type HomePlace = { kind: 'none' } | { kind: 'uk'; region: UkRegion } | { kind: 'abroad'; country: Country }

export const NO_HOME: HomePlace = { kind: 'none' }

/** Countries a user "outside the UK" can choose (the canonical list without the United Kingdom). */
export const COUNTRIES_OUTSIDE_UK: readonly Country[] = COUNTRIES.filter((c) => c !== UNITED_KINGDOM)

export { UK_REGIONS }

/** Read the stored columns. Anything not canonical (or both set) reads as "not set" — never guessed. */
export function homePlaceFromRow(row: { home_region?: unknown; home_country?: unknown } | null | undefined): HomePlace {
  const region = typeof row?.home_region === 'string' ? row.home_region : null
  const country = typeof row?.home_country === 'string' ? row.home_country : null
  if (region && country) return NO_HOME
  if (region && isUkRegion(region)) return { kind: 'uk', region }
  if (country && isCountry(country) && country !== UNITED_KINGDOM) return { kind: 'abroad', country }
  return NO_HOME
}

/** The values to write: exactly one of the two columns (or neither). */
export function homePlaceToColumns(p: HomePlace): { home_region: string | null; home_country: string | null } {
  if (p.kind === 'uk') return { home_region: p.region, home_country: null }
  if (p.kind === 'abroad') return { home_region: null, home_country: p.country }
  return { home_region: null, home_country: null }
}

/** "UK — London" / "Outside the UK — France" / null. */
export function homePlaceLabel(p: HomePlace): string | null {
  if (p.kind === 'uk') return `UK — ${p.region}`
  if (p.kind === 'abroad') return `Outside the UK — ${p.country}`
  return null
}

const PARENT_SLUGS = new Set(SPECIALTY_PARENTS.map((p) => p.slug))
const PARENT_LABEL = new Map(SPECIALTY_PARENTS.map((p) => [p.slug, p.label]))

export function specialtyLabel(slug: string): string {
  return PARENT_LABEL.get(slug) ?? slug
}

/**
 * The profile's specialty as a parent slug: onboarding and Settings store the slug; older rows may hold a raw label,
 * which maps through the taxonomy (same reading as Settings). "other" and unknown values read as null.
 */
export function profileSpecialtySlug(raw: string | null | undefined): string | null {
  if (!raw || !raw.trim()) return null
  const slug = PARENT_SLUGS.has(raw) ? raw : canonicalSpecialty(raw).parent
  return slug && slug !== 'other' && PARENT_SLUGS.has(slug) ? slug : null
}

/**
 * Additional specialties as stored: known parent slugs only (not "other", not the primary specialty), no duplicates,
 * first three kept. Anything else is dropped.
 */
export function cleanExtraSpecialties(values: unknown, primary?: string | null): string[] {
  if (!Array.isArray(values)) return []
  const primarySlug = profileSpecialtySlug(primary ?? null)
  const out: string[] = []
  for (const v of values) {
    if (typeof v !== 'string' || !PARENT_SLUGS.has(v) || v === 'other' || v === primarySlug || out.includes(v)) continue
    out.push(v)
    if (out.length === EXTRA_SPECIALTY_LIMIT) break
  }
  return out
}

/** The Settings picker's options: every parent except "Other", the main specialty and those already chosen, A–Z. */
export function extraSpecialtyOptions(chosen: string[], primary: string | null): { slug: string; label: string }[] {
  const primarySlug = profileSpecialtySlug(primary)
  return SPECIALTY_PARENTS.filter((p) => p.slug !== 'other' && p.slug !== primarySlug && !chosen.includes(p.slug))
    .map((p) => ({ slug: p.slug, label: p.label }))
    .sort((a, b) => a.label.localeCompare(b.label))
}

/** The value written to user_profiles.extra_specialties: NULL for none. */
export function extraSpecialtiesColumn(values: string[], primary?: string | null): string[] | null {
  const clean = cleanExtraSpecialties(values, primary)
  return clean.length ? clean : null
}

type PgError = { code?: string; message?: string } | null | undefined

/** Friendly copy for a save / load error on the three columns. Never the raw message. */
export function interestsErrorMessage(error: PgError): string {
  const code = error?.code ?? ''
  // Column not deployed yet (PostgREST schema cache / Postgres undefined column).
  if (code === 'PGRST204' || code === '42703' || code === 'PGRST205' || code === '42P01') return INTERESTS_UNAVAILABLE
  if (code === '23514') return INTERESTS_INVALID
  return INTERESTS_SAVE_ERROR
}

export interface Interests {
  home: HomePlace
  extraSpecialties: string[]
}

type Result<T> = { data: T; error: null } | { data: null; error: string }

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Client = { from: (table: string) => any }

/** Own query, so a database without the columns yet cannot break the rest of the profile. */
export async function loadInterests(supabase: Client, userId: string): Promise<Result<Interests>> {
  try {
    const { data, error } = await supabase
      .from('user_profiles')
      .select('specialty, home_region, home_country, extra_specialties')
      .eq('id', userId)
      .maybeSingle()
    if (error) return { data: null, error: interestsErrorMessage(error) }
    return {
      data: { home: homePlaceFromRow(data), extraSpecialties: cleanExtraSpecialties(data?.extra_specialties, data?.specialty ?? null) },
      error: null,
    }
  } catch {
    return { data: null, error: INTERESTS_SAVE_ERROR }
  }
}

/** Writes only the two home columns (onboarding's optional field). */
export async function saveHomePlace(supabase: Client, userId: string, home: HomePlace): Promise<Result<true>> {
  try {
    const { error } = await supabase.from('user_profiles').update(homePlaceToColumns(home)).eq('id', userId)
    if (error) return { data: null, error: interestsErrorMessage(error) }
    return { data: true, error: null }
  } catch {
    return { data: null, error: INTERESTS_SAVE_ERROR }
  }
}

/** Writes the home columns and the additional specialties (Settings). */
export async function saveInterests(
  supabase: Client,
  userId: string,
  interests: Interests,
  primarySpecialty: string | null
): Promise<Result<true>> {
  if (interests.extraSpecialties.length > EXTRA_SPECIALTY_LIMIT) return { data: null, error: EXTRA_SPECIALTY_LIMIT_MESSAGE }
  try {
    const { error } = await supabase
      .from('user_profiles')
      .update({ ...homePlaceToColumns(interests.home), extra_specialties: extraSpecialtiesColumn(interests.extraSpecialties, primarySpecialty) })
      .eq('id', userId)
    if (error) return { data: null, error: interestsErrorMessage(error) }
    return { data: true, error: null }
  } catch {
    return { data: null, error: INTERESTS_SAVE_ERROR }
  }
}
