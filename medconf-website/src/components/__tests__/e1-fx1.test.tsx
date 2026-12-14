// UX Brief E §1 review fixes (E1-FX1): home-region placeholders, For you notice copy.
import { describe, it, expect } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { HomeRegionField, chooseWhere } from '@/components/account/HomeRegionField'
import { ForYouNotice, ForYouEmpty } from '@/components/directory/ForYouNotice'
import { forYouSummary, EMPTY_BASIS } from '@/lib/for-you'

describe('HomeRegionField: no silent default region / country', () => {
  it('"In the UK" / "Outside the UK" leave the place unset until an explicit choice', () => {
    expect(chooseWhere('uk')).toEqual({ pending: 'uk', place: { kind: 'none' } })
    expect(chooseWhere('abroad')).toEqual({ pending: 'abroad', place: { kind: 'none' } })
    expect(chooseWhere('none')).toEqual({ pending: null, place: { kind: 'none' } })
  })
  it('the region and country selects offer a placeholder first and select only the saved value', () => {
    const uk = renderToStaticMarkup(<HomeRegionField value={{ kind: 'uk', region: 'London' }} onChange={() => {}} />)
    expect(uk).toContain('Choose a region')
    expect(uk.indexOf('Choose a region')).toBeLessThan(uk.indexOf('UK — '))
    expect(uk).toMatch(/<option value="London" selected/)
    const ab = renderToStaticMarkup(<HomeRegionField value={{ kind: 'abroad', country: 'France' }} onChange={() => {}} />)
    expect(ab).toContain('Choose a country')
    expect(ab).toMatch(/<option value="France" selected/)
    const none = renderToStaticMarkup(<HomeRegionField value={{ kind: 'none' }} onChange={() => {}} />)
    expect(none).not.toContain('Choose a region')
  })
})

describe('For you notice copy', () => {
  const s = forYouSummary({ ...EMPTY_BASIS, societies: ['RCP'] })
  it('does not tell a user without a main specialty (or who chose Other) to "add your specialty"', () => {
    const html = renderToStaticMarkup(<ForYouNotice summary={s} />)
    expect(html).not.toContain('Add your specialty')
    expect(html).toContain('Add more interests')
  })
  it('the empty state asks for "a specialty", not "your specialty"', () => {
    expect(renderToStaticMarkup(<ForYouEmpty />)).not.toContain('Add your specialty')
  })
})
