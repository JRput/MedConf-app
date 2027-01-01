"""Masterlist v2, fifth round: European societies of priority 3 (see `several`)."""
import re
from datetime import date
from typing import Any, Dict, List

from .event_site import tier
from .several import Ev, Several


class EURAPAGExtractor(Several):
    """The price table stands twice, as a grid and as a list: the grid is read. The dinner is an extra."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EURAPAG", "Obstetrics & Gynaecology", "European Association of Paediatric and Adolescent Gynaecology", "Slovakia", "EUR"
    LISTING_URL = "https://eurapag.org/upcoming-pag-events/"
    KNOWN = re.compile(r"(?i)gala dinner|^(?:50|150|[2-9][0-9]0) ?\u20ac$")
    _X = dict(city="Bratislava", hall="DoubleTree by Hilton Hotel", fees="https://eurapag2027.com/congress-registration/", book="https://eurapag2027.com/")
    EVENTS = (
        Ev("European Congress of Paediatric and Adolescent Gynaecology {year}", r"^\d+th European Congress of Paediatric and Adolescent Gynaecology\n(?P<when>\d+\u2013\d+ \w+ 20\d\d)",
           rows=r"^(?P<who>(?:Non-m|M)ember EURAPAG|IFEPAG fellows|Trainees|Nurses & Non Medical professionals|Students)\n(?P<a>\d+\u20ac)\n(?P<b>\d+\u20ac)\n(?P<c>\d+\u20ac)\n(?P<d>\d+\u20ac)$",
           periods=(("Early bird", r"^Early bird\nuntil (.+)$"), ("Regular", r"^Regular\n[^\n]+ \u2013 (.+)$"), ("Late", r"^Late bird\n[^\n]+ \u2013 (.+)$"), ("On site", "")), **_X),
        Ev("Paneuropean PAG Trainee Congress {year}", r"^\d+th Paneuropean PAG Trainee Congress\n(?P<when>\d+ \w+ 20\d\d)", lines=(
            ("Registered for the main congress", r"^Registered 17th [^\n]+\n(\d+ \u20ac)"), ("Not registered for the main congress", r"^Non-Registered [^\n]+\n(\d+ \u20ac)")), **_X))


class EFRRExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EFRR", "Rehabilitation Medicine", "European Forum for Research in Rehabilitation", "Ireland", "EUR"
    LISTING_URL = "https://efrr.org/meetings"
    EVENTS = (Ev("European Forum for Research in Rehabilitation Conference {year}", r"^EFRR 20\d\d - (?P<when>.+20\d\d) in Limerick", city="Limerick", hall="University of Limerick", book="https://www.efrr2027.com/"),)


class LisbonStrokeExtractor(Several):
    """Its days, hall and prices stand in the programme, a leaflet of the congress office."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Lisbon Stroke Summit", "Neurology", "Lisbon Stroke Summit", "Portugal", "EUR"
    LISTING_URL = "https://www.admedic.pt/uploads/programa_lisbon-stroke-summit-2027.pdf"
    KNOWN_EVENTS = re.compile(r"(?i)congresso|reuni|curso|jornadas|masterclass|robotic|APU")  # the bookings of other societies with the same organiser
    EVENTS = (Ev("Lisbon Stroke Summit {year}", r"^(?P<when>\w+ \d+\w\w - \d+\w\w 20\d\d)$", city="Lisbon", hall="Conference Centre Pestana Palace", book="https://www.admedic.pt/eventos/lisbon-stroke-summit-2027.html", lines=(
        ("Specialists", r"^Specialists \.+ (\d+\u20ac)"), ("Residents and other healthcare professionals", r"^Residents and Other Healthcare Professional \.+ (\d+\u20ac)"))),)


