// src/app/cpd-log/page.tsx
//
// Public page about the CPD log. The log itself is /cpd (members only); signed-out visitors to /cpd are sent here
// (lib/auth/gate.ts). Static: it reads no session or cookie and collects nothing.

import type { Metadata } from 'next'
import { SHARE_OG_IMAGES, SHARE_TWITTER_IMAGES } from '@/app/share-image'
import { CpdIntroPage } from '@/components/cpd-intro/CpdIntroPage'
import { SITE_NAME } from '@/lib/site'

const TITLE = `Free CPD log for doctors: record points and reflections — ${SITE_NAME}`
const DESCRIPTION = 'Keep the conferences and courses you attend in one free CPD log, with points and reflections, then export it as a PDF or CSV file for your appraisal.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/cpd-log' },
  openGraph: { title: TITLE, description: DESCRIPTION, url: '/cpd-log', type: 'website', siteName: SITE_NAME, images: SHARE_OG_IMAGES },
  twitter: { card: 'summary_large_image', title: TITLE, description: DESCRIPTION, images: SHARE_TWITTER_IMAGES },
}

export default function Page() {
  return <CpdIntroPage />
}
