"""Masterlist v2, fifth round: international societies of priority 3, second part (see `several`)."""
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from .event_site import FeeRead, page_lines, tier
from .main_list_3 import days
from .several import Ev, Several, tidy
from .society_reader import in_reach, whole
from .world_societies import mark, place


class CILADExtractor(Several):
    """Its list also names Pramed, a visit of the college's teachers to a country, which is left out."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "CILAD", "Dermatology", "Colegio Ibero-Latinoamericano de Dermatolog\u00eda", "Argentina", "USD"
    LISTING_URL = "https://cilad.org/eventos/"
    KNOWN_EVENTS = re.compile(r"(?i)pramed|diplomatura|focus 10|curso|radla")
    EVENTS = (Ev("Teracilad {year}", r"^V Teracilad 20\d\d\nBuenos Aires, Argentina\n(?P<when>\d+ a \d+ (?:de )?\w+ de 20\d\d)$", city="Buenos Aires"),
              Ev("Congreso Ibero-Latinoamericano de Dermatolog\u00eda CILAD {year}", r"^XXVI CILAD\n[^\n]*Panam\u00e1[^\n]*\n(?P<when>\d+ a \d+ (?:de )?\w+ de 20\d\d)$", city="Panam\u00e1", country="Panama"))


class DubaiDermaExtractor(Several):
    """The prices stand on a booking form that is filled in step by step."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Dubai Derma", "Dermatology", "INDEX Conferences & Exhibitions", "United Arab Emirates", "USD"
    LISTING_URL = "https://dubaiderma.com/registration/"
    _V = dict(city="Dubai", hall="Dubai World Trade Centre")
    EVENTS = (Ev("Dubai World Dermatology and Laser Conference & Exhibition {year}", r"^Dubai Derma Conference\n(?P<when>\d+ \u2013 \d+ \w+ 20\d\d)$", about="Dubai Derma Conference presents", **_V),
              Ev("Pre-Conference Course on Dermatology & Dermatopathology {year}", r"^Pre-Conference Course on Dermatology & Dermatopathology\n(?P<when>\d+ \u2013 \d+ \w+ 20\d\d)$", kind="course", about="A course dedicated exclusively", **_V),
              Ev("AADA Fellowship Course on Dermatology, Aesthetics and Laser {year}", r"^AADA Fellowship Course on Dermatology, Aesthetics and Laser\n(?P<when>\d+ \u2013 \d+ \w+ 20\d\d)$", kind="course", about="Boost your knowledge", **_V))