class BIOSTROKEExtractor(Several):
    """The price, on the booking site, includes two nights and the meals."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "BIOSTROKE", "Neurology", "BIOSTROKE", "Germany", "EUR"
    LISTING_URL = "https://www.biostroke.de/biostroke"
    DRAWN, SELECTOR = re.compile(r"https://doo\.net/"), 'text="Total in EUR"'
    EVENTS = (Ev("BIOSTROKE Meeting {year}", r"^Dates: (?P<when>\w+ \d+ to \d+, 20\d\d)$", city="Hohenkammer", hall="Hohenkammer Castle", about="BIOSTROKE offers a unique platform",
                 fees="https://doo.net/en-us/widget/227700/buchung?booking_widget_config_name=booking-16129-112604&organizerId=16129&locale=en-us", lines=(
                     ("Regular", r"^Regular\n(\u20ac[\d.]+)$"), ("Early career (students and postdocs without tenure)", r"^Early Career\n[^\n]+\n(\u20ac[\d.]+)$"))),)


class ECOSEPExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ECOSEP", "Sports & Exercise Medicine", "European College of Sports & Exercise Physicians", "Portugal", "EUR"
    LISTING_URL = "https://www.ecosep2027.com/"
    EVENTS = (Ev("ECOSEP & EA4SD International Congress of Sports Medicine and Sports Dentistry {year}", r"^Egas Moniz School of Health & Science, Lisbon, Portugal (?P<when>.+20\d\d)$", at=LISTING_URL, city="Caparica",
                 hall="Egas Moniz School of Health & Science", where=LISTING_URL + "abstracts.php", lines=(
                     ("Egas Moniz students | Early bird", r"^Egas Moniz School of Health & Science Students\nFull 2-day fees\nEarly Bird\n([\d.]+ EUR)$"),
                     ("Students and professionals other than dentists and physicians", r"^Students & Professionals other[^\n]+\nFull 2-day fees\nRegular\n([\d.]+ EUR)$"),
                     ("SOFTE \u2013 Sports on the Field Trauma & Emergencies", r"^SOFTE[^\n]+\nFull 2-day fees\nRegular\n([\d.]+ EUR)$"),
                     ("EA4SD & ECOSEP member | Early bird", r"^EA4SD & ECOSEP Members\nFull 2-day fees\nEarly Bird\n([\d.]+ EUR)$"), ("EA4SD & ECOSEP member | Regular", r"^EA4SD & ECOSEP Members\nFull 2-day fees\nEarly Bird\n[^\n]+\nRegular\n([\d.]+ EUR)$"),
                     ("Non-member | Early bird", r"^EA4SD & ECOSEP Non Members\nFull 2-day fees\nEarly Bird\n([\d.]+ EUR)$"), ("Non-member | Regular", r"^EA4SD & ECOSEP Non Members\nFull 2-day fees\nEarly Bird\n[^\n]+\nRegular\n([\d.]+ EUR)$"))),)


class EORSExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EORS", "Trauma & Orthopaedics", "European Orthopaedic Research Society", "Greece", "EUR"
    LISTING_URL = "https://eors2027.org/"
    EVENTS = (Ev("European Orthopaedic Research Society Annual Meeting {year}", r"^(?P<when>\d+ ?- ?\d+ SEPTEMBER 20\d\d)$", at=LISTING_URL, city="Chania", fees=LISTING_URL + "register",
                 rows=r"^(?P<who>(?:Standard Registration|New Investigator|Resident|Student) \u2013 (?:Non )?Member)\*?\n(?P<a>\d+\u20ac)\n(?P<b>\d+\u20ac)\n(?P<c>\d+\u20ac)$",
                 periods=(("Early", r"^Early Registration\n[^\n]+ \u2013 (.+)$"), ("Regular", ""), ("On site", ""))),)


class EuroCTOExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EuroCTO", "Cardiology", "Euro CTO Club", "Germany", "EUR"
    LISTING_URL = "https://www.eurocto.eu/"
    EVENTS = (Ev("Euro Dach CTO {year} \u2013 Experts Live CTO", r"^(?P<when>\w+ \d+\w\w - \d+\w\w, 20\d\d) - Messe Frankfurt", city="Frankfurt", hall="Kap Europa Congress Center", book="https://www.eurocto.eu/Events/en-GB/3193/euro-dach-cto-2027"),
              Ev("German CTO & CHIP Meeting {year}", r"^Date: (?P<when>\w+ \d+\w\w & \d+\w\w, 20\d\d)$", city="Hamburg"))


class ESDOExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ESDO", "Medical Oncology", "European Society of Digestive Oncology", "Italy", "EUR"
    LISTING_URL = "https://www.esdo.eu/education-meetings/"
    EVENTS = (Ev("ESDO GI Masterclass {year}", r"^\d+th ESDO MASTERCLASS (?P<when>.+20\d\d) in Aviano", city="Aviano", kind="course"),)


class ESAOExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "ESAO", "Research", "European Society for Artificial Organs"
    LISTING_URL = "https://www.esao.org/"
    EVENTS = (Ev("Congress of the European Society for Artificial Organs {year}", r"^\d+\w\w Congress of ESAO\n(?P<when>.+20\d\d)$", city="Bath"),)


class ESWIExtractor(Several):
    """Its calendar also names congresses of others."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ESWI", "Infectious Disease", "European Scientific Working Group on Influenza", "Spain", "EUR"
    LISTING_URL = "https://eswi.org/activities/conferences"
    KNOWN_EVENTS = re.compile(r"(?i)community meeting|world diabetes|RSV\) Symposium|lung science")
    EVENTS = (Ev("ESWI Conference {year}", r"in Valencia from (?P<when>\d+ ?[-\u2013] ?\d+ \w+ 20\d\d)", at=LISTING_URL + "/11th-eswi-conference-2027", city="Valencia", about="In keeping with ESWI"),)


class ESCAIDEExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ESCAIDE", "Public Health", "European Centre for Disease Prevention and Control", "Czech Republic", "EUR"
    LISTING_URL = "https://www.escaide.eu/"
    EVENTS = (Ev("European Scientific Conference on Applied Infectious Disease Epidemiology (ESCAIDE) {year}", r"^Prague and online, (?P<when>.+20\d\d)$", city="Prague", form="hybrid"),)


class EuropeanCancerExtractor(Several):
    """Its home page also carries congresses of its member societies."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "European Cancer Organisation", "Medical Oncology", "European Cancer Organisation", "Belgium", "EUR"
    LISTING_URL = "https://www.europeancancer.org/summit.html"
    EVENTS = (Ev("European Cancer Summit {year}", r"The European Cancer Summit (?P<year>20\d\d): (?P<when>\d+ & \d+ \w+), in Brussels", city="Brussels", form="hybrid"),
              Ev("Community 365 Roundtable: Multidisciplinary delivery of precision cancer care {year}", r"^(?P<when>\d+ \w+ 20\d\d)\b[^\n]* CET$", form="online", kind="webinar", about="Join ECO",
                 at="https://www.europeancancer.org/events/481:community-365-roundtable-multidisciplinary-delivery-of-precision-cancer-care-integrating-expertise-more-effectively.html"))


class EHTGExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "EHTG", "Clinical Genetics", "European Hereditary Tumour Group"
    LISTING_URL = "https://www.ehtg-meeting.org/"
    EVENTS = (Ev("European Hereditary Tumour Group Annual Meeting {year}", r"from the (?P<when>\d+\w\w to \d+\w\w) of (?P<month>October 20\d\d)", at=LISTING_URL, city="Edinburgh"),)


class ECAExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "European Cytogeneticists Association", "Clinical Genetics", "European Cytogeneticists Association", "Sweden", "EUR"
    LISTING_URL = "https://www.eca2027.org/"
    KNOWN = re.compile(r"handling fee")
    EVENTS = (Ev("European Cytogenomics Conference {year}", r"^(?P<when>\w+ \d+-\d+, 20\d\d)$", at=LISTING_URL, city="Stockholm", about="Since its launch in 1997", fees=LISTING_URL + "en/REGISTRATION.html",
                 rows=r"^(?P<who>(?:Non-)?E\.C\.A\. Member|Technologist \(E\.C\.A\. Member\))\n(?P<a>\u20ac \d+)\n(?P<b>\u20ac \d+)\n(?P<c>\u20ac \d+)$",
                 periods=(("Early bird", r"^Before or on\n(.+)$"), ("Late", r"^between and on\n[^\n]+ - (.+)$"), ("On site", ""))),)


class ESMRMBExtractor(Several):
    """Its calendar lists congresses of others."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ESMRMB", "Radiology", "European Society for Magnetic Resonance in Medicine and Biology", "Italy", "EUR"
    LISTING_URL = "https://www.esmrmb.org/"
    KNOWN_EVENTS = re.compile(r"(?i)neuroscience|world|erasmus|expo|summit")
    EVENTS = (Ev("ESMRMB Annual Scientific Meeting {year}", r"^ESMRMB 20\d\d\n(?P<when>\w+ \d+-\d+, 20\d\d)$", city="Florence"),)


