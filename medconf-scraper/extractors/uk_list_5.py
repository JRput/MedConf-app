"""Masterlist v2, fifth round: British and Irish societies of priority 3, first part. Each event is found on its own page by the words that
give its days (see `several`)."""
import re
from datetime import date
from typing import Any, Dict, List

from .event_site import page_lines, tier
from .several import Ev, Several


class MSENHSExtractor(Several):
    """Its tickets are sold on medtribe.com, which asks AI readers to stay out: never opened, so no prices."""
    SOCIETY, SPECIALTY, ORGANISER = "MSE NHS", "Medical Education", "Mid and South Essex NHS Foundation Trust"
    LISTING_URL = "https://www.mse.nhs.uk/innovation-in-medical-education-conference"
    NO_PRICES_AT = re.compile(r"medtribe\.com")
    FORBIDDEN_HOSTS = ("medtribe.com",)
    KNOWN_EVENTS = re.compile(r"(?i)christmas|kidney")
    EVENTS = (Ev("International Innovation in Medical Education Conference {year}", r"at The Cliffs Pavilion on (?P<when>\d+ \w+ 20\d\d)", city="Southend-on-Sea", hall="Cliffs Pavilion", about="This one-day conference is dedicated"),)


class BIGSPDExtractor(Several):
    """The gala dinner for those who stay elsewhere is an extra."""
    SOCIETY, SPECIALTY, ORGANISER = "BIGSPD", "Psychiatry", "British and Irish Group for the Study of Personality Disorder"
    LISTING_URL = "https://bigspd.org.uk/conference-2027/"
    KNOWN = re.compile(r"^\u00a380$|Dinner Event")
    _UNTIL = r"Early Bird registration until (\d+\w\w \w+ 20\d\d)$"
    EVENTS = (Ev("BIGSPD Annual Conference {year}", r"^Join us in Birmingham, (?P<when>\d+\w\w to \d+\w\w \w+ 20\d\d)", city="Birmingham", about="Join us in Birmingham", lines=(
        ("3-day residential | Early bird", r"2 nights Accommodation\nEarly Bird registration until [^\n]+\n(\u00a3\d+)", _UNTIL), ("3-day residential | Standard", r"2 nights Accommodation\n[^\n]+\n[^\n]+\nStandard[^\n]+\n(\u00a3\d+)"),
        ("Non-residential | Early bird", r"^Non-Residential[^\n]+\nEarly Bird[^\n]+\n(\u00a3\d+)", _UNTIL), ("Non-residential | Standard", r"^Non-Residential[^\n]+\n[^\n]+\n[^\n]+\nStandard[^\n]+\n(\u00a3\d+)"),
        ("Single day | Early bird", r"fee per day\n(\u00a3\d+)\nStandard", _UNTIL), ("Single day | Standard", r"Standard registration after [^\n]+ fee per day\n(\u00a3\d+)"))),)


class BRSExtractor(Several):
    """Two courses and the annual meeting, each with a page of its own. The night before the course is an extra."""
    SOCIETY, SPECIALTY, ORGANISER = "Bone Research Society", "Rheumatology", "Bone Research Society"
    LISTING_URL = "https://boneresearchsociety.org/meetings/"
    KNOWN = re.compile(r"(?i)\u00a389 per room|\u00a3135\.00|refund of 70%")
    EVENTS = (
        Ev("BRS Adult Rare Bone Disease: Two-Day Course {year}", r"^Thursday (?P<when>\d+ & Friday \d+ \w+ 20\d\d)$", at="https://boneresearchsociety.org/meeting/rarebonedisease2027/", hall="Keele Hall",
           city="Keele", address="Keele Hall, Keele University, Staffordshire", kind="course", lines=(("Two days | Residential", r"^Two Day Residential Registration fee: (\u00a3\d+)"), ("Two days | Non-residential", r"^Two Day Non-Residential fee: (\u00a3\d+)"))),
        Ev("BRS Oxford Clinical Training Course in Osteoporosis and other Metabolic Bone Diseases {year}", r"^Tuesday (?P<when>\d+ - Thursday \d+ \w+ 20\d\d)$", at="https://boneresearchsociety.org/meeting/brsctc2027/",
           city="Oxford", hall="Merton College", kind="course", about="", lines=(("Residential", r"^Residential fee: (\u00a3[\d.]+)$"), ("Non-residential", r"^Non-residential fee: (\u00a3[\d.]+)$"))),
        Ev("BRS Annual Meeting {year}", r"(?P<when>\d+ \w+ ?[-\u2013] ?\d+ \w+ 20\d\d)", at="https://boneresearchsociety.org/meeting/brs2027/", city="Birmingham", hall="IET Birmingham: Austin Court", where=LISTING_URL))


