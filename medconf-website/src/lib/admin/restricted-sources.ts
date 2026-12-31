// src/lib/admin/restricted-sources.ts
// The one list of organisers whose site rules (terms of use or robots.txt) do not allow automated readers or AI
// tools. Shown on /admin/sources, "Not allowed" tab. Add an entry here whenever a source is paused, left out or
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
    sourceId: 43, name: 'IAS (International AIDS Society)', site: 'iasociety.org', scope: 'whole', rule: 'terms',
    reason: 'The terms say you will not open the site by automated means, whether through a bot, a script or otherwise.',
    action: 'Still read by the ordinary scraper, never by Haiku. Waiting for a decision on pausing it.', checkedOn: '2026-12-29',
  },
  {
    sourceId: 96, name: 'ACOG Annual Meeting', site: 'acog.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.",
    action: 'Still read by the ordinary scraper, never by Haiku. Waiting for a decision on pausing it.', checkedOn: '2026-12-29',
  },
  {
    sourceId: 106, name: 'AAO (American Academy of Ophthalmology)', site: 'aao.org', scope: 'whole', rule: 'terms',
    reason: 'The terms bar web crawlers and bots, and bar putting the content into AI tools without permission.',
    action: 'Switched off. It has never been read.', checkedOn: '2026-12-29',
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
    sourceId: null, name: 'ABCD (Association of British Clinical Diabetologists)', site: 'abcd.care', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the whole site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'British Transplantation Society', site: 'bts.org.uk', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the whole site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'APAGBI (Association of Paediatric Anaesthetists)', site: 'apagbi.org.uk', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the whole site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: "Obstetric Anaesthetists' Association", site: 'oaa-anaes.ac.uk', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the whole site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Society of Occupational Medicine', site: 'som.org.uk', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the whole site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'ASME (Association for the Study of Medical Education)', site: 'asme.org.uk', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the whole site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Irish Association for Emergency Medicine', site: 'iaem.ie', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the whole site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Scottish Perioperative Medicine Society', site: 'spoms.org.uk', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the whole site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'MedTribe', site: 'medtribe.com', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the whole site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'British Nuclear Medicine Society', site: 'bnms.org.uk', scope: 'whole', rule: 'robots',
    reason: 'The robots file tells every automated reader to stay off the whole site.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Academy of Medical Educators', site: 'medicaleducators.org', scope: 'whole', rule: 'robots',
    reason: 'The robots file tells every automated reader to stay off the whole site.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'BAPIO (British Association of Physicians of Indian Origin)', site: 'bapio.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'British Association for Psychopharmacology', site: 'bap.org.uk', scope: 'whole', rule: 'robots',
    reason: 'The robots file tells every automated reader to stay off the site.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Trauma Care', site: 'traumacare.org.uk', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'UK Hospital at Home Society', site: 'hospitalathome.org.uk', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'American Congress of Rehabilitation Medicine', site: 'acrm.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'American Gastroenterological Association', site: 'gastro.org', scope: 'whole', rule: 'robots',
    reason: 'The robots file tells every automated reader to stay off the site.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Asia Oceania Federation of Nuclear Medicine and Biology', site: 'aofnmb.org', scope: 'check', rule: 'robots',
    reason: "The robots file names OpenAI's crawler (GPTBot) and tells it to stay out. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Canadian Ophthalmological Society', site: 'cos-sco.ca', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'CardioVascular Research Foundation (Korea) - TCTAP', site: 'cvrf.org', scope: 'whole', rule: 'robots',
    reason: 'The robots file tells every automated reader to stay off the site.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Centre for Arab Genomic Studies (Pan Arab Human Genetics Conference)', site: 'cags.org.ae', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Confederacion Latinoamericana de Sociedades de Anestesiologia (CLASA)', site: 'anestesiaclasa.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'European Association of Oral Medicine (EAOM)', site: 'eaom.eu', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'European Bifurcation Club (EBC)', site: 'bifurc.eu', scope: 'whole', rule: 'terms',
    reason: 'The terms say users must not crawl or scrape the service.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'European Congenital Heart Surgeons Association', site: 'echsa.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'European Laryngological Society (ELS)', site: 'elsoc.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Federation of Infectious Diseases Societies of Southern Africa (FIDSSA)', site: 'fidssa.co.za', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'International Congress on Autoimmunity (Kenes)', site: 'autoimmunity.kenes.com', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'International Federation of Human Genetics Societies (ICHG)', site: 'ifhgs.org', scope: 'whole', rule: 'robots',
    reason: 'The robots file tells every automated reader to stay off the site.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'International Menopause Society', site: 'imsociety.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'International Parkinson and Movement Disorder Society', site: 'movementdisorders.org', scope: 'whole', rule: 'terms',
    reason: 'The terms say users must not use any robot or other automated tool to open the site.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Latin American Society for Pediatric Gastroenterology, Hepatology and Nutrition', site: 'laspghan.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Paediatric Research in Emergency Departments International Collaborative (PREDICT)', site: 'predict.org.au', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. Ordinary readers are allowed.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Society for Inherited Metabolic Disorders', site: 'simd.org', scope: 'whole', rule: 'robots',
    reason: 'The robots file tells every automated reader to stay off the site.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'AMEE (medical education)', site: 'amee.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'European Cystic Fibrosis Society', site: 'ecfs.eu', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'WONCA Europe', site: 'woncaeurope.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'EASD (European Association for the Study of Diabetes)', site: 'easd.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'EACTS (European Association for Cardio-Thoracic Surgery)', site: 'eacts.org', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: "European Paediatric Surgeons' Association", site: 'eupsa.eu', scope: 'whole', rule: 'robots',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Society of Gynecologic Oncology', site: 'sgo.org', scope: 'whole', rule: 'both',
    reason: "The robots file names AI crawlers, including Claude's, and tells them to stay off the site. The terms also ban automated readers.", action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'Paediatric Critical Care Society', site: 'pccsociety.uk', scope: 'whole', rule: 'terms',
    reason: 'The terms ban automated readers.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'European Society of Coloproctology', site: 'escp.eu.com', scope: 'whole', rule: 'terms',
    reason: 'The terms ban automated readers.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'EUROSPINE', site: 'eurospine.org', scope: 'whole', rule: 'terms',
    reason: 'The terms ban automated readers.', action: 'Never added.', checkedOn: '2026-12-29',
  },
  {
    sourceId: null, name: 'American Society of Plastic Surgeons', site: 'plasticsurgery.org', scope: 'whole', rule: 'terms',
    reason: 'The terms ban automated readers.', action: 'Never added.', checkedOn: '2026-12-29',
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