class ESERExtractor(Several):
    """Three half days on three Thursdays. The recordings have a price of their own, left out."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ESER", "Radiology", "European Society of Emergency Radiology", "", "EUR"
    LISTING_URL = "https://www.eser-society.org/"
    EVENTS = (Ev("ESER Online Emergency Radiology Essentials Course {year}", r"^(?P<when>\d+ \w+ 20\d\d \u2013 \d+ \w+ 20\d\d)$", at=LISTING_URL + "eser-online-emergency-radiology-essentials-course-2027/", form="online", kind="course", about="The inaugural edition",
                 fees="https://meetsosimple.indigoevents.co/events/eser-emergency-radiology-essentials-course-2027", lines=(("ESER member", r"LIVE ONLINE Edition is (free of charge) for ESER MEMBERS"), ("Non-member", r"Registration Rate for Non-members will be (\d+),-\u20ac"))),)


class ISSSICExtractor(Several):
    """Its registration opens in February 2027: no prices yet."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ISS/SIC", "General Surgery", "International Society of Surgery", "South Africa", "EUR"
    LISTING_URL = "https://www.isw2028.com"
    EVENTS = (Ev("International Surgical Week {year}", r"^Join us from (?P<when>.+20\d\d) at the", at=LISTING_URL, city="Cape Town", hall="Cape Town International Convention Centre", about="The scientific programme and pre-congress"),)


class EMHGExtractor(Several):
    """The price on its page is that of the 2023 meeting."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EMHG", "Anaesthetics", "European Malignant Hyperthermia Group", "Sweden", "EUR"
    LISTING_URL = "https://www.emhg.org/meetings"
    KNOWN = re.compile(r"(?i)150\u20ac|membership")
    KNOWN_EVENTS = re.compile(r"(?i)euroanaesthesia|European Society of Anaesthesiology")
    EVENTS = (Ev("EMHG Annual Meeting {year}", r"^Lund, Sweden; (?P<when>.+20\d\d)$", at="https://www.emhg.org/2027_program", city="Lund", hall="Gamla Biskopshuset", address="Biskopsgatan 1, 223 62 Lund"),)


class EFASAudiologyExtractor(Several):
    """Prices in Danish crowns (the euros beside them are rounded); guests and the dinner are extras."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "European Federation of Audiology Societies", "Otolaryngology", "European Federation of Audiology Societies", "Denmark", "DKK"
    LISTING_URL = "https://www.efas.ws/"
    KNOWN = re.compile(r"(?i)accompanying|dinner|~")
    EVENTS = (Ev("EFAS Congress {year}", r"^\d+ th EFAS Congress in Odense, Denmark: (?P<when>\w+ \d+\u2013\d+, 20\d\d)", city="Odense", hall="University of Southern Denmark", fees="https://www.sdu.dk/en/efas2027/registration-abstracts",
                 book="https://www.sdu.dk/en/efas2027", rows=r"^(?P<who>Standard|Student \(bachelor and master\))\*?\n(?P<a>\d+ DKK) \(~\d+ \u20ac\)(?:\n(?P<b>\d+ DKK) \(~\d+ \u20ac\))?",
                 periods=(("Early bird", r"^\(until (.+)\)$"), ("Regular", ""))),
              Ev("EFAS Congress {year}", r"^\d+ th EFAS Congress in Lyon, France: (?P<when>.+20\d\d) \(", city="Lyon", country="France"))

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        """The student price is the same in both periods: one ticket."""
        out = super().tickets(e, page, start)
        return [tier(["Student (bachelor and master)"], t["price_gbp"], "DKK") if t["tier_label"].startswith("Student") else t for t in out]


class WADEMExtractor(Several):
    """Prices with the 10% VAT."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "WADEM", "Emergency Medicine", "World Association for Disaster and Emergency Medicine", "France", "EUR"
    LISTING_URL = "https://wadem.org/congress/paris-2027/"
    KNOWN = re.compile(r"save \u20ac25|Join the association")
    EVENTS = (Ev("WADEM Congress on Disaster and Emergency Medicine {year}", r"^Event Dates: (?P<when>.+20\d\d)$", at=LISTING_URL + "getting-there/", city="Paris", hall="Centre des Congr\u00e8s de la Villette", where=LISTING_URL,
                 about="WADEM cordially invites you", about_at=LISTING_URL, fees=LISTING_URL + "registration/", rows=r"^(?P<who>(?:WADEM|Non-)[^\n]+?)(?: \*)?\n(?P<a>\u20ac[\d,]+)\n(?P<b>\u20ac[\d,]+)\n(?P<c>\u20ac[\d,]+)\n(?P<d>\u20ac[\d,]+)$",
                 periods=(("Super early", r"^Super Early\nuntil (.+)$"), ("Early", r"^Early\n[^\n]+ \u2013 (.+)$"), ("Regular", r"^Regular\n[^\n]+ \u2013 (.+)$"), ("Late/On site", ""))),)


class EUBSExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EUBS", "General Medicine", "European Underwater and Baromedical Society", "Denmark", "EUR"
    LISTING_URL = "http://www.eubs2027.dk"
    EVENTS = (Ev("EUBS Annual Scientific Meeting {year}", r"^(?P<when>\d+-\d+\w\w \w+ 20\d\d)$", at=LISTING_URL, city="Copenhagen", about="This meeting will bring together"),)


class ESSPDExtractor(Several):
    """Those who wish to attend the summer school apply by e-mail."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ESSPD", "Psychiatry", "European Society for the Study of Personality Disorders", "Italy", "EUR"
    LISTING_URL = "https://www.esspd.eu/"
    EVENTS = (Ev("ESSPD Clinical Workshops {year}", r"^(?P<when>.+20\d\d) \u00b7 Vilnius University", city="Vilnius", hall="Vilnius University", country="Lithuania", kind="workshop"),
              Ev("ESSPD Summer School {year}", r"will take place on (?P<when>.+20\d\d) at the Alba del Borgo", at=LISTING_URL + "summer-school/", city="Fidenza", hall="Alba del Borgo", where=LISTING_URL, kind="course", about="The 2027 ESSPD Summer school"))