class BAOPExtractor(Several):
    """The site is about the coming meeting alone. Dinner and room are extras."""
    SOCIETY, SPECIALTY, ORGANISER = "BAOP", "Ophthalmology", "British Association for Ophthalmic Pathology"
    LISTING_URL = "https://www.baop.org.uk/"
    KNOWN = re.compile(r"(?i)^delegate - \u00a375|\u00a390\.00 per night|free cancell")
    EVENTS = (Ev("BAOP Annual Meeting {year}", r"^(?P<when>\d+\w\w & \d+\w\w \w+ 20\d\d)$", city="Hitchin", hall="Hitchin Priory Hotel", address="Hitchin Priory Hotel, Hitchin, SG5 2DL", fees=LISTING_URL + "registration", lines=(
        ("Consultant/Senior (including retired) | Two days", r"2 -day registration\nRATE[ :-]+(\u00a3[\d.]+)"), ("Consultant/Senior (including retired) | One day", r"1 -day registration\nRATE[ :-]+(\u00a3[\d.]+)"),
        ("Trainee | Per day", r"^Trainee Grade rate: Per day: (\u00a3[\d.]+)"))),)


class NAPICUExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "NAPICU", "Psychiatry", "National Association of Psychiatric Intensive Care Units"
    LISTING_URL = "https://napicu.org.uk/news-events/"
    _COURSES = "https://napicu.org.uk/category/events/courses/"
    _FEB = r"Early Bird Ticket Price to (31st January 20\d\d)"
    EVENTS = (
        Ev("Raising the Standard: The Future of Secure Mental Health Transport {year}", r"^Wednesday (?P<when>\d+\w\w \w+ 20\d\d)\b.+Online Via Zoom|^Raising the Standard: The Future of Secure Mental Health Transport \w+ (?P<month>\d+\w\w \w+ 20\d\d)", at=_COURSES, form="online", kind="webinar"),
        Ev("NAPICU Annual Conference {year}", r"^Join us at the Mercure Hotel, Northampton on (?P<when>.+20\d\d)$", at="https://napicu.org.uk/2027-annual-conference-main-page/", city="Northampton", hall="Mercure Hotel",
           about="Our annual conference brings together"),
        Ev("NAPICU CAMHS Landscape Study Knowledge Exchange Event {year}", r"^Date: (?P<when>.+20\d\d)$", at="https://napicu.org.uk/camhs-event-march-2027/", city="Northampton", hall="Mercure Hotel", about="As part of NAPICU", lines=(
            ("Standard | Early bird", r"Standard Registration (\u00a3\d+)", _FEB), ("Standard", r"Standard Registration \u00a3\d+ \(increases to (\u00a3\d+)"), ("Group of 3 delegates | Early bird", r"Group of 3 Registration (\u00a3\d+)", _FEB),
            ("Group of 3 delegates", r"Group of 3 Registration \u00a3\d+ \(increases to (\u00a3\d+)"), ("Student | Early bird", r"Student Registration (\u00a3\d+)", _FEB), ("Student", r"Student Registration \u00a3\d+ \(increases to (\u00a3\d+)"))))


class BEECSExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "BEECS", "Ophthalmology", "British Emergency Eye Care Society"
    LISTING_URL = "https://beecs.co.uk/annual-meeting/"
    EVENTS = (Ev("BEECS Annual Conference {year}", r"^(?P<when>\d+ \w+ to \d+ \w+ 20\d\d)$", city="Oxford"),)


