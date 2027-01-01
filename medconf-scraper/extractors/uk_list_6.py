"""Masterlist v2, fifth round: British societies and organisers of priority 3, second part (see `several`)."""
import re
from datetime import date
from typing import Any, Dict, List, Optional

from .event_site import page_lines, tier
from .main_list_3 import days
from .several import Ev, Several
from .society_reader import in_reach

_VAT = "incl. 20% VAT"


class PiPExtractor(Several):
    """Its news page is the list; each conference has a page with its tickets. Speakers' tickets are not for delegates."""
    SOCIETY, SPECIALTY, ORGANISER = "Partners in Paediatrics", "Paediatrics", "Partners in Paediatrics"
    LISTING_URL = "https://partnersinpaediatrics.org/news-events/?z=1&cat=events"
    _AT = "https://partnersinpaediatrics.org/news-events/"
    KNOWN = re.compile(r"Speakers, Moderators")
    EVENTS = (
        Ev("PAN Trainee Prize Evening {year}", r"^PAN Trainee Prize Evening \u2013 Thursday (?P<when>.+20\d\d)$", city="Birmingham", hall="Medicine Bakery", address="Mailbox, 53 Wharfside St, Birmingham B1 1RE", kind="meeting"),
        Ev("Paediatric Advanced Practice Network (PAPn) Conference {year}", r"^Date: Friday (?P<when>.+20\d\d)$", at=_AT + "paediatric-advanced-practice-network-papn-conference-2027/", city="Sheffield",
           hall="Education Centre, Sheffield Children\u2019s Hospital", address="100 Napier Street, Sheffield, S11 8HA", about="The Paediatric Advanced Practice Network (PAPn) would like", lines=(
            ("Partners in Paediatrics member organisations", r"ONLY\. If your trust[^\n]+\n\u00a3 ([\d.]+)"), ("General admission", r"^General Admission Ticket\n\u00a3 ([\d.]+)"))),
        Ev("Paediatric Anaesthetic Network (PAN) Annual Conference {year}", r"^Friday (?P<when>\d+\w\w \w+ 20\d\d)$", at=_AT + "paediatric-anaesthetic-network-pan-annual-conference-2027/", city="Birmingham", hall="theStudio",
           about="We are delighted to welcome you", lines=tuple((n, rf"^{n.replace(' / ', ' ?/ ?')}\n\u00a3 ([\d.]+)") for n in ("Consultants / SAS Grades", "Residents / Fellows", "AHP's / Other"))))


class SAGExtractor(Several):
    """Tickets are sold on bookcpd.com, whose page names them only in its data for search engines and in the booking box."""
    SOCIETY, SPECIALTY, ORGANISER = "Scottish Airway Group", "Anaesthetics", "Scottish Airway Group"
    LISTING_URL = "https://bookcpd.com/events/scottish-airway-group-annual-meeting-2027"
    EVENTS = (Ev("Scottish Airway Group Annual Meeting {year}", r"^(?P<when>\d+ \w+ 20\d\d)$", city="Glasgow", hall="Strathclyde University Technology & Innovation Centre", address="99 George Street", about="Once again, we have put together", cpd=r"^(\d+) CPD Points$", offers=True),)


class SDSExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "Scottish Dermatological Society", "Dermatology", "Scottish Dermatological Society"
    LISTING_URL = "https://www.sdsevents.org/"
    KNOWN = re.compile(r"\u00a310\.00|from \u00a30")
    EVENTS = (Ev("Scottish Skin Cancer Annual Meeting {year}", r"^SCOTTISH SKIN CANCER ANNUAL MEETING 20\d\d\nThursday (?P<when>.+20\d\d)$", at=LISTING_URL, city="Edinburgh", hall="Dynamic Earth", address="112-116 Holyrood Road, Edinburgh, EH8 8AS",
                 form="hybrid", fees="https://sdsevents.org/scottish-skin-cancer-meeting",
                 lines=tuple((f"{n} | {k}", rf"^{n}{v} - (\u00a3[\d.]+)$") for k, v in (("In person", ""), ("Virtual", " - virtual")) for n in ("Full registration", "Trainees/Nurses/AHP", "Audit staff"))),)


