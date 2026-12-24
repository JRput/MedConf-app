// Atlas engine settings: ONE place for the map style, zoom limits and the approved motion values
// (UX_ROADMAP/ATLAS_PLAN.md §3, §6, §11; mockup atlas-mockup/index.html "Config").
//
// The tile/style source lives ONLY here (a guard test checks no other file names the tile host), so plan B
// (a self-hosted Protomaps file) is a one-line change.

/** OpenFreeMap "Positron" style (OpenStreetMap data, OpenMapTiles schema, free, no key). Restyled in MediCon colours. */
export const ATLAS_STYLE_URL = 'https://tiles.openfreemap.org/styles/positron'

/** Credit for the place positions (GeoNames cities1000, CC BY 4.0). The tile credit comes from the style itself. */
export const GEONAMES_CREDIT_HTML = 'Places: <a href="https://www.geonames.org/" target="_blank" rel="noopener noreferrer">GeoNames</a>'

/** Below this zoom one pin per country; above it city pins and clusters. Cross-fade across ± COUNTRY_FADE. */
export const COUNTRY_ZOOM = 2.75
export const COUNTRY_FADE = 0.2

/** Idle spin: degrees of longitude per second, only at or below this zoom, resuming this long after the last touch. */
export const SPIN_DEG_PER_S = 2.4
export const SPIN_MAX_ZOOM = 3.2
export const SPIN_RESUME_MS = 5000

export const MIN_ZOOM = 0
export const MAX_ZOOM = 14

/** City clusters: merge radius (px) and the last zoom at which cities merge. */
export const CLUSTER_RADIUS = 40
export const CLUSTER_MAX_ZOOM = 6

/**
 * Country pins: only touching neighbours merge, and only at the widest views (zoom ≤ 2). These are the phone values
 * (and the floor everywhere). On wider screens the start view sits at zoom 1.9–2.6, where 22 px leaves western
 * Europe's pins and badges on top of each other, so the merge radius follows the computed start zoom
 * (lib/atlas/camera.ts countryClusterOptions): neighbours closer than COUNTRY_MERGE_PX on screen at the start view
 * merge. MapLibre clusters per whole tile zoom (it rounds clusterMaxZoom), so the merge zoom stays a whole number
 * below COUNTRY_ZOOM.
 */
export const COUNTRY_CLUSTER_RADIUS = 22
export const COUNTRY_CLUSTER_MAX_ZOOM = 2
/** Wide screens: on-screen distance (px) under which country pins merge at the start view (badge + pin width). */
export const COUNTRY_MERGE_PX = 64

/** Start view: the Atlantic, so the Americas and Europe both show (the globe is fitted to the screen). */
export const HOME_CENTER: [number, number] = [-22, 33]

/** The hairline rim is drawn while the whole globe is visible. */
export const RIM_MAX_ZOOM = 4.6

/** Camera timings (ms). Keyboard-initiated moves and reduced motion never animate. */
export const CLUSTER_ZOOM_MS = 450
export const FLY_MS = 1100

/** Pins render at this backing-store ratio (sharp on 3x phones without bloating desktop memory). */
export const PIN_PIXEL_RATIO_MAX = 3
