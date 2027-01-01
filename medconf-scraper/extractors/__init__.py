# extractors/__init__.py
"""
Per-source detail-page extractors.

Each source (RCGP, RCSEng, RSM, future sources) gets its own extractor module
that knows the HTML structure of that source's event detail pages. A registry
maps source_id (or source_name) to the matching extractor.

Architecture:
- Listing-page extraction (browser.get_event_cards) is GENERIC across sources.
- Detail-page extraction is PER-SOURCE because event detail pages have
  highly varied markup for pricing, venue, dates, etc.
- If no extractor is registered for a source, the FallbackExtractor uses the
  generic LLM-only extraction path (the previous default behaviour).

To onboard a new source:
1. Inspect a few of its event detail pages.
2. Create extractors/<source_slug>.py with a class implementing extract_detail().
3. Register it in EXTRACTOR_REGISTRY below.
"""

from typing import Dict, Any, Optional

from .base import BaseExtractor
from .annual_meetings import ACNSExtractor, AGSMeetingExtractor, BIHSExtractor
from .bgs import BGSExtractor
from .european_societies import EBMTExtractor, EFICExtractor, EPNSExtractor
from .fallback import FallbackExtractor
from .ra_uk import RAUKExtractor
from .tribe_society import AnaesthesiaIrelandExtractor, UKKidneyExtractor
from .main_list_1 import BAOSExtractor, BASHExtractor, BritSpineExtractor, BSGARExtractor, EPAExtractor, RCSIExtractor, SCTSExtractor
from .main_list_2 import AAAAIExtractor, AAHPMExtractor, ACPExtractor, ASCPTExtractor, IPNAExtractor, SSHExtractor
from .main_list_3 import (BAHNOExtractor, BAOMSExtractor, BASHHExtractor, BASOExtractor, BCCAExtractor, BMUSExtractor, BSHHeartFailureExtractor, BSPExtractor,
                          ICOExtractor, PCCSExtractor, PCDSExtractor, UKSMOExtractor)
from .uk_list_2 import (AgeAnaesthesiaExtractor, BAPOExtractor, BHVSExtractor, BOPSSExtractor, BPAIIGExtractor, BPNSExtractor, BSCMRExtractor, BSCNExtractor,
                        BSCOSExtractor, BSDSExtractor, BSMDExtractor, BritishSleepExtractor, LabMedExtractor)
from .europe_list_1 import (EACDExtractor, EACPTExtractor, EACTAICExtractor, EAMSExtractor, EBJISExtractor, ECASExtractor, ECPCAExtractor, EDAExtractor, EHMSGExtractor, EMNExtractor, ENETSExtractor, ESAExtractor, ESCEOExtractor, ESNMExtractor, ESSRExtractor, EVERExtractor, IALMExtractor)
from .europe_list_2 import (EBAExtractor, EPCExtractor, EPOSExtractor, ERSRhinologyExtractor, ESCRExtractor, ESPAExtractor, ESPNExtractor, EUFEMEDExtractor, EUNOSExtractor, EUSOBIExtractor, ICRSExtractor, ICSExtractor, VASExtractor, WHSExtractor)
from .europe_list_3 import (EAAExtractor, EAEDExtractor, EAPExtractor, ESASOExtractor, ESHaematologyExtractor, ESOSchoolExtractor)
from . import world_list_1, world_list_2, world_list_3, world_list_4, world_list_5, world_list_6, world_list_7, world_list_8
from . import europe_list_5, uk_list_5, uk_list_6
from .europe_list_4 import (ERASExtractor, ESESExtractor, ESMINTExtractor, ESPUExtractor, EuroELSOExtractor, RIMSExtractor, WFSBPExtractor)
from .uk_list_4 import (BACPRExtractor, BADSExtractor, BAGPExtractor, BCIGExtractor, BESExtractor, BSACPExtractor, BSGMExtractor, BSSPDExtractor, SSMExtractor)
from .uk_list_3 import (BSEchoExtractor, BSNRExtractor, BSPRExtractor, BSSRExtractor, FFLMExtractor, IDSIExtractor, ISEHExtractor, REaSoNExtractor,
                        SEAUKExtractor, SRTExtractor, SSAExtractor, UKBCGExtractor, UKCSExtractor, UKNOSExtractor)
from .main_list_4 import (ACAMHExtractor, BAPSExtractor, BGCSExtractor, BOMSSExtractor, BSACIExtractor, BSCIExtractor, CGDentExtractor, CPsychIExtractor,
                          IADExtractor, IDAExtractor, ILAEBritishExtractor, OOCExtractor, UKISCRSExtractor)
from .europe_congresses import (EAHADExtractor, EAHPBAExtractor, ECNPExtractor, EFPExtractor, ESOExtractor, ESPENExtractor, ECCNExtractor, PReSExtractor, EFCSExtractor,
                                ECTMIHExtractor, ESSOExtractor)
from .approved_societies import ESPGHANExtractor, ESTSExtractor, IFSOECExtractor, ASBrSExtractor, SIRExtractor, CISExtractor, NASSExtractor, EUPHAExtractor, CIRSEExtractor, ESRAExtractor, ETAExtractor, NCCNExtractor, ACRRadiologyExtractor, IUSTIExtractor, ASiTExtractor, PCRSExtractor, RCPIExtractor, ITSExtractor, BritishPainExtractor, BASSExtractor, ACTACCExtractor
from .international_societies import (AACAPExtractor, AACPDMExtractor, AANPExtractor, ASRMExtractor, ASTMHExtractor, ICOMSExtractor, IFSSHExtractor,
                                      IHPBAExtractor, NAMEExtractor)
from .europe_societies import AEPCExtractor, EAACIExtractor, EAPCExtractor, EAPDExtractor, EASOExtractor, EHSExtractor, ESHExtractor, ESVSExtractor
from .world_societies_2 import (ACOEMExtractor, ASGEExtractor, ASSHExtractor, ASVSExtractor, EKSExtractor, ESNRExtractor, EurotransplantExtractor, IAPDExtractor,
                                ISSHPExtractor, UENPSExtractor, UGSAExtractor)
from .world_societies import (ACTRIMSExtractor, ANZSPEDExtractor, APSAExtractor, CFASExtractor, ESBSExtractor, EVRSExtractor, FMFExtractor, GA2LENExtractor,
                              GRAPPAExtractor, ICREExtractor, ISICEMExtractor, SMAExtractor)
