// Where the map engine's worker script lives. MapLibre 6 ships its worker as a separate, self-contained ES module
// (dist/maplibre-gl-worker.mjs) and finds it from its own `import.meta.url`, which a bundler rewrites, so the page
// tells it explicitly. `new URL('<package path>', import.meta.url)` is the bundler-native asset reference
// (webpack 5 and Turbopack both emit the file into /_next/static and return its URL). The worker is fetched only
// when the Atlas creates its map: no other page references this module. Only this file is emitted: maplibre-gl's own
// default-worker lookup, which made the bundler copy its whole dist folder, is neutralised at build time
// (maplibre-build-loader.cjs).
export function maplibreWorkerUrl(): string {
  return new URL('maplibre-gl/dist/maplibre-gl-worker.mjs', import.meta.url).toString()
}
