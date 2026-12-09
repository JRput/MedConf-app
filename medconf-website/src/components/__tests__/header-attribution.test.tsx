import { describe, it, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { HeaderAttribution } from '@/components/event/HeaderAttribution'
import { societyInfo } from '@/lib/taxonomy/societies'

const render = (organiserName: string | null | undefined, society: string | null) =>
  renderToStaticMarkup(<HeaderAttribution organiserName={organiserName} society={society} />)

describe('HeaderAttribution', () => {
  it('organiser absent or blank: the society chip, unchanged', () => {
    for (const o of [undefined, null, '  ']) {
      const html = render(o, 'BSGE')
      expect(html).toContain('<button')
      expect(html).not.toContain('Listed via')
      expect(html).not.toContain('header-organiser')
    }
    expect(render(null, null)).toBe('')
  })
  it('organiser equals the listing society (code, any case, or full name): unchanged', () => {
    const full = societyInfo('RCGP')?.name ?? 'RCGP'
    for (const o of ['RCGP', 'rcgp', full, full.toUpperCase()]) {
      const html = render(o, 'RCGP')
      expect(html).toBe(render(null, 'RCGP'))
      expect(html).not.toContain('Listed via')
    }
  })
  it('a different organiser is shown, with the listing society only as "Listed via"', () => {
    const html = render('Royal College of Obstetricians and Gynaecologists', 'BSGE')
    const bsge = societyInfo('BSGE')?.name ?? 'BSGE'
    expect(html).toContain('data-testid="header-organiser"')
    expect(html).toContain('Royal College of Obstetricians and Gynaecologists')
    expect(html).toContain('Listed via')
    // BSGE appears only after "Listed via", never as the organiser text.
    const organiserSpan = html.split('Listed via')[0]
    expect(organiserSpan).not.toContain(bsge)
    expect(organiserSpan).not.toContain('BSGE')
  })
  it('a different organiser with no listing society shows just the organiser', () => {
    const html = render('RCOG', null)
    expect(html).toContain('RCOG')
    expect(html).not.toContain('Listed via')
    expect(html).not.toContain('<button')
  })
})
