// Escape closes the top-most layer, one at a time.
import { describe, expect, it } from 'vitest'
import { LAYER_ORDER, topLayer } from '@/lib/atlas/layers'

describe('Escape layering', () => {
  it('closes the top-most open layer first', () => {
    expect(topLayer({})).toBeNull()
    expect(topLayer({ near: true })).toBe('near')
    expect(topLayer({ near: true, panel: true })).toBe('panel')
    expect(topLayer({ near: true, panel: true, popup: true })).toBe('popup')
    expect(topLayer({ panel: true, popup: true, consent: true })).toBe('consent')
    expect(topLayer({ consent: true, search: true })).toBe('search')
    expect(topLayer({ search: true, drawer: true })).toBe('drawer')
    expect(topLayer({ drawer: true, menu: true, near: true })).toBe('menu')
  })

  it('pressing Escape repeatedly peels the layers in order', () => {
    const open: Partial<Record<(typeof LAYER_ORDER)[number], boolean>> = { search: true, popup: true, panel: true, near: true }
    const closed: string[] = []
    for (let l = topLayer(open); l; l = topLayer(open)) {
      closed.push(l)
      open[l] = false
    }
    expect(closed).toEqual(['search', 'popup', 'panel', 'near'])
  })

  it("'fullscreen' is the bottom-most layer: Escape leaves it only when nothing else is open", () => {
    expect(LAYER_ORDER[LAYER_ORDER.length - 1]).toBe('fullscreen')
    expect(topLayer({ fullscreen: true })).toBe('fullscreen')
    for (const l of LAYER_ORDER.filter((x) => x !== 'fullscreen')) {
      expect(topLayer({ fullscreen: true, [l]: true })).toBe(l)
    }
  })
})
