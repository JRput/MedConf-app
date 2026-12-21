// src/components/home/Graticule.tsx
//
// The hero backdrop the owner picked (21 Dec 2026): very faint latitude/longitude lines continuing the globe's grid
// across the hero. The line work is a static file (public/graticule.svg) used as a CSS mask over a brand-coloured
// layer, so the ~8 KB of path data is not repeated in the page's RSC payload and the tint follows light/dark. The
// disc mask / fade toward the headline lives in home.module.css; hidden below 768 px. Decorative: aria-hidden.

export function Graticule({ className }: { className?: string }) {
  return <div className={className} aria-hidden="true" />
}
