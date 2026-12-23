// Small hand-made atlas_data() payloads for the Atlas tests.
import type { AtlasRaw, AtlasRawEvent, AtlasRawSession } from '@/lib/atlas/data'

export const GENERATED = '2026-12-23'

export const PLACES = {
  london: { city: 'London', country: 'United Kingdom', lat: 51.5074, lon: -0.1278 },
  leeds: { city: 'Leeds', country: 'United Kingdom', lat: 53.8008, lon: -1.5491 },
  paris: { city: 'Paris', country: 'France', lat: 48.8566, lon: 2.3522 },
  lyon: { city: 'Lyon', country: 'France', lat: 45.764, lon: 4.8357 },
  boston: { city: 'Boston', country: 'United States', lat: 42.3601, lon: -71.0589 },
  nowhere: { city: 'Atlantis', country: 'United Kingdom', lat: null, lon: null },
  nocountry: { city: 'East Malling', country: null, lat: 51.2878, lon: 0.4396 },
} as const

let nextId = 1

export function ev(over: Partial<AtlasRawEvent> & { at?: keyof typeof PLACES | null } = {}): AtlasRawEvent {
  const { at = 'london', ...rest } = over
  const place = at ? PLACES[at] : null
  return {
    id: nextId++,
    name: `Event ${nextId}`,
    specialty: 'Cardiology',
    type: 'conference',
    start: '2027-03-10',
    end: '2027-03-12',
    format: 'in_person',
    city: place?.city ?? null,
    region: null,
    country: place?.country ?? null,
    lat: place?.lat ?? null,
    lon: place?.lon ?? null,
    society: 'ESC',
    sourceShortName: 'esc',
    cpd: true,
    cpdPoints: 12,
    abstractOpen: false,
    abstractDeadline: null,
    abstractNote: null,
    priceBand: '300-500',
    priceFrom: 350,
    priceCurrency: 'EUR',
    nextEarlyBird: null,
    nonClinical: false,
    flagship: false,
    onDemand: false,
    scheduleType: null,
    locationCount: null,
    mayBeCancelled: false,
    organiserUrl: 'https://organiser.example/event',
    ...rest,
  }
}

export function session(courseId: number, at: keyof typeof PLACES, start = '2027-02-01'): AtlasRawSession {
  const p = PLACES[at]
  return { id: nextId++, courseId, start, end: start, city: p.city, region: null, country: p.country, lat: p.lat, lon: p.lon }
}

export function raw(events: AtlasRawEvent[], sessions: AtlasRawSession[] = []): AtlasRaw {
  return { generated: GENERATED, events, sessions }
}
