// Twitter / X card image: the same picture as the Open Graph one. The config exports must sit in this file as literals
// (Next reads them statically), so only the renderer and the alt text are shared.
export { default, alt } from './opengraph-image'
export const size = { width: 1200, height: 630 }
export const contentType = 'image/png'
