// src/lib/admin/restricted-sources.ts
// The one list of organisers whose site rules (terms of use or robots.txt) do not allow automated readers or AI
// tools. Shown on /admin/sources, "Site rules" tab. Add an entry here whenever a source is paused, left out or
// partly skipped for that reason. Sites that merely BLOCK us (Cloudflare, log-in walls) are a different problem and
// belong in DIFFICULT_SOURCES.md.
import type { SourceHealthRow } from './source-health'

/** whole = we should not read the site; part = only some pages or a second site; check = found in research, never added. */
export type RestrictionScope = 'whole' | 'part' | 'check'
export type RestrictionRule = 'terms' | 'robots' | 'both'

export interface RestrictedSource {
  /** scraper_sources.id, or null when the source was never added. */
  sourceId: number | null
  name: string
  site: string
  scope: RestrictionScope
  rule: RestrictionRule
  /** What the site says, in plain English. */
  reason: string
  /** What the directory does about it. */
  action: string
  /**
   * Events that carry the "not scrapable" icon for admins: 'all' of the source's events, or only these ids.
   * Leave out when nothing is missing from the events (the details come from another site that allows us).
   */
  marks?: 'all' | readonly number[]
  /** ISO date the rule was last read. */
  checkedOn: string
}

export const RULE_LABEL: Record<RestrictionRule, string> = {
  terms: 'Terms of use',
  robots: 'Robots file',
  both: 'Terms and robots file',
}

export const SCOPE_ORDER: RestrictionScope[] = ['whole', 'part', 'check']
export const SCOPE_TITLE: Record<RestrictionScope, string> = {
  whole: 'Whole site not allowed',
  part: 'Some pages not allowed',
  check: 'Never added, rule still to be confirmed',
}
export const SCOPE_NOTE: Record<RestrictionScope, string> = {
  whole: 'These should stay switched off unless the organiser gives permission or a feed.',
  part: 'These are still read, except for the pages named here.',
  check: 'Found while researching new sources. Confirm the rule before adding any of them.',
}

