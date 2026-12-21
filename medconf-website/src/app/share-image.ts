// The site's share image (app/opengraph-image.tsx and app/twitter-image.tsx, file-convention routes). Pages that set
// their own openGraph / twitter metadata replace the inherited images, so they point at the same picture with these.
import { SITE_NAME } from '@/lib/site'

export const SHARE_IMAGE_ALT = `${SITE_NAME}: every medical conference, just one click away`

export const SHARE_OG_IMAGES = [{ url: '/opengraph-image', width: 1200, height: 630, alt: SHARE_IMAGE_ALT }]
export const SHARE_TWITTER_IMAGES = [{ url: '/twitter-image', width: 1200, height: 630, alt: SHARE_IMAGE_ALT }]