class AAAMExtractor(Several):
    """One block for each course: title, days, town and two prices. The board examinations are left out."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "AAAM", "Aesthetic Medicine", "American Academy of Aesthetic Medicine", "United States", "USD"
    KNOWN = re.compile(r"USD")                                              # every course of the list has its own two prices
    LISTING_URL = "https://www.aaamed.org/"
    KNOWN_EVENTS = re.compile(r"(?i)board examination")
    CARD = re.compile(r"^(?:L\d|M)\n(?P<title>.+)\n(?P<when>\w+ \d+ - \w+ \d+, 20\d\d)\n(?P<town>[^\n]+)\nUSD (?P<member>[\d,]+)\nNon-member: USD (?P<other>[\d,]+)$", re.M)
    LANDS = {"Jamaica": "Jamaica", "Colombia": "Colombia", "Trinidad": "Trinidad and Tobago"}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        cards, out = list(self.CARD.finditer("\n".join(page_lines(html)))), {}
        for m in cards:
            start, end = days(tidy(m["when"]))
            if not start or not in_reach(start, today) or "Board Examination" in m["title"]:
                self.left_out.append((start or "", end or ""))
                continue
            title, town = m["title"].strip(), m["town"].strip()
            at = f"{self.LISTING_URL}#{mark(title + ' ' + town, start)}"
            out[at] = {"title": title, "booking_url": self.LISTING_URL, "source_url": at, "start_date": start, "end_date": end, "town": town, "member": m["member"], "other": m["other"]}
        return list(out.values()) if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        self.ABOUT_ON_PAGE = False
        city, _, land = shell["town"].partition(", ")
        place(out, "", city, self.LANDS.get(land, self.COUNTRY))
        out["organiser_name"], out["organiser_url"], out["event_type"] = self.ORGANISER, url, "course"
        return whole([tier((name,), float(shell[k].replace(",", "")), "USD") for name, k in (("Member", "member"), ("Non-member", "other"))], url)


def _ascpd() -> Tuple[Tuple[str, ...], ...]:
    groups = (("ASCPD and partner society members", r"ASCPD / [^\n]*Members"), ("Non-member doctors", "Non-Member Doctors"), ("Trainee medical officers, nurses, practice staff", "Trainee Medical Officers / Nurses / Practice Staff"))
    early = r"Early Registration \(On or before (\d+ \w+ 20\d\d)\)"
    full = [(f"Full symposium \u00b7 {name} \u00b7 {when}", r"^Full Symposium Registration Rates\n(?:[^\n]+\n)*?" + row + r"\n" + gap + r"\$([\d,]+)$", *until)
            for name, row in groups for when, gap, until in (("Early", "", (early,)), ("Late", r"\$[\d,]+\n", ()))]
    return (*full, ("Full symposium \u00b7 Registrars", r"^Registrars\n\$(0)$"),
            *((f"{said} \u00b7 {name}", rf"^{many} Day Rate\n(?:[^\n]+\n)*?" + row + r"\n\$([\d,]+)$") for many, said in (("Two", "Two days"), ("One", "One day")) for name, row in groups))


class ASCPDExtractor(Several):
    """The prices for watching afterwards are left out."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ASCPD", "Dermatology", "Australasian Society of Cosmetic and Procedural Dermatologists", "Australia", "AUD"
    LISTING_URL = "https://ascpd.org.au/events/ascpd-symposium/"
    KNOWN = re.compile(r"(?i)per night|gala dinner|on demand|\$1,365|\$1,745|\$1,115|\$175")
    EVENTS = (Ev("ASCPD Symposium {year}", r"(?P<when>\d+\u2013\d+ \w+ 20\d\d)", at=LISTING_URL, city="Melbourne", hall="Crown Conference Centre", lines=_ascpd()),)


class HTAiExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "HTAi", "Public Health", "Health Technology Assessment international", "Malta", "USD"
    LISTING_URL = "https://htai.org/"
    _D = r"^(?P<when>\w+ \d+), 20\d\d\n\d+:\d\d [ap]m\n\u2013\n(?P<end>\w+ \d+, 20\d\d)$"
    EVENTS = (Ev("HTAi Global Policy Forum {year}", _D, at="https://htai.org/event/htai-2027-gpf/", city="St. Paul\u2019s Bay", about="The HTAi 2027 Global Policy Forum"),
              Ev("HTAi Latin America Policy Forum {year}", _D, at="https://htai.org/event/htai-2027-latin-america-policy-forum/", city="Lima", country="Peru", about="The HTAi 2027 Latin America Policy Forum"),
              Ev("HTAi Annual Meeting {year}", _D, at="https://htai.org/event/htai-2027-annual-meeting-2/", city="Brussels", country="Belgium", about="Health Technology Assessment International (HTAi) is pleased"))


class ACTAExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ACTA", "Research", "Australian Clinical Trials Alliance", "Australia", "AUD"
    LISTING_URL = "https://clinicaltrialsalliance.org.au/acta-2027/"
    EVENTS = (Ev("ACTA International Clinical Trials & Registries Symposium {year}", r"^(?P<when>\d+\u2013\d+ \w+ 20\d\d) \| ", at=LISTING_URL, city="Perth", hall="Pan Pacific Perth", about="Join researchers, clinicians"),)


class AAPASCIExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "AAP/ASCI/APSA", "Research", "Association of American Physicians, American Society for Clinical Investigation and American Physician Scientists Association", "United States", "USD"
    LISTING_URL = "https://www.jointmeeting.org/2027"
    EVENTS = (Ev("AAP/ASCI/APSA Joint Meeting {year}", r"^(?P<when>\w+ \d+\u2013\d+, 20\d\d) \| ", at=LISTING_URL, city="Chicago", hall="Swiss\u00f4tel Chicago", about="The meeting brings together physician-scientists"),)


class ASBHExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ASBH", "Professionalism & Ethics", "American Society for Bioethics and Humanities", "United States", "USD"
    LISTING_URL = "https://asbh.org/"
    KNOWN_EVENTS = re.compile(r"(?i)virtual annual conference|conference experience")  # questions about 2028
    EVENTS = (Ev("ASBH Annual Conference {year}", r"^Join us in Columbus, OH, (?P<when>\w+ \d+-\d+, 20\d\d)$", city="Columbus"),)


class ACLMExtractor(Several):
    """Three prices for each group: early, regular, on site. Retired fellows, past presidents and guests are left out."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ACLM", "Forensic & Legal Medicine", "American College of Legal Medicine", "United States", "USD"
    LISTING_URL = "https://members.aclm.org/events"
    KNOWN = re.compile(r"(?i)fellow emeritus|past president|guest|\$500|\$300")
    EVENTS = (Ev("ACLM Annual Conference {year}", r"ACLM Annual Conference\nStart\n\w+, (?P<when>\w+ \d+, 20\d\d)\n[^\n]+\nEnd\n\w+, (?P<end>\w+ \d+, 20\d\d)$", at=LISTING_URL, city="Las Vegas", hall="Paris Hotel", fees="https://members.aclm.org/event-6935973",
                 lines=(("Student non-member \u00b7 Early bird", r"^Student Non-Member Early Bird Registration \u2013 (\$[\d.]+)$", r"Early Bird Registration ends on (\w+ \d+, 20\d\d)"),) + tuple(
        (f"{name} \u00b7 {when}", rf"^{row}\n(?:\(One day only\)\n)?" + r"\$[\d,]+\n" * k + r"\$([\d,]+)$", *until)
        for name, row in (("Member", "Members"), ("Non-member", "Non-members"), ("Student member", "Student Member"), ("Single day", "Single Day Rate"))
        for k, (when, until) in enumerate((("Early bird", (r"Early Bird Registration ends on (\w+ \d+, 20\d\d)",)), ("Regular", ()), ("On site", ()))))),)


class AEEDCExtractor(Several):
    """The prices stand on a booking form that is filled in step by step. The trade fair's own gatherings are left out."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "AEEDC", "Dentistry", "INDEX Conferences & Exhibitions", "United Arab Emirates", "USD"
    LISTING_URL = "https://aeedc.com/registration"
    KNOWN_EVENTS = re.compile(r"(?i)exclusive courses|advanced specialty|post-aeedc|business hub|exhibition")
    _D = r"\n(?P<when>\d+ - \d+ \w+ 20\d\d)$"
    _V = dict(city="Dubai", hall="Dubai World Trade Centre", where="https://aeedc.com/conferences/")
    EVENTS = (Ev("AEEDC Dubai Conference {year}", r"^AEEDC Dubai 20\d\d Conference" + _D, about="A 3-day comprehensive scientific program", **_V),
              Ev("AEEDC Dubai World Orthodontic Conference {year}", r"^AEEDC Dubai World Orthodontic Conference 20\d\d" + _D, about="A 2-day focused conference", **_V),
              Ev("AEEDC Dubai World Oral & Maxillofacial Surgery Conference {year}", r"^AEEDC Dubai World Oral & Maxillofacial Surgery Conference 20\d\d" + _D, about="A 2.5-day specialty conference", **_V),
              Ev("Dubai World Dental Meeting (DWDM) {year}", r"^Dubai World Dental Meeting \(DWDM\) 20\d\d" + _D, kind="course", about="A 3-day pre-conference event", **_V))


class AACDExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "AACD", "Dentistry", "American Academy of Cosmetic Dentistry", "United States", "USD"
    LISTING_URL = "https://aacd.com/conference-dates"
    KNOWN_EVENTS = re.compile(r"(?i)academy of cosmetic dentistry|member connect|topic:")  # meetings of its local academies, and for members only
    EVENTS = (Ev("AACD Annual Scientific Session {year}", r"^(?P<when>\w+ \d+-\w+ \d+, 20\d\d)\nHollywood, FL$", city="Hollywood", hall="The Diplomat Beach Resort", book="https://www.aacdconference.com/event/2027/home"),
              Ev("AACD Annual Scientific Session {year}", r"^(?P<when>\w+ \d+-\d+, 20\d\d)\nLas Vegas, NV$", city="Las Vegas", hall="Fontainebleau Resort"))


class ICCNExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "IFCN", "Neurology", "International Federation of Clinical Neurophysiology", "Netherlands", "EUR"
    LISTING_URL = "https://iccn.ifcn.info/"
    EVENTS = (Ev("International Congress of Clinical Neurophysiology (ICCN) {year}", r"^Rotterdam, The Netherlands - (?P<when>\d+-\d+ \w+ 20\d\d)$", city="Rotterdam"),)


class ASOExtractor(Several):
    """Its branches' dinners and the days for members only are left out; the European congress is another body's."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ASO", "Dentistry", "Australian Society of Orthodontists", "Australia", "AUD"
    LISTING_URL = "https://www.aso.org.au/Shared_Content/Events/Event-Listing.aspx"
    KNOWN = re.compile(r"^\$(?:2,150|1,850|995|2,850|860)$")
    KNOWN_EVENTS = re.compile(r"(?i)EOS|european orthodontic|ANZAP|members|dinner|recent grad")
    _AT = "https://www.aso.org.au/EventDetail?EventKey="
    _D = r"^\w+day, (?P<when>\d+ \w+ 20\d\d) to\n\w+day, (?P<end>\d+ \w+ 20\d\d)$"
    EVENTS = (Ev("Australasian Postgraduate Orthodontic Meeting (APOM) {year}", _D, at=_AT + "PGM032027", city="Canberra", address="18 National Circuit", about="Attendees will gain", lines=(("Registration", r"^(Complimentary)$"),)),
              Ev("ASOFRE Foundation Meeting {year}", _D, at=_AT + "190327FRE", city="Canberra", hall="Hotel Realm", about="On behalf of the ASOFRE Committee",
                 fees="https://www.asofremeeting.com.au/registration", lines=tuple((said, rf"^{row}[^\n]*\n\$[\d,]+\n\$([\d,]+)$") for said, row in (
                     ("ASO member", "ASO Member"), ("Non-member", "Non-Member"), ("Overseas member", "Overseas Member"), ("ASO honorary life member", "ASO Honorary Life Member"), ("ASO recent graduate member", "ASO Recent Graduate"),
                     ("ASO retired member", "ASO Retired Member"), ("Full-time academic", "Full Time Academic"), ("Australian postgraduate student", "Australian Postgraduate"), ("Overseas postgraduate student", "Overseas Postgraduate")))),
              Ev("Meeting of the Australasian Begg Society of Orthodontics {year}", _D, at=_AT + "ABSO022027", city="Perth", about="We look forward to you joining us"))


class GNYDMExtractor(Several):
    """Days without a year, under a heading that has it. Registration opens in April."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "GNYDM", "Dentistry", "Greater New York Dental Meeting", "United States", "USD"
    LISTING_URL = "https://www.gnydm.com/about/future-meetings/"
    EVENTS = tuple(Ev("Greater New York Dental Meeting {year}", rf"^(?P<year>{y})\nMeeting Dates: \w+, (?P<when>\w+ \d+\w\w) - \w+, (?P<end>\w+ \d+\w\w)$", city="New York") for y in (2027, 2028, 2029))


class DiabetesCanadaExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Diabetes Canada", "Diabetes & Endocrinology", "Diabetes Canada", "Canada", "CAD"
    LISTING_URL = "https://www.diabetes.ca/community-and-events/programs-and-events/diabetes-canada-csem-professional-conference"
    EVENTS = (Ev("Diabetes Canada/CSEM Professional Conference {year}", r"^(?P<year>20\d\d) Professional Conference\nOttawa, ON\n(?P<when>\w+ \d+-\d+) ", at=LISTING_URL, city="Ottawa", hall="Rogers Centre Ottawa"),)


