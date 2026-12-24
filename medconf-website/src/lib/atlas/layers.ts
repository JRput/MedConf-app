// Which Atlas layer Escape closes (pure). Escape closes ONE layer: the top-most open one (ATLAS-B2 §1, plan §11).
// Menus, the More filters drawer and the Add to calendar menu are Radix layers that close themselves on Escape and
// mark the event handled (defaultPrevented); the page's own handler then does nothing. They are still listed here so
// the order is written down in one place. 'fullscreen' is the bottom-most: with nothing else open, Escape leaves it
// (only where the browser lets the page see Escape, see fullscreen.ts).

export type AtlasLayer = 'menu' | 'drawer' | 'search' | 'consent' | 'popup' | 'panel' | 'near' | 'fullscreen'

/** Top-most first. */
export const LAYER_ORDER: readonly AtlasLayer[] = ['menu', 'drawer', 'search', 'consent', 'popup', 'panel', 'near', 'fullscreen']

export function topLayer(open: Partial<Record<AtlasLayer, boolean>>): AtlasLayer | null {
  return LAYER_ORDER.find((l) => open[l]) ?? null
}
