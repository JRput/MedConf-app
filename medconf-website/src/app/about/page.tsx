// src/app/about/page.tsx
//
// Public "About" page. Static: it reads no session or cookie and collects nothing.

import type { Metadata } from 'next'
import { SHARE_OG_IMAGES, SHARE_TWITTER_IMAGES } from '@/app/share-image'
import { AboutPage } from '@/components/about/AboutPage'
import { SITE_NAME } from '@/lib/site'

const TITLE = `About — ${SITE_NAME}`
const DESCRIPTION = `${SITE_NAME} is built by an NHS doctor for doctors and medical students, to make finding conferences and courses and planning study leave easier.`

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/about' },
  openGraph: { title: TITLE, description: DESCRIPTION, url: '/about', type: 'website', siteName: SITE_NAME, images: SHARE_OG_IMAGES },
  twitter: { card: 'summary_large_image', title: TITLE, description: DESCRIPTION, images: SHARE_TWITTER_IMAGES },
}

export default function Page() {
  return <AboutPage />
}
