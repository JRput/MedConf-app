// Kinetic D1: the collapsible filter panel. Section summaries, the head count + chips, open/closed defaults, aria wiring,
// the two-column Location/Price grids, and the session memory format.
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { DEFAULT_FILTERS, type DirectoryFilters } from '@/lib/directory-query'
import { FilterControls } from '@/components/directory/FilterControls'
import { ActiveFilterChips } from '@/components/directory/ActiveFilterChips'
import { DEFAULT_OPEN, FILTER_SECTIONS_KEY, FilterSection, parseStored, sectionStates } from '@/components/directory/FilterSection'

const f = (over: Partial<DirectoryFilters> = {}): DirectoryFilters => ({ ...DEFAULT_FILTERS, ...over })
const noop = () => {}
const text = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ')

describe('sectionStates (the folded header summary)', () => {
  it('says "Any" and is inactive when nothing is chosen', () => {
    const s = sectionStates(f())
    for (const id of Object.keys(s) as (keyof typeof s)[]) {
      expect(s[id].summary).toBe('Any')
      expect(s[id].active).toBe(false)
    }
  })

  it('date: preset label, or "Custom dates" for a range', () => {
    expect(sectionStates(f({ datePreset: 'next-3-months' })).date).toEqual({ summary: 'Next 3 months', active: true })
    expect(sectionStates(f({ dateFrom: '2027-01-01', dateTo: '2027-02-01' })).date).toEqual({ summary: 'Custom dates', active: true })
  })

  it('multi-choice sections: the label for one, "N selected" for more', () => {
    expect(sectionStates(f({ format: ['online'] })).format.summary).toBe('Online')
    expect(sectionStates(f({ type: ['course', 'workshop'] })).type.summary).toBe('2 selected')
    expect(sectionStates(f({ specialty: ['oncology'] })).specialty.summary).toBe('Oncology')
    expect(sectionStates(f({ specialty: ['oncology', 'cardiology', 'radiology'] })).specialty.summary).toBe('3 selected')
  })

  it('location: scope plus the sub-selection count', () => {
    expect(sectionStates(f({ scope: 'uk' })).location).toEqual({ summary: 'UK', active: true })
    expect(sectionStates(f({ scope: 'uk', region: ['London', 'Wales'] })).location.summary).toBe('UK, 2 regions')
    expect(sectionStates(f({ scope: 'international', countryName: ['France'] })).location.summary).toBe('International, 1 country')
    expect(sectionStates(f({ scope: 'online' })).location.summary).toBe('Online')
  })

  it('price and other', () => {
    expect(sectionStates(f({ price: 'free' as DirectoryFilters['price'] })).price.active).toBe(true)
    expect(sectionStates(f({ cpd: true })).other).toEqual({ summary: 'CPD accredited', active: true })
    expect(sectionStates(f({ cpd: true, abstractsOpen: true })).other.summary).toBe('2 selected')
  })
})

describe('session memory format', () => {
  it('uses the documented key and ignores anything that is not a boolean map', () => {
    expect(FILTER_SECTIONS_KEY).toBe('medcon:filter-sections')
    expect(parseStored('{"date":false,"format":true,"x":3}')).toEqual({ date: false, format: true })
    expect(parseStored('')).toEqual({})
    expect(parseStored('[1]')).toEqual({})
    expect(parseStored('not json')).toEqual({})
  })
})

