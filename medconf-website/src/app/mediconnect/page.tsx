// src/app/mediconnect/page.tsx
//
// Public "MediConnect, coming soon" page. Fully static: it reads no database, session or cookie, holds no form and
// collects nothing, so the same HTML serves visitors and members.

import type { Metadata } from 'next'
import { SHARE_OG_IMAGES, SHARE_TWITTER_IMAGES } from '@/app/share-image'
import { MediConnectTeaser } from '@/components/mediconnect-teaser/MediConnectTeaser'
import { SITE_NAME } from '@/lib/site'

export const dynamic = 'force-static'

const TITLE = `MediConnect, coming soon — ${SITE_NAME}`
const DESCRIPTION = `See which colleagues are going to the same medical conference and say hello before you get there. MediConnect is coming soon to ${SITE_NAME}.`

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/mediconnect' },
  openGraph: { title: TITLE, description: DESCRIPTION, url: '/mediconnect', type: 'website', siteName: SITE_NAME, images: SHARE_OG_IMAGES },
  twitter: { card: 'summary_large_image', title: TITLE, description: DESCRIPTION, images: SHARE_TWITTER_IMAGES },
  robots: { index: true, follow: true },
}

export default function MediConnectPage() {
  return <MediConnectTeaser />
}