class SICSExtractor(Several):
    """Its events page also carries meetings of other Scottish societies."""
    SOCIETY, SPECIALTY, ORGANISER = "SICS", "Intensive Care Medicine", "Scottish Intensive Care Society"
    LISTING_URL = "https://www.scottishintensivecare.org.uk/events/"
    KNOWN_EVENTS = re.compile(r"(?i)west of scotland|sics 2026")
    EVENTS = (Ev("SICS Annual Scientific Meeting {year}", r"^(?P<when>\d+\u2013\d+ \w+ 20\d\d) \| Crieff Hydro", at=LISTING_URL + "sics-annual-scientific-meeting-2027/", city="Crieff", hall="Crieff Hydro", about="This year\u2019s meeting promises"),)


class SOCExtractor(Several):
    """MAVERICK, on its home page, is Moorfields' own."""
    SOCIETY, SPECIALTY, ORGANISER = "Scottish Ophthalmological Club", "Ophthalmology", "Scottish Ophthalmological Club"
    LISTING_URL = "https://www.s-o-c.org.uk/Meetings-Info/meetings.php"
    KNOWN_EVENTS = re.compile(r"(?i)MAVERICK|Moorfields")
    KNOWN = re.compile(r"(?i)prize")
    _ONE = "https://www.s-o-c.org.uk/Meetings-Info/meetingDetails/Scottish-Ophthalmological-Club-Spring-Meeting"
    EVENTS = (Ev("Scottish Ophthalmological Club Spring Meeting {year}", r"^Scottish Ophthalmological Club Spring Meeting\nDate: Friday (?P<when>.+20\d\d)$", city="Glasgow", hall="Glasgow Marriott Hotel", address="500 Argyle Street, Glasgow, G3 8RR", where=_ONE, fees=_ONE, lines=tuple(
        (f"{said} | {when}", rf"^{row}\n" + r"\u00a3\d+\n" * k + r"\u00a3(\d+)$") for said, row in (
            ("Ophthalmologist or doctor", "Ophthalmologist/Doctor"), ("Retired ophthalmologist or doctor", "Retired Ophthalmologist/Doctor"), ("Community optometrist", "Community Optometrist"), ("Hospital optometrist", "Hospital Optometrist"),
            ("Nurse", "Nurses"), ("Orthoptist", "Orthoptists"), ("Medical student", r"Medical Students \(Free if chosen to present\)")) for k, when in enumerate(("Regular", "Late")))),)


class SSGExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "Scottish Society of Gastroenterology", "Gastroenterology", "Scottish Society of Gastroenterology"
    LISTING_URL = "https://www.thessg.org/content/meetings-calendar"
    _AT = "https://www.thessg.org/scottish-society-gastroenterology-"
    _CME = "https://www.cmevents.co/events/ercp"                          # names only its lowest price ("from \u00a350"), the rest show after a choice
    KNOWN_EVENTS = re.compile(r"(?i)bile duct")                          # listed from the RCPSG
    KNOWN = re.compile(r"(?i)from \u00a350|^\u00a365\.00$")
    EVENTS = (
        Ev("ERCP & EUS Symposium {year}", r"^ERCP & EUS Symposium \w+day, (?P<when>\d+ \w+, 20\d\d to \w+, \d+ \w+, 20\d\d)$", city="Stoke on Trent", hall="DoubleTree by Hilton Stoke on Trent", address="Etruria Hall Festival Way, Stoke-on-Trent ST1 5BQ",
           where=_CME, about="Join this symposium for Practical ERCP", about_at=_CME, book=_CME),
        Ev("Scottish Society of Gastroenterology Summer Meeting {year}", r"^\w+day, (?P<when>\d+ \w+, 20\d\d to \w+, \d+ \w+, 20\d\d)$", at=_AT + "summer-meeting-2027", city="Dunblane"),
        Ev("Scottish Society of Gastroenterology Winter Meeting {year}", r"^\w+day, (?P<when>\d+ \w+, 20\d\d to \w+, \d+ \w+, 20\d\d)$", at=_AT + "winter-meeting-2027", city="Dunblane"))


class SSPExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "Scottish Society of Physicians", "General Medicine", "Scottish Society of Physicians"
    LISTING_URL = "https://www.scottishphysicians.org.uk/node/137"
    EVENTS = (Ev("Scottish Society of Physicians Annual Meeting {year}", r"will take place on Thursday (?P<when>\d+ & Friday \d+ \w+ 20\d\d)", city="Edinburgh", hall="Royal College of Physicians of Edinburgh"),)


