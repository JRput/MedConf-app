import { SITE_NAME, SITE_URL } from '@/lib/site'

/**
 * schema.org WebSite markup: tells Google the site is called "MediCon" (the domain is hyphenated, medi-con.co.uk).
 * Homepage only: Google reads a site name from the home page of the domain and nowhere else
 * (developers.google.com/search/docs/appearance/site-names).
 */
export function SiteNameJsonLd() {
  const json = {
    '@context': 'https://schema.org',
    '@type': 'WebSite',
    name: SITE_NAME,
    alternateName: ['Medi-Con', 'medi-con.co.uk'],
    url: `${SITE_URL}/`,
  }
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(json) }} />
}