from .uk_societies import BOSTAAExtractor, PMHAExtractor, PROSExtractor, PEdSIGExtractor, AssociationOfAnaesthetistsExtractor
from .rsm import RSMExtractor
from .rcseng import RCSEngExtractor
from .rcgp import RCGPExtractor
from .rcp import RCPExtractor
from .rcseng_courses import RCSEngCoursesExtractor
from .rcem import RCEMExtractor
from .rcog import RCOGExtractor
from .rcr import RCRAIConferenceExtractor, RCREventsPortalExtractor
from .bopa import BOPAExtractor
from .btog import BTOGExtractor
from .asco import ASCOAnnualExtractor, ASCOMeetingsExtractor
from .esmo import ESMOExtractor
from .aacr import AACRExtractor
from .estro import ESTROExtractor
from .sabcs import SABCSExtractor
from .esgo import ESGOCongressExtractor, ESGOCoursesExtractor
from .sitc import SITCExtractor
from .alsg import ALSGExtractor
from .rcpsg import RCPSGExtractor
from .rcpath import RCPathExtractor
from .rcpsych import RCPsychExtractor
from .rcsed import RCSEdExtractor
from .resus import ResusExtractor
from .rcpe import RCPEExtractor
from .rcpch import RCPCHExtractor
from .rcophth import RCOphthExtractor
from .fph import FPHExtractor
from .fom import FOMExtractor
from .fpm import FPMExtractor
from .escardio import ESCExtractor
from .acpgbi import ACPGBIExtractor
from .asgbi import ASGBIExtractor
from .cosrh import CoSRHExtractor
from .ficm import FICMExtractor
from .rcoa import RCoAExtractor
from .arvo import ARVOExtractor
from .iasociety import IASExtractor
from .mddus import MDDUSExtractor
from .themdu import MDUExtractor
from .baets import BaetsExtractor
from .aans import AansExtractor
from .aagl import AaglExtractor
from .esp_pathology import EspPathologyExtractor
from .uroweb import UrowebExtractor
from .eanm import EanmExtractor
from .sccm import SccmExtractor
from .advance_he import AdvanceHeExtractor
from .ifosworld import IfosworldExtractor
from .idweek import IdweekExtractor
from .isuog import IsuogExtractor
from .ihi import IhiExtractor
from .b_s_h import BSHExtractor
from .acep import AcepExtractor
from .ersnet import ErsnetExtractor
from .bsge import BsgeExtractor
from .bcis import BcisExtractor
from .fdi import FdiExtractor
from .ecco_ibd import EccoIbdExtractor
from .easl import EaslExtractor
from .bapras import BaprasExtractor
from .esicm import EsicmExtractor
from .apm import ApmExtractor
from .era import EraExtractor
from .eusem import EusemExtractor
from .dermamedical import DermamedicalExtractor
from .biasp import BiaspExtractor
from .bia import BiaExtractor
from .sam import SamExtractor
from .aaos import AaosExtractor
from .theultrasoundsite import TheUltrasoundSiteExtractor
from .endocrine import EndocrineExtractor
from .arrs import ArrsExtractor
from .bsccp import BsccpExtractor
from .crf import CrfExtractor
from .eadv import EadvExtractor
from .ataccgroup import AtaccExtractor
from .interfaceaesthetics import InterfaceAestheticsExtractor
from .bdiap import BdiapExtractor
from .esaic import EsaicExtractor
from .euretina import EuretinaExtractor
from .aasld import AasldExtractor
from .bess import BessExtractor
from .ukio import UkioExtractor
from .ddw import DdwExtractor
from .ectrims import EctrimsExtractor
from .efort import EfortExtractor
from .eaps_kenes import EapsExtractor
from .espid import EspidExtractor
from .pas_meeting import PasExtractor
from .acog import AcogExtractor
from .escmid import EscmidExtractor
from .croi import CroiExtractor
from .myesr import MyesrExtractor
from .ccrlondon import CcrLondonExtractor
from .nhsconfedexpo import NhsConfedExpoExtractor
from .viveevent import ViveExtractor
from .aaic import AaicExtractor
from .aao import AaoExtractor
from .acc import AccExtractor
from .asahq import AsahqExtractor
from .asn_online import AsnOnlineExtractor
from .auanet import AuanetExtractor
from .baaps import BaapsExtractor
from .boa import BoaExtractor
from .bofas import BofasExtractor
from .bpna import BpnaExtractor
from .bsg import BsgExtractor
from .chestnet import ChestnetExtractor
from .ean import EanExtractor
from .escrs import EscrsExtractor
from .ics import IcsExtractor
from .rsna import RsnaExtractor
from .ueg import UegExtractor
from .bapm import BapmExtractor
from .bmfms import BmfmsExtractor
from .brit_thoracic import BritThoracicExtractor
from .bsir import BsirExtractor
from .rheumatology import RheumatologyExtractor
from .sbns import SbnsExtractor
from .aad import AadExtractor
from .aan import AanExtractor
from .augis import AugisExtractor
from .aap import AapExtractor
from .amwc import AmwcExtractor
from .bad_annual import BadAnnualExtractor
from .bsped import BspedExtractor
from .rewired import RewiredExtractor
from .acr import AcrExtractor
from .ats import AtsExtractor
from .eular_congress import EularCongressExtractor
from .bcs import BcsExtractor
from .nhs_england_events import NhsEnglandEventsExtractor
from .imcas import ImcasExtractor
from .ors import OrsExtractor
from .eans import EansExtractor
from .theabn import TheabnExtractor
from .wfns import WfnsExtractor
from .ese_hormones import EseHormonesExtractor
from .face import FaceExtractor
from .esge_days import EsgeDaysExtractor
from .eha_congress import EhaCongressExtractor
from .himss_conference import HimssConferenceExtractor
from .esska_congress import EsskaCongressExtractor
from .ada_meetings import AdaMeetingsExtractor
from .diabetes_uk import DiabetesUkExtractor
from .ent_uk import EntUkExtractor
from .british_hip_society import BritishHipSocietyExtractor
from .cns import CnsExtractor
from .eshre import EshreExtractor
from .eular import EularExtractor
from .hematology import HematologyExtractor
from .pcronline import PcronlineExtractor
from .siu_urology import SiuUrologyExtractor
from .associationofbreastsurgery import AssociationOfBreastSurgeryExtractor
from .basl import BASLExtractor
from .baus import BAUSExtractor
from .bbts import BBTSExtractor
from .bssh import BSSHExtractor
from .his import HISExtractor
from .vascularsociety import VascularSocietyExtractor