class BNCSExtractor(Several):
    """Its calendar also names webinars of ASNC and BNMS."""
    SOCIETY, SPECIALTY, ORGANISER = "BNCS", "Cardiology", "British Nuclear Cardiology Society"
    LISTING_URL = "https://www.bncs.org.uk/new-events"
    KNOWN_EVENTS = re.compile(r"ASNC/BNMS|Wellcome Collection")
    EVENTS = (Ev("Nuclear Cardiology Course {year} \u2013 Royal Brompton, London", r"^Nuclear Cardiology Course 20\d\d .*\n(?P<when>\w+, \w+ \d+, 20\d\d)$", at=LISTING_URL + "/nuclear-cardiology-course-2027-royal-brompton-london",
                 city="London", hall="Paul Wood Lecture Theatre", address="Guy Scadding Building, Dovehouse Street, London SW3", kind="course"),)


class BPGExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "British Photodermatology Group", "Dermatology", "British Photodermatology Group"
    LISTING_URL = "https://bpg.org.uk/annual-meetings/"
    KNOWN_EVENTS = re.compile(r"(?i)annual report|BSID|handbook|guest lecture")
    EVENTS = (Ev("Photodermatology Course {year}", r"in Dundee from Monday (?P<when>.+? 20\d\d)\.", city="Dundee", hall="Photobiology Unit, Ninewells Hospital", kind="course"),)


class BriSCEVExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "BriSCEV", "Ophthalmology", "British Society for Clinical Electrophysiology of Vision"
    LISTING_URL = "https://briscev.wildapricot.org/"
    EVENTS = (Ev("BriSCEV Annual Course and Conference {year}", r"take place in Belfast on (?P<when>.+?20\d\d)", city="Belfast", hall="Assembly Buildings Conference Centre", address="10 Fisherwick Place, Belfast, BT1 6DW"),)


class BSRSExtractor(Several):
    """The booking form asks who one is first: a member, or not."""
    SOCIETY, SPECIALTY, ORGANISER = "BSRS", "Ophthalmology", "British Society for Refractive Surgery"
    LISTING_URL = "https://bsrs.co.uk/conference/"
    KNOWN = re.compile(r"(?i)dinner for \u00a395|1 CPD point for every hour")
    EVENTS = (Ev("BSRS Annual Conference {year}", r"takes place on Saturday (?P<when>\d+ and Sunday \d+ \w+ 20\d\d)", about="A two-day weekend", fees=LISTING_URL + "conference-registration/",
                 rows=r"^(?:Rates: (?P<group>.+?) ?\(Required\)\n)?(?P<who>Weekend Delegate|Single day - (?:Saturday|Sunday)): (?P<a>\u00a3\d+)$"),)

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        out = super().tickets(e, page, start)
        for t in out:
            t["tier_label"] = re.sub(r" ?\( ?((?:Non-)?Member)\)", " \u00b7 \\1", t["tier_label"]).replace(" /Optometrists", " / Optometrists").replace("Single day - ", "Single day \u00b7 ")
        return out


class BSERExtractor(Several):
    """The price table is laid out in columns: the categories, then all early prices, then all standard ones."""
    SOCIETY, SPECIALTY, ORGANISER = "BSER", "Radiology", "British Society of Emergency Radiology"
    LISTING_URL = "https://www.bser.org/conference"
    EVENTS = (Ev("BSER Annual Conference {year}", r"^The Spine, Liverpool \| (?P<when>.+20\d\d)$", city="Liverpool", hall="The Spine", about="Join us in Liverpool for two days", tables=("",)),
              Ev("BSER Webinar Series {year}: first session", r"^Our first session will be held on (?P<when>\d+\w\w \w+ 20\d\d)", at="https://www.bser.org/", form="online", kind="webinar", book="https://www.bser.org/webinars"))

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        text = "\n".join(ln for ln in page_lines(page) if ln.strip("\u200b "))
        m = re.search(r"Delegate category\n((?:.+\n)+?)Early Bird\n((?:\u00a3\d+\n)+)Standard\n((?:\u00a3\d+\n)+)Early bird deadline \u2013 30 June 20\d\d", text)
        who, early, full = ([x for x in m[k].split("\n") if x] for k in (1, 2, 3)) if m else ([], [], [])
        if not who or not len(who) == len(early) == len(full):
            return []
        names = [w.replace(" \u2013 ", " \u00b7 ") for w in who]
        return [tier([n, "Early bird"], float(p[1:]), "GBP", True, f"{start.year}-06-30") for n, p in zip(names, early)] + [tier([n, "Standard"], float(p[1:]), "GBP") for n, p in zip(names, full)]


