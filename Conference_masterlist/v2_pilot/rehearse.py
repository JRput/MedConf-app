"""Rehearse masterlist v2 readers: the real nightly path (listing, detail pages, data contract, location normaliser) on the live
sites, with every database write blocked by tools/contract_preflight.py. The sources are not in scraper_sources yet, so their
rows are given here in memory. Then the nightly abstract reader is run on the events found (its results are printed, not saved).
Output: rehearsal.json with public facts only (event, dates, place, prices, links)."""
import json, os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRAPER = HERE.parents[1] / "medconf-scraper"
sys.path.insert(0, str(SCRAPER))
SOURCES = {
    173: ("BGS", "https://www.bgs.org.uk/events"), 174: ("RA-UK", "https://www.ra-uk.org/"), 175: ("UKKA", "https://www.ukkidney.org/events"),
    176: ("CAI", "https://www.anaesthesia.ie/events/"), 177: ("BIHS", "https://bihs.org.uk/events"), 178: ("EPNS", "https://www.epns.info/meetings/"),
    179: ("EFIC", "https://europeanpainfederation.eu/"), 180: ("EBMT", "https://www.ebmt.org/events"), 181: ("ACNS", "https://www.acns.org/"),
    182: ("AGS", "https://meeting.americangeriatrics.org"),
    183: ("BOSTAA", "https://www.bostaa.ac.uk/Upcoming"), 184: ("PMHA", "https://www.pmha-uk.org/annual-conference"),
    185: ("PROS", "https://intpros.org/news-calendar/events/"), 186: ("PEdSIG", "https://www.pedsig.co.uk/pages/32-events"),
    187: ("AoA", "https://anaesthetists.org/CPD-and-events/Book-an-event"),
    188: ("ESBS", "https://www.esbs.eu/new-page-7"), 189: ("ISICEM", "https://www.isicem.org/events"), 190: ("ACTRIMS", "https://www.forum.actrims.org/"),
    191: ("GRAPPA", "https://www.grappanetwork.org/events/"), 192: ("FMF", "http://fetalmedicine.org/website/#/"),
    193: ("APSA", "https://apsapedsurg.org/continuing-education/events/annual-meeting/"), 194: ("CFAS", "https://cfas.ca/en-CA/education/events"),
    195: ("SMA", "https://sma.org.au/events/"), 196: ("GA2LEN", "https://global-allergy.network/"),
    197: ("ANZSPED", "https://anzsped.org/Web/Events/Events_Calendar.aspx"), 198: ("EVRS", "https://evrsglobal.com/events/list/"), 199: ("ICRE", "https://icre.royalcollege.ca/en"),
    200: ("ASSH", "https://www.assh.org/annualmeeting/general-information/future-annual-meetings"),
    201: ("ASVS", "https://asvs2027.pages.dev/"),
    202: ("ESNR", "https://www.esnr.org/"),
    203: ("Eurotransplant", "https://annualmeeting.eurotransplant.org/"),
    204: ("IAPD", "https://iapdworld.org/congress-3/upcoming-congress-events/"),
    205: ("ISSHP", "https://isshp.org/"),
    206: ("ACOEM", "https://acoem.org/American-Occupational-Health-Conference-(AOHC)/Future-Conferences"),
    207: ("UGSA", "https://ugsa.com.au/event/"),
    208: ("UENPS", "https://www.uenps.eu/events/"),
    209: ("EKS", "https://knee-society.com/meetings/"),
    210: ("ASGE", "https://www.asge.org/home/education-meetings/education"),
    211: ("BASH", "https://bash.org.uk/events/"),
    212: ("BAOS", "https://www.baos.org.uk/other-events/"),
    213: ("BritSpine", "https://www.britspine.com/"),
    214: ("BSGAR", "https://www.bsgar.org/education/courses/"),
    215: ("RCSI", "https://www.rcsi.com/dublin/news-and-events/events?page=0"),
    216: ("SCTS", "https://scts.org/events"),
    217: ("EPA", "https://www.europsy.net/past-future-congresses/"),
    218: ("AAAAI", "https://annualmeeting.aaaai.org/attendee/future-dates-locations"),
    219: ("AAHPM", "https://aahpm.org/education-events/annual-assembly/about-assembly/"),
    220: ("ACP", "https://annualmeeting.acponline.org/"),
    222: ("ASCPT", "https://www.ascpt.org/Meetings/Past-Annual-Meetings"),
    223: ("IPNA", "https://ipna2027.org/"),
    224: ("SSH", "https://imsh2027.org/about"),
    225: ("BASO", "https://www.baso.org.uk/events"),
    226: ("BASHH", "https://www.bashh.org/professionals/events/"),
    227: ("BAHNO", "https://bahno.org.uk/news_and_events/events"),
    228: ("BAOMS", "https://www.baoms.org.uk/education/events_and_courses"),
    229: ("PCCS", "https://pccsuk.org/events"),
    230: ("BCCA", "https://www.bcca-uk.org/events"),
    231: ("BMUS", "https://www.bmus.org/mediacentre/events/"),
    232: ("BSH Heart Failure", "https://members.bsh.org.uk/events"),
    233: ("BSP", "https://www.bsperio.org.uk/events/bsp-event-calendar"),
    234: ("ICO", "https://www.eyedoctors.ie/news-events/"),
    235: ("PCDS", "https://www.pcds.org.uk/events/all-events"),
    236: ("UKSMO", "https://www.theacp.org.uk/calendar1"),
    237: ("ACAMH", "https://www.acamh.org/events/"),
    238: ("BAPS", "https://www.baps.org.uk/events/"),
    239: ("BGCS", "https://www.bgcs.org.uk/events/"),
    240: ("BOMSS", "https://bomss.org/events/"),
    241: ("BSACI", "https://www.bsaci.org/education-and-events/calendar-of-events/"),
    242: ("BSCI", "https://bsci.org.uk/meetings-and-courses/meetings/"),
    243: ("CGDent", "https://cgdent.uk/events/"),
    244: ("CPsychI", "https://irishpsychiatry.ie/courses-events/"),
    245: ("ILAE British Branch", "https://ilaebritish.org.uk/events-grid/"),
    246: ("IAD", "https://irishdermatologists.ie/events/"),
    247: ("IDA", "https://dentist.ie/events/"),
    248: ("OOC", "https://www.ooc.uk.com/"),
    249: ("UKISCRS", "https://www.ukiscrs.org.uk/"),
    250: ("AEPC", "https://www.aepc.org/events"),
    251: ("EAPD", "https://www.eapd.eu/"),
    252: ("EAHAD", "https://eahadcongress.com/"),
    253: ("ECNP", "https://www.ecnp.eu/meetings/"),
    254: ("EFP", "https://www.efp.org/news-events/"),
    255: ("ESPEN", "https://espencongress.com/"),
    256: ("ESSO", "https://www.essoweb.org/courses/"),
    257: ("ESO", "https://eso-stroke.org/events/"),
    258: ("E-AHPBA", "https://www.eahpbacongress.org/"),
    259: ("ECCN", "https://eccn.ifcn.info/"),
    260: ("PReS", "https://www.pres.eu/pres2027/"),
    261: ("EAACI", "https://eaaci.org/events/"),
    262: ("EAPC", "https://eapcnet.eu/congress"),
    263: ("EASO", "https://eco2027.org/"),
    264: ("EFCS", "https://cytology2027.eu/"),
    265: ("EHS", "https://europeanherniasociety.eu/events/"),
    266: ("ESVS", "https://esvs.org/events-esvs/"),
    267: ("ESH", "https://www.eshonline.org/meetingsevents/annual-meeting/"),
    268: ("FESTMIH", "https://ectmih2027.eu/"),
    269: ("AACPDM", "https://www.aacpdm.org/events/upcoming-events"),
    270: ("AACAP", "https://www.aacap.org/AACAP/CME_and_Meetings/Future_Annual_Meetings.aspx"),
    271: ("AANP", "https://www.neuropath.org/meetings"),
    272: ("ASRM", "https://www.asrm.org/news-and-events/upcoming-meetings/"),
    273: ("ASTMH", "https://www.astmh.org/annual-meeting/past-meeting"),
    274: ("IAOMS", "https://icoms.joynconference.com/conference/home"),
    275: ("IFSSH", "https://www.ifssh.info/triennial-congresses.php"),
    276: ("IHPBA", "https://www.ihpba.org/education-resources/world-congress/"),
    277: ("NAME", "https://www.thename.org/future-meetings"),
    278: ("ESPGHAN", "https://espghancongress.org/"),
    279: ("ESTS", "https://estsmeeting.com/"),
    280: ("IFSO-EC", "https://ifso-ec2027.com/"),
    281: ("ASBrS", "https://www.breastsurgeons.org/meeting/"),
    282: ("SIR", "https://www.sirweb.org/education/events/"),
    283: ("CIS", "https://clinimmsoc.org/CIS/Meetings.htm"),
    284: ("NASS", "https://www.spine.org/AM"),
    285: ("EUPHA", "https://eupha.org/events"),
    286: ("CIRSE", "https://www.cirse.org/onsite/event-calendar/"),
    287: ("ESRA", "https://esraeurope.org/meetings/?meeting_type=esra-events"),
    288: ("ETA", "https://www.eurothyroid.com/event-list.html"),
    289: ("NCCN", "https://www.nccn.org/education-research/educational-events-and-programs/calendar-of-events"),
    290: ("ACR Radiology", "https://www.acr.org/Education-and-CME/ACR-Institute-for-Radiologic-Pathology/Categorical-Courses"),
    292: ("IUSTI", "https://iusti.org/events/"),
    293: ("ASiT", "https://asit.org/events"),
    294: ("PCRS", "https://www.pcrs-uk.org/events"),
    295: ("RCPI", "https://www.rcpi.ie/Calendar/calendar?Type=CPDEvents"),
    297: ("ITS", "https://irishthoracicsociety.com/events-list/"),
    298: ("British Pain Society", "https://www.britishpainsociety.org/mediacentre/events/"),
    299: ("BASS", "https://spinesurgeons.ac.uk/Events"),
    300: ("ACTACC", "https://actacc.org/education/meetings-calendar"),
    302: ("AAA", "https://www.ageanaesthesia.com/asm2027"),
    303: ("LabMed", "https://labmed.org.uk/events-and-awards/event-calendar.html"),
    304: ("BAPO", "https://www.bapo.co.uk/upcoming-events/"),
    305: ("BHVS", "https://bhvs.org/upcoming-events/"),
    306: ("BOPSS", "https://www.bopss.co.uk/meetings"),
    307: ("BPAIIG", "https://www.bpaiig.org/event-list"),
    308: ("BPNS", "https://www.bpns.org.uk/events.aspx"),
    309: ("British Sleep Society", "https://www.sleepsociety.org.uk/events/"),
    310: ("BSCOS", "https://www.bscos.org.uk/public/events-education/bscos-meetings-and-courses"),
    311: ("BSCN", "https://www.bscn.org.uk/events.aspx"),
    312: ("BSDS", "https://bsds.org.uk/events/"),
    313: ("BSMD", "https://www.bsmd.org.uk/events-courses"),
    314: ("BSCMR", "https://bscmr.org/events/"),
    315: ("BSE", "https://www.bsecho.org/iCore/Events/Events_List.aspx"),
    316: ("BSNR", "https://bsnr.org.uk/events/"),
    317: ("BSPR", "https://www.bspr.co.uk/"),
    318: ("BSSR", "https://bssr.org.uk/events/"),
    319: ("FFLM", "https://fflm.ac.uk/product-category/events/"),
    320: ("IDSI", "https://idsociety.ie/"),
    321: ("ISEH", "https://iseh.co.uk/events"),
    322: ("REaSoN", "https://www.reasonmeeting.co.uk/"),
    323: ("SEA UK", "https://www.seauk.org/"),
    324: ("SSA", "https://www.addiction-ssa.org/events/"),
    325: ("SRT", "https://www.thesrt.co.uk/coming-soon"),
    326: ("UKBCG", "https://ukbcg.org/"),
    327: ("UKNOS", "https://uknos.com/events/"),
    328: ("UKCS", "https://www.ukcs.uk.net/"),
    329: ("BADS", "https://www.bads.co.uk/events/"),
    330: ("BSSPD", "https://www.bsspd.org/Events.aspx"),
    331: ("BAGP", "https://www.thebagp.org/events/"),
    332: ("BCIG", "https://www.bcig.org.uk/events"),
    333: ("BES", "https://britishendodonticsociety.org.uk/events/?yearview=all"),
    334: ("BSGM", "https://bsgm.org.uk/events/"),
    335: ("BSACP", "https://bsacp.org.uk/events/"),
    336: ("BACPR", "https://www.bacpr.org/forthcoming-events-calendar"),
    337: ("SSM", "https://www.socsocmed.org.uk/news-and-events/upcoming-events"),
    338: ("EACD", "https://eacd2027.com/"),
    339: ("ECPCA", "https://ecpca2027.com/ECPCA2027/welcome"),
    340: ("EVER", "https://evercongress.org/"),
    341: ("EMN", "https://www.emn2027.com/"),
    342: ("ENETS", "https://enetsconference.org/"),
    343: ("EACTAIC", "https://www.eactaic.org/events"),
    344: ("ECAS", "https://ecas-heartrhythm.org/annual-congress/"),
    345: ("EDA", "https://edaconference2027.be/"),
    346: ("IALM", "https://ialm2027.org/"),
    347: ("ESSR", "https://www.bergen2027.essr.org/"),
    348: ("ESA Surgical", "https://alicante2027.europeansurgicalassociation.org/"),
    349: ("EAMS", "https://eac.eamshq.net/"),
    350: ("EACPT", "https://eacpt.org/category/meetings/upcoming-meetings/"),
    351: ("EHMSG", "https://www.workshop.ehmsg.org/"),
    352: ("ESNM", "https://neurogastro2027.org/"),
    353: ("ESCEO", "https://wco-iof-esceo.org/"),
    354: ("EBJIS", "https://ebjis.org/event-calendar/"),
    355: ("VAS", "https://vas2027.org/"),
    356: ("EPC", "https://epc2027.eu/"),
    357: ("EPOS", "https://epos2027.org/"),
    358: ("EUFEMED", "https://www.eufemed.eu/event/eufemed-conference-2027/"),
    359: ("ESPA", "https://www.euroespa.com/"),
    360: ("ICS Continence", "https://www.ics.org/2027/about"),
    361: ("ESPN", "https://www.espn-online.org/next-events/"),
    362: ("EUNOS", "https://www.eunos.eu/Upcoming-events"),
    363: ("EBA", "https://www.euroburn.org/event/"),
    364: ("WHS", "https://www.worldhealthsummit.org/events/annual-whs"),
    365: ("ICRS", "https://cartilage.org/events/"),
    366: ("EUSOBI", "https://www.eusobi.org/events/eusobi-2027/"),
    367: ("ESCR", "https://www.escr.org/events/"),
    368: ("ERS Rhinology", "https://www.europeanrhinologicsociety.org/events/"),
    369: ("EAP", "https://eapaediatrics.eu/eap-2027-10th-congress-mastercourse-from-nose-to-lungs-20-23-may-2027-barcelona-spain/"),
    370: ("EAED", "https://www.eaed.org/meetings/future-meetings"),
    371: ("EAA", "https://www.andrologyacademy.net/upcoming-events"),
    372: ("ESASO", "https://www.esaso.org/cme-courses/"),
    373: ("ESH Haematology", "https://www.esh.org/conferences"),
    374: ("European School of Oncology", "https://www.eso.net/catalogue/"),
    375: ("ERAS", "https://erassociety.org/events/"),
    376: ("EuroELSO", "https://www.euroelso-congress.com/"),
    377: ("ESPU", "https://www.espu.org/events/"),
    378: ("ESMINT", "https://www.esmint.eu/events/"),
    379: ("RIMS", "https://www.rehabinms.org/main-menu/education/live-education"),
    380: ("WFSBP", "https://www.wfsbp-congress.org/"),
    381: ("ESES", "https://www.eses.cc/article/19/upcoming-meetings-in-endocrine-surgery"),
}
from extractors import EXTRACTOR_REGISTRY  # noqa: E402
SOURCES.update({i: (c.SOCIETY, c.LISTING_URL) for i, c in EXTRACTOR_REGISTRY.items() if 382 <= i < 700})
KEEP = ("conference_name", "start_date", "end_date", "start_time", "venue_name", "city", "region", "country", "event_format", "event_type", "specialty",
        "cpd_points", "society", "organiser_name", "source_url", "booking_url", "organiser_url", "description", "is_sold_out", "cancel_notice",
        "contract_flags")