class SASWRExtractor(Several):
    """The prices of its booking list are those of past meetings: this one says "Details TBC"."""
    SOCIETY, SPECIALTY, ORGANISER = "SASWR", "Anaesthetics", "Society of Anaesthetists of the South Western Region"
    LISTING_URL = "https://saswr.org/Meeting-Registration"
    KNOWN_EVENTS = re.compile(r"(?i)dinner|20(?:1\d|2[0-6])")
    EVENTS = (Ev("SASWR Spring Meeting {year}", r"^20\d\d Spring Meeting\nStart\n(?P<when>\d+ \w+ 20\d\d)\n[^\n]+\nEnd\n(?P<end>\d+ \w+ 20\d\d)$", city="Torbay"),)


class SPWExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "Society of Physicians in Wales", "General Medicine", "Society of Physicians in Wales"
    LISTING_URL = "https://www.societyofphysiciansinwales.co.uk/"
    NO_PRICES_AT = re.compile(r"square\.site")                                # its shop still sells the 2026 meetings
    EVENTS = (Ev("Society of Physicians in Wales Spring Meeting {year}", r"^Spring Meeting, Portmeirion Village\n(?P<when>.+20\d\d)$", city="Portmeirion"),)


class SENAExtractor(Several):
    """Free to attend, as its home page says."""
    SOCIETY, SPECIALTY, ORGANISER = "SENA", "Neurology", "South of England Neurosciences Association"
    LISTING_URL = "https://www.sena.org.uk/meetings/"
    _X = dict(city="London", hall="Royal Society of Medicine", address="1 Wimpole Street, London W1G 0AE", kind="meeting", fees="https://www.sena.org.uk/", year="SENA meetings",
              about="The aim of the SENA meetings", about_at="https://www.sena.org.uk/", lines=(("All delegates", r"SENA meetings is that they are (free) to attend"),))
    EVENTS = tuple(Ev(f"SENA {t} Meeting {{year}}", rf"^{t} 20\d\d\n[^\n]+\n(?P<when>\d+ \w+ 20\d\d)\n@The Royal Society of Medicine$", **x) for x in (_X,) for t in ("Spring", "Autumn"))


class WelshICSExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "Welsh Intensive Care Society", "Intensive Care Medicine", "Welsh Intensive Care Society"
    LISTING_URL = "https://www.welshics.org/wics-summer-scientific-meeting-2027"
    EVENTS = (Ev("Welsh Intensive Care Society Summer Scientific Meeting {year}", r"^Cardigan, West Wales - Monday & Tuesday (?P<when>\d+\w\w and \d+\w\w) of (?P<month>\w+ 20\d\d)$", city="Cardigan", hall="The Cliff Hotel and Spa"),)


class WSSExtractor(Several):
    """The shop shows "£0.00" until the registration opens: no price."""
    SOCIETY, SPECIALTY, ORGANISER = "Welsh Surgical Society", "General Surgery", "Welsh Surgical Society"
    LISTING_URL = "https://www.welshsurgeons.com/meetings-events/"
    KNOWN = re.compile(r"\u00a3199|\u00a30\.00")
    EVENTS = (Ev("Welsh Surgical Society Spring Meeting {year}", r"Spring meeting in Conwy on the (?P<when>.+20\d\d)\.$", at="https://www.welshsurgeons.com/event/welsh-surgeons-spring-meeting-2027/", city="Conwy", hall="The Quay Hotel",
                 address="Deganwy Quay, Deganwy, Conwy, LL31 9DJ"),)


class WessexICSExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "Wessex Intensive Care Society", "Intensive Care Medicine", "Wessex Intensive Care Society"
    LISTING_URL = "https://wessexintensivecare.org/events"
    KNOWN = re.compile(r"\u00a3250|\u00a335/head")
    EVENTS = (Ev("Wessex Intensive Care Society Summer Meeting {year}", r"^WICS Summer Meeting\nFriday (?P<when>.+20\d\d)$", city="Poole", hall="RNLI College", book="https://buytickets.at/wics/2418709"),)


class WoSSAExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "WoSSA", "Anaesthetics", "West of Scotland Society of Anaesthetists"
    LISTING_URL = "https://www.wossa.org.uk/meetings"
    EVENTS = (Ev("WoSSA Spring Scientific Meeting {year}", r"^Date: Friday (?P<when>.+20\d\d)$", kind="meeting", lines=(("All delegates", r"(?i)\b(free) (?:for all )?to (?:attend|all)|(?i:free for all)"),)),)


class HBGExtractor(Several):
    """Sold on Eventbrite. Its own courses have no day yet."""
    SOCIETY, SPECIALTY, ORGANISER = "Herts and Beds Gastroenterology", "Gastroenterology", "Herts and Beds Gastroenterology"
    LISTING_URL = "https://hertsandbedsgastro.co.uk/"
    EVENTS = (Ev("Herts and Beds Gastroenterology Symposium {year}", r"^Monday (?P<when>\d+\w\w \w+ 20\d\d)$", city="Harpenden", hall="Rothamsted Enterprises",
                 where="https://www.eventbrite.co.uk/e/herts-and-beds-gastroenterology-symposium-2027-tickets-2005071881974"),)


class CSOSExtractor(Several):
    """The price stands in the "warning order", a leaflet; the dinner is an extra."""
    SOCIETY, SPECIALTY, ORGANISER = "CSOS", "Trauma & Orthopaedics", "Combined Services Orthopaedic Society"
    LISTING_URL = "https://www.csos.org.uk/csos-2027"
    KNOWN = re.compile(r"(?i)dinner|\u00a3100 per person")
    KNOWN_EVENTS = re.compile(r"(?i)conference ticket")
    _X = dict(city="Cardiff", hall="Royal Welsh College of Music and Drama")
    EVENTS = (Ev("CSOS Annual Research Meeting {year}", r"^CSOS Cardiff\n(?P<when>.+20\d\d)$", at=LISTING_URL, address="Cathays Park, Cardiff CF10 3ER", about="The aim of the conference", fees="https://www.csos.org.uk/s/CSOS-2027-Warning-order.pdf", year="two-day meeting", book=LISTING_URL, lines=(
                  ("Officers", r"(\u00a3\d+) for Officers"), ("Foundation trainees, non-commissioned officers and junior ranks", r"(\u00a3\d+) for Foundation trainees"), ("Medical students", r"(\u00a3\d+) for Medical Students")), **_X),
              Ev("iCSOS Instructional Course {year}", r"^(?P<when>\d+ & \d+ \w+ 20\d\d)$", at="https://www.csos.org.uk/icsos-2027", kind="course", about="ICSOS is the instructional CSOS", lines=(("All delegates", r"iCSOS will be (free) with funding"),), **_X))


class STARExtractor(Several):
    """The page names the day first, without more than "Save the date"."""
    SOCIETY, SPECIALTY, ORGANISER = "STAR", "Anaesthetics", "Severn Trainee Anaesthetic Research"
    LISTING_URL = "https://www.anaesthesiaresearch.org/conference"
    EVENTS = (Ev("STAR Conference {year}", r"^SAVE THE DATE\n(?P<when>\w+ \d+\w\w 20\d\d)$", city="Bristol", hall="Learning & Research Centre, Southmead Hospital", address="Southmead Road, Westbury-on-Trym, Bristol BS10 5NB"),)


class NWNODNExtractor(Several):
    """The annual conference is booked on medtribe.com, which asks AI readers to stay out: never opened; the price stands on the network's own page."""
    SOCIETY, SPECIALTY, ORGANISER = "NWNODN", "Neonatology", "North West Neonatal Operational Delivery Network"
    LISTING_URL = "https://www.neonatalnetwork.co.uk/nwnodn/events/"
    FORBIDDEN_HOSTS = ("medtribe.com",)
    NO_PRICES_AT = re.compile(r"medtribe\.com")
    EVENTS = (Ev("NWNODN Annual Conference {year}", r"^NWNODN Annual Conference 20\d\d\n(?:Featured\n)?(?P<when>\d+ \w+, 20\d\d)", city="Wigan", hall="The Edge", address="Riveredge, Wigan", about="Whether you\u2019re looking to expand", lines=(
                  ("All delegates", r"^Riveredge, Wigan\n[^\n]+\n(\u00a3[\d.]+)$"),)),
              Ev("NeoBEE \u2013 Neonatal Best Practice Education Event {year}", r"Date: (?P<when>.+20\d\d)$", at="https://www.neonatalnetwork.co.uk/nwnodn/event/neobee-neonatal-best-practice-education-event/",
                 city="Solihull", hall="Cranmore Park Conference Centre"))