class BSLMExtractor(Several):
    """The list names its own events; the members' launch price is on a page that shows nothing without signing in."""
    SOCIETY, SPECIALTY, ORGANISER = "BSLM", "General Practice", "British Society of Lifestyle Medicine"
    LISTING_URL = "https://bslm.org.uk/events/"
    _DAY = r"(?P<when>\d+\w\w \w+, 20\d\d)"
    EVENTS = (Ev("Lifestyle Medicine for Weight Management Study Day {year}", r"^[\d.]+am, " + _DAY + r" - [^\n]+\nEdinburgh\nLifestyle Medicine for Weight", city="Edinburgh", kind="workshop"),
              Ev("BSLM Annual Conference {year}", r"^[\d.]+am, (?P<when>\d+\w\w \w+, 20\d\d - [\d.]+pm, \d+\w\w \w+, 20\d\d)\nVenue Cymru", city="Llandudno", hall="Venue Cymru", about="Join us and be part of"))


class BrainConferenceExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "Guarantors of Brain", "Neurology", "Guarantors of Brain"
    LISTING_URL = "https://guarantorsofbrain.org/conference/"
    EVENTS = (Ev("The Brain Conference {year}", r"^The next Brain Conference will take place on (?P<when>.+20\d\d) at", city="London", hall="1 Basinghall Avenue", address="1 Basinghall Avenue, London EC2V"),)


class ILDINExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "ILD-IN", "Respiratory Medicine", "Interstitial Lung Disease Interdisciplinary Network"
    LISTING_URL = "https://ild-in.org.uk/conference/"
    KNOWN = re.compile(r"(?i)bursar|abstract submissions are now closed|upload abstract")
    EVENTS = (Ev("ILD-IN Annual Conference {year}", r"^ILD-IN Annual Conference 20\d\d\n(?P<when>.+20\d\d)$", city="Birmingham", hall="Birmingham Conference and Events Centre", address="Hill St, Birmingham B5 4EW"),
              Ev("Manchester Interstitial Lung Disease Course {year}", r"^Date:\n(?P<when>.+20\d\d)$", at="https://ild-in.org.uk/manchester-interstitial-lung-disease-course-2027/", city="Manchester", hall="Manchester Marriott Hotel Piccadilly",
                 address="91 London Road, Manchester M1 2PG", kind="course", about="The Manchester Interstitial Lung Disease Course is"))


class IASSimExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY = "IAS Simulation", "Medical Education", "Irish Association for Simulation", "Ireland"
    LISTING_URL = "https://www.iassim.com/symposium"
    EVENTS = (Ev("IAS Winter Webinar {year}: Beyond Borders: Advancing Global Health Through Simulation", r"^Join us online on \w+, (?P<when>\d+\w\w \w+ 20\d\d)", form="online"),)


class LPFExtractor(Several):
    """One page drawn by scripts, with the days of its meetings in a running band."""
    SOCIETY, SPECIALTY, ORGANISER = "London Pain Forum", "Pain Medicine", "London Pain Forum"
    LISTING_URL = "https://www.londonpainforum.co.uk/"
    DRAWN, SELECTOR = re.compile(r".*londonpainforum"), "text=Winter Symposium"
    EVENTS = (Ev("London Pain Forum Winter Symposium {year}", r"Winter Symposium Tignes France (?P<when>\d+-\d+ \w+ 20\d\d)", city="Tignes", country="France"),
              Ev("Aberdeen Interventional Workshop {year}", r"Aberdeen Interventional Workshop (?P<when>\d+-\d+ \w+ 20\d\d)", city="Aberdeen", kind="workshop"),
              Ev("International Regenerative Medicine USG Course {year}", r"(?P<when>\d+ \w+ - \d+ \w+ 20\d\d) - \w+ International Regenerative Medicine USG Course, Bangalore", city="Bangalore", country="India", kind="course", hall="Ramaiah Advanced Learning Center", address="New BEL Road, M.S.R Nagar, Bangalore (Bengaluru)-560054", lines=(
                 ("Early bird", r"^Regular Registration Fee \(before [\d.]+\): (\u00a3\d+)", r"Fee \(before ([\d.]+)\)"), ("Late", r"^Late Registration Fee \(from [\d.]+\): (\u00a3[\d.]+)"))))