def scrape(ids):
    from tools import contract_preflight as cp
    os.environ["DATA_CONTRACT_SOURCES"] = "all"
    cp.install_client_guard()
    import database, scraper, data_contract
    patches = cp.Patches()
    patches.set(database, "BRAKE_MIN_ROWS", 10 ** 9)
    rec = cp.install_recording(database, patches)
    database.set_run_id("rehearsal")
    cp.assume_migration(database, patches)
    rows = [{"id": i, "source_name": SOURCES[i][0], "society": SOURCES[i][0], "base_url": SOURCES[i][1], "active": True, "extraction_instructions": "",
             "pagination_type": "single_page", "pagination_template": None, "max_pages_hint": 1, "last_full_walk_at": None, "last_scraped_at": None,
             "last_status": None, "detail_is_multipage": True, "default_event_type": "mixed"} for i in ids]
    database.get_active_sources = lambda: rows
    out = {}
    for i in ids:
        r = cp.run_source(i, rec, limit_seconds=900, scraper=scraper, database=database, data_contract=data_contract)
        state = rec.recorder.state
        events = {k[1]: v for k, v in state.items() if k[0] == "conferences" and v}
        tiers = {}
        for k, v in state.items():
            if k[0] == "pricing_tiers" and v:
                tiers.setdefault(v.get("conference_id"), []).append(
                    [v.get("currency"), float(v["price_gbp"]) if v.get("price_gbp") is not None else None, v.get("tier_label"), v.get("early_bird_deadline")])
        out[i] = {"society": SOURCES[i][0], "status": r.get("status"), "error": r.get("error") or r.get("error_details"), "summary": r.get("summary"),
                  "seconds": r.get("seconds"), "refused": r.get("rejections_seen"),
                  "events": [{**{c: e.get(c) for c in KEEP if e.get(c) not in (None, "", [], {})}, "tiers": tiers.get(cid, [])} for cid, e in events.items()]}
        rules = [{k: str(q.get(k))[:200] for k in ("field", "reason", "old_value", "table_name", "detail") if q.get(k)} for q in rec.recorder.quarantine.values()]
        out[i]["removed_or_refused"] = rules
        out[i]["self_check"] = [{"event": (events.get(v.get("conference_id")) or {}).get("conference_name"), "field": v.get("field"), "detail": v.get("detail")}
                                for k, v in state.items() if k[0] == "contract_flags" and v]
        print(f"[{SOURCES[i][0]}] {out[i]['status']} {out[i]['summary']} {len(events)} events, {sum(map(len, tiers.values()))} prices", flush=True)
    return out