class SERGSExtractor(Several):
    """Its robotic courses have no fixed days."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "SERGS", "Obstetrics & Gynaecology", "Society of European Robotic Gynaecological Surgery", "France", "EUR"
    LISTING_URL = "https://conference.sergs.org/"
    KNOWN = re.compile(r"(?i)accompanying|exhibitor|20 euros|^100 \u20ac")
    EVENTS = (Ev("SERGS Annual Conference {year}", r"^(?P<when>\w+ \d+ - \d+, 20\d\d)!$", at=LISTING_URL, city="Paris", fees=LISTING_URL + "registration/",
                 rows=r"^(?P<who>SERGS member|Specialist|Resident & fellow & trainees|Nurses|Low income countries)\*{0,3}\n(?P<a>\d+ \u20ac)\n(?P<b>\d+ \u20ac)\n(?P<c>\d+ \u20ac)$",
                 periods=(("Early bird", r"^Early bird rate\nuntil (.+)$"), ("Regular", r"^Regular rate\nuntil (.+)$"), ("On site", ""))),)


class EUROGINExtractor(Several):
    """Each pass shows the full price, then the one until mid-January; three passes for delegates from Italy."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EUROGIN", "Infectious Disease", "EUROGIN", "Italy", "EUR"
    LISTING_URL = "https://www.eurogin.com/"
    KNOWN = re.compile(r"(?i)save up to|share capital")
    _BY = r"^Offer ends (\d+\w\w \w+)$"
    EVENTS = (Ev("EUROGIN International Multidisciplinary HPV Congress {year}", r"^(?P<when>\w+\. \d+-\d+, 20\d\d) \| Bologna", at=LISTING_URL, city="Bologna", hall="Bologna Congress Center", fees=LISTING_URL + "register", lines=tuple(
        row for name, head in (("4 days \u00b7 Standard", r"4-day \([^\n]+\nStandard"), ("4 days \u00b7 Middle-income countries", "Middle-income countries"), ("4 days \u00b7 Low-income countries", "Low-income countries"), ("4 days \u00b7 Student", "Student"),
                               ("4 days \u00b7 Delegates from Italy", "Delegati dall\u2019Italia"), ("4 days \u00b7 Students from Italy", "Studenti dall\u2019Italia"), ("Italian workshop, one day", "Pass per il workshop italiano"))
        for row in ((f"{name} | Early bird", rf"^{head}\n(?:\D[^\n]*\n|12 feb[^\n]*\n)+?\u20ac[\d,]+\n(\u20ac[\d,]+)$", r"^Offer ends (\d+\w\w \w+)$"), (f"{name} | Standard", rf"^{head}\n(?:\D[^\n]*\n|12 feb[^\n]*\n)+?(\u20ac[\d,]+)$")))),)