describe('FilterSection', () => {
  const render = (id: 'date' | 'format', active = false) =>
    renderToStaticMarkup(
      <FilterSection id={id} title={id === 'date' ? 'Date' : 'Format'} summary="Any" active={active}>
        <button>inside</button>
      </FilterSection>
    )

  it('Date, Type and Specialty start open; the rest start folded', () => {
    expect(DEFAULT_OPEN).toMatchObject({ date: true, type: true, specialty: true, format: false, location: false, price: false, society: false, other: false })
    expect(render('date')).toContain('aria-expanded="true"')
    expect(render('format')).toContain('aria-expanded="false"')
  })

  it('a section holding an active filter starts open, with a dot and a screen-reader note', () => {
    const html = render('format', true)
    expect(html).toContain('aria-expanded="true"')
    expect(html).toContain('bg-brand')
    expect(text(html)).toContain('(filter on)')
    expect(render('format')).not.toContain('bg-brand')
  })

  it('the header button controls the body by id; a folded body is inert; header is at least 44 px on touch and 36 px on desktop', () => {
    const html = render('format')
    const controls = html.match(/aria-controls="([^"]+)"/)?.[1]
    expect(controls).toBeTruthy()
    expect(html).toContain(`id="${controls}"`)
    expect(html).toMatch(/inert/)
    expect(render('date')).not.toMatch(/inert/)
    expect(html).toContain('min-h-11')
    expect(html).toContain('lg:min-h-9')
  })

  it('opens with grid rows 0fr to 1fr on --ease-out', () => {
    const html = render('date')
    expect(html).toContain('grid-rows-[0fr]')
    expect(html).toContain('data-[open=true]:grid-rows-[1fr]')
    expect(html).toContain('ease-(--ease-out)')
    expect(html).not.toContain('transition-all')
  })
})

describe('FilterControls head', () => {
  const render = (filters: DirectoryFilters, showTitle = true) =>
    renderToStaticMarkup(<FilterControls filters={filters} facets={null} onChange={noop} onClearAll={noop} showTitle={showTitle} />)

  it('shows nothing extra when no filter is active', () => {
    const html = render(f())
    expect(html).not.toContain('Clear all')
    expect(html).not.toContain('chip-bracket')
    expect(html).not.toContain('Active filters')
    expect(text(html)).toContain('Filters')
  })

  it('shows the bracketed count, Clear all and one removable chip per active choice', () => {
    const html = render(f({ datePreset: 'this-month', format: ['online'], specialty: ['oncology'] }))
    expect(html).toContain('chip-bracket')
    expect(text(html)).toMatch(/3\s*active/)
    expect(html).toContain('Clear all')
    expect(html).toContain('aria-label="Active filters"')
    for (const label of ['Remove filter: This month', 'Remove filter: Online', 'Remove filter: Oncology']) expect(html).toContain(label)
  })

  it('the phone sheet passes showTitle=false: no second "Filters" heading', () => {
    expect(render(f(), true)).toContain('<h2')
    expect(render(f(), false)).not.toContain('<h2')
  })

  it('has all eight sections and the summary for each', () => {
    const html = render(f({ datePreset: 'next-3-months', type: ['course', 'workshop'] }))
    for (const id of ['date', 'format', 'type', 'specialty', 'location', 'price', 'society', 'other']) expect(html).toContain(`data-section="${id}"`)
    expect(text(html)).toContain('Next 3 months')
    expect(text(html)).toContain('2 selected')
  })

  it('Location and Price are two-column grids with label over count; nothing is forced into one equal-width row', () => {
    const html = render(f())
    expect(html).toMatch(/grid w-full grid-cols-2[^"]*"[^>]*aria-label="Location"/)
    expect(html).toContain('aria-label="Price band"')
    expect(html.match(/grid w-full grid-cols-2/g)).toHaveLength(2)
    expect(html).not.toContain('flex-1 px-2')
  })
})

describe('ActiveFilterChips surfaces', () => {
  it('renders nothing with no filter', () => {
    expect(renderToStaticMarkup(<ActiveFilterChips filters={f()} onChange={noop} />)).toBe('')
  })
  it('the results copy hides from lg (the sidebar shows the same chips); the panel copy always shows', () => {
    const filters = f({ cpd: true })
    expect(renderToStaticMarkup(<ActiveFilterChips filters={filters} onChange={noop} />)).toContain('lg:hidden')
    const panel = renderToStaticMarkup(<ActiveFilterChips filters={filters} onChange={noop} surface="panel" />)
    expect(panel).not.toContain('lg:hidden')
    expect(panel).toContain('max-lg:h-11')
  })
})