class BestPracticeExtractor(Several):
    """Free for British healthcare professionals; the others pay, and the page gives that price without the VAT."""
    SOCIETY, SPECIALTY, ORGANISER = "Best Practice Show", "General Practice", "CloserStill Media"
    LISTING_URL = "https://www.bestpracticeshow.co.uk/"
    KNOWN = re.compile(r"transaction fee|invitation letter|\u00a3799 ?\+ ?VAT")
    EVENTS = (Ev("Best Practice London {year}", r"^Best Practice London\n(?P<when>.+20\d\d)$", city="London", hall="Olympia London", fees=LISTING_URL + "london/register", lines=(
                  ("Healthcare professionals in the NHS, primary care and related settings", r"Registration is (free) for eligible healthcare professionals"),
                  ("International delegates and commercial companies | " + _VAT, r"passes are priced at \u00a3(\d+) ?\+ ?VAT"))),
              Ev("Best Practice Birmingham {year}", r"(?i)^(?P<when>\d+-\d+ \w+ 20\d\d) \| NEC Birmingham$", city="Birmingham", hall="NEC Birmingham", cpd=r"^(\d+) CPD points by attending", at=LISTING_URL + "birmingham",
                 lines=(("Healthcare professionals in primary care", r"Best Practice Birmingham is (free) to attend for eligible healthcare professionals"),)))


class PeriOpXExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "PeriOpX", "Anaesthetics", "PeriOpX"
    LISTING_URL = "https://www.periopx.com/"
    EVENTS = (Ev("PeriOpX Perioperative Anaesthesia Symposium {year}", r"^(?P<when>\d+ & \d+ \w+ 20\d\d)$", at=LISTING_URL, city="Isleworth", hall="DTEC, West Middlesex University Hospital", address="Twickenham Road, Isleworth, Middlesex, TW7 6AF", about="Join us on 25th", cpd=r"^(\d+) CPD points (?:already )?accredited by the RCoA",
                 where="https://www.eventbrite.co.uk/e/periop-x-2027-perioperative-anaesthesia-symposium-tickets-2004976234891"),)


class _Listing(Several):
    """An organiser whose list gives title, day and hall for each conference; `WANTED` says which are about clinical care."""
    CARD = WANTED = re.compile("")
    ADDRESS = re.compile("")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], 0
        hrefs = [m for m in re.findall(r'href="([^"#]+)"', html) if self.ADDRESS.search(m)]
        for m in self.CARD.finditer("\n".join(page_lines(html))):
            start, end = days(m["when"].replace(",", ""))
            seen += 1
            if not start or not in_reach(start, today) or not self.WANTED.search(m["title"]):
                self.left_out.append((start or "", end or ""))
                continue
            at = self.page_of(m["title"], start, hrefs)
            if not at:
                self.unread.append(f"no page found for {m['title']} ({start})")
                continue
            out.append({"title": m["title"], "booking_url": at, "start_date": start, "end_date": end, "hall": m["hall"]})
        return out if seen else None

    def page_of(self, title: str, start: str, hrefs: List[str]) -> str:
        raise NotImplementedError