class ESDPPPExtractor(Several):
    """Prices with the 19% VAT; the evenings are extras."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ESDPPP", "Clinical Pharmacology", "European Society for Developmental Perinatal and Paediatric Pharmacology", "Germany", "EUR"
    LISTING_URL = "https://www.esdppp.org/congresses/berchtesgaden-2027/"
    KNOWN = re.compile(r"(?i)trip to|bavarian evening")
    _EARLY, _LATE = r"^Registration fees Early Bird [^\n]+\n(?:[^\n]+\n)*?", r"^Registration fees Regular [^\n]+\n(?:[^\n]+\n)*?"
    EVENTS = (Ev("ESDPPP Congress {year}", r"between (?P<when>\w+ \d+\w\w to \d+\w\w 20\d\d)", city="Berchtesgaden", hall="Kulturhof Stanggass", about="Share your research", fees="https://esdppp2027.eu/registration/", at=LISTING_URL, lines=(
        ("Member | Early bird", _EARLY + r"Members \u2013 ([\d,]+) \u20ac", r"Early Bird ([\d.]+)$"), ("Non-member | Early bird", _EARLY + r"Non \u2013 Members \u2013 ([\d,]+) \u20ac", r"Early Bird ([\d.]+)$"),
        ("PhD student | Early bird", _EARLY + r"PhD students \u2013 ([\d,]+) \u20ac", r"Early Bird ([\d.]+)$"), ("Pre-symposium (Tuesday)", r"^Pre Symposium Tuesday \u2013 ([\d,]+) \u20ac"),
        ("Member | Regular", _LATE + r"Members \u2013 ([\d,]+) \u20ac"), ("Non-member | Regular", _LATE + r"Non \u2013 Members \u2013 ([\d,]+) \u20ac"), ("PhD student | Regular", _LATE + r"PhD students \u2013 ([\d,]+) \u20ac"))),)


class ENCALSExtractor(Several):
    """The dinner is an extra."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ENCALS", "Neurology", "European Network to Cure ALS", "Germany", "EUR"
    LISTING_URL = "https://encals.eu/meetings/"
    KNOWN = re.compile(r"(?i)dinner|^(?:25|35)\.00 \u20ac")
    EVENTS = (Ev("ENCALS Meeting {year}", r"^(?P<when>\d+\u2013\d+ \w+ 20\d\d) in L\u00fcbeck", at="https://encals2027.com", city="L\u00fcbeck", fees="https://encals2027.com/registration",
                 rows=r"^(?P<who>\(Postgraduate\) students|Established researcher \(including post docs\)|Non-medical professionals|INARC members|For any other association or commitment|PRE-CONGRESS DAY [^\n]+|Industry)\*?\n(?P<a>[\d,.]+ \u20ac)\n(?P<b>[\d,.]+ \u20ac)$",
                 periods=(("Early bird", r"^Early-bird\nuntil (.+)$"), ("Regular", ""))),)


class EFASAutonomicExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "European Federation of Autonomic Societies", "Neurology", "European Federation of Autonomic Societies", "Germany", "EUR"
    LISTING_URL = "https://efas2027.welcome-manager.de/front/index.php"
    EVENTS = (Ev("EFAS Meeting {year} (autonomic nervous system)", r"28th EFAS Meeting on (?P<when>.+20\d\d) at the German", at=LISTING_URL, city="Cologne", hall="German Aerospace Center (DLR)", about="The autonomic nervous system is"),)


class EHFGExtractor(Several):
    """A policy forum; its webinars are not listed."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EHFG", "Public Health", "European Health Forum Gastein", "Austria", "EUR"
    LISTING_URL = "https://www.ehfg.org/"
    KNOWN_EVENTS = re.compile(r"(?i)webinar|commitment to action")
    EVENTS = (Ev("European Health Forum Gastein {year}", r"^EHFG (?P<year>20\d\d): (?P<when>\d+ \w+ - \d+ \w+)$", city="Bad Hofgastein"),)


class EDCTPExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EDCTP", "Infectious Disease", "Global Health EDCTP3", "Spain", "EUR"
    LISTING_URL = "https://edctpforum.eu/article/registrations-for-the-edctp-forum-2027-are-open"
    EVENTS = (Ev("EDCTP Forum {year}", r"will take place in Madrid, Spain, on (?P<when>.+20\d\d) at", at=LISTING_URL, city="Madrid", hall="IFEMA Palacio Municipal", about="The biennial EDCTP Forum", lines=(("All participants", r"EDCTP Forum 20\d\d is (free of charge)"),)),)


class ESCDExtractor(Several):
    """Its skin allergy meeting of 2027 is held, and sold, by EAACI."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ESCD", "Dermatology", "European Society of Contact Dermatitis", "Croatia", "EUR"
    LISTING_URL = "https://www.escd.org/"
    KNOWN = re.compile(r"0,00")
    KNOWN_EVENTS = re.compile(r"SAM 2027")
    EVENTS = (Ev("ESCD Congress {year}", r"^(?P<when>\d+ - \d+ \w+ 20\d\d) Zagreb", city="Zagreb"),)


