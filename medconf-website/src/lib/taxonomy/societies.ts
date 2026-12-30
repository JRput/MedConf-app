// src/lib/taxonomy/societies.ts
//
// Map from `scraper_sources.society` short code → display metadata.
// Pulled from a live read of `scraper_sources` (44 active rows, ids 1-45
// skipping 40) on 2026-10-02 via the public anon-key SELECT — the table has
// a public-read RLS policy (see supabase_schema.sql's "Anyone can view
// scraper sources"). Several sources share one society code (RCEM has 3
// rows, RCSEng 2, RCOG 2, RCR 2, ASCO 2, ESGO 2) — this map is keyed by
// the society code, not the source row, which is exactly what lets the
// directory fold them into one filter chip (the pattern `useConferences.ts`
// already uses for `society` vs `sourceId`).
//
// When a new source is onboarded (see extractors/PLAYBOOK.md), add its
// `society` code here too, or it'll render with no full name / grouping in
// the society filter until this file is updated.

export type SocietyKind = 'royal-college' | 'faculty' | 'specialist' | 'international' | 'defence' | 'other'

export interface SocietyInfo {
  short: string
  name: string
  kind: SocietyKind
  country: string // ISO-ish short label; 'International' for multi-country societies
}

export const SOCIETIES: Record<string, SocietyInfo> = {
  RCGP: { short: 'RCGP', name: 'Royal College of General Practitioners', kind: 'royal-college', country: 'UK' },
  RCSEng: { short: 'RCSEng', name: 'Royal College of Surgeons of England', kind: 'royal-college', country: 'UK' },
  RSM: { short: 'RSM', name: 'Royal Society of Medicine', kind: 'specialist', country: 'UK' },
  RCP: { short: 'RCP', name: 'Royal College of Physicians', kind: 'royal-college', country: 'UK' },
  RCEM: { short: 'RCEM', name: 'Royal College of Emergency Medicine', kind: 'royal-college', country: 'UK' },
  RCOG: { short: 'RCOG', name: 'Royal College of Obstetricians and Gynaecologists', kind: 'royal-college', country: 'UK' },
  RCR: { short: 'RCR', name: 'Royal College of Radiologists', kind: 'royal-college', country: 'UK' },
  BOPA: { short: 'BOPA', name: 'British Oncology Pharmacy Association', kind: 'specialist', country: 'UK' },
  BTOG: { short: 'BTOG', name: 'British Thoracic Oncology Group', kind: 'specialist', country: 'UK' },
  ASCO: { short: 'ASCO', name: 'American Society of Clinical Oncology', kind: 'international', country: 'US' },
  ESMO: { short: 'ESMO', name: 'European Society for Medical Oncology', kind: 'international', country: 'International' },
  AACR: { short: 'AACR', name: 'American Association for Cancer Research', kind: 'international', country: 'US' },
  ESTRO: { short: 'ESTRO', name: 'European Society for Radiotherapy and Oncology', kind: 'international', country: 'International' },
  SABCS: { short: 'SABCS', name: 'San Antonio Breast Cancer Symposium', kind: 'international', country: 'US' },
  ESGO: { short: 'ESGO', name: 'European Society of Gynaecological Oncology', kind: 'international', country: 'International' },
  SITC: { short: 'SITC', name: 'Society for Immunotherapy of Cancer', kind: 'international', country: 'US' },
  ALSG: { short: 'ALSG', name: 'Advanced Life Support Group', kind: 'specialist', country: 'UK' },
  RCPSG: { short: 'RCPSG', name: 'Royal College of Physicians and Surgeons of Glasgow', kind: 'royal-college', country: 'UK' },
  RCPath: { short: 'RCPath', name: 'Royal College of Pathologists', kind: 'royal-college', country: 'UK' },
  RCPsych: { short: 'RCPsych', name: 'Royal College of Psychiatrists', kind: 'royal-college', country: 'UK' },
  RCSEd: { short: 'RCSEd', name: 'Royal College of Surgeons of Edinburgh', kind: 'royal-college', country: 'UK' },
  'Resus Council UK': { short: 'Resus Council UK', name: 'Resuscitation Council UK', kind: 'specialist', country: 'UK' },
  RCPE: { short: 'RCPE', name: 'Royal College of Physicians of Edinburgh', kind: 'royal-college', country: 'UK' },
  RCPCH: { short: 'RCPCH', name: 'Royal College of Paediatrics and Child Health', kind: 'royal-college', country: 'UK' },
  RCOphth: { short: 'RCOphth', name: 'Royal College of Ophthalmologists', kind: 'royal-college', country: 'UK' },
  FPH: { short: 'FPH', name: 'Faculty of Public Health', kind: 'faculty', country: 'UK' },
  FOM: { short: 'FOM', name: 'Faculty of Occupational Medicine', kind: 'faculty', country: 'UK' },
  FPM: { short: 'FPM', name: 'Faculty of Pharmaceutical Medicine', kind: 'faculty', country: 'UK' },
  ESC: { short: 'ESC', name: 'European Society of Cardiology', kind: 'international', country: 'International' },
  ACPGBI: { short: 'ACPGBI', name: 'Association of Coloproctology of Great Britain and Ireland', kind: 'specialist', country: 'UK' },
  ASGBI: { short: 'ASGBI', name: 'Association of Surgeons of Great Britain and Ireland', kind: 'specialist', country: 'UK' },
  CoSRH: { short: 'CoSRH', name: 'College of Sexual and Reproductive Healthcare', kind: 'specialist', country: 'UK' },
  FICM: { short: 'FICM', name: 'Faculty of Intensive Care Medicine', kind: 'faculty', country: 'UK' },
  ARVO: { short: 'ARVO', name: 'Association for Research in Vision and Ophthalmology', kind: 'international', country: 'US' },
  IAS: { short: 'IAS', name: 'International AIDS Society', kind: 'international', country: 'International' },
  MDDUS: { short: 'MDDUS', name: 'Medical and Dental Defence Union of Scotland', kind: 'defence', country: 'UK' },
  MDU: { short: 'MDU', name: 'Medical Defence Union', kind: 'defence', country: 'UK' },
  RCoA: { short: 'RCoA', name: 'Royal College of Anaesthetists', kind: 'royal-college', country: 'UK' },
  // Wave 2a/2b (2026-10-03)
  BAETS: { short: 'BAETS', name: 'British Association of Endocrine and Thyroid Surgeons', kind: 'specialist', country: 'UK' },
  AANS: { short: 'AANS', name: 'American Association of Neurological Surgeons', kind: 'international', country: 'US' },
  AAGL: { short: 'AAGL', name: 'AAGL — Advancing Minimally Invasive Gynecology Worldwide', kind: 'international', country: 'US' },
  ESP: { short: 'ESP', name: 'European Society of Pathology', kind: 'international', country: 'EU' },
  EAU: { short: 'EAU', name: 'European Association of Urology', kind: 'international', country: 'EU' },
  EANM: { short: 'EANM', name: 'European Association of Nuclear Medicine', kind: 'international', country: 'EU' },
  SCCM: { short: 'SCCM', name: 'Society of Critical Care Medicine', kind: 'international', country: 'US' },
  'Advance HE': { short: 'Advance HE', name: 'Advance HE (higher-education teaching and leadership)', kind: 'other', country: 'UK' },
  IFOS: { short: 'IFOS', name: 'International Federation of ORL Societies', kind: 'international', country: 'International' },
  IDWeek: { short: 'IDWeek', name: 'IDWeek — IDSA, SHEA, HIVMA and PIDS joint meeting', kind: 'international', country: 'US' },
  ISUOG: { short: 'ISUOG', name: 'International Society of Ultrasound in Obstetrics and Gynecology', kind: 'international', country: 'International' },
  IHI: { short: 'IHI', name: 'Institute for Healthcare Improvement', kind: 'international', country: 'US' },
  BSH: { short: 'BSH', name: 'British Society for Haematology', kind: 'specialist', country: 'UK' },
  ACEP: { short: 'ACEP', name: 'American College of Emergency Physicians', kind: 'international', country: 'US' },
  ERS: { short: 'ERS', name: 'European Respiratory Society', kind: 'international', country: 'EU' },
  BSGE: { short: 'BSGE', name: 'British Society for Gynaecological Endoscopy', kind: 'specialist', country: 'UK' },
  BCIS: { short: 'BCIS', name: 'British Cardiovascular Intervention Society', kind: 'specialist', country: 'UK' },
  FDI: { short: 'FDI', name: 'FDI World Dental Federation', kind: 'international', country: 'International' },
  ECCO: { short: 'ECCO', name: "European Crohn's and Colitis Organisation", kind: 'international', country: 'EU' },
  EASL: { short: 'EASL', name: 'European Association for the Study of the Liver', kind: 'international', country: 'EU' },
  BAPRAS: { short: 'BAPRAS', name: 'British Association of Plastic, Reconstructive and Aesthetic Surgeons', kind: 'specialist', country: 'UK' },
  ESICM: { short: 'ESICM', name: 'European Society of Intensive Care Medicine', kind: 'international', country: 'EU' },
  APM: { short: 'APM', name: 'Association for Palliative Medicine', kind: 'specialist', country: 'UK' },
  ERA: { short: 'ERA', name: 'European Renal Association', kind: 'international', country: 'EU' },
  EUSEM: { short: 'EUSEM', name: 'European Society for Emergency Medicine', kind: 'international', country: 'EU' },
  'Derma Medical': { short: 'Derma Medical', name: 'Derma Medical (aesthetic medicine training)', kind: 'other', country: 'UK' },
  BIASP: { short: 'BIASP', name: 'British and Irish Association of Stroke Physicians', kind: 'specialist', country: 'UK' },
  BIA: { short: 'BIA', name: 'British Infection Association', kind: 'specialist', country: 'UK' },
  SAM: { short: 'SAM', name: 'Society for Acute Medicine', kind: 'specialist', country: 'UK' },
  // Wave 2c batch 3 (2026-10-13)
  AAOS: { short: 'AAOS', name: 'American Academy of Orthopaedic Surgeons', kind: 'international', country: 'US' },
  'The Ultrasound Site': { short: 'The Ultrasound Site', name: 'The Ultrasound Site (point-of-care ultrasound training)', kind: 'other', country: 'UK' },
  'Endocrine Society': { short: 'Endocrine Society', name: 'Endocrine Society', kind: 'international', country: 'US' },
  ARRS: { short: 'ARRS', name: 'American Roentgen Ray Society', kind: 'international', country: 'US' },
  BSCCP: { short: 'BSCCP', name: 'British Society for Colposcopy and Cervical Pathology', kind: 'specialist', country: 'UK' },
  CRF: { short: 'CRF', name: 'Cardiovascular Research Foundation', kind: 'international', country: 'US' },
  EADV: { short: 'EADV', name: 'European Academy of Dermatology and Venereology', kind: 'international', country: 'EU' },
  'ATACC Group': { short: 'ATACC Group', name: 'ATACC Group (Anaesthesia Trauma and Critical Care)', kind: 'other', country: 'UK' },
  'Interface Aesthetics': { short: 'Interface Aesthetics', name: 'Interface Aesthetics (aesthetic medicine training)', kind: 'other', country: 'UK' },
  BDIAP: { short: 'BDIAP', name: 'British Division of the International Academy of Pathology', kind: 'specialist', country: 'UK' },
  // Wave 2c batch 4 (sources 85-102, 2026-10-14)
  ESAIC: { short: 'ESAIC', name: 'European Society of Anaesthesiology and Intensive Care', kind: 'international', country: 'EU' },
  EURETINA: { short: 'EURETINA', name: 'European Society of Retina Specialists', kind: 'international', country: 'EU' },
  AASLD: { short: 'AASLD', name: 'American Association for the Study of Liver Diseases', kind: 'international', country: 'US' },
  BESS: { short: 'BESS', name: 'British Elbow and Shoulder Society', kind: 'specialist', country: 'UK' },
  UKIO: { short: 'UKIO', name: 'UK Imaging and Oncology Congress', kind: 'specialist', country: 'UK' },
  DDW: { short: 'DDW', name: 'Digestive Disease Week', kind: 'international', country: 'US' },
  ECTRIMS: { short: 'ECTRIMS', name: 'European Committee for Treatment and Research in Multiple Sclerosis', kind: 'international', country: 'EU' },
  EFORT: { short: 'EFORT', name: 'European Federation of National Associations of Orthopaedics and Traumatology', kind: 'international', country: 'EU' },
  EAPS: { short: 'EAPS', name: 'European Academy of Paediatric Societies', kind: 'international', country: 'EU' },
  ESPID: { short: 'ESPID', name: 'European Society for Paediatric Infectious Diseases', kind: 'international', country: 'EU' },
  PAS: { short: 'PAS', name: 'Pediatric Academic Societies', kind: 'international', country: 'US' },
  ACOG: { short: 'ACOG', name: 'American College of Obstetricians and Gynecologists', kind: 'international', country: 'US' },
  ESCMID: { short: 'ESCMID', name: 'European Society of Clinical Microbiology and Infectious Diseases', kind: 'international', country: 'EU' },
  CROI: { short: 'CROI', name: 'Conference on Retroviruses and Opportunistic Infections', kind: 'international', country: 'US' },
  ESR: { short: 'ESR', name: 'European Society of Radiology (ECR)', kind: 'international', country: 'EU' },
  'CCR London': { short: 'CCR London', name: 'CCR London (clinical, cosmetic and regenerative medicine congress)', kind: 'other', country: 'UK' },
  'NHS ConfedExpo': { short: 'NHS ConfedExpo', name: 'NHS ConfedExpo (NHS Confederation and NHS England)', kind: 'other', country: 'UK' },
  // Wave 2d (sources 103–143, 2026-10-22)
  EAN: { short: 'EAN', name: 'European Academy of Neurology', kind: 'international', country: 'EU' },
  AAIC: { short: 'AAIC', name: "Alzheimer's Association International Conference (AAIC)", kind: 'international', country: 'US' },
  AUA: { short: 'AUA', name: 'American Urological Association', kind: 'international', country: 'US' },
  AAO: { short: 'AAO', name: 'American Academy of Ophthalmology', kind: 'international', country: 'US' },
  RSNA: { short: 'RSNA', name: 'Radiological Society of North America', kind: 'international', country: 'US' },
  CHEST: { short: 'CHEST', name: 'American College of Chest Physicians (CHEST)', kind: 'international', country: 'US' },
  BOFAS: { short: 'BOFAS', name: 'British Orthopaedic Foot and Ankle Society', kind: 'specialist', country: 'UK' },
  BPNA: { short: 'BPNA', name: 'British Paediatric Neurology Association', kind: 'specialist', country: 'UK' },
  ACC: { short: 'ACC', name: 'American College of Cardiology', kind: 'international', country: 'US' },
  ASN: { short: 'ASN', name: 'American Society of Nephrology', kind: 'international', country: 'US' },
  ASA: { short: 'ASA', name: 'American Society of Anesthesiologists', kind: 'international', country: 'US' },
  UEG: { short: 'UEG', name: 'United European Gastroenterology', kind: 'international', country: 'EU' },
  BAAPS: { short: 'BAAPS', name: 'British Association of Aesthetic Plastic Surgeons', kind: 'specialist', country: 'UK' },
  BSSH: { short: 'BSSH', name: 'British Society for Surgery of the Hand', kind: 'specialist', country: 'UK' },
  'Vascular Society': { short: 'Vascular Society', name: 'Vascular Society of Great Britain and Ireland', kind: 'specialist', country: 'UK' },
  BAUS: { short: 'BAUS', name: 'British Association of Urological Surgeons', kind: 'specialist', country: 'UK' },
  HIS: { short: 'HIS', name: 'Healthcare Infection Society', kind: 'specialist', country: 'UK' },
  BBTS: { short: 'BBTS', name: 'British Blood Transfusion Society', kind: 'specialist', country: 'UK' },
  ABS: { short: 'ABS', name: 'Association of Breast Surgery', kind: 'specialist', country: 'UK' },
  BASL: { short: 'BASL', name: 'British Association for the Study of the Liver', kind: 'specialist', country: 'UK' },
  BSIR: { short: 'BSIR', name: 'British Society of Interventional Radiology', kind: 'specialist', country: 'UK' },
  BMFMS: { short: 'BMFMS', name: 'British Maternal and Fetal Medicine Society', kind: 'specialist', country: 'UK' },
  BTS: { short: 'BTS', name: 'British Thoracic Society', kind: 'specialist', country: 'UK' },
  BSR: { short: 'BSR', name: 'British Society for Rheumatology', kind: 'specialist', country: 'UK' },
  BAPM: { short: 'BAPM', name: 'British Association of Perinatal Medicine', kind: 'specialist', country: 'UK' },
  SBNS: { short: 'SBNS', name: 'Society of British Neurological Surgeons', kind: 'specialist', country: 'UK' },
  BSG: { short: 'BSG', name: 'British Society of Gastroenterology', kind: 'specialist', country: 'UK' },
  BOA: { short: 'BOA', name: 'British Orthopaedic Association', kind: 'specialist', country: 'UK' },
  ESCRS: { short: 'ESCRS', name: 'European Society of Cataract and Refractive Surgeons', kind: 'international', country: 'EU' },
  ICS: { short: 'ICS', name: 'Intensive Care Society', kind: 'specialist', country: 'UK' },
  EULAR: { short: 'EULAR', name: 'European Alliance of Associations for Rheumatology (EULAR)', kind: 'international', country: 'EU' },
  PCR: { short: 'PCR', name: 'PCR — EuroPCR and PCR courses (interventional cardiology)', kind: 'international', country: 'EU' },
  SIU: { short: 'SIU', name: "Société Internationale d'Urologie (SIU)", kind: 'international', country: 'International' },
  ESHRE: { short: 'ESHRE', name: 'European Society of Human Reproduction and Embryology', kind: 'international', country: 'EU' },
  ASH: { short: 'ASH', name: 'American Society of Hematology', kind: 'international', country: 'US' },
  AUGIS: { short: 'AUGIS', name: 'Association of Upper Gastrointestinal Surgeons of Great Britain and Ireland', kind: 'specialist', country: 'UK' },
  // Wave 3 (2026-11-09)
  AAP: { short: 'AAP', name: 'American Academy of Pediatrics', kind: 'international', country: 'US' },
  AMWC: { short: 'AMWC', name: 'Aesthetic & Anti-Aging Medicine World Congress (AMWC)', kind: 'international', country: 'FR' },
  BAD: { short: 'BAD', name: 'British Association of Dermatologists', kind: 'specialist', country: 'UK' },
  BSPED: { short: 'BSPED', name: 'British Society for Paediatric Endocrinology and Diabetes', kind: 'specialist', country: 'UK' },
  'Digital Health Rewired': { short: 'Digital Health Rewired', name: 'Digital Health Rewired', kind: 'other', country: 'UK' },
  ACR: { short: 'ACR', name: 'American College of Rheumatology', kind: 'international', country: 'US' },
  ATS: { short: 'ATS', name: 'American Thoracic Society', kind: 'international', country: 'US' },
  BCS: { short: 'BCS', name: 'British Cardiovascular Society', kind: 'specialist', country: 'UK' },
  'NHS England': { short: 'NHS England', name: 'NHS England (events portal)', kind: 'other', country: 'UK' },
  IMCAS: { short: 'IMCAS', name: 'International Master Course on Aging Science (IMCAS)', kind: 'international', country: 'FR' },
  ORS: { short: 'ORS', name: 'Orthopaedic Research Society', kind: 'international', country: 'US' },
  // Wave 3 batch 3-C (2026-11-13)
  EANS: { short: 'EANS', name: 'European Association of Neurosurgical Societies', kind: 'international', country: 'EU' },
  ABN: { short: 'ABN', name: 'Association of British Neurologists', kind: 'specialist', country: 'UK' },
  WFNS: { short: 'WFNS', name: 'World Federation of Neurosurgical Societies', kind: 'international', country: 'International' },
  ESE: { short: 'ESE', name: 'European Society of Endocrinology', kind: 'international', country: 'EU' },
  FACE: { short: 'FACE', name: 'FACE – The Aesthetic Show UK (Informa)', kind: 'other', country: 'UK' },
  ESGE: { short: 'ESGE', name: 'European Society of Gastrointestinal Endoscopy', kind: 'international', country: 'EU' },
  EHA: { short: 'EHA', name: 'European Hematology Association', kind: 'international', country: 'EU' },
  // Wave 3 batch 3-D (2026-11-20)
  HIMSS: { short: 'HIMSS', name: 'HIMSS – Healthcare Information and Management Systems Society', kind: 'international', country: 'US' },
  ESSKA: { short: 'ESSKA', name: 'European Society for Sports Traumatology, Knee Surgery and Arthroscopy', kind: 'international', country: 'EU' },
  ADA: { short: 'ADA', name: 'American Diabetes Association', kind: 'international', country: 'US' },
  'Diabetes UK': { short: 'Diabetes UK', name: 'Diabetes UK', kind: 'specialist', country: 'UK' },
  'ENT UK': { short: 'ENT UK', name: 'ENT UK – British Association of Otorhinolaryngology', kind: 'specialist', country: 'UK' },
  BHS: { short: 'BHS', name: 'British Hip Society', kind: 'specialist', country: 'UK' },
  // Masterlist v2 pilot (2026-12-29)
  BGS: { short: 'BGS', name: 'British Geriatrics Society', kind: 'specialist', country: 'UK' },
  'RA-UK': { short: 'RA-UK', name: 'Regional Anaesthesia UK', kind: 'specialist', country: 'UK' },
  UKKA: { short: 'UKKA', name: 'UK Kidney Association', kind: 'specialist', country: 'UK' },
  CAI: { short: 'CAI', name: 'College of Anaesthesiologists of Ireland', kind: 'specialist', country: 'Ireland' },
  BIHS: { short: 'BIHS', name: 'British and Irish Hypertension Society', kind: 'specialist', country: 'UK' },
  EPNS: { short: 'EPNS', name: 'European Paediatric Neurology Society', kind: 'international', country: 'EU' },
  EFIC: { short: 'EFIC', name: 'European Pain Federation EFIC', kind: 'international', country: 'EU' },
  EBMT: { short: 'EBMT', name: 'European Society for Blood and Marrow Transplantation', kind: 'international', country: 'EU' },
  ACNS: { short: 'ACNS', name: 'American Clinical Neurophysiology Society', kind: 'international', country: 'US' },
  AGS: { short: 'AGS', name: 'American Geriatrics Society', kind: 'international', country: 'US' },
  // Masterlist v2, five UK societies (2026-12-29)
  BOSTAA: { short: 'BOSTAA', name: 'British Orthopaedic Sports Trauma and Arthroscopy Association', kind: 'specialist', country: 'UK' },
  PMHA: { short: 'PMHA', name: 'Paediatric Mental Health Association', kind: 'specialist', country: 'UK' },
  PROS: { short: 'PROS', name: 'Paediatric Radiation Oncology Society', kind: 'international', country: 'International' },
  PEdSIG: { short: 'PEdSIG', name: 'Paediatric Educators Special Interest Group', kind: 'specialist', country: 'UK' },
  AoA: { short: 'AoA', name: 'Association of Anaesthetists', kind: 'specialist', country: 'UK' },
  // Masterlist v2, international societies from the rejected list (2026-12-30)
  ESBS: { short: 'ESBS', name: 'European Skull Base Society', kind: 'international', country: 'EU' },
  ISICEM: { short: 'ISICEM', name: 'International Symposium on Intensive Care and Emergency Medicine', kind: 'international', country: 'International' },
  ACTRIMS: { short: 'ACTRIMS', name: 'Americas Committee for Treatment and Research in Multiple Sclerosis', kind: 'international', country: 'US' },
  GRAPPA: { short: 'GRAPPA', name: 'Group for Research and Assessment of Psoriasis and Psoriatic Arthritis', kind: 'international', country: 'International' },
  FMF: { short: 'FMF', name: 'The Fetal Medicine Foundation', kind: 'international', country: 'International' },
  APSA: { short: 'APSA', name: 'American Pediatric Surgical Association', kind: 'international', country: 'US' },
  CFAS: { short: 'CFAS', name: 'Canadian Fertility and Andrology Society', kind: 'international', country: 'International' },
  SMA: { short: 'SMA', name: 'Sports Medicine Australia', kind: 'international', country: 'International' },
  GA2LEN: { short: 'GA2LEN', name: 'Global Allergy and Asthma Excellence Network', kind: 'international', country: 'International' },
  ANZSPED: { short: 'ANZSPED', name: 'Australia and New Zealand Society for Paediatric Endocrinology and Diabetes', kind: 'international', country: 'International' },
  EVRS: { short: 'EVRS', name: 'European VitreoRetinal Society', kind: 'international', country: 'EU' },
  ICRE: { short: 'ICRE', name: 'International Conference on Residency Education', kind: 'international', country: 'International' },
  ASSH: { short: 'ASSH', name: 'American Society for Surgery of the Hand', kind: 'international', country: 'US' },
  ASVS: { short: 'ASVS', name: 'Asian Society for Vascular Surgery', kind: 'international', country: 'International' },
  ESNR: { short: 'ESNR', name: 'European Society of Neuroradiology', kind: 'international', country: 'EU' },
  Eurotransplant: { short: 'Eurotransplant', name: 'Eurotransplant', kind: 'international', country: 'EU' },
  IAPD: { short: 'IAPD', name: 'International Association of Paediatric Dentistry', kind: 'international', country: 'International' },
  ISSHP: { short: 'ISSHP', name: 'International Society for the Study of Hypertension in Pregnancy', kind: 'international', country: 'International' },
  ACOEM: { short: 'ACOEM', name: 'American College of Occupational and Environmental Medicine', kind: 'international', country: 'US' },
  UGSA: { short: 'UGSA', name: 'Urogynaecological Society of Australasia', kind: 'international', country: 'International' },
  UENPS: { short: 'UENPS', name: 'Union of European Neonatal and Perinatal Societies', kind: 'international', country: 'EU' },
  EKS: { short: 'EKS', name: 'European Knee Society', kind: 'international', country: 'EU' },
  ASGE: { short: 'ASGE', name: 'American Society for Gastrointestinal Endoscopy', kind: 'international', country: 'US' },
  BASH: { short: 'BASH', name: 'British Association for the Study of Headache', kind: 'specialist', country: 'UK' },
  BAOS: { short: 'BAOS', name: 'British Association of Oral Surgeons', kind: 'specialist', country: 'UK' },
  BritSpine: { short: 'BritSpine', name: 'BritSpine (UK Spine Societies Board)', kind: 'specialist', country: 'UK' },
  BSGAR: { short: 'BSGAR', name: 'British Society of Gastrointestinal and Abdominal Radiology', kind: 'specialist', country: 'UK' },
  RCSI: { short: 'RCSI', name: 'Royal College of Surgeons in Ireland', kind: 'royal-college', country: 'Ireland' },
  SCTS: { short: 'SCTS', name: 'Society for Cardiothoracic Surgery in Great Britain and Ireland', kind: 'specialist', country: 'UK' },
  EPA: { short: 'EPA', name: 'European Psychiatric Association', kind: 'international', country: 'EU' },
  AAAAI: { short: 'AAAAI', name: 'American Academy of Allergy, Asthma & Immunology', kind: 'international', country: 'US' },
  AAHPM: { short: 'AAHPM', name: 'American Academy of Hospice and Palliative Medicine', kind: 'international', country: 'US' },
  ACP: { short: 'ACP', name: 'American College of Physicians', kind: 'international', country: 'US' },
  ASCPT: { short: 'ASCPT', name: 'American Society for Clinical Pharmacology and Therapeutics', kind: 'international', country: 'US' },
  IPNA: { short: 'IPNA', name: 'International Pediatric Nephrology Association', kind: 'international', country: 'International' },
  SSH: { short: 'SSH', name: 'Society for Simulation in Healthcare', kind: 'international', country: 'US' },
  BASO: { short: 'BASO', name: 'BASO ~ The Association for Cancer Surgery', kind: 'specialist', country: 'UK' },
  BASHH: { short: 'BASHH', name: 'British Association for Sexual Health and HIV', kind: 'specialist', country: 'UK' },
  BAHNO: { short: 'BAHNO', name: 'British Association of Head and Neck Oncologists', kind: 'specialist', country: 'UK' },
  BAOMS: { short: 'BAOMS', name: 'British Association of Oral and Maxillofacial Surgeons', kind: 'specialist', country: 'UK' },
  PCCS: { short: 'PCCS', name: 'Primary Care Cardiovascular Society', kind: 'specialist', country: 'UK' },
  BCCA: { short: 'BCCA', name: 'British Congenital Cardiac Association', kind: 'specialist', country: 'UK' },
  BMUS: { short: 'BMUS', name: 'British Medical Ultrasound Society', kind: 'specialist', country: 'UK' },
  'BSH Heart Failure': { short: 'BSH Heart Failure', name: 'British Society for Heart Failure', kind: 'specialist', country: 'UK' },
  BSP: { short: 'BSP', name: 'British Society of Periodontology and Implant Dentistry', kind: 'specialist', country: 'UK' },
  ICO: { short: 'ICO', name: 'Irish College of Ophthalmologists', kind: 'specialist', country: 'Ireland' },
  PCDS: { short: 'PCDS', name: 'Primary Care Dermatology Society', kind: 'specialist', country: 'UK' },
  UKSMO: { short: 'UKSMO', name: 'UK Society for Medical Oncology', kind: 'specialist', country: 'UK' },
  ACAMH: { short: 'ACAMH', name: 'Association for Child and Adolescent Mental Health', kind: 'specialist', country: 'UK' },
  BAPS: { short: 'BAPS', name: 'British Association of Paediatric Surgeons', kind: 'specialist', country: 'UK' },
  BGCS: { short: 'BGCS', name: 'British Gynaecological Cancer Society', kind: 'specialist', country: 'UK' },
  BOMSS: { short: 'BOMSS', name: 'British Obesity and Metabolic Specialist Society', kind: 'specialist', country: 'UK' },
  BSACI: { short: 'BSACI', name: 'British Society for Allergy and Clinical Immunology', kind: 'specialist', country: 'UK' },
  BSCI: { short: 'BSCI', name: 'British Society of Cardiovascular Imaging', kind: 'specialist', country: 'UK' },
  CGDent: { short: 'CGDent', name: 'College of General Dentistry', kind: 'royal-college', country: 'UK' },
  CPsychI: { short: 'CPsychI', name: 'College of Psychiatrists of Ireland', kind: 'royal-college', country: 'Ireland' },
  'ILAE British Branch': { short: 'ILAE British Branch', name: 'International League Against Epilepsy, British Branch', kind: 'specialist', country: 'UK' },
  IAD: { short: 'IAD', name: 'Irish Association of Dermatologists', kind: 'specialist', country: 'Ireland' },
  IDA: { short: 'IDA', name: 'Irish Dental Association', kind: 'specialist', country: 'Ireland' },
  OOC: { short: 'OOC', name: 'Oxford Ophthalmological Congress', kind: 'specialist', country: 'UK' },
  UKISCRS: { short: 'UKISCRS', name: 'UK and Ireland Society of Cataract and Refractive Surgeons', kind: 'specialist', country: 'UK' },
  AEPC: { short: 'AEPC', name: 'Association for European Paediatric and Congenital Cardiology', kind: 'specialist', country: 'EU' },
  EAPD: { short: 'EAPD', name: 'European Academy of Paediatric Dentistry', kind: 'specialist', country: 'EU' },
  EAHAD: { short: 'EAHAD', name: 'European Association for Haemophilia and Allied Disorders', kind: 'specialist', country: 'EU' },
  ECNP: { short: 'ECNP', name: 'European College of Neuropsychopharmacology', kind: 'specialist', country: 'EU' },
  EFP: { short: 'EFP', name: 'European Federation of Periodontology', kind: 'specialist', country: 'EU' },
  ESPEN: { short: 'ESPEN', name: 'European Society for Clinical Nutrition and Metabolism', kind: 'specialist', country: 'EU' },
  ESSO: { short: 'ESSO', name: 'European Society of Surgical Oncology', kind: 'specialist', country: 'EU' },
  ESO: { short: 'ESO', name: 'European Stroke Organisation', kind: 'specialist', country: 'EU' },
  'E-AHPBA': { short: 'E-AHPBA', name: 'European-African Hepato-Pancreato-Biliary Association', kind: 'specialist', country: 'EU' },
  ECCN: { short: 'ECCN', name: 'European Congress of Clinical Neurophysiology (IFCN)', kind: 'specialist', country: 'EU' },
  PReS: { short: 'PReS', name: 'Paediatric Rheumatology European Society', kind: 'specialist', country: 'EU' },
  EAACI: { short: 'EAACI', name: 'European Academy of Allergy and Clinical Immunology', kind: 'specialist', country: 'EU' },
  EAPC: { short: 'EAPC', name: 'European Association for Palliative Care', kind: 'specialist', country: 'EU' },
  EASO: { short: 'EASO', name: 'European Association for the Study of Obesity', kind: 'specialist', country: 'EU' },
  EFCS: { short: 'EFCS', name: 'European Federation of Cytology Societies', kind: 'specialist', country: 'EU' },
  EHS: { short: 'EHS', name: 'European Hernia Society', kind: 'specialist', country: 'EU' },
  ESVS: { short: 'ESVS', name: 'European Society for Vascular Surgery', kind: 'specialist', country: 'EU' },
  ESH: { short: 'ESH', name: 'European Society of Hypertension', kind: 'specialist', country: 'EU' },
  FESTMIH: { short: 'FESTMIH', name: 'Federation of European Societies for Tropical Medicine and International Health', kind: 'specialist', country: 'EU' },
  AACPDM: { short: 'AACPDM', name: 'American Academy for Cerebral Palsy and Developmental Medicine', kind: 'international', country: 'US' },
  AACAP: { short: 'AACAP', name: 'American Academy of Child and Adolescent Psychiatry', kind: 'international', country: 'US' },
  AANP: { short: 'AANP', name: 'American Association of Neuropathologists', kind: 'international', country: 'US' },
  ASRM: { short: 'ASRM', name: 'American Society for Reproductive Medicine', kind: 'international', country: 'US' },
  ASTMH: { short: 'ASTMH', name: 'American Society of Tropical Medicine and Hygiene', kind: 'international', country: 'US' },
  IAOMS: { short: 'IAOMS', name: 'International Association of Oral and Maxillofacial Surgeons', kind: 'international', country: 'International' },
  IFSSH: { short: 'IFSSH', name: 'International Federation of Societies for Surgery of the Hand', kind: 'international', country: 'International' },
  IHPBA: { short: 'IHPBA', name: 'International Hepato-Pancreato-Biliary Association', kind: 'international', country: 'International' },
  NAME: { short: 'NAME', name: 'National Association of Medical Examiners', kind: 'international', country: 'US' },
  ESPGHAN: { short: 'ESPGHAN', name: 'European Society for Paediatric Gastroenterology, Hepatology and Nutrition', kind: 'specialist', country: 'EU' },
  ESTS: { short: 'ESTS', name: 'European Society of Thoracic Surgeons', kind: 'specialist', country: 'EU' },
  'IFSO-EC': { short: 'IFSO-EC', name: 'International Federation for the Surgery and Other Therapies for Obesity, European Chapter', kind: 'specialist', country: 'EU' },
  ASBrS: { short: 'ASBrS', name: 'American Society of Breast Surgeons', kind: 'international', country: 'US' },
  SIR: { short: 'SIR', name: 'Society of Interventional Radiology', kind: 'international', country: 'US' },
  CIS: { short: 'CIS', name: 'Clinical Immunology Society', kind: 'international', country: 'US' },
  NASS: { short: 'NASS', name: 'North American Spine Society', kind: 'international', country: 'US' },
  EUPHA: { short: 'EUPHA', name: 'European Public Health Association', kind: 'specialist', country: 'EU' },
  CIRSE: { short: 'CIRSE', name: 'Cardiovascular and Interventional Radiological Society of Europe', kind: 'specialist', country: 'EU' },
  ESRA: { short: 'ESRA', name: 'European Society of Regional Anaesthesia and Pain Therapy', kind: 'specialist', country: 'EU' },
  ETA: { short: 'ETA', name: 'European Thyroid Association', kind: 'specialist', country: 'EU' },
  NCCN: { short: 'NCCN', name: 'National Comprehensive Cancer Network', kind: 'international', country: 'US' },
  'ACR Radiology': { short: 'ACR Radiology', name: 'American College of Radiology', kind: 'international', country: 'US' },
  IUSTI: { short: 'IUSTI', name: 'International Union against Sexually Transmitted Infections', kind: 'international', country: 'International' },
  ASiT: { short: 'ASiT', name: 'Association of Surgeons in Training', kind: 'specialist', country: 'UK' },
  PCRS: { short: 'PCRS', name: 'Primary Care Respiratory Society', kind: 'specialist', country: 'UK' },
  RCPI: { short: 'RCPI', name: 'Royal College of Physicians of Ireland', kind: 'royal-college', country: 'Ireland' },
  ITS: { short: 'ITS', name: 'Irish Thoracic Society', kind: 'specialist', country: 'Ireland' },
  'British Pain Society': { short: 'British Pain Society', name: 'The British Pain Society', kind: 'specialist', country: 'UK' },
  BASS: { short: 'BASS', name: 'British Association of Spine Surgeons', kind: 'specialist', country: 'UK' },
  ACTACC: { short: 'ACTACC', name: 'Association for Cardiothoracic Anaesthesia and Critical Care', kind: 'specialist', country: 'UK' },
  // AAN (American Academy of Neurology), AAD (American Academy of Dermatology) and
  // CNS (Congress of Neurological Surgeons) were excluded by the owner on 2026-10-23
  // (their terms forbid automated access / third-party reuse). scraper_sources rows
  // 140–142 stay inactive; if ever activated they surface via the runtime fallback
  // in societiesByKind(extraCodes) until added here.
  Community: { short: 'Community', name: 'Community submissions', kind: 'other', country: 'International' },
  ViVE: { short: 'ViVE', name: 'ViVE (digital health event)', kind: 'other', country: 'US' },
}