def abstracts(found, ids):
    import abstract_nightly as an
    for i in ids:
        rows = [{"id": -(n + 1), "source_id": i, "archived": False, "abstract_deadline": None, "abstract_status": None, "abstract_deadline_note": None,
                 **{c: e.get(c) for c in ("conference_name", "start_date", "end_date", "source_url", "booking_url", "organiser_url", "event_type")}}
                for n, e in enumerate(found[i]["events"]) if e.get("event_type") in ("conference", "workshop") or (i == 175 and e.get("event_type") == "course")]      # as the nightly reader
        try:
            for r in an.run_source(i, rows, time.time() + 420)[1]:
                found[i]["events"][-int(r["id"]) - 1]["abstract"] = {k: r.get(k) for k in ("what", "new", "status", "line", "line_url", "held", "not_read", "mentions", "pages", "seconds")}
        except Exception as e:  # noqa: BLE001
            found[i]["abstract_error"] = f"{type(e).__name__}: {e}"[:300]
        print(f"[{SOURCES[i][0]}] abstracts done", flush=True)


if __name__ == "__main__":
    ids = [int(x) for x in sys.argv[1].split(",")]
    dest = Path(sys.argv[2])
    if len(sys.argv) > 3:                                   # second step, own process: abstract dates for the events just found
        found = {int(k): v for k, v in json.loads(dest.read_text()).items()}
        abstracts(found, ids)
    else:
        found = scrape(ids)
    dest.write_text(json.dumps(found, indent=1, ensure_ascii=False, default=str))