class ConvenzisExtractor(_Listing):
    """NHS conferences; the ones about buildings, computers and staffing are left out. Prices without VAT, shown with it. A title that is held twice a year
    is told apart by its page's own day."""
    SOCIETY, SPECIALTY, ORGANISER = "Convenzis", "Medical Leadership", "Convenzis"
    LISTING_URL = "https://www.convenzis.co.uk/events"
    CARD = re.compile(r"^(?P<title>.{12,})\n\d\d:\d\d [ap]m\n(?P<when>\d\d \w{3}, 20\d\d)\n(?P<hall>.+)\nBook tickets$", re.M)
    WANTED = re.compile(r"(?i)^(?:radvision|path360|careanywhere|lungvision|cardiovision|futurepoct|endoscopy360|genomicsconnect|oncologyconnect|chcfuture|nhteams)|decontamination")
    ADDRESS = re.compile(r"/events/[\w-]+$")
    KNOWN = re.compile(r"(?i)prize draw|charity of the ye|\u00a3100 voucher")
    KNOWN_EVENTS = re.compile(r"(?i)estates|cyber|hope congress|EPR|net ?zero|peoplefirst|patientpath|procure|digital|AI")
    SUBJECT = (("radvision", "Radiology"), ("path360", "Pathology"), ("lungvision", "Respiratory Medicine"), ("cardiovision", "Cardiology"), ("endoscopy", "Gastroenterology"), ("genomics", "Clinical Genetics"), ("oncology", "Medical Oncology"))

    def page_of(self, title: str, start: str, hrefs: List[str]) -> str:
        first = re.split(r"[^a-z0-9]", title.lower())[0]
        for u in dict.fromkeys(hrefs):
            slug = u.rsplit("/", 1)[1].lower().replace("-", "")
            if slug.startswith(first) and self.days_of(self.get(u if u.startswith("http") else "https://www.convenzis.co.uk" + u)) == start:
                return u if u.startswith("http") else "https://www.convenzis.co.uk" + u
        return ""

    @staticmethod
    def days_of(page: str) -> str:
        m = re.search(r"^Date\n(.+)$", "\n".join(page_lines(page)), re.M)
        return (days(m[1].replace(",", ""))[0] or "") if m else ""

    def event(self, shell: Dict[str, Any]) -> Ev:
        town = next((t for t in ("London", "Manchester", "Leeds", "Cardiff", "Glasgow", "Birmingham") if re.search(rf"\b{t}\b", shell["hall"])), "")
        hall, _, rest = shell["hall"].partition(", ")
        return Ev(shell["title"], "", city=town, hall=hall, address=rest, tables=("",), year="Book your tickets", cpd=r"(?i)\b(\d+) CPD points")

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        lines = page_lines(page)
        rows = [(lines[i - 1], m) for i, ln in enumerate(lines) for m in [re.fullmatch(r"\u00a3([\d,]+\.\d\d) (excl|No) VAT", ln)] if m and i]
        return [tier([name, _VAT if m[2] == "excl" else ""], round(float(m[1].replace(",", "")) * (1.2 if m[2] == "excl" else 1), 2), "GBP") for name, m in rows]


class IGPPExtractor(_Listing):
    """A public policy institute: only its conferences about patient care. Free for the public sector; no price for others before the booking form."""
    SOCIETY, SPECIALTY, ORGANISER = "IGPP", "Medical Leadership", "Institute of Government and Public Policy"
    LISTING_URL = "https://igpp.org.uk/events"
    CARD = re.compile(r"^(?P<title>.{12,})\nEvent\nEvent Details\n(?P<when>\d+ \w+ 20\d\d)\n(?P<hall>.+)$", re.M)
    WANTED = re.compile(r"(?i)surgery|healthcare conference|operating theatres|patient|nursing|mental health|cancer")
    ADDRESS = re.compile(r"/event/\w+$")
    KNOWN_EVENTS = re.compile(r".")

    def page_of(self, title: str, start: str, hrefs: List[str]) -> str:
        said = re.sub(r"\W+", "_", title.lower()).strip("_")
        at = next((u for u in hrefs if re.sub(r"^the_", "", u.rsplit("/", 1)[1].lower()) == re.sub(r"^the_", "", said)), "")
        return at if at.startswith("http") or not at else "https://igpp.org.uk" + at

    def event(self, shell: Dict[str, Any]) -> Ev:
        hall, _, town = shell["hall"].partition(", ")
        return Ev(shell["title"], "", city=town, hall=hall, about="Join the Institute of Government" if "Surgery" in shell["title"] else "The Institute of Government", year="PLEASE NOTE", lines=(("Delegate, public, NHS and voluntary sectors", r"PLEASE NOTE: (Free) delegate registration"),))


