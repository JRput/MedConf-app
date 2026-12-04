// Dashboard feeds hide non-clinical events (brief 2.5) unless the user's specialty is Leadership & Management,
// the same exception the specialty-alerts job makes.
export const NON_CLINICAL_SPECIALTY_SLUG = 'leadership-management'

export function shouldHideNonClinical(specialtySlug: string | null | undefined): boolean {
  return specialtySlug !== NON_CLINICAL_SPECIALTY_SLUG
}