class DigitalHealthCanadaExtractor(Several):
    """One price for every module of its course; the price for all seven together is left out, and so are the exhibitors' and speakers' prices of its conference. The members' site only opens after signing in."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Digital Health Canada", "Digital Health", "Digital Health Canada", "Canada", "CAD"
    LISTING_URL = "https://digitalhealthcanada.com/learning-pathways/hip-live-learning-series/"
    DRAWN = re.compile(r"https://www\.e-healthconference\.com/.+registration")  # refuses the plain reader now and then
    KNOWN = re.compile(r"(?i)series (?:early|regular)|early bird pricing|regular pricing|full series|all seven|^\$(?:850|1,?500|950|1,?700|1,?225|2,?100|762|810|725|150|765)$")
    KNOWN_EVENTS = re.compile(r"(?i)webinar|community of action|CHIEF|exam|what will happen")
    _P = r"^Single session pricing: [^\n]*"
    EVENTS = (Ev("e-Health Conference & Tradeshow {year}", r"^(?P<when>May \d+ - \d+) \u2022 VANCOUVER(?:\n[^\n]+)*?\n\u00a9 (?P<year>20\d\d) ", at="https://www.e-healthconference.com/", city="Vancouver", form="in_person",
                 fees="https://www.e-healthconference.com/e-health-27/e-health-registration/", lines=tuple((f"{said} \u00b7 Early bird", rf"^{row}\n\$([\d,]+)$", r"Early Bird rate available until (\w+ \d+, 20\d\d)") for said, row in (
                     ("Individual", "Individual"), ("Individual member", "Individual Member"), ("Full-time student", "Full-time\nStudent"), ("Patient or patient partner", "Patient /\nPatient Partner"), ("Emerging professional", "Emerging Professional"),
                     ("Group of 10 delegates", "Group 10"), ("Group of 20 delegates", "Group 20"), ("Group of 10 members", "Group 10 Member"), ("Group of 20 members", "Group 20 Member")))),
              *(Ev(f"HIP Live Learning: {name} {{year}}", rf"^HIP Live Learning 20\d\d: {name}\n(?P<when>\w+ \d+, 20\d\d)$", form="online", kind="course", about=f"The {name} module", about_at=at, book=at, lines=lines)
                for lines in (((("Member", _P + r"Member: \$(\d+) per module /"), ("Non-member", _P + r"Non-Member: \$(\d+) per module$"))),)
                for name in ("Clinical and Health Services", "Information Management", "Healthcare Transformation", "Project Management", "Technology Ecosystem", "Analysis and Evaluation", "The Canadian Health System")
                for at in ("https://digitalhealthcanada.com/event-calendar/hip-live-learning-2027-" + name.lower().replace(" ", "-") + "/",)))


class CSPLExtractor(Several):
    """Its registration page still has the days and prices of 2025."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "CSPL", "Medical Leadership", "Canadian Society of Physician Leaders", "Canada", "CAD"
    LISTING_URL = "https://physicianleadershipconference.com/ccpl-2027/submit-an-abstract-2027/"
    EVENTS = (Ev("Canadian Conference on Physician Leadership {year}", r"^Canadian Conference on Physician Leadership:\n(?P<when>\w+ \d+-\d+, 20\d\d)$", at=LISTING_URL, city="Calgary", about="The 2027 conference theme",
                 about_at="https://physicianleadershipconference.com/"),)


class ACRPExtractor(Several):
    """Its prices stand in a picture; the page gives them in words for the Friday workshops alone."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ACRP", "Research", "Association of Clinical Research Professionals", "United States", "USD"
    LISTING_URL = "https://2027.acrpnet.org/program-overview"
    KNOWN = re.compile(r"(?i)workshop|\$599|\$799|\$160|\$200|\$75")
    EVENTS = (Ev("ACRP Annual Conference {year}", r"^ACRP (?P<year>20\d\d) is where[^\n]*\n(?:[^\n]+\n)+?Friday, (?P<when>April \d+)\n(?:[^\n]+\n)+?Monday, (?P<end>May \d+)$", at=LISTING_URL, city="San Diego", about="ACRP 2027 is where clinical research"),)
