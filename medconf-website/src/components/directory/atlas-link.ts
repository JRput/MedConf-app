// The directory's "Map" button: the Atlas with the same filters (ATLAS-P2-T2). One link format serves both pages
// (lib/atlas/url.ts), so this only drops what is list-only (sort, page, page size). A region filter travels along
// untouched (the map does not use it, says so, and gives it back on "← Directory"; F-A8 M2). Nothing else is ever
// added: a Nearest place is not part of the filters, so it can never reach this link.

import type { DirectoryFilters } from '@/lib/directory-query'
import { serializeAtlasUrl } from '@/lib/atlas/url'

export function atlasHrefFor(filters: DirectoryFilters): string {
  const qs = serializeAtlasUrl({ filters, month: null, city: null, event: null, camera: null }).toString()
  return qs ? `/atlas?${qs}` : '/atlas'
}