class OSEMExtractor(Several):
    """The prices stand in columns: early ones, standard ones, then the four categories."""
    SOCIETY, SPECIALTY, ORGANISER = "OSEM", "Emergency Medicine", "Oxford School of Emergency Medicine"
    LISTING_URL = "https://www.osemconference.com/"
    EVENTS = (Ev("OSEM Conference {year}", r"^When\n[\d:-]+, (?P<when>\d+\w\w \w+ 20\d\d)$", city="Oxford", hall="Mathematics Institute, University of Oxford", address="Mathematics Institute, University of Oxford, OX2 6GG",
                 about="Emergency Medicine demands breadth", fees=LISTING_URL + "tickets", tables=("",)),)

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        text = "\n".join(page_lines(page))
        m = re.search(r"EARLY BIRD\n((?:\u00a3\d+\n)+)STANDARD\n((?:\u00a3\d+\n)+)CATEGORY\n((?:\d\. .+\n)+)", text)
        early, full, who = ([x for x in m[k].split("\n") if x] for k in (1, 2, 3)) if m else ([], [], [])
        if not who or not len(who) == len(early) == len(full):
            return []
        names = [w[3:] for w in who]
        return [tier([n, "Early bird"], float(p[1:]), "GBP", True) for n, p in zip(names, early)] + [tier([n, "Standard"], float(p[1:]), "GBP") for n, p in zip(names, full)]


class BSIDExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "BSID", "Dermatology", "British Society for Investigative Dermatology"
    LISTING_URL = "https://www.bsid.org.uk/bsid-annual-meeting/"
    KNOWN_EVENTS = re.compile(r"(?i)scholarship|award|bursar")
    EVENTS = (Ev("BSID Annual Meeting {year}", r"will be held in York on (?P<when>.+20\d\d)$", city="York", hall="The Milner York Hotel", about="An engaging & informative Scientific programme"),)


class UKMCSExtractor(Several):
    """The webinar's price is on its members' site, drawn by scripts."""
    SOCIETY, SPECIALTY, ORGANISER = "UKMCS", "Cardiology", "UK Maternal Cardiology Society"
    LISTING_URL = "https://www.ukmcs.co.uk/events"
    TICKETS = "https://members.ukmcs.co.uk/events/6afadf637bb1aa000843ed94"
    DRAWN, SELECTOR = re.compile(r"https://members\.ukmcs"), "text=Ticket"
    KNOWN = re.compile(r"\u00a360 is very reasonable")
    EVENTS = (Ev("UKMCS Webinar: Global Trotting Series {year}: 1st stop Europe", r"1st stop Europe\n\w+, (?P<when>\d+ \w+ 20\d\d)", form="online", kind="workshop", about="This inaugural Global Trotting webinar", fees=TICKETS,
                 lines=(("Non-member", r"^Non-Member Ticket\n(\u00a3[\d.]+)$"),)),)


class GWSSAExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "GWSSA", "Anaesthetics", "Glasgow and West of Scotland Society of Anaesthetists"
    LISTING_URL = "https://gwssa.co.uk/"
    EVENTS = (
        Ev("GWSSA Spring Meeting {year}", r"^Date: (?P<when>\d+/\d+/20\d\d)$", at=LISTING_URL + "spring-meeting-2027/", city="Glasgow", hall="the Studio", address="the Studio, Hope Street, Glasgow",
           rows=r"^(?P<who>Consultants|Resident Doctors and Other Grades|Allied Health Professionals|Students): (?P<a>\u00a3\d+)\.?$"),
        Ev("GWSSA Procedures and Clinical Skills Day {year}", r"^Date : (?P<when>\d+\w\w \w+ 20\d\d)$", at=LISTING_URL + "procedures-day-2027/", city="Glasgow", hall="Kirklands Hospital", kind="workshop",
           about="Join us for a skills day", lines=(("Resident Doctors", r"^Resident Doctors (\u00a3\d+)\.$"),)))


class LSAExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER = "Liverpool Society of Anaesthetists", "Anaesthetics", "Liverpool Society of Anaesthetists"
    LISTING_URL = "https://www.lsoa.org.uk/"
    EVENTS = (
        Ev("LSA and Liverpool Medical Institution Joint Evening Meeting {year}: High Impact Neck Injuries: TT and Grand National", r"^\w+day (?P<when>\d+\w\w \w+ 20\d\d) at", at=LISTING_URL + "lmi-meeting-january-2027", city="Liverpool",
           hall="Liverpool Medical Institute", address="114 Mount Pleasant, Liverpool L3 5SR", lines=(("Registered delegate", r"^(Free) admittance for all who have registered"),)),
        Ev("LSA 'By Popular Demand' Meeting {year}", r"^Tuesday (?P<when>\d+\w\w \w+ 20\d\d) at", at=LISTING_URL + "march-2027", city="Liverpool", hall="Institute in the Park", address="Alder Hey Hospital, L12 2AP", about="This will be an all day meeting"),
        Ev("LSA Meeting at the Liverpool Medical Institution {year}", r"^LMI\n(?P<when>\d+\w\w May 20\d\d)$", city="Liverpool"))


class MIOExtractor(Several):
    """The dinner is an extra; no charge for trainees from the region."""
    SOCIETY, SPECIALTY, ORGANISER = "MIO", "Otolaryngology", "Midland Institute of Otorhinolaryngology"
    LISTING_URL = "https://www.mio.org.uk/events"
    KNOWN = re.compile(r"(?i)^black tie dinner")
    EVENTS = (Ev("MIO Spring Meeting {year}", r"^Tuesday (?P<when>\d+\w\w May to Wednesday \d+\w\w May, 20\d\d)", at=LISTING_URL + "/mio-spring-meeting-2027/", city="Stratford-upon-Avon", hall="Billesley Manor Hotel", address="Billesley Manor Hotel, B49 6NF", lines=(
        ("Member", r"^Member: (\u00a3\d+)"), ("Member | Single day", r"^Member: \u00a3\d+ \[(\u00a3\d+) for single"), ("Non-member", r"^Non-member: (\u00a3\d+)"), ("Non-member | Single day", r"^Non-member: \u00a3\d+ \[(\u00a3\d+) for single"),
        ("Trainee (MIO East/West regions)", r"^Trainees: (No charge) \("))),)


class NEOSExtractor(Several):
    """Members pay no meeting fee beyond the yearly one."""
    SOCIETY, SPECIALTY, ORGANISER = "NEOS", "Ophthalmology", "North of England Ophthalmological Society"
    LISTING_URL = "https://neos.org.uk/"
    KNOWN = re.compile(r"(?i)prizes?|award|membership|^\u00a325$|per year|^From \u00a320")
    EVENTS = (Ev("NEOS Spring Meeting {year}", r"^spring meeting\n\w+ (?P<when>\d+\w\w \w+ 20\d\d)$", city="Preston", hall="Barton Grange Hotel", lines=(("Non-member | Per day", r"^Non-members meeting fee\n(\u00a3\d+)$"),)),)


class NTAMExtractor(Several):
    """What it asks is for the meeting together with seven nights' half board: a package, not a ticket, and fully booked."""
    SOCIETY, SPECIALTY, ORGANISER = "NTAM", "Anaesthetics", "North Thames Anaesthetic Meeting"
    LISTING_URL = "https://www.ntam.org.uk/"
    KNOWN = re.compile(r"\u00a3[\d,]+|(?i:fully booked|early bird)")
    EVENTS = (Ev("North Thames Anaesthetic Meeting {year}", r"^Sunday (?P<when>\d+ to Friday \d+ \w+ 20\d\d)$", city="Tignes", hall="Hotel Village Montana", country="France", about="NTAM runs an annual"),)
