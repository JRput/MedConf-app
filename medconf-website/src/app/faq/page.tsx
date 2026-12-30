// src/app/faq/page.tsx
//
// Public "FAQ" page. Static: it reads no session or cookie and collects nothing.

import type { Metadata } from 'next'
import { SHARE_OG_IMAGES, SHARE_TWITTER_IMAGES } from '@/app/share-image'
import { FaqPage } from '@/components/faq/FaqPage'
import { SITE_NAME } from '@/lib/site'

const TITLE = `Frequently asked questions — ${SITE_NAME}`
const DESCRIPTION = `How ${SITE_NAME} works: where listings come from, booking, reminders, the CPD log, your account and your privacy.`

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/faq' },
  openGraph: { title: TITLE, description: DESCRIPTION, url: '/faq', type: 'website', siteName: SITE_NAME, images: SHARE_OG_IMAGES },
  twitter: { card: 'summary_large_image', title: TITLE, description: DESCRIPTION, images: SHARE_TWITTER_IMAGES },
}

export default function Page() {
  return <FaqPage />
}