class EWMAExtractor(Several):
    """Its calendar lists the meetings of many national societies."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EWMA", "Dermatology", "European Wound Management Association", "Finland", "EUR"
    LISTING_URL = "https://ewma.org/ewma2027/"
    KNOWN_EVENTS = re.compile(r"(?i)special issue|conference_draft")
    KNOWN = re.compile(r"(?i)name change|excl\. VAT|^(?:624|730|810|223|299|109|380|549|190|20|[\d,]+\.\d\d) \u20ac$")      # the same prices without VAT; the masterclasses and the forum "by invitation only" are apart

    @staticmethod
    def _who(said: str) -> str:
        """"1 DAY CONFERENCE REGISTRATION / Members of national ... / EWMA members / Non-members": the days stand once, above their first row."""
        days = re.match(r"([12]) DAY[^\n(]*(\([^)]*\))?\n", said)
        first = {"1": "1 day", "2": "2 days (26-27 May)"}[days[1]] if days else "3 days"
        anyone, member, finnish = "Non-members" in said, "EWMA members" in said, "Suomen" in said
        name = "Member or non-member" if anyone and member else "Non-member" if anyone else \
            "Member (EWMA, a cooperating national society, SHHY or the Finnish Nurses Association)" if member else \
            "Member of SHHY or the Finnish Nurses Association" if finnish else said.split("\n")[0].replace(" registration", "")
        return f"{first} \u00b7 {name}"

    EVENTS = (Ev("European Wound Management Association Conference {year}", r"will take place on (?P<when>.+20\d\d) in Helsinki", at=LISTING_URL, city="Helsinki",
                 fees=LISTING_URL + "registration-hotel/", who=_who.__func__,
                 rows=r"^(?P<who>(?:[12] DAY CONFERENCE REG[^\n]+\n)?(?:Members of national[^\n]+\n|See the list here\n|EWMA members\n|SHHY members\n|Suomen [^\n]+\n|Non-members\n|Student registration\n\([^\n]+\n|Industry delegate[^\n]+\n)+)"
                      r"(?P<a>[\d,]+ \u20ac)\n\([^\n]+\n(?P<b>[\d,]+ \u20ac)\n\([^\n]+\n(?P<c>[\d,]+ \u20ac)$(?=[\s\S]*^Other Registration Fees$)",
                 periods=(("Early", r"^Until and incl\. (.+20\d\d)$"), ("Regular", r"^9 April \u2013 (.+20\d\d)$"), ("Late", ""))),
              Ev("European Wound Management Association Conference {year}", r"will take place on (?P<when>.+20\d\d) in Amsterdam", at="https://ewma.org/ewma-2028-conference/", city="Amsterdam", country="Netherlands", about="EWMA 2028 will feature"))


class ESLDExtractor(Several):
    """Its sessions at congresses of others are left out."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ESLD", "Dermatology", "European Society for Lasers and Energy-Based Devices", "Bulgaria", "EUR"
    LISTING_URL = "https://www.esld.eu/esld-events"
    KNOWN_EVENTS = re.compile(r"(?i)IMCAS|EADV|collaborative|ESLD THURSDAY|janvier")
    EVENTS = (Ev("ESLD Hands-On Laser & EBD Teaching Course {year}", r"^Sofia, Bulgaria\n(?P<when>.+20\d\d)$", at="https://www.esld.eu/news-detail/96-registration-now-open-esld-hands-on-laser-ebd-teaching-course-sofia-2027", city="Sofia",
                 hall="Ac\u0131badem City Clinic - University Hospital Tokuda", kind="course", about="This course is designed to combine",
                 fees="https://www.esld.eu/esld-teaching-course", lines=(("Member", r"^Members fee\n(\d+ \u20ac)$"), ("Non-member", r"^Non members fee\n(\d+ \u20ac)$"))),)


