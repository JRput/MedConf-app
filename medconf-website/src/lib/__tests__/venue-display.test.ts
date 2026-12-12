import { describe, expect, it } from 'vitest'
import { formatVenue, formatVenueCard } from '../venue-display'
import { locationLine } from '../directory'

describe('formatVenue', () => {
  it('full row: name · address, city, country', () => {
    const v = formatVenue({ venue_name: 'Manchester Central', venue_address: 'Windmill Street', city: 'Manchester', country: 'United Kingdom' })
    expect(formatVenue({ venue_name: 'ExCeL', venue_address: 'Royal Victoria Dock', city: 'London', country: 'United Kingdom' }).text).toBe('ExCeL · Royal Victoria Dock, London, United Kingdom')
    expect(v.text).toBe('Manchester Central · Windmill Street, United Kingdom')
    expect(v.name).toBe('Manchester Central')
  })
  it('never repeats the city when the venue name contains it', () => {
    expect(formatVenue({ venue_name: 'Manchester Central', city: 'Manchester' }).text).toBe('Manchester Central')
    expect(formatVenue({ venue_name: 'Manchester Central', city: 'Manchester', country: 'United Kingdom' }).text).toBe('Manchester Central · United Kingdom')
  })
  it('address missing', () => {
    expect(formatVenue({ venue_name: 'ExCeL', venue_address: null, city: 'London', country: 'United Kingdom' }).text).toBe('ExCeL · London, United Kingdom')
    expect(formatVenue({ venue_name: 'ExCeL', city: 'London' }).text).toBe('ExCeL · London')
  })
  it('address already containing the city', () => {
    expect(formatVenue({ venue_name: 'ExCeL', venue_address: 'Royal Victoria Dock, London E16', city: 'London', country: 'UK' }).text)
      .toBe('ExCeL · Royal Victoria Dock, London E16, UK')
  })
  it('venue containing the city with a comma', () => {
    expect(formatVenue({ venue_name: 'Royal College of Physicians, London', city: 'London', country: 'United Kingdom' }).text)
      .toBe('Royal College of Physicians, London · United Kingdom')
  })
  it('venue that is only the city', () => {
    expect(formatVenue({ venue_name: 'Manchester', city: 'Manchester' }).text).toBe('Manchester')
  })
  it('whole words only (York is not inside New Yorkshire)', () => {
    expect(formatVenue({ venue_name: 'Yorkshire Hall', city: 'York' }).text).toBe('Yorkshire Hall · York')
  })
  it('no venue name: place only', () => {
    expect(formatVenue({ city: 'Leeds', country: 'United Kingdom' }).text).toBe('Leeds, United Kingdom')
    expect(formatVenue({}).text).toBe('')
  })
})

describe('formatVenueCard / locationLine', () => {
  it('card shows venue name, city with no address and no repeat', () => {
    expect(formatVenueCard({ venue_name: 'ExCeL', city: 'London' })).toBe('ExCeL, London')
    expect(formatVenueCard({ venue_name: 'Manchester Central', city: 'Manchester' })).toBe('Manchester Central')
  })
  it('locationLine: venue leads for in-person events', () => {
    expect(locationLine({ venueName: 'ExCeL', city: 'London', region: 'London', format: 'in_person' })).toBe('ExCeL, London')
  })
  it('locationLine: unchanged without a venue, online, multi-location, local centres', () => {
    expect(locationLine({ city: 'Leeds', region: 'Yorkshire', format: 'in_person' })).toBe('Leeds, Yorkshire')
    expect(locationLine({ venueName: 'Zoom', city: null, region: null, format: 'online' })).toBeNull()
    expect(locationLine({ venueName: 'X', city: 'A', region: null, format: 'in_person', scheduleType: 'sessions', locationCount: 12 })).toBe('12 locations')
    expect(locationLine({ venueName: 'X', city: 'A', region: null, format: 'in_person', scheduleType: 'local_centres', locationCount: 90 })).toBeNull()
  })
})
