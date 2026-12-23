// The Atlas's default event set, matching the directory's default view: non-clinical events (festive lunches, AGMs,
// receptions…) are hidden until the visitor asks for them (directory `?nonclinical=1`). ATLAS-B2 replaces this
// with the full filter state; every count on the page must come from the same predicate.

import type { AtlasEvent } from '@/lib/atlas/data'

export function atlasDefaultInclude(e: AtlasEvent): boolean {
  return !e.nonClinical
}