class EHTELExtractor(Several):
    """Its calendar also lists congresses of others; the evening before is for members."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "EHTEL", "Digital Health", "European Health Telematics Association", "Belgium", "EUR"
    LISTING_URL = "https://www.ehtel.eu/ehtel-symposium.html"
    NO_PRICES_AT = re.compile(r"tickettailor\.com")                       # asks for a human check
    KNOWN_EVENTS = re.compile(r"(?i)get-together|reception|digital health week|integrated care|management conference|HLTH")
    EVENTS = (Ev("Thought Leader EHTEL Symposium {year}", r"^(?P<when>\d+ \w+ 20\d\d): Thought Leader EHTEL Symposium", at=LISTING_URL, city="Brussels", hall="Ateliers des Tanneurs", about="On 26-27 January 2027, we move"),)


class EuroNetMRPHExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "EuroNet MRPH", "Public Health", "European Network of Medical Residents in Public Health"
    LISTING_URL = "https://euronetmrph.org/meetings/"
    EVENTS = (Ev("EuroNet MRPH Spring Meeting {year}", r"^The Spring Meeting 20\d\d, Thursday (?P<when>\d+ and Friday \d+ \w+ 20\d\d)", city="London", hall="Imperial College London", kind="meeting"),)


class OsteologyExtractor(Several):
    """Symposia of its national groups and its research academies, each with its own currency; the academies' prices are shown without tax."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Osteology Foundation", "Dentistry", "Osteology Foundation", "Switzerland", "CHF"
    LISTING_URL = "https://www.osteology.org/en/events"
    KNOWN = re.compile(r"conomisez")
    _AT = "https://www.osteology.org/"
    _FEES = (("Early career", r"^Early Career Fee\n(CHF [\d,]+)$"), ("Experienced professional", r"^Experience[ds] Professional Fee\n(CHF [\d,]+)$"))
    EVENTS = (
        Ev("National Osteology Symposium London {year}", r"^Friday (?P<when>\d+\w\w March 20\d\d)$", at=_AT + "en/london", city="London", country="United Kingdom", hall="Royal College of Physicians", currency="GBP", about="A one-day intensive immersion", lines=(
            ("Full programme | Early bird", r"^Early Bird Fees\n(\u00a3\d+)$", r"price \( From (1st January 20\d\d)"), ("Full programme | Late", r"^Late Fees\n(\u00a3\d+)$"), ("Student (lectures only)", r"^Student Fees \(Lectures only\)\n(\u00a3\d+)$"))),
        Ev("National Osteology Symposium Bordeaux {year}", r"^(?P<when>\d+\u2013\d+ avril 20\d\d), Palais de la Bourse", at=_AT + "bordeaux", city="Bordeaux", country="France", hall="Palais de la Bourse", currency="EUR", lines=(
            ("Early bird", r"^(\d+ \u20ac) au lieu de", r"^Tarif Early Bird jusqu'au (.+20\d\d)$"), ("Standard", r"au lieu de (\d+ \u20ac)"))),
        Ev("Osteology Research Academy Zurich {year}", r"^(?P<when>\d+-\d+ \w+ 20\d\d) \|", at=_AT + "ora-zurich", city="Zurich", hall="University of Zurich", kind="course", about="Master the complete research journey", lines=_FEES),
        Ev("Osteology Research Academy Boston {year}", r"^(?P<when>\d+-\d+ \w+ 20\d\d) \|", at=_AT + "ora-boston", city="Boston", country="United States", hall="Harvard School of Dental Medicine", kind="course", about="Master advanced techniques", lines=_FEES))


class ORCAExtractor(Several):
    """Joint meeting with the American Academy of Cariology, on that academy's site; guests pay for the evenings only."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ORCA", "Dentistry", "European Organisation for Caries Research", "United States", "USD"
    LISTING_URL = "https://aacariology.org/2027-aac-orca-conference/"
    KNOWN = re.compile(r"(?i)accompanying|^\$(?:250|300)$")
    EVENTS = (Ev("AAC/ORCA Conference {year}", r"^Join us in Ann Arbor, Michigan, (?P<when>\w+ \d+\u2013\d+, 20\d\d)", at=LISTING_URL, city="Ann Arbor", hall="University of Michigan School of Dentistry", about="Bringing together academics",
                 rows=r"^(?P<who>Members \(AAC and/or ORCA\)|Nonmembers|One day registration)\*?\n(?P<a>\$\d+)\n(?P<b>\$\d+)$", periods=(("Early bird", r"^Early bird \u00a7\n\((.+)\)$"), ("Standard", ""))),)


class ECGExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "European College of Gerodontology", "Dentistry", "European College of Gerodontology", "Spain", "EUR"
    LISTING_URL = "https://gerodontology.eu/annual-meeting/"
    KNOWN = re.compile(r"\u20ac3,000")
    EVENTS = (Ev("European College of Gerodontology Congress {year}", r"^Madrid, Spain\n(?P<when>.+20\d\d)$", city="Madrid"),)