export const RESTRICTED_SOURCES: readonly RestrictedSource[] = [
  {
    sourceId: 105, name: 'AUA (American Urological Association)', site: 'auanet.org', scope: 'whole', rule: 'terms',
    reason: 'The page says AUA content may not be used with bots or AI tools.',
    action: 'Paused since 22 December 2026. Events already listed stay until their date passes.', marks: 'all', checkedOn: '2026-12-22',
  },
  {
    sourceId: 90, name: 'DDW (Digestive Disease Week)', site: 'ddw.org', scope: 'whole', rule: 'robots',
    reason: 'The site tells automated readers to stay out.',
    action: 'Paused since 22 December 2026. Events already listed stay until their date passes.', marks: 'all', checkedOn: '2026-12-22',
  },
  {
    sourceId: null, name: 'World Heart Federation', site: 'world-heart-federation.org', scope: 'whole', rule: 'terms',
    reason: 'The terms say nobody may use, copy or pass on any material from the site without its written permission.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'ANZAOMS (oral and maxillofacial surgeons, Australia and New Zealand)', site: 'anzaoms.org', scope: 'whole', rule: 'terms',
    reason: 'The terms allow personal, non-commercial use only, and no links to the site without permission.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'HGSA (Human Genetics Society of Australasia)', site: 'hgsa.org.au', scope: 'whole', rule: 'terms',
    reason: 'The terms allow personal, non-commercial use only, and no links to the site without permission.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'IMSANZ (Internal Medicine Society of Australia and New Zealand)', site: 'imsanz.org.au', scope: 'whole', rule: 'terms',
    reason: 'The terms allow personal, non-commercial use only, and no links to the site without permission.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'AAMC (Association of American Medical Colleges)', site: 'aamc.org', scope: 'whole', rule: 'terms',
    reason: 'The terms bar collecting content or opening the site by automated means such as bots, robots, spiders or scrapers.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'World Institute of Pain', site: 'worldinstituteofpain.org', scope: 'whole', rule: 'terms',
    reason: 'The terms bar any robot, spider or other automatic means of opening the site.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'SIVA (Society for Intravenous Anaesthesia)', site: 'siva.ac.uk', scope: 'whole', rule: 'terms',
    reason: 'The terms allow copying for personal use or study only, no commercial use and no links to the site, without written permission.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'NATA (patient blood management, haemostasis and thrombosis)', site: 'nataonline.com', scope: 'whole', rule: 'terms',
    reason: 'The terms allow personal, non-commercial use only, and no links to the site without permission.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'AACB (Australasian Association for Clinical Biochemistry and Laboratory Medicine)', site: 'aacb.asn.au', scope: 'whole', rule: 'terms',
    reason: 'The terms prohibit reproduction, distribution and any use beyond viewing, and allow no links to the site without permission.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'SIRS (Schizophrenia International Research Society)', site: 'schizophreniaresearchsociety.org', scope: 'whole', rule: 'terms',
    reason: 'The terms bar systematic or automated data collection, scraping and data mining named, without written consent.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'Abdominal Wall Reconstruction Europe (Mark Allen Group)', site: 'awreurope.com', scope: 'whole', rule: 'terms',
    reason: 'Its organiser, Mark Allen Group, reserves all rights, including those for text and data mining and AI training, and bars commercial use.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: null, name: 'International Congress on Peer Review (American Medical Association)', site: 'peerreviewcongress.org', scope: 'whole', rule: 'terms',
    reason: 'All rights are reserved, including those for text and data mining and AI training; its organiser, the American Medical Association, allows no copying without written consent.',
    action: 'Never added. Left out on 1 January 2027.', checkedOn: '2027-01-01',
  },
  {
    sourceId: 140, name: 'AAN (American Academy of Neurology)', site: 'aan.com', scope: 'whole', rule: 'both',
    reason: 'The terms ban any automated access and AI use without written consent. The robots file also shuts out AI crawlers.',
    action: 'Left out since 23 October 2026.', checkedOn: '2026-10-22',
  },
  {
    sourceId: 141, name: 'AAD (American Academy of Dermatology)', site: 'aad.org', scope: 'whole', rule: 'terms',
    reason: 'The terms do not allow content to go into other databases or AI models without credit, or for commercial use, unless AAD gives written permission.',
    action: 'Left out since 23 October 2026.', checkedOn: '2026-10-22',
  },
  {
    sourceId: 142, name: 'CNS (Congress of Neurological Surgeons)', site: 'cns.org', scope: 'whole', rule: 'terms',
    reason: 'The terms do not allow content to be copied into other apps, bots or websites, including AI tools.',
    action: 'Left out since 23 October 2026.', checkedOn: '2026-10-22',
  },
  {
    sourceId: null, name: 'AAO-HNSF (American Academy of Otolaryngology)', site: 'entnet.org', scope: 'whole', rule: 'both',
    reason: 'The terms do not allow content to be passed to software, bots or AI tools. The robots file also shuts out AI crawlers.',
    action: 'Never added.', checkedOn: '2026-12-02',
  },
  {
    sourceId: null, name: 'American College of Surgeons, Clinical Congress', site: 'facs.org', scope: 'whole', rule: 'terms',
    reason: 'A notice on the site bars use of its content in outside tools, including AI, without written permission.',
    action: 'Never added.', checkedOn: '2026-12-13',
  },
  {
    sourceId: 60, name: 'ERS (European Respiratory Society)', site: 'channel.ersnet.org', scope: 'part', rule: 'robots',
    reason: 'Six academy and virtual school events keep their prices on pages the robots file asks automated readers not to open. AI crawlers are asked to stay off the whole site.',
    action: 'Those six show no price and link to ERS. Everything else is read by the ordinary scraper, never by Haiku.',
    marks: [3617, 2669, 4230, 4231, 4638, 5994], checkedOn: '2026-12-22',
  },
  {
    sourceId: 169, name: 'Diabetes UK Professional Conference', site: 'dukpc.diabetes.org.uk', scope: 'part', rule: 'terms',
    reason: 'The conference site is run by Haymarket, whose terms ban scraping, bots and AI use without written consent.',
    action: 'The conference site is never opened, so there are no prices. Dates and city come from the main Diabetes UK site.', marks: 'all', checkedOn: '2026-12-02',
  },
  {
    sourceId: 165, name: 'EHA Congress', site: 'congress.ehaweb.org', scope: 'part', rule: 'robots',
    reason: 'The robots file on the congress site shuts out all automated readers.',
    action: 'The congress site is never opened. Details come from ehaweb.org.', checkedOn: '2026-11-14',
  },
  {
    sourceId: 162, name: 'ESGE Days', site: 'esge.com', scope: 'part', rule: 'terms',
    reason: 'The terms on the society site do not allow automated access.',
    action: 'The society site is never opened. Details come from esgedays.org.', checkedOn: '2026-11-14',
  },
  {
    sourceId: 157, name: 'IMCAS', site: 'imcas.com', scope: 'part', rule: 'robots',
    reason: 'The robots file does not allow the registration pages.',
    action: 'Events are listed without prices.', marks: 'all', checkedOn: '2026-11-09',
  },
  {
    sourceId: 150, name: 'BSPED Annual Meeting', site: 'bsped.org.uk', scope: 'part', rule: 'robots',
    reason: 'Registration is on a separate booking site whose robots file shuts out all automated readers.',
    action: 'The meeting is listed without prices or venue.', marks: 'all', checkedOn: '2026-11-09',
  },
  {
    sourceId: null, name: 'ABCD (Association of British Clinical Diabetologists)', site: 'abcd.care', scope: 'check', rule: 'robots',
    reason: 'Events pages are open to general readers, but AI crawlers are shut out.', action: 'Not added.', checkedOn: '2026-12-11',
  },
  {
    sourceId: null, name: 'British Transplantation Society', site: 'bts.org.uk', scope: 'check', rule: 'robots',
    reason: 'Events pages are open to general readers, but AI crawlers are shut out.', action: 'Not added.', checkedOn: '2026-12-11',
  },
  {
    sourceId: null, name: 'MedTribe', site: 'medtribe.com', scope: 'check', rule: 'robots',
    reason: 'AI crawlers are shut out of the whole site.', action: 'Not added.', checkedOn: '2026-12-11',
  },
  {
    sourceId: null, name: 'BAOMS (oral and maxillofacial surgeons)', site: 'baoms.org.uk', scope: 'check', rule: 'robots',
    reason: 'The robots file seems to shut out everyone, but only part of it could be read.', action: 'Not added.', checkedOn: '2026-12-11',
  },
  {
    sourceId: null, name: 'British Nuclear Medicine Society', site: 'bnms.org.uk', scope: 'check', rule: 'robots',
    reason: 'The events page was refused to Claude. It is not clear whether that covers all automated readers.', action: 'Not added.', checkedOn: '2026-12-11',
  },
  {
    sourceId: null, name: 'Academy of Medical Educators', site: 'medicaleducators.org', scope: 'check', rule: 'robots',
    reason: 'The site was refused to Claude. It is not clear whether that covers all automated readers.', action: 'Not added.', checkedOn: '2026-12-11',
  },
  {
    sourceId: null, name: 'Scottish Perioperative Medicine Society', site: 'spoms.org.uk', scope: 'check', rule: 'robots',
    reason: 'The site was refused to Claude. It is not clear whether that covers all automated readers.', action: 'Not added.', checkedOn: '2026-12-11',
  },
]

export type RestrictionStatus = { label: string; tone: 'success' | 'warning' | 'neutral' }

/** Status from the live scraper switch, so a "whole site" source that is still switched on stands out. */
export function restrictionStatus(entry: RestrictedSource, rows: readonly SourceHealthRow[]): RestrictionStatus {
  if (entry.sourceId === null) return { label: 'Not added', tone: 'neutral' }
  const row = rows.find((r) => r.sourceId === entry.sourceId)
  if (!row) return { label: 'Status not loaded', tone: 'neutral' }
  if (!row.isActive) return { label: 'Switched off', tone: 'neutral' }
  return entry.scope === 'whole' ? { label: 'Still switched on', tone: 'warning' } : { label: 'Partly read', tone: 'success' }
}

/** The entry behind an event's "not scrapable" icon, or null when the event is read normally. */
export function restrictionForEvent(sourceId: number | null | undefined, conferenceId: number): RestrictedSource | null {
  if (sourceId == null) return null
  return (
    RESTRICTED_SOURCES.find(
      (e) => e.sourceId === sourceId && (e.marks === 'all' || (Array.isArray(e.marks) && e.marks.includes(conferenceId)))
    ) ?? null
  )
}