export function societyInfo(short: string | null | undefined): SocietyInfo | null {
  if (!short) return null
  // A source added to scraper_sources before this map is updated must still
  // be browsable: fall back to the code as its name under 'other'. Keep the
  // map current for full names (and run `npm run check:societies`).
  return SOCIETIES[short] ?? { short, name: short, kind: 'other', country: 'Unknown' }
}

/**
 * Grouped by `kind`, for a faceted society filter (royal colleges first, etc).
 * `extraCodes` (e.g. the keys of `directory_facets.society`) lets a society
 * that exists in the DB but not yet in SOCIETIES still appear, under 'other'
 * with its code as its name. 'unspecified' (null bucket) and 'Community'
 * (pseudo-society) are never added. No argument = SOCIETIES only.
 */
export function societiesByKind(extraCodes?: Iterable<string>): Record<SocietyKind, SocietyInfo[]> {
  const out: Record<SocietyKind, SocietyInfo[]> = {
    'royal-college': [],
    faculty: [],
    specialist: [],
    international: [],
    defence: [],
    other: [],
  }
  for (const s of Object.values(SOCIETIES)) out[s.kind].push(s)
  if (extraCodes) {
    const seen = new Set<string>()
    for (const code of extraCodes) {
      if (seen.has(code) || code in SOCIETIES || code === 'unspecified' || code === 'Community') continue
      seen.add(code)
      const info = societyInfo(code)
      if (info) out.other.push(info)
    }
  }
  for (const k of Object.keys(out) as SocietyKind[]) out[k].sort((a, b) => a.name.localeCompare(b.name))
  return out
}