class GIANTExtractor(Several):
    """Free for NHS staff; the rest pay more in four steps, printed without the VAT."""
    SOCIETY, SPECIALTY, ORGANISER = "GIANT Health", "Digital Health", "GIANT Health"
    LISTING_URL = "https://www.giant.health/giant-2027"
    KNOWN = re.compile(r"RRP|Uber voucher|\u00a344 billion")
    _P = (("Super early bird", "Super Early Bird", r"1st Jan - (10th July)"), ("Early bird", "Early Bird", r"10th July - (9th Oct)"), ("Regular", "10th Oct", ""), ("Last chance", "30th Nov", ""))
    EVENTS = (Ev("GIANT Health {year}", r"^Monday (?P<when>\d+\w\w and Tuesday \d+\w\w \w+ 20\d\d)$", at=LISTING_URL, city="London", hall="Business Design Centre", address="52 Upper Street, London N1 0QH", fees="https://www.giant.health/tickets", lines=(
        ("NHS staff and community health providers", r"This event is (FREE) TO ATTEND for NHS"), ("Academic and government | " + _VAT, r"^Ticket for Academic and Government\.\n(\u00a3\d+) \+ VAT"),
        *((f"{who} | {name} | {_VAT}", rf"^{at}[^\n]*\n(?:[^\n]* - [^\n]*\n)?(?:{who}|Business: [^\n]+\n{who}): (\u00a3\d+) \+ VAT", *([until] if until else [])) for name, at, until in _P for who in ("Business", "Executive")))),)


class MMCExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "Midlands Medical Conferences", "Anaesthetics", "Midlands Medical Conferences CIC"
    LISTING_URL = "https://www.midlandsmedicalconferences.org/events-1"
    KNOWN = re.compile(r"\u00a336 administration")
    _WHO = ("Consultants, Specialists and SAS Doctors", "Resident Doctors and MTI Doctors", "Nurses, Retired Doctors, ACPs, AAs, AHPs and ACCPs", "Foundation Year Doctors")
    EVENTS = (Ev("Preparing for the Future: Anaesthesia, Critical Care, Pain Medicine, Perioperative Medicine & Research {year}", r"^Preparing for the Future: [^\n]+\nFriday (?P<when>.+20\d\d)$", city="London", hall="Leonardo Royal Hotel London Tower Bridge",
                 address="45 Prescot Street, London, England, E1 8GP", form="hybrid", about="This one-day, in-person and online conference", fees="https://www.midlandsmedicalconferences.org/january-2027", lines=tuple(
                     (f"{w} | {k}", rf"^{w}\n{skip}(\u00a3\d+)$") for w in _WHO for k, skip in (("In person", ""), ("Online", r"\u00a3\d+\n"))) + tuple(
                     (f"Low- and lower-middle-income countries, Europe (excluding the UK and Ireland) and students | {k}", rf"^Doctors working in low-income[^\n]+\n{skip}(\u00a3\d+)$") for k, skip in (("In person", ""), ("Online", r"\u00a3\d+\n")))),)


class HRIExtractor(Several):
    """Each rate has two columns: low and high income countries; prices with VAT."""
    SOCIETY, SPECIALTY, ORGANISER = "Harm Reduction International", "Public Health", "Harm Reduction International"
    LISTING_URL = "https://hr27.hri.global/"
    _R = (("Early bird", r"^Early bird rate\n[^\n]+\n", r"^Early bird rate\nuntil ([\d/]+)$"), ("Standard", r"^Standard rate\n[^\n]+\n", ""))
    EVENTS = (Ev("Harm Reduction International Conference {year} (HR27)", r"^(?P<when>\d+ - \d+ \w+ 20\d\d)$", at=LISTING_URL, city="Belfast", hall="ICC Belfast", about="The Harm Reduction International Conference", fees=LISTING_URL + "registration/", lines=(
        *((f"{who} | {name}", at + skip + r"(\u00a3[\d,.]+)$", *([until] if until else [])) for name, at, until in _R for who, skip in (("Low income country, student or unwaged", ""), ("High income country", r"\u00a3[\d,.]+\ninc\. VAT\n"))),
        ("All delegates | Onsite", r"^Onsite rate\n[^\n]+\n(\u00a3[\d,.]+)$"))),)


class SHIFTExtractor(Several):
    """Its price list names the private sector only; what the public sector pays is not said."""
    SOCIETY, SPECIALTY, ORGANISER = "SHIFT Health & Care", "Digital Health", "SHIFT Health & Care"
    LISTING_URL = "https://www.shiftevent.co.uk/registration"
    EVENTS = (Ev("SHIFT Health & Care {year}", r"^When\n(?P<when>.+20\d\d)$", city="London", hall="Excel London", lines=(("Private sector", r"^Private Sector - (\u00a3\d+)$"),)),)