# source_id → extractor class
# IDs come from the scraper_sources table (see Supabase).
EXTRACTOR_REGISTRY: Dict[int, type[BaseExtractor]] = {
    1: RCGPExtractor,                   # Royal College of General Practitioners
    2: RCSEngExtractor,                 # Royal College of Surgeons of England
    3: RSMExtractor,                    # Royal Society of Medicine
    4: RCPExtractor,                    # Royal College of Physicians
    5: RCSEngCoursesExtractor,          # RCSEng Surgical Courses (event_type='course')
    6: RCEMExtractor,                   # RCEM events calendar (live)
    7: RCEMExtractor,                   # RCEM on-demand catch-up (is_on_demand=TRUE)
    8: RCEMExtractor,                   # RCEM Annual Conference 2027 (flagship subsite)
    9: RCOGExtractor,                   # RCOG events & courses (eventsair.com detail pages)
    10: RCOGExtractor,                  # RCOG World Congress 2027 (USD pricing, KL)
    11: RCRAIConferenceExtractor,       # RCR Global AI Conference 2026 (flagship subsite)
    12: RCREventsPortalExtractor,       # RCR events portal (Salesforce LWC, shadow DOM)
    13: BOPAExtractor,                  # British Oncology Pharmacy Association (Tribe Events API)
    14: BTOGExtractor,                  # British Thoracic Oncology Group (WordPress /events/ future section)
    15: ASCOAnnualExtractor,            # American Society of Clinical Oncology — Annual Meeting flagship
    16: ASCOMeetingsExtractor,          # ASCO Meetings-Education (Breakthrough Singapore + future satellites)
    17: ESMOExtractor,                  # European Society for Medical Oncology — meeting calendar (Nuxt SPA)
    18: AACRExtractor,                  # American Association for Cancer Research — meetings & workshops calendar (WordPress, 5-page pagination)
    19: ESTROExtractor,                 # European Society for Radiotherapy and Oncology — congresses (server-rendered, 2 events)
    20: SABCSExtractor,                 # San Antonio Breast Cancer Symposium — flagship WordPress (USD tables, /key-dates)
    21: ESGOCongressExtractor,          # ESGO Annual Congress (congress.esgo.org, EUR HTML tables)
    22: ESGOCoursesExtractor,           # ESGO courses listing (esgo.org/esgo-courses, BEM cards)
    23: SITCExtractor,                  # SITC 41st Annual Meeting 2026 (Wix flagship; 2026 pricing behind JS role picker → deferred to remediator)
    24: ALSGExtractor,                  # Advanced Life Support Group — 14 course-type PHP tables (course/sessions, httpx)
    25: RCPSGExtractor,                 # RCPSG Glasgow — Drupal /education catalogue (mixed, multi-session courses)
    26: RCPathExtractor,                # Royal College of Pathologists — Preside CMS single listing (mixed, upcoming/past div split)
    27: RCPsychExtractor,               # Royal College of Psychiatrists — one-page calendar (mixed, httpx UA workaround for CloudFront WAF)
    28: RCSEdExtractor,                 # RCSEd — services.rcsed.ac.uk catalogue ?page=1..5 (mixed)
    29: ResusExtractor,                 # Resuscitation Council UK — course hub + availability tables (course/sessions, no public fees)
    30: RCPEExtractor,                      # RCPE — Drupal /events listing, page_query pagination, deterministic icon-chip dates/venue/CPD + #fees tab pricing (bypasses pricing_tables.py's headin
    31: RCPCHExtractor,                     # RCPCH (Royal College of Paediatrics and Child Health) — events + courses/webinars, paginated static HTML, cs-/ev- shared field shape
    32: RCOphthExtractor,                   # RCOphth (32) — WordPress listing override (generic walker finds 0 cards) + plain WordPress detail pages, no anti-bot
    33: FPHExtractor,                       # FPH: custom CMS, page-query pagination (?pageSize=12&pageIndex=N), no fees ever published on-site (booking via members-portal login or off-site organi
    34: FOMExtractor,                       # FOM (Faculty of Occupational Medicine) — tiny 1-2 event listing, both externally-run, no pricing/venue on-site
    35: FPMExtractor,                       # FPM (Faculty of Pharmaceutical Medicine) events -- WordPress listing at /events/, mixed conference/course/workshop catalogue, 9 upcoming events at onb
    36: ESCExtractor,                       # European Society of Cardiology congress calendar - meta-tag driven detail pages + structured registration fee tables, EUR pricing.
    37: ACPGBIExtractor,                    # Coloproctology events aggregator calendar (ACPGBI); year-paginated (2026, 2027, ...), free-text fees/CPD (no markup tables), title-filtered to drop th
    38: ASGBIExtractor,                     # ASGBI — Webflow static cards: International Surgical Congress + EGS Symposium listings (fees behind JS portal, not scraped)
    39: CoSRHExtractor,                     # CoSRH (ex-FSRH) — iMIS Cloud SPA, browser-first listing, 4 fee-table shapes
    40: RCoAExtractor,                      # RCoA — INACTIVE: Cloudflare also blocks GitHub-runner IPs (works from home). Drupal, 0-indexed pager, fee JPGs
    41: FICMExtractor,                      # FICM — Drupal behind Cloudflare (browser profile rotation), 0-indexed pager, server-rendered tabs
    42: ARVOExtractor,                      # ARVO Annual Meeting — flagship microsite, single shell per year, USD pricing tables
    43: IASExtractor,                       # IAS flagship conferences (International AIDS Conference, IAS Conference on HIV Science, HIVR4P) - homepage mega-menu as listing, thin market
    44: MDDUSExtractor,                     # 44: MDDUSExtractor,  # MDDUS training & CPD (Interactive Zoom courses, page_query listing, date cross-check for CMS date bug)
    45: MDUExtractor,                       # MDU Learn & Develop — dated CPD courses (event_type='course', sessions[]) via the site's own search-widget JSON API; no /events page exists
    46: BaetsExtractor,                     # BAETS - Tribe Events API family
    47: AansExtractor,                      # AANS - Tribe Events API family
    48: AaglExtractor,                      # AAGL - Tribe Events API family
    49: EspPathologyExtractor,              # ESP - Tribe Events API family
    50: UrowebExtractor,                    # EAU Events (50) - Nuxt SPA, listing via site's own GraphQL (token captured in-browser), 55 upcoming live events, EUR/no fees publi
    51: EanmExtractor,                      # European Association of Nuclear Medicine - calendar of events via Stec REST API (EANM + third-party listings)
    52: SccmExtractor,                      # 52: SCCM — single calendar page (75 cards) + flagship Congress page; shells use #evt-hash identity URLs, real link returned as boo
    53: AdvanceHeExtractor,                 # Advance HE: UK HE leadership/teaching/governance events, WordPress query-loop listing (~111 upcoming), sparse detail pages with GB
    54: IfosworldExtractor,                 # IFOS ORL congress calendar - Tribe Events REST API, ~16 upcoming, USD fees when stated
    55: IdweekExtractor,                    # IDWeek annual meeting - flagship microsite, single shell per year, USD pricing table
    56: IsuogExtractor,                     # ISUOG — static events calendar (upcoming tab only), approved courses + education webinars/livestream courses, GBP fee tables
    57: IhiExtractor,                       # IHI — dated course/certification runs from /learn/courses cards + ConferenceEvent JSON-LD from /connect/events; USD
    58: BSHExtractor,                       # British Society for Haematology (events listing, server-rendered)
    59: AcepExtractor,                      # 59: ACEP — American College of Emergency Physicians event calendar (JSON API listing, USD, no fees published)
    60: ErsnetExtractor,                     # 60: European Respiratory Society - WordPress generic family (constants only)
    61: BsgeExtractor,                       # 61: British Society for Gynaecological Endoscopy - WordPress generic family (constants only)
    62: BcisExtractor,                       # 62: British Cardiovascular Intervention Society - WordPress generic family (constants only)
    63: FdiExtractor,                        # 63: FDI World Dental Federation - family extractor on Drupal archive (constants only)
    64: EccoIbdExtractor,                    # 64: ECCO - family extractor on Joomla calendar (constants only)
    65: EaslExtractor,                       # 65: EASL (European Association for the Study of the Liver) events: WordPress family subclass + bespoke venue/course/organiser_url handling
    66: BaprasExtractor,                     # 66: BAPRAS events: Sitefinity listing via WordPress family base; bespoke prose fee/location parser and organiser_url
    67: EsicmExtractor,                      # 67: ESICM events: 'Next events' grid only; bespoke header (city/venue) and fee-grid parsing
    68: ApmExtractor,                        # 68: APM events: MEC list skin parsed with divider year; ticket block fees; JSON-LD offers ignored
    69: EraExtractor,                        # 69: ERA events: multi-source shells (endorsed events, Congress, Education Meetings, CME courses); external sites left to the explorer
    70: EusemExtractor,                      # 70: European Society for Emergency Medicine - Joomla course articles, home-menu walk (family subclass + listing override)
    71: DermamedicalExtractor,               # 71: Derma Medical UK aesthetic-medicine courses - WooCommerce variation JSON -> course + sessions (family subclass + override)
    72: BiaspExtractor,                      # 72: British and Irish Association of Stroke Physicians - single free-form events page, block parser (BaseExtractor, bespoke)
    73: BiaExtractor,                        # 73: British Infection Association - concrete5 event_list cards, family subclass + prose venue parsing
    74: SamExtractor,                        # 74: Society for Acute Medicine - Events Manager, three listing URLs unioned, per-page H1 + date line (family subclass + overrides)
    75: AaosExtractor,                       # 75: AAOS: 3 course category pages + future-meetings Annual Meetings; fees from same-site /registration/ sub-page (USD)
    76: TheUltrasoundSiteExtractor,          # 76: The Ultrasound Site: WooCommerce shop; one course row per two-day product, day-only products folded into fee tiers (GBP)
    77: EndocrineExtractor,                  # 77: Endocrine Society: hub CEU sentence + ENDO future meetings + Keystone joint meetings; Keystone fees from pricing page (USD)
    78: ArrsExtractor,                       # 78: ARRS: server-rendered events table; longitudinal rows grouped into parent courses with sessions; symposium/course fees from page tables (USD)
    79: BsccpExtractor,                      # 79: BSCCP: Craft CMS /events card list (page 1 only); Register button kept as organiser_url; trainee OSCE exam skipped
    80: CrfExtractor,                        # 80: CRF events calendar: one flat page of cards (dates/venue on the card) linking to each meeting's own site; fees read from the meeting's USD rate grid (family subclass, list_shells_override)
    81: EadvExtractor,                       # 81: EADV events calendar: flat page of partner-congress cards (complete shells, external booking URL) plus EADV's own Symposium/Congress from their page titles (family subclass, list_shells_override)
    82: AtaccExtractor,                      # 82: ATACC Group: WooCommerce product grid of dated trauma/critical-care courses -> one course parent per group (ATACC Course, ATACC Ireland) with sessions[] (family subclass)
    83: InterfaceAestheticsExtractor,        # 83: Interface Aesthetics (UK injectables training): /courses/ links -> course pages; one parent per course with sessions[] from the Upcoming Dates rows (family subclass)
    84: BdiapExtractor,                      # 84: BDIAP (pathology) future meetings: .aspx bullet list -> detail pages; venue from ./location.aspx, fees from ./registration.aspx tables (family subclass)
    85: EsaicExtractor,                      # 85: ESAIC - WP REST /wp-json/wp/v2/event (ACF dates/place); own events parsed from esaic.org pages, endorsed events from the API record, congress fee grids from the organiser registration page
    86: EuretinaExtractor,                   # 86: EURETINA - future-meetings table parsed from the rendered Elementor page (first schedule block, deduped); rows without a microsite link get a listing#slug URL
    87: AasldExtractor,                      # 87: AASLD - Drupal JSON:API /jsonapi/index/events (browser), plus The Liver Meeting microsite (/tlm-NN/home + /event-registration) which the index omits
    88: BessExtractor,                       # 88: BESS - CoBlocks events carousel read from the rendered listing; links to event pages, partner (ORUK) pages and WooCommerce product pages followed
    89: UkioExtractor,                       # 89: UKIO single-congress site (one upcoming edition) - single_congress family
    90: DdwExtractor,                        # 90: PAUSED 2026-12-22 (site refuses automated readers). DDW single-congress site (one upcoming edition) - single_congress family
    91: EctrimsExtractor,                    # 91: ECTRIMS single-congress site (one upcoming edition) - single_congress family
    92: EfortExtractor,                      # 92: EFORT single-congress site (one upcoming edition) - single_congress family
    93: EapsExtractor,                       # 93: EAPS single-congress site (one upcoming edition) - single_congress family
    94: EspidExtractor,                      # 94: ESPID single-congress site (one upcoming edition) - single_congress family
    95: PasExtractor,                        # 95: PAS single-congress site (one upcoming edition) - single_congress family
    96: AcogExtractor,                       # 96: ACOG single-congress site (one upcoming edition) - single_congress family
    97: EscmidExtractor,                     # 97: ESCMID single-congress site (one upcoming edition) - single_congress family
    98: CroiExtractor,                       # 98: CROI single-congress site (one upcoming edition) - single_congress family
    99: MyesrExtractor,                      # 99: ESR single-congress site (one upcoming edition) - single_congress family
    100: CcrLondonExtractor,                  # 100: CCR London single-congress site (one upcoming edition) - single_congress family
    101: NhsConfedExpoExtractor,              # 101: NHS ConfedExpo single-congress site (one upcoming edition) - single_congress family
    102: ViveExtractor,                       # 102: ViVE single-congress site (one upcoming edition) - single_congress family
    103: EanExtractor,                        # 103: EAN single-congress site (one upcoming edition) - single_congress family
    104: AaicExtractor,                       # 104: AAIC single-congress site (one upcoming edition) - single_congress family
    105: AuanetExtractor,                     # 105: PAUSED 2026-12-22 (terms bar bots / AI tools). AUA single-congress site (one upcoming edition) - single_congress family
    106: AaoExtractor,                        # 106: AAO single-congress site (one upcoming edition) - single_congress family
    107: RsnaExtractor,                       # 107: RSNA single-congress site (one upcoming edition) - single_congress family
    108: ChestnetExtractor,                   # 108: CHEST single-congress site (one upcoming edition) - single_congress family
    109: BofasExtractor,                      # 109: BOFAS single-congress site (one upcoming edition) - single_congress family
    110: BpnaExtractor,                       # 110: BPNA single-congress site (one upcoming edition) - single_congress family
    111: AccExtractor,                        # 111: ACC single-congress site (one upcoming edition) - single_congress family
    112: AsnOnlineExtractor,                  # 112: ASN single-congress site (one upcoming edition) - single_congress family
    113: AsahqExtractor,                      # 113: ASA single-congress site (one upcoming edition) - single_congress family
    114: UegExtractor,                        # 114: UEG single-congress site (one upcoming edition) - single_congress family
    115: BaapsExtractor,                      # 115: BAAPS events calendar (bespoke, plastic/aesthetic-surgery events only)
    130: BsgExtractor,                        # 130: BSG events: Kentico/Blazor prerendered cards, walk ?page=N&start=<today> to the pager total; fees from the 'Registration fees' block; event type from title
    131: BoaExtractor,                        # 131: BOA event & course calendar: Eventfolio JSON endpoint via ems_calendar.EmsCalendarExtractor; third-party rows kept only if orthopaedic/surgical; 2027 Annual Congress from future-congresses page
    132: EscrsExtractor,                      # 132: ESCRS meetings & events: Umbraco event-search cards (plain HTTP), year-less dates resolved from URL/next occurrence, annual events enriched from the wintermeeting/congress microsites, Vision to Venture fees via members.escrs.org tickets
    133: IcsExtractor,                        # 133: Intensive Care Society events calendar: Eventfolio JSON endpoint via ems_calendar.EmsCalendarExtractor, SOA congress enriched from /events/soaNN.html, fee images left to the remediator
    116: BSSHExtractor,                       # 116: BSSH events: LightMedia year-view listing (current + 2 years), bespoke fee-matrix/prose/bookwhen fee parsing, 3-way event_type from row class
    117: VascularSocietyExtractor,            # 117: Vascular Society events: LightMedia current-year + calendar/date/<YYYY> listing; deposit/ticket/prose/external-hop fee parsing; ASM fee image read via vision
    118: BAUSExtractor,                       # 118: BAUS events: LightMedia ?view=year listing + sitemap fallback for next-year events (date routes 502), dates from add-to-calendar JSON, ticket-table fees
    119: HISExtractor,                        # 119: HIS events: Umbraco events-diary card list (+HISCON from conferences page), side-menu registration sub-page fees, two-hop FIS fees, event_type from URL section
    120: BBTSExtractor,                       # 120: BBTS events: Svelte-SSR news-style feed filtered to /events/bbts_events/, month archives, free-text date/venue parsing; sparse (2 upcoming)
    121: AssociationOfBreastSurgeryExtractor, # 121: ABS courses & events: Umbraco calendar cards (card date = last day, so details read in listing), registration sub-page fee grid, ABS Conference page + abstracts sub-page
    122: BASLExtractor,                       # 122: BASL events: ColdFusion single-page list (eid/999) with month headings and inline write-ups, fragment booking URLs, prose fee parsing
    124: BsirExtractor,                       # 124: BSIR (interventional radiology): crawl of /events/ series pages for the dated prose line; fees from the Register link (VITALS two-column page, ASM CIRSE grid)
    125: BmfmsExtractor,                      # 125: BMFMS (maternal & fetal medicine) events calendar: year-view date_row rows, current + next 2 year pages; fees on external organiser sites
    126: BritThoracicExtractor,               # 126: BTS (respiratory): short courses + Winter/Summer meetings + webinars + third-party courses; fees in a Fees block / booking-rates table
    127: RheumatologyExtractor,               # 127: BSR (rheumatology): DNN listings for conferences, courses, webinars; detail Date/Venue/CPD labels + Members/Non-members pricing tabs
    128: BapmExtractor,                       # 128: BAPM (perinatal medicine) meetings and events: teaser cards -> event pages; end date from Date line or intro duration; EventsAir fees for BAPM's own conference
    129: SbnsExtractor,                       # 129: SBNS (neurosurgery) event calendar: Eventfolio cards -> event pages; society meetings plus external courses; fee widget + organiser Book Now link
    134: EularExtractor,                      # 134: EULAR events directory (Odoo): paginated cards -> event page dates/place; EUR fee from edu.eular.org Moodle page for EULAR-run courses
    135: PcronlineExtractor,                  # 135: PCR courses (EuroPCR family): /Courses cards -> course page JSON-LD venue + /Register pricing-item fees (EUR/SGD)
    136: SiuUrologyExtractor,                 # 136: SIU (urology): events page blocks + annual Congress from /congress-YYYY pages (EUR fee tables)
    137: EshreExtractor,                      # 137: ESHRE: Campus workshop calendar (venue, EACCME credits, EUR fee table on /Registration) + Annual Meeting from /Annual-Meeting
    139: HematologyExtractor,                 # 139: ASH (hematology.org): Annual Meeting + Highlights of ASH regional meetings, USD fee grids, one edition per programme
    140: AanExtractor,                        # 140: AAN (aan.com): Annual Meeting, Fall Conference, APP Conference from the upcoming-events page; no fees public; NO AI use allowed by site
    141: AadExtractor,                        # 141: AAD (aad.org): Annual Meeting 2027/2028, summer educational meeting, Hands-On: Cosmetics course; USD; NO AI use allowed by site terms
    142: CnsExtractor,                        # 142: CNS (cns.org): Annual Meeting, courses, joint section meetings and listed third-party symposia; JS listings via browser; USD; NO AI use allowed by site terms
    143: AugisExtractor,                      # 143: AUGIS (augis.org): upper GI surgery events table + ASM banner; booking behind member login so no fees; Cvent summary hop for time/venue
    147: AapExtractor,                        # 147: AAP National Conference (aapexperience.org): next edition from /future-dates/; fees only once the registration page names that year; 10 s crawl delay
    148: AmwcExtractor,                       # 148: AMWC Cannes (amwc-conference.com): Informa site; EUR early/final tiers from /register/; poster abstract deadline
    149: BadAnnualExtractor,                  # 149: BAD Annual Meeting (badannualmeeting.co.uk): next edition; no tiers until /registration/ shows that year
    150: BspedExtractor,                      # 150: BSPED Annual Meeting (bsped.org.uk): dates/city from forthcoming-meetings; EventsForce microsite is robots Disallow: / so no fees/venue
    151: RewiredExtractor,                    # 151: Digital Health Rewired (digitalhealthrewired.com): GBP tiers incl. free public sector; speaker call dates
    152: AcrExtractor,                        # 152: ACR Convergence (rheumatology.org): current edition while running, verified_empty between editions, USD tiers
    153: AtsExtractor,                        # 153: ATS International Conference (thoracic.org): next edition; fees/venue only when published for that year
    154: EularCongressExtractor,              # 154: EULAR Congress (congress.eular.org): congress only (eular.org events = 134); EUR tiers; abstract deadline
    155: BcsExtractor,                        # 155: BCS (britishcardiovascularsociety.org.uk): dated courses on EventsAir microsites + Annual Conference (dates from the rate-card PDF); GBP
    156: NhsEnglandEventsExtractor,           # 156: NHS England events portal (events.england.nhs.uk): paged ticketing portal, clinical/education/leadership relevance gate, dropped titles logged
    157: ImcasExtractor,                      # 157: IMCAS (imcas.com): own congresses only (World/Americas/Asia/China); /registration robots-disallowed so no fees; discovery off
    158: OrsExtractor,                        # 158: ORS (ors.org): menu-listed event pages + future annual meetings; USD grid on /register<year>/ only when the heading names the year
    159: EansExtractor,                       # 159: EANS (eans.org): YourMembership community calendar + EANS Congress page; community_calendar family; Cloudflare → browser fetch
    160: TheabnExtractor,                     # 160: ABN (theabn.org): community calendar, ABN Annual Meeting; community_calendar family
    161: WfnsExtractor,                       # 161: WFNS (wfns.org): Future Events tab, official courses/congresses; no fees published
    163: EseHormonesExtractor,                # 163: ESE (ese-hormones.org): events & key dates via the site's search API; bespoke EUR fee grid (Porto course); ECE flagship
    164: FaceExtractor,                       # 164: FACE / The Aesthetic Show UK (faceconference.com): single_congress, between editions → verified_empty
    162: EsgeDaysExtractor,                   # 162: ESGE Days (esgedays.org): single_congress; esge.com itself is off-limits (terms of use)
    165: EhaCongressExtractor,                # 165: EHA Congress (ehaweb.org/connect-network): single_congress; congress.ehaweb.org robots Disallow / — never fetched
    166: HimssConferenceExtractor,          # 166: HIMSS Global Health Conference (himssconference.com): single_congress, USD pass cards; himss.org blocked on the runner — never fetched
    167: EsskaCongressExtractor,            # 167: ESSKA Congress (esska-congress.org, biennial): single_congress; fees/abstracts not published until autumn 2027; esska.org blocked on the runner — never fetched
    168: AdaMeetingsExtractor,              # 168: ADA professional meetings (professional.diabetes.org/meetings): prose listing, USD fee grids via bespoke parser; diabetes.org community events excluded (wave 4)
    169: DiabetesUkExtractor,              # 169: Diabetes UK (www.diabetes.org.uk diary): own host ONLY — dukpc.diabetes.org.uk is Haymarket-terms-barred (scraping/AI ban), never fetched/stored; fees absent by design (wave 4)
    171: EntUkExtractor,                   # 171: ENT UK events calendar (entuk.org/events, month walk 15 months, Third Party relevance gate; GBP ticket tables per membership grade) (wave 4)
    172: BritishHipSocietyExtractor,       # 172: British Hip Society (britishhipsociety.com/meetings/events, DotNetNuke): fees via declared registrar link (rsm.ac.uk page / bhsmeeting.com ticket PDF), strong provenance (wave 4)
    # masterlist v2 pilot: small readers on society_reader.SocietyReader (own fixed pages, no AI, no follow-up searches)
    173: BGSExtractor,                     # 173: British Geriatrics Society (bgs.org.uk/events)
    174: RAUKExtractor,                    # 174: Regional Anaesthesia UK (ra-uk.org): courses table + annual meeting page
    175: UKKidneyExtractor,                # 175: UK Kidney Association (ukkidney.org): Tribe events calendar
    176: AnaesthesiaIrelandExtractor,      # 176: College of Anaesthesiologists of Ireland (anaesthesia.ie): Tribe events calendar, no exams
    177: BIHSExtractor,                    # 177: British and Irish Hypertension Society (bihs.org.uk): own events on the year calendar
    178: EPNSExtractor,                    # 178: European Paediatric Neurology Society (epns.info/meetings + epns-congress.com)
    179: EFICExtractor,                    # 179: European Pain Federation congress (europeanpainfederation.eu/efic<year>)
    180: EBMTExtractor,                    # 180: EBMT annual meeting and educational meetings (ebmt.org/events)
    181: ACNSExtractor,                    # 181: American Clinical Neurophysiology Society annual meeting (acns.org)
    182: AGSMeetingExtractor,              # 182: American Geriatrics Society annual meeting (meeting.americangeriatrics.org)
    183: BOSTAAExtractor,                  # 183: British Orthopaedic Sports Trauma and Arthroscopy Association (bostaa.ac.uk/Upcoming)
    184: PMHAExtractor,                    # 184: Paediatric Mental Health Association winter conference (pmha-uk.org); its ticket site is linked, not read
    185: PROSExtractor,                    # 185: Paediatric Radiation Oncology Society congress + education day (intpros.org -> pros<year>.org)
    186: PEdSIGExtractor,                  # 186: Paediatric Educators SIG (pedsig.co.uk): a short list of meetings
    187: AssociationOfAnaesthetistsExtractor,  # 187: Association of Anaesthetists (anaesthetists.org): conferences, seminars, core topics, webinars
    188: ESBSExtractor,                    # 188: European Skull Base Society (esbs.eu, esbs<year>.eu): London congress May 2027
    189: ISICEMExtractor,                  # 189: ISICEM (isicem.org): the Brussels intensive care symposium and the office's smaller meetings
    190: ACTRIMSExtractor,                 # 190: ACTRIMS Forum (forum.actrims.org)
    191: GRAPPAExtractor,                  # 191: GRAPPA (grappanetwork.org/events), UK workshop included
    192: FMFExtractor,                     # 192: The Fetal Medicine Foundation (fetalmedicine.org): courses and world congress
    193: APSAExtractor,                    # 193: American Pediatric Surgical Association annual meeting (apsapedsurg.org)
    194: CFASExtractor,                    # 194: Canadian Fertility and Andrology Society (cfas.ca)
    195: SMAExtractor,                     # 195: Sports Medicine Australia (sma.org.au/events): mostly evening webinars
    196: GA2LENExtractor,                  # 196: Global Allergy and Asthma Excellence Network (global-allergy.network)
    197: ANZSPEDExtractor,                 # 197: Australia and New Zealand paediatric endocrinology (anzsped.org)
    198: EVRSExtractor,                    # 198: European VitreoRetinal Society (evrsglobal.com, meeting.evrsglobal.com)
    199: ICREExtractor,                    # 199: International Conference on Residency Education (icre.royalcollege.ca)
    200: ASSHExtractor,                    # 200: American Society for Surgery of the Hand (assh.org): annual meetings and courses
    201: ASVSExtractor,                    # 201: Asian Society for Vascular Surgery congress (asvs2027.pages.dev)
    202: ESNRExtractor,                    # 202: European Society of Neuroradiology (esnr.org): courses and annual meeting
    203: EurotransplantExtractor,          # 203: EuroTransplant Annual Meeting (annualmeeting.eurotransplant.org)
    204: IAPDExtractor,                    # 204: International Association of Paediatric Dentistry congress (iapd<year>.org)
    205: ISSHPExtractor,                   # 205: hypertension in pregnancy world congress (isshp.org, mercyperinatal.com)
    206: ACOEMExtractor,                   # 206: American occupational medicine college (acoem.org): AOHC and live webinars
    207: UGSAExtractor,                    # 207: Urogynaecological Society of Australasia annual meeting (ugsa.com.au)
    208: UENPSExtractor,                   # 208: European neonatal societies (uenps.eu): jENS congress
    209: EKSExtractor,                     # 209: European Knee Society (knee-society.com): World Arthroplasty Congress
    210: ASGEExtractor,                    # 210: American Society for Gastrointestinal Endoscopy (asge.org)
    211: BASHExtractor,                    # 211: British Association for the Study of Headache (bash.org.uk)
    212: BAOSExtractor,                    # 212: British Association of Oral Surgeons (baos.org.uk)
    213: BritSpineExtractor,               # 213: BritSpine and the National Spine Network meeting (britspine.com)
    214: BSGARExtractor,                   # 214: gastrointestinal and abdominal radiology (bsgar.org)
    215: RCSIExtractor,                    # 215: Royal College of Surgeons in Ireland (rcsi.com)
    216: SCTSExtractor,                    # 216: Society for Cardiothoracic Surgery (scts.org)
    217: EPAExtractor,                     # 217: European Psychiatric Association (europsy.net, epa-congress.org)
    218: AAAAIExtractor,                   # 218: American allergy and immunology academy (annualmeeting.aaaai.org)
    219: AAHPMExtractor,                   # 219: American hospice and palliative medicine academy (aahpm.org)
    220: ACPExtractor,                     # 220: American College of Physicians, Internal Medicine Meeting (annualmeeting.acponline.org)
    222: ASCPTExtractor,                   # 222: American clinical pharmacology society (ascpt.org)
    223: IPNAExtractor,                    # 223: International Pediatric Nephrology Association congress (ipna2027.org)
    224: SSHExtractor,                     # 224: Society for Simulation in Healthcare, IMSH (imsh<year>.org)
    225: BASOExtractor,                   # 225: The Association for Cancer Surgery (baso.org.uk)
    226: BASHHExtractor,                  # 226: British Association for Sexual Health and HIV (bashh.org)
    227: BAHNOExtractor,                  # 227: British Association of Head and Neck Oncologists (bahno.org.uk)
    228: BAOMSExtractor,                  # 228: British Association of Oral and Maxillofacial Surgeons (baoms.org.uk)
    229: PCCSExtractor,                   # 229: Primary Care Cardiovascular Society (pccsuk.org)
    230: BCCAExtractor,                   # 230: British Congenital Cardiac Association (bcca-uk.org)
    231: BMUSExtractor,                   # 231: British Medical Ultrasound Society (bmus.org)
    232: BSHHeartFailureExtractor,        # 232: British Society for Heart Failure (members.bsh.org.uk)
    233: BSPExtractor,                    # 233: British Society of Periodontology (bsperio.org.uk)
    234: ICOExtractor,                    # 234: Irish College of Ophthalmologists (eyedoctors.ie)
    235: PCDSExtractor,                   # 235: Primary Care Dermatology Society (pcds.org.uk)
    236: UKSMOExtractor,                  # 236: UK Society for Medical Oncology (theacp.org.uk)
    237: ACAMHExtractor,                  # 237: Association for Child and Adolescent Mental Health (acamh.org)
    238: BAPSExtractor,                   # 238: British Association of Paediatric Surgeons (baps.org.uk)
    239: BGCSExtractor,                   # 239: British Gynaecological Cancer Society (bgcs.org.uk)
    240: BOMSSExtractor,                  # 240: British Obesity and Metabolic Specialist Society (bomss.org)
    241: BSACIExtractor,                  # 241: British Society for Allergy and Clinical Immunology (bsaci.org)
    242: BSCIExtractor,                   # 242: British Society of Cardiovascular Imaging (bsci.org.uk)
    243: CGDentExtractor,                 # 243: College of General Dentistry (cgdent.uk)
    244: CPsychIExtractor,                # 244: College of Psychiatrists of Ireland (irishpsychiatry.ie)
    245: ILAEBritishExtractor,            # 245: ILAE British Branch (ilaebritish.org.uk)
    246: IADExtractor,                    # 246: Irish Association of Dermatologists (irishdermatologists.ie)
    247: IDAExtractor,                    # 247: Irish Dental Association (dentist.ie)
    248: OOCExtractor,                    # 248: Oxford Ophthalmological Congress (ooc.uk.com)
    249: UKISCRSExtractor,                # 249: UK and Ireland Society of Cataract and Refractive Surgeons (ukiscrs.org.uk)
    252: EAHADExtractor, 253: ECNPExtractor, 254: EFPExtractor, 255: ESPENExtractor, 257: ESOExtractor, 258: EAHPBAExtractor,
    250: AEPCExtractor, 251: EAPDExtractor, 261: EAACIExtractor, 262: EAPCExtractor, 263: EASOExtractor, 265: EHSExtractor, 266: ESVSExtractor, 267: ESHExtractor,
    256: ESSOExtractor, 259: ECCNExtractor, 260: PReSExtractor, 264: EFCSExtractor, 268: ECTMIHExtractor,
    269: AACPDMExtractor, 270: AACAPExtractor, 271: AANPExtractor, 272: ASRMExtractor, 273: ASTMHExtractor, 274: ICOMSExtractor, 275: IFSSHExtractor,
    276: IHPBAExtractor, 277: NAMEExtractor,
    278: ESPGHANExtractor,
    279: ESTSExtractor,
    280: IFSOECExtractor,
    281: ASBrSExtractor,
    282: SIRExtractor,
    283: CISExtractor,
    284: NASSExtractor,
    285: EUPHAExtractor,
    286: CIRSEExtractor,
    287: ESRAExtractor,
    288: ETAExtractor,
    289: NCCNExtractor,
    290: ACRRadiologyExtractor,
    292: IUSTIExtractor,
    293: ASiTExtractor,
    294: PCRSExtractor,
    295: RCPIExtractor,
    297: ITSExtractor,
    298: BritishPainExtractor,
    299: BASSExtractor,
    300: ACTACCExtractor,
    # Masterlist v2, second UK and Ireland round (January 2027)
    302: AgeAnaesthesiaExtractor,
    303: LabMedExtractor,
    304: BAPOExtractor,
    305: BHVSExtractor,
    306: BOPSSExtractor,
    307: BPAIIGExtractor,
    308: BPNSExtractor,
    309: BritishSleepExtractor,
    310: BSCOSExtractor,
    311: BSCNExtractor,
    312: BSDSExtractor,
    313: BSMDExtractor,
    314: BSCMRExtractor,
    315: BSEchoExtractor,
    316: BSNRExtractor,
    317: BSPRExtractor,
    318: BSSRExtractor,
    319: FFLMExtractor,
    320: IDSIExtractor,
    321: ISEHExtractor,
    322: REaSoNExtractor,
    323: SEAUKExtractor,
    324: SSAExtractor,
    325: SRTExtractor,
    326: UKBCGExtractor,
    327: UKNOSExtractor,
    328: UKCSExtractor,
    # Societies whose site rules restrict copying, added on the owner's decision of 31 December 2026
    329: BADSExtractor,
    330: BSSPDExtractor,
    331: BAGPExtractor,
    332: BCIGExtractor,
    333: BESExtractor,
    334: BSGMExtractor,
    335: BSACPExtractor,
    336: BACPRExtractor,
    337: SSMExtractor,
    # Third round: Europe
    338: EACDExtractor,
    339: ECPCAExtractor,
    340: EVERExtractor,
    341: EMNExtractor,
    342: ENETSExtractor,
    343: EACTAICExtractor,
    344: ECASExtractor,
    345: EDAExtractor,
    346: IALMExtractor,
    347: ESSRExtractor,
    348: ESAExtractor,
    349: EAMSExtractor,
    350: EACPTExtractor,
    351: EHMSGExtractor,
    352: ESNMExtractor,
    353: ESCEOExtractor,
    354: EBJISExtractor,
    355: VASExtractor,
    356: EPCExtractor,
    357: EPOSExtractor,
    358: EUFEMEDExtractor,
    359: ESPAExtractor,
    360: ICSExtractor,
    361: ESPNExtractor,
    362: EUNOSExtractor,
    363: EBAExtractor,
    364: WHSExtractor,
    365: ICRSExtractor,
    366: EUSOBIExtractor,
    367: ESCRExtractor,
    368: ERSRhinologyExtractor,
    369: EAPExtractor,
    370: EAEDExtractor,
    371: EAAExtractor,
    372: ESASOExtractor,
    373: ESHaematologyExtractor,
    374: ESOSchoolExtractor,
    375: ERASExtractor,
    376: EuroELSOExtractor,
    377: ESPUExtractor,
    378: ESMINTExtractor,
    379: RIMSExtractor,
    380: WFSBPExtractor,
    381: ESESExtractor,
    382: world_list_1.NAEMSPExtractor,
    383: world_list_1.CrohnsColitisExtractor,
    384: world_list_1.NANSExtractor,
    385: world_list_1.AAFSExtractor,
    386: world_list_1.ICOHExtractor,
    387: world_list_1.SARExtractor,
    388: world_list_1.SHEAExtractor,
    389: world_list_1.SCDAExtractor,
    390: world_list_1.AHNSExtractor,
    391: world_list_1.ANSExtractor,
    392: world_list_1.ARSExtractor,
    393: world_list_1.SCAExtractor,
    394: world_list_1.SCMRExtractor,
    395: world_list_1.ISHLTExtractor,
    396: world_list_1.CUGHExtractor,
    397: world_list_1.STFMExtractor,
    398: world_list_1.ISTMExtractor,
    399: world_list_1.ACPMExtractor,
    400: world_list_1.ISMRMExtractor,
    401: world_list_2.CDSExtractor,
    402: world_list_2.PIDSExtractor,
    403: world_list_2.WMSExtractor,
    404: world_list_2.CRAExtractor,
    405: world_list_2.IDFExtractor,
    406: world_list_2.APHNExtractor,
    407: world_list_2.AAEMExtractor,
    408: world_list_2.IPEGExtractor,
    409: world_list_2.AMMIExtractor,
    410: world_list_2.ILTSExtractor,
    411: world_list_2.AACEExtractor,
    412: world_list_2.ASNRExtractor,
    413: world_list_2.CAEPExtractor,
    414: world_list_2.ISSLSExtractor,
    415: world_list_2.RANZCPExtractor,
    416: world_list_2.SCTExtractor,
    417: world_list_2.ASCVTSExtractor,
    418: world_list_2.CPSExtractor,
    419: world_list_2.SOAPExtractor,
    420: world_list_2.AAESExtractor,
    421: world_list_2.CICMExtractor,
    422: world_list_2.ISMICSExtractor,
    423: world_list_2.CSOHNSExtractor,
    424: world_list_3.ADHDExtractor,
    425: world_list_3.WSPCHSExtractor,
    426: world_list_3.ISPRMExtractor,
    427: world_list_3.ISPDExtractor,
    428: world_list_3.ASMExtractor,
    429: world_list_3.WPAExtractor,
    430: world_list_3.ANZAHPEExtractor,
    431: world_list_3.IOISExtractor,
    432: world_list_3.SNISExtractor,
    433: world_list_3.ADLMExtractor,
    434: world_list_3.AIDHExtractor,
    435: world_list_3.CSANZExtractor,
    436: world_list_3.ADSExtractor,
    437: world_list_3.IFSOExtractor,
    438: world_list_3.WAMLExtractor,
    439: world_list_3.APLARExtractor,
    440: world_list_3.SICOTExtractor,
    441: world_list_3.IHSExtractor,
    442: world_list_3.SRSExtractor,
    443: world_list_3.AASTExtractor,
    444: world_list_3.AAPPerioExtractor,
    445: world_list_3.ANAExtractor,
    446: world_list_3.ISSExtractor,
    447: world_list_3.AAOMExtractor,
    448: world_list_3.ISDEExtractor,
    449: world_list_3.APHPBAExtractor,
    450: world_list_3.ICOIExtractor,
    451: world_list_3.IMSExtractor,
    452: world_list_3.CSACIExtractor,
    453: world_list_3.AAPLExtractor,
    454: world_list_3.ASDSExtractor,
    455: world_list_3.APHRSExtractor,
    456: world_list_3.HSANZExtractor,
    457: world_list_3.ACRRMExtractor,
    458: world_list_4.CTOSExtractor,
    459: world_list_4.SFPExtractor,
    460: world_list_4.IAASMExtractor,
    461: world_list_4.ANZSCTSExtractor,
    462: world_list_4.TOSExtractor,
    463: world_list_4.CSSANZExtractor,
    464: world_list_4.SNOExtractor,
    465: world_list_4.WFSAExtractor,
    466: world_list_4.INSExtractor,
    467: world_list_4.ISRSExtractor,
    468: world_list_4.AAAPExtractor,
    469: world_list_4.AAOMPExtractor,
    470: world_list_4.AAOMRExtractor,
    472: world_list_4.ASCCPExtractor,
    473: world_list_4.ASMBSExtractor,
    474: world_list_4.ASPNExtractor,
    475: world_list_4.APOAExtractor,
    476: world_list_4.APSSExtractor,
    477: world_list_4.ACEMExtractor,
    478: world_list_4.ASAExtractor,
    479: world_list_4.ANZANExtractor,
    480: world_list_4.ANZSNExtractor,
    481: world_list_4.ANZSPMExtractor,
    482: world_list_4.CAROExtractor,
    483: world_list_4.CFPCExtractor,
    484: world_list_4.IACExtractor,
    485: world_list_4.ISAPSExtractor,
    486: world_list_4.SAEMExtractor,
    487: world_list_4.SDBPExtractor,
    488: world_list_4.SOGCExtractor,
    489: world_list_5.ASTSExtractor,
    490: world_list_5.STSExtractor,
    491: world_list_5.TROGExtractor,
    492: world_list_5.APAOExtractor,
    493: world_list_5.AAPHDExtractor,
    494: world_list_5.ANZGOGExtractor,
    495: world_list_5.ASPIREExtractor,
    496: world_list_5.ASPHOExtractor,
    497: world_list_5.ASRAExtractor,
    498: world_list_5.AANEMExtractor,
    499: world_list_5.AAPDExtractor,
    500: world_list_5.PSANZExtractor,
    501: world_list_5.GESTExtractor,
    502: world_list_5.COAExtractor,
    503: world_list_5.CASExtractor,
    504: world_list_5.ABSExtractor,
    505: world_list_5.TSANZExtractor,
    506: world_list_5.ISCFSExtractor,
    507: world_list_5.WorldSleepExtractor,
    508: world_list_5.AESExtractor,
    509: world_list_6.ASHMExtractor,
    510: world_list_6.AUGSExtractor,
    511: world_list_6.WAOExtractor,
    512: world_list_6.ISHExtractor,
    513: world_list_6.WSPIDExtractor,
    514: world_list_6.WSCExtractor,
    515: world_list_6.AAHKSExtractor,
    516: world_list_6.AAOMSExtractor,
    517: world_list_6.AABBExtractor,
    518: world_list_6.HotTopicsExtractor,
    519: world_list_6.RNZCGPExtractor,
    520: world_list_6.WCPGHANExtractor,
    521: world_list_6.AustralianOrthopaedicExtractor,
    522: world_list_6.TTSExtractor,
    523: world_list_6.CARExtractor,
    524: world_list_6.ICNExtractor,
    525: uk_list_5.MSENHSExtractor,
    526: uk_list_5.BIGSPDExtractor,
    527: uk_list_5.BRSExtractor,
    528: uk_list_5.BAOPExtractor,
    529: uk_list_5.NAPICUExtractor,
    530: uk_list_5.BEECSExtractor,
    531: uk_list_5.BNCSExtractor,
    532: uk_list_5.BPGExtractor,
    533: uk_list_5.BriSCEVExtractor,
    534: uk_list_5.BSRSExtractor,
    535: uk_list_5.BSERExtractor,
    536: uk_list_5.BSLMExtractor,
    537: uk_list_5.BrainConferenceExtractor,
    538: uk_list_5.ILDINExtractor,
    539: uk_list_5.IASSimExtractor,
    540: uk_list_5.LPFExtractor,
    541: uk_list_5.OSEMExtractor,
    542: uk_list_5.BSIDExtractor,
    543: uk_list_5.UKMCSExtractor,
    544: uk_list_5.GWSSAExtractor,
    545: uk_list_5.LSAExtractor,
    546: uk_list_5.MIOExtractor,
    547: uk_list_5.NEOSExtractor,
    548: uk_list_5.NTAMExtractor,
    549: uk_list_6.PiPExtractor,
    550: uk_list_6.SAGExtractor,
    551: uk_list_6.SDSExtractor,
    552: uk_list_6.SICSExtractor,
    553: uk_list_6.SOCExtractor,
    554: uk_list_6.SSGExtractor,
    555: uk_list_6.SSPExtractor,
    556: uk_list_6.SASWRExtractor,
    557: uk_list_6.SPWExtractor,
    558: uk_list_6.SENAExtractor,
    559: uk_list_6.WelshICSExtractor,
    560: uk_list_6.WSSExtractor,
    561: uk_list_6.WessexICSExtractor,
    562: uk_list_6.WoSSAExtractor,
    563: uk_list_6.HBGExtractor,
    564: uk_list_6.CSOSExtractor,
    565: uk_list_6.STARExtractor,
    566: uk_list_6.NWNODNExtractor,
    567: uk_list_6.BestPracticeExtractor,
    568: uk_list_6.PeriOpXExtractor,
    569: uk_list_6.ConvenzisExtractor,
    570: uk_list_6.IGPPExtractor,
    571: uk_list_6.GIANTExtractor,
    572: uk_list_6.MMCExtractor,
    573: uk_list_6.HRIExtractor,
    574: uk_list_6.SHIFTExtractor,
    575: europe_list_5.EURAPAGExtractor,
    576: europe_list_5.EFRRExtractor,
    577: europe_list_5.LisbonStrokeExtractor,
    578: europe_list_5.BIOSTROKEExtractor,
    579: europe_list_5.ECOSEPExtractor,
    580: europe_list_5.EORSExtractor,
    581: europe_list_5.EuroCTOExtractor,
    582: europe_list_5.ESDOExtractor,
    583: europe_list_5.ESAOExtractor,
    584: europe_list_5.ESWIExtractor,
    585: europe_list_5.ESCAIDEExtractor,
    586: europe_list_5.EuropeanCancerExtractor,
    587: europe_list_5.EHTGExtractor,
    588: europe_list_5.ECAExtractor,
    589: europe_list_5.ESMRMBExtractor,
    590: europe_list_5.ESERExtractor,
    591: europe_list_5.ISSSICExtractor,
    592: europe_list_5.EMHGExtractor,
    593: europe_list_5.EFASAudiologyExtractor,
    594: europe_list_5.WADEMExtractor,
    595: europe_list_5.EUBSExtractor,
    596: europe_list_5.ESSPDExtractor,
    597: europe_list_5.SERGSExtractor,
    598: europe_list_5.EUROGINExtractor,
    599: europe_list_5.ESDPPPExtractor,
    600: europe_list_5.ENCALSExtractor,
    601: europe_list_5.EFASAutonomicExtractor,
    602: europe_list_5.EHFGExtractor,
    603: europe_list_5.EDCTPExtractor,
    604: europe_list_5.ESCDExtractor,
    605: europe_list_5.EWMAExtractor,
    606: europe_list_5.ESLDExtractor,
    607: europe_list_5.EHTELExtractor,
    608: europe_list_5.EuroNetMRPHExtractor,
    609: europe_list_5.OsteologyExtractor,
    610: europe_list_5.ORCAExtractor,
    611: europe_list_5.ECGExtractor,
    612: world_list_7.ASNCExtractor,
    613: world_list_7.WABIPExtractor,
    614: world_list_7.AABIPExtractor,
    615: world_list_7.WEOExtractor,
    616: world_list_7.ThyroidExtractor,
    617: world_list_7.CSTExtractor,
    618: world_list_7.NZRAExtractor,
    619: world_list_7.PANLARExtractor,
    620: world_list_7.PALTmedExtractor,
    621: world_list_7.AACTExtractor,
    622: world_list_7.ISHAMExtractor,
    623: world_list_7.ACTMExtractor,
    624: world_list_7.WASExtractor,
    625: world_list_7.UICCExtractor,
    626: world_list_7.JSMOExtractor,
    627: world_list_7.AORTICExtractor,
    628: world_list_7.HTRSExtractor,
    629: world_list_7.DPAExtractor,
    630: world_list_7.CytologyExtractor,
    631: world_list_7.NLAExtractor,
    632: world_list_7.ANZFSSExtractor,
    633: world_list_7.AOSRExtractor,
    634: world_list_7.APSCVIRExtractor,
    635: world_list_7.SPAExtractor,
    636: world_list_7.NZSAExtractor,
    637: world_list_7.CanadianPainExtractor,
    638: world_list_7.CCSSAExtractor,
    639: world_list_7.CASEMExtractor,
    640: world_list_7.AAPhysiatryExtractor,
    641: world_list_7.RMSANZExtractor,
    642: world_list_7.CAPSExtractor,
    643: world_list_7.ISBIExtractor,
    644: world_list_7.APVRSExtractor,
    645: world_list_7.AUSExtractor,
    646: world_list_7.AAFPRSExtractor,
    647: world_list_7.ANZAPPLExtractor,
    648: world_list_7.ALAPEExtractor,
    649: world_list_7.APPESExtractor,
    650: world_list_7.OceaniaAcademyExtractor,
    651: world_list_7.SIBENExtractor,
    652: world_list_7.CARRAExtractor,
    653: world_list_7.NAPCRGExtractor,
    654: world_list_8.CILADExtractor,
    655: world_list_8.DubaiDermaExtractor,
    656: world_list_8.AAAMExtractor,
    657: world_list_8.ASCPDExtractor,
    658: world_list_8.HTAiExtractor,
    659: world_list_8.ACTAExtractor,
    660: world_list_8.AAPASCIExtractor,
    661: world_list_8.ASBHExtractor,
    662: world_list_8.ACLMExtractor,
    663: world_list_8.AEEDCExtractor,
    664: world_list_8.AACDExtractor,
    665: world_list_8.ICCNExtractor,
    666: world_list_8.ASOExtractor,
    667: world_list_8.GNYDMExtractor,
    668: world_list_8.DiabetesCanadaExtractor,
    669: world_list_8.DigitalHealthCanadaExtractor,
    670: world_list_8.CSPLExtractor,
    671: world_list_8.ACRPExtractor,
}


def get_extractor(source: Dict[str, Any]) -> BaseExtractor:
    """
    Return the registered extractor for a source, or the fallback if none.

    `source` is the row from scraper_sources (must include 'id').
    """
    cls = EXTRACTOR_REGISTRY.get(source["id"], FallbackExtractor)
    return cls(source)


__all__ = ["get_extractor", "BaseExtractor", "FallbackExtractor", "RSMExtractor"]
