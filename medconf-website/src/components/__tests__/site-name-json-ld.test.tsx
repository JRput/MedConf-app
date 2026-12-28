import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { SiteNameJsonLd } from '@/components/home/SiteNameJsonLd'

describe('SiteNameJsonLd', () => {
  it('gives Google the name MediCon for the site root', () => {
    const html = renderToStaticMarkup(<SiteNameJsonLd />)
    const json = JSON.parse(html.replace(/^<script[^>]*>/, '').replace(/<\/script>$/, ''))
    expect(json['@type']).toBe('WebSite')
    expect(json.name).toBe('MediCon')
    expect(new URL(json.url).pathname).toBe('/')
  })
})
