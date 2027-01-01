"""Masterlist v2, fifth round: international societies of priority 3, first part (see `several`)."""
import html as _html
import json
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from .event_site import page_lines, tier
from .several import Ev, Several


class _America(Several):
    COUNTRY, CURRENCY = "United States", "USD"


class ASNCExtractor(_America):
    """Its courses on demand are left out."""
    SOCIETY, SPECIALTY, ORGANISER = "ASNC", "Cardiology", "American Society of Nuclear Cardiology"
    LISTING_URL = "https://www.asnc.org/education-events/"
    KNOWN_EVENTS = re.compile(r"(?i)foundations workshop|hybrid imaging|cardiac amyloidosis|masterclass|board exam")  # meetings of others and recorded series in its calendar; the joint webinars are one entry
    _D = r"\n(?P<when>\w+ \d+, 20\d\d(?: \u2014 \w+ \d+, 20\d\d)?)$"
    _AT = "https://www.asnc.org/event/"
    EVENTS = (Ev("Nuclear Cardiology Show-a-Case for Fellows-in-Training {year}", r"^Nuclear Cardiology Show-a-Case for Fellows-in-Training" + _D, kind="meeting", city="Houston", hall="Embassy Suites Houston Downtown",
                 where=_AT + "nuclear-cardiology-for-fellows-in-training/", fees=_AT + "nuclear-cardiology-for-fellows-in-training/", lines=(("Registration", r"^Registration Rates\n(Complimentary)!$"),)),
              Ev("Cardiac PET Technologist Workshop {year}", r"^Cardiac PET Technologist Workshop" + _D, form="online", kind="workshop", fees=_AT + "cardiac-pet-technologist-workshop/", lines=(
                  ("Member \u00b7 Early", r"^Members: (\$\d+) \(", r"Early Registration Rates Thru (\w+\. \d+)!"), ("Member \u00b7 Standard", r"^Members: \$\d+ \(Standard: (\$\d+)\)"),
                  ("Non-member \u00b7 Early", r"^Non-Members: (\$\d+) \(", r"Early Registration Rates Thru (\w+\. \d+)!"), ("Non-member \u00b7 Standard", r"^Non-Members: \$\d+ \(Standard: (\$\d+)\)"))),
              Ev("ASNC Cardiac PET and Myocardial Blood Flow Hands-On Workshop {year}", r"^ASNC Cardiac PET and Myocardial Blood Flow Hands-On Workshop" + _D, kind="workshop", fees=_AT + "asnc-cardiac-pet-mbf-hands-on-workshop/", lines=tuple(
                  t for row in ("Physician and Scientist Member", "Trainee/Associate/Technologist Member", "Non-Member") for t in (
                      (row + " \u00b7 Early", "^" + row + r" \u2013 (\$\d+) ", r"Registration Rates: Save now through (\w+ \d+, 20\d\d)"), (row + " \u00b7 Standard", "^" + row + r" \u2013 \$\d+ \(standard rate: (\$\d+)\)")))),
              Ev("ASNC and BNMS Joint Webinar Series {year}", r"^ASNC and BNMS Joint Webinar Series" + _D, form="online", kind="webinar", fees=_AT + "asnc-bnms-webinar-series/", lines=(("Registration", r"^Registration Rates Per Webinar\n(Complimentary) for all$"),)))


class WABIPExtractor(Several):
    """It lists the courses it endorses; its own congress comes every second year. Listed: the Asian Pacific congress it holds with others."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "WABIP", "Respiratory Medicine", "World Association for Bronchology and Interventional Pulmonology", "Philippines", "USD"
    LISTING_URL = "https://www.wabip.com/events"
    KNOWN_EVENTS = re.compile(r"(?i)masterclass|summit|APIPA|course|workshop|symposium")
    EVENTS = (Ev("Asian Pacific Congress on Bronchology and Interventional Pulmonology {year}", r"^Date: (?P<when>\w+ \d+ \u2013 \d+, 20\d\d)$", at="https://www.wabip.com/events/apcb2027/", city="Mandaluyong City", hall="EDSA Shangri-La Manila",
                 address="1 Garden Way, Ortigas Centre, Mandaluyong City 1550", about="11th Asian Pacific Congress on Bronchology and Interventional Pulmonology as"),)


class AABIPExtractor(_America):
    """Members' calls, grant deadlines and chapter meetings stand in the same list."""
    SOCIETY, SPECIALTY, ORGANISER = "AABIP", "Respiratory Medicine", "American Association for Bronchology and Interventional Pulmonology"
    LISTING_URL = "https://www.aabronchology.org/"
    KNOWN_EVENTS = re.compile(r"(?i)deadline|chapter meeting|RFA")
    EVENTS = (Ev("CY 2027 Medicare Final Rules: Interventional Pulmonology and Advanced Bronchoscopy Update", r"^\w+ (?P<when>\w+ \d+, 20\d\d) \{Webinar\} CY 2027 Medicare", form="online", kind="webinar"),
              Ev("Mid-Year Advanced Bronchoscopy and Thoracoscopy Course for IP Fellows {year}", r"^(?P<when>\w+ \d+\u2013\d+, 20\d\d) \u00b7 Houston", at=LISTING_URL + "2027-ip-fellows-advanced-course", city="Houston", hall="Houston Methodist MITIE", kind="course", about="Welcome! We are delighted"),
              Ev("IP Fellow Boot Camp {year}", r"^(?P<when>\w+ \d+\u2013\d+, 20\d\d) \u00b7 UC San Diego", at=LISTING_URL + "2027-ip-fellow-bootcamp", city="San Diego", hall="UC San Diego", kind="course", about="Designed for incoming"),
              Ev("AABIP Annual Conference {year}", r"10th Annual Conference, taking place (?P<when>\w+ \d+-\d+, 20\d\d) in New York", at=LISTING_URL + "submit-2027-session-proposal", city="New York City"))


class WEOExtractor(Several):
    """It lists the many meetings it endorses. Its own: the capsule endoscopy summit."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "WEO", "Gastroenterology", "World Endoscopy Organization", "China", "USD"
    LISTING_URL = "https://www.worldendo.org/events"
    KNOWN_EVENTS = re.compile(r"(?i)WEGE|regional conference|D\u00fcsseldorf|symposium|endors|webinar 1|knowledge gaps|in-person training waves")
    EVENTS = (Ev("WEO Capsule Endoscopy Global Summit {year}", r"^Date: (?P<when>\w+ \d+-\d+, 20\d\d)$", at=LISTING_URL + "/weo-capsule-endoscopy-global-summit-2027-weo-cegs", city="Chongqing", address="18 Nishang Road, Yubei District, Chongqing 401120",
                 form="hybrid", about="The WEO Capsule Endoscopy Global Summit 20"),)


class ThyroidExtractor(_America):
    """Its page also names the meetings of its sister societies."""
    SOCIETY, SPECIALTY, ORGANISER = "American Thyroid Association", "Diabetes & Endocrinology", "American Thyroid Association"
    LISTING_URL = "https://www.thyroid.org/professionals/meetings/"
    KNOWN_EVENTS = re.compile(r"(?i)NJAE|WCTC|asia and oceania|european thyroid|world congress")
    _D = r" ATA \u00ae Annual Meeting\n(?P<when>\w+ \d+-\d+, 20\d\d)$"
    EVENTS = (Ev("American Thyroid Association Annual Meeting {year}", "^2027" + _D, city="Denver", hall="Hyatt Regency Denver Convention Center"), Ev("American Thyroid Association Annual Meeting {year}", "^2028" + _D, city="Austin", hall="JW Marriott"))


class CSTExtractor(Several):
    """The same page names the meetings of others."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Canadian Society of Transplantation", "Transplantation", "Canadian Society of Transplantation", "Canada", "CAD"
    LISTING_URL = "https://www.cst-transplant.ca/Future_Events.html"
    KNOWN_EVENTS = re.compile(r"(?i)ILTS|fellowship curriculum")       # others' congresses and its teaching for fellows
    EVENTS = tuple(Ev("CST Annual Scientific Meeting {year}", rf"^(?P<year>{y}), (?P<when>\w+ \d+-\d+), CST Annual Scientific Meeting", city=city) for y, city in ((2027, "Calgary"), (2028, "Halifax")))


class NZRAExtractor(Several):
    """Prices with the New Zealand tax. Its workshops on the Thursday cost nothing."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "New Zealand Rheumatology Association", "Rheumatology", "New Zealand Rheumatology Association", "New Zealand", "NZD"
    LISTING_URL = "https://nzraasm.eenz.com/"
    KNOWN = re.compile(r"(?i)187|222|257|extra tickets|breakfast|return|cancellati")
    EVENTS = (Ev("New Zealand Rheumatology Association Annual Scientific Meeting {year}", r"^NZRA Annual Scientific Meeting (?P<year>20\d\d)\n(?P<when>\d+ - \d+ September)$", city="Waitangi", hall="Copthorne Bay of Islands", at=LISTING_URL, fees=LISTING_URL + "registration/",
                 rows=r"^(?P<who>Specialist, Honorary or Overseas Member|Associate & Trainee Member|NZHPR Member|NZRA Life Member still in clinical practice|Medical Student|Non-Member|(?:Thursday|Friday|Saturday) \d+ September)\n(?P<a>\$[\d,.]+)\n(?P<b>\$[\d,.]+)$",
                 periods=(("Early", r"discount ends on \w+ (.+20\d\d) ?\.$"), ("Late", ""))),)


def _panlar() -> Tuple[Tuple[str, ...], ...]:
    times = (("Early", r"^Tarifa temprana Hasta el (\d+ de \w+ de 20\d\d)"), ("Regular", r"^Tarifa regular [^\n]*\u2013 (\d+ \w+ 20\d\d)"), ("Late",))
    return (*((f"{said} \u00b7 {when}", rf"^{row}[^\n]*\n" + r"USD \d+\n" * k + r"USD (\d+)$", *(until if when == "Early" else ()))
              for said, row in (("Rheumatologists", "Reumat\u00f3logos"), ("Related professionals", "Profesionales relacionados"), ("Physiotherapy, occupational therapy, nursing and nutrition graduates", "Graduados en"),
                                ("Residents and students", "Residentes y estudiantes")) for k, (when, *until) in enumerate(times)), ("Day pass", r"^Pase diario\nUSD (\d+)$"))


class PANLARExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "PANLAR", "Rheumatology", "Pan-American League of Associations for Rheumatology", "Argentina", "USD"
    LISTING_URL = "https://congreso-panlar.com/"
    EVENTS = (Ev("Pan American Congress of Rheumatology PANLAR {year}", r"Congreso Panamericano de Reumatolog\u00eda (?P<when>\d+ \u2014 \d+ de \w+ de 20\d\d)$", city="Buenos Aires", hall="Hotel Hilton", at=LISTING_URL, fees="https://congreso-panlar.com/tarifas-de-inscripcion", lines=_panlar()),)


class PALTmedExtractor(_America):
    """The online course of its directors' curriculum has three price periods."""
    SOCIETY, SPECIALTY, ORGANISER = "PALTmed", "Geriatric Medicine", "Post-Acute and Long-Term Care Medical Association"
    LISTING_URL = "https://paltmed.org/events"
    _D = r"^(?P<when>\w+ \d+, 20\d\d) - \w+ \d+, 20\d\d\n"
    _C = dict(form="online", kind="course", about="New for 2027", rows=r"^(?P<who>Member|Non-Member)\n(?P<a>\$[\d,]+)\n(?P<b>\$[\d,]+)\n(?P<c>\$[\d,]+)$", periods=(("Early bird", r"^Early Bird Rate\nDeadline (.+)$"), ("Regular", ""), ("Late", "")))
    EVENTS = (Ev("PALTconnect Live! {year}", _D + r"PALTconnect Live!", form="online", kind="webinar"),
              Ev("PALTmed Annual Meeting {year}", r"^(?P<when>\w+ \d+, 20\d\d - \w+ \d+, 20\d\d)\nPALTmed27", city="Albuquerque"), Ev("Business of Medicine Symposium {year}", _D + "Business of Medicine Symposium", form="online"),
              *(Ev("PALTmed Core Synthesis {year}", r"^Live (?:Virtual )?Program - (?P<when>\w+ \d+, 20\d\d)$", at=f"https://learn.paltmed.org/products/core-synthesis-{day}", **c) for c in (_C,) for day in ("february-26-2027", "june-9-2027", "november-6-2027")),
              Ev("PALTmed Annual Meeting {year}", r"^(?P<when>\w+ \d+, 20\d\d - \w+ \d+, 20\d\d)\nPALTmed28", city="Cincinnati"))
    del _C


class AACTExtractor(_America):
    SOCIETY, SPECIALTY, ORGANISER = "AACT", "Clinical Pharmacology", "American Academy of Clinical Toxicology"
    LISTING_URL = "https://www.clintox.org/nacct"
    KNOWN = re.compile(r"\$150|\$25\b|NACCT-2026")
    EVENTS = (Ev("North American Congress of Clinical Toxicology (NACCT) {year}", r"^(?P<year>2027) - (?P<when>\w+ \d+-\d+), Charlotte", city="Charlotte"),
              Ev("AACT Section Webinar: Geriatric Toxicology", r"^AACT Section Webinar: Geriatric Toxicology\n(?P<when>\w+ \d+, 20\d\d)$", at="https://www.clintox.org/event/aact-webinar-20270105", form="online", kind="webinar"),
              Ev("AACT Section Webinar: Toxic History", r"^AACT Section Webinar: Toxic History\n(?P<when>\w+ \d+, 20\d\d)$", at="https://www.clintox.org/event/aact-webinar-20270316", form="online", kind="webinar"))


class ISHAMExtractor(Several):
    """Its calendar names the congresses of many others."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ISHAM", "Microbiology", "International Society for Human and Animal Mycology", "South Africa", "USD"
    LISTING_URL = "https://www.isham.org/event/"
    KNOWN = re.compile(r"(?!)")
    KNOWN_EVENTS = re.compile(r"(?i)aspergillosis|pasteur|ESCMID|ESPID|paediatric infectious|TIMM|trends|international mycological|API 2027|awareness week|APSMM")
    EVENTS = (Ev("ISHAM Africa Conference {year}", r"^(?P<when>\d+ \w+ 20\d\d - \d+ \w+ 20\d\d)$", at=LISTING_URL + "2nd-isham-africa-conference/", city="Cape Town"),
              Ev("ISHAM Congress {year}", r"^\d+\w\w ISHAM Congress, Cape Town, South Africa\n(?P<when>\d+ \w+ 20\d\d - \d+ \w+ 20\d\d)$", city="Cape Town"))


class ACTMExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ACTM", "Infectious Disease", "Australasian College of Tropical Medicine", "Australia", "AUD"
    LISTING_URL = "https://www.tropmed.org/"
    EVENTS = (Ev("Southern Cross Australasian Travel Medicine and Tropical Medicine Conference {year}", r"^(?P<when>\d+-\d+ \w+ 20\d\d)\nAerial", at=LISTING_URL, city="Sydney", hall="Aerial Function Centre, University of Technology"),)


class WASExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "World Association for Sexual Health", "Sexual & Reproductive Health", "World Association for Sexual Health", "South Africa", "USD"
    LISTING_URL = "https://www.worldsexualhealth.net/"
    KNOWN_EVENTS = re.compile(r"(?i)self-learning")
    EVENTS = (Ev("WAS Webinar \u2013 The Future of Condoms: New Ideas for Pleasure, Access, and Impact", r"^WAS Webinar - The Future of Condoms: .+? (?P<when>\d+ \w+ 20\d\d),", form="online", kind="webinar"),
              Ev("World Congress of the World Association for Sexual Health (WAS) {year}", r"taking place in Cape Town, South Africa, (?P<when>\w+ \d+-\d+, 20\d\d)", city="Cape Town",
                 at=LISTING_URL + "post/save-the-date-28th-was-world-congress-announces-dates-and-theme-for-cape-town-2027"))


class UICCExtractor(Several):
    """One forum is by invitation and webinars are for members."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "UICC", "Medical Oncology", "Union for International Cancer Control", "Switzerland", "USD"
    LISTING_URL = "https://www.uicc.org/what-we-do/events"
    EVENTS = (Ev("World Cancer Leaders' Summit {year}", r"will take place in Nairobi, Kenya, from (?P<when>\d+\u2013\d+ \w+ 20\d\d)", at=LISTING_URL + "/world-cancer-leaders-summit/world-cancer-leaders-summit-2027", city="Nairobi", country="Kenya", about="The World Cancer Leaders"),
              Ev("World Cancer Congress {year}", r"will take place (?P<when>\d+-\d+ \w+ 20\d\d) at Palexpo", at=LISTING_URL + "/world-cancer-congress/world-cancer-congress-2028-take-place-switzerland", city="Geneva", hall="Palexpo", about="UICC's World Cancer Congress"),
              Ev("Cancer Planners Forum {year}", r"will take place from (?P<when>\d+ to \d+ \w+ 20\d\d) in Geneva", at=LISTING_URL + "/cancer-planners-forum/cancer-planners-forum-2027", city="Geneva", about="The Cancer Planners Forum returns"))


class JSMOExtractor(Several):
    """Members and others, doctors and other staff, each with an early and a regular price, in yen."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "JSMO", "Medical Oncology", "Japanese Society of Medical Oncology", "Japan", "JPY"
    LISTING_URL = "https://www.c-linkage.co.jp/jsmo2027/en/"
    EVENTS = (Ev("Japanese Society of Medical Oncology Annual Meeting {year}", r"^(?P<when>\w+ \d+\w\w\u2013\d+\w\w, 20\d\d) \(", at=LISTING_URL, city="Kanazawa", hall="Ishikawa Ongakudo", form="hybrid", fees=LISTING_URL + "registration.html",
                 rows=r"^(?P<who>Doctors/Industry Professionals|Fellows, Residents, Nurses, and Technicians \(Non-industry medical professionals\))[^\n]*\n(?P<a>JPY [\d,]+)\n(?P<b>JPY [\d,]+)$", periods=(("Early", r"^Early Registration: .+ to (.+?20\d\d)"), ("Regular", ""))),)
    _WHO = ("JSMO member, ESMO member", "JSMO member", "ESMO member", "Non-member")

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        """The four blocks of the page, each with the same two rows; students are free."""
        out = super().tickets(e, page, start)
        if len(out) != 16 or not re.search(r"Students \(undergraduates\)", page):
            return []
        for k, t in enumerate(out):
            t["tier_label"] = f"{self._WHO[k // 4]} \u00b7 {t['tier_label']}"
        return out + [tier(["Students and interns within two years of graduation"], 0.0, "JPY")]


class AORTICExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "AORTIC", "Medical Oncology", "African Organisation for Research and Training in Cancer", "Kenya", "USD"
    LISTING_URL = "https://aortic-africa.org/conference/"
    EVENTS = (Ev("AORTIC International Conference on Cancer in Africa {year}", r"Conference on Cancer in Africa, from (?P<when>\d+-\d+ \w+ 20\d\d), in Kenya", at=LISTING_URL),)


class HTRSExtractor(_America):
    """Evenings are extras; the two half-day courses before the meeting are tickets."""
    SOCIETY, SPECIALTY, ORGANISER = "HTRS", "Haematology", "Hemostasis and Thrombosis Research Society"
    LISTING_URL = "https://www.htrs.org/"
    KNOWN_EVENTS = re.compile(r"(?i)trainee workshop|pre-con|member-led workshops|allied health")  # add-ons before its symposium
    KNOWN = re.compile(r"(?i)evening event|^\$(?:30|45|60|75|100|125)\.00$")
    EVENTS = (Ev("HTRS Scientific Symposium {year}", r"HTRS 20\d\d Scientific Symposium[^\n]*\n(?P<when>\d+ - \d+ \w+, 20\d\d)$", city="Philadelphia", hall="Loews Philadelphia Hotel", fees=LISTING_URL + "rates",
                 rows=r"^(?P<who>(?!Evening)[^\n]+)\n(?P<a>\$[\d,.]+)\n(?P<b>\$[\d,.]+)$", periods=(("Early bird", r"^Early Bird Registration Deadline \w+, (.+?20\d\d)"), ("General", ""))),)


class DPAExtractor(_America):
    """Its session at the USCAP meeting is part of that meeting."""
    SOCIETY, SPECIALTY, ORGANISER = "Digital Pathology Association", "Pathology", "Digital Pathology Association"
    LISTING_URL = "https://digitalpathologyassociation.org/pathvisions27-save-the-date"
    EVENTS = (Ev("Pathology Visions {year}", r"Mark your calendar for (?P<when>\w+ \d+\u2013\d+, 20\d\d)", at=LISTING_URL, city="Phoenix", hall="JW Marriott Phoenix Desert Ridge", about="Bringing together the global"),)


class CytologyExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Australian Society of Cytology", "Pathology", "Australian Society of Cytology", "Australia", "AUD"
    LISTING_URL = "https://www.cytology.com.au/"
    EVENTS = (Ev("Australian Society of Cytology Annual Scientific Meeting {year}", r"^(?P<when>\d+-\d+ October 20\d\d)$", at=LISTING_URL, city="Manly", hall="QStation", address="1 North Head Scenic Drive, Manly", about="The Australian Society of Cytology is proud"),)


class NLAExtractor(_America):
    """Four price periods; the first one is over. The live stream costs the same."""
    SOCIETY, SPECIALTY, ORGANISER = "National Lipid Association", "Cardiology", "National Lipid Association"
    LISTING_URL = "https://www.lipid.org/conferences/scientific-sessions/"
    KNOWN = re.compile(r"(?i)319|\$560|\$610|\$195|\$699|1,?259|(?i:valet)|\$60\u2013")
    EVENTS = (Ev("NLA Scientific Sessions {year}", r"^Dates\n(?P<when>\w+ \d+\u2013\d+, 20\d\d)$", at=LISTING_URL, city="Nashville", hall="Omni Nashville Hotel", where="https://lipid.org/conferences/scientific-sessions/venue/", form="hybrid", fees="https://lipid.org/conferences/scientific-sessions/registration",
                 rows=r"^(?P<who>NLA Member|Non-Member|Industry|Fellow)\n\$[\d,]+\n(?P<a>\$[\d,]+)\n(?P<b>\$[\d,]+)\n(?P<c>\$[\d,]+)$", periods=(("Early bird", r"^Early Bird\n\w+ \d+, 20\d\d \u2013 (.+20\d\d)$"), ("Regular", ""), ("On site", ""))),)

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        """The courses of the day before, sold with the meeting or alone."""
        text, out = "\n".join(page_lines(page)), super().tickets(e, page, start)
        for m in re.finditer(r"^(Foundations of Lipidology|Masters in Lipidology|Mastering Triglycerides)\n(Free|\$\d+)\n(\$[\d,]+)\n(\$[\d,]+)\n(\$[\d,]+)$", text, re.M):
            out += [tier([f"Pre-conference course: {m[1]}", who], float(re.sub(r"[$,]", "", m[k]).replace("Free", "0")), "USD") for k, who in enumerate(("Fellow or resident", "NLA member", "Non-member", "Industry"), 2)]
        return out


class ANZFSSExtractor(Several):
    """The branches' evening meetings are left out."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ANZFSS", "Forensic & Legal Medicine", "Australian and New Zealand Forensic Science Society", "Australia", "AUD"
    LISTING_URL = "https://anzfss2027.com/registration/"
    KNOWN = re.compile(r"1,350")
    EVENTS = (Ev("ANZFSS International Symposium on the Forensic Sciences {year}", r"all sessions from (?P<when>\d+ \w+ \u2013 \d+ \w+ 20\d\d)", at=LISTING_URL, city="Hobart", hall="Hotel Grand Chancellor", where="https://anzfss2027.com/venue/", about="On behalf of the ANZFSS",
                 about_at="https://anzfss2027.com", rows=r"^(?P<who>(?:Non-)?Member \u2013 (?:Full Delegate|Student)|Day Registration \u2013 (?:Delegate|Student))\n(?P<a>\$[\d,]+)(?:\n(?P<b>\$[\d,]+))?$", periods=(("Early bird", r"^Early Bird \(until (.+)\)$"), ("Standard", ""))),)

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        """A day costs the same early and late."""
        return [tier([t["tier_label"].split(" \u00b7 ")[0]], t["price_gbp"], "AUD") if t["tier_label"].startswith("Day") else t for t in super().tickets(e, page, start)]


class AOSRExtractor(Several):
    """Prices for delegates from abroad (those from Uzbekistan pay in their own money)."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "AOSR", "Radiology", "Asian Oceanian Society of Radiology", "Uzbekistan", "USD"
    LISTING_URL = "https://theaosr.org/aocr/upcoming-aocr"
    KNOWN = re.compile(r"UZS|(?i:accompanying)")
    _D = r" Asian Oceanian Congress of Radiology \(AOCR %s\)\n(?P<when>\w+ \d+, 20\d\d - \w+ \d+, 20\d\d)$"
    EVENTS = (Ev("Asian Oceanian Congress of Radiology (AOCR) {year}", _D % 2027, city="Tashkent", where="https://aocr2027.uz/en", fees="https://aocr2027.uz/en/registration", rows=r"^(?P<who>Standard|Allied medical specialties|Residents / Students|Medical physicists / laboratory technicians|Delegate)\n(?:\D[^\n]+\n)?"
                 r"Early registration(?P<a> \d+ USD)\nLate registration[^\d\n]*(?P<b> \d+ USD)\nExtra-Late registration(?P<c> \d+ USD)$", periods=(("Early", ""), ("Late", ""), ("Extra late", ""))),
              Ev("Asian Oceanian Congress of Radiology (AOCR) {year}", _D % 2028, city="Hong Kong", hall="Hong Kong Convention & Exhibition Centre", country="Hong Kong"))


class APSCVIRExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "APSCVIR", "Radiology", "Asia Pacific Society of Cardiovascular and Interventional Radiology", "Singapore", "SGD"
    LISTING_URL = "https://www.apscvir.org/events"
    EVENTS = (Ev("APSCVIR SGCR-WIRES {year}", r"APSCVIR SGCR-WIRES 20\d\d from (?P<when>\d+ - \d+ \w+ 20\d\d)", city="Singapore", about="Join us in Singapore"),)


class SPAExtractor(Several):
    """Its meetings share the week and the hotel with those of two sister societies. Prices show only after an e-mail address."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Society for Pediatric Anesthesia", "Anaesthetics", "Society for Pediatric Anesthesia", "United States", "USD"
    LISTING_URL = "https://pedsanesthesia.org/education-and-meetings/upcoming-meetings/"
    _D = r"[^\n]*\n(?P<when>\w+ \d+(?:-\d+)?, %s)$"
    _B = dict(city="Nassau", hall="Atlantis Paradise Island", country="Bahamas", form="hybrid")
    _O = dict(city="Oxon Hill", hall="Gaylord National Resort & Convention Center")
    EVENTS = (Ev("SPA-AAP Pediatric Anesthesiology {year}", "^SPA-AAP Pediatric Anesthesiology" + _D % 2027, book="https://www2.pedsanesthesia.org/meetings/2027winter/guide", **_B),
              Ev("Congenital Cardiac Anesthesia Society Annual Meeting {year}", "^CCAS" + _D % 2027, book="https://www2.ccasociety.org/meetings/2027annual/guide/reg/index.iphtml", **_B),
              Ev("Society for Pediatric Pain Medicine Annual Meeting {year}", "^SPPM" + _D % 2027, book="https://www2.pedspainmedicine.org/meetings/2027annual/guide/reg/index.iphtml", **_B),
              Ev("Society for Pediatric Anesthesia Annual Meeting {year}", r"^SPA \d+\w\w Annual Meeting" + _D % 2027, city="Boston"),
              Ev("SPA-AAP Pediatric Anesthesiology {year}", "^SPA-AAP Pediatric Anesthesiology" + _D % 2028, **_O), Ev("Society for Pediatric Anesthesia Annual Meeting {year}", r"^SPA \d+\w\w Annual Meeting" + _D % 2028, city="Chicago"),
              Ev("Congenital Cardiac Anesthesia Society Annual Meeting {year}", "^CCAS" + _D % 2028, **_O),
              Ev("Society for Pediatric Pain Medicine Annual Meeting {year}", "^SPPM" + _D % 2028, **_O))


class NZSAExtractor(Several):
    """Its calendar names the meetings of others; listed are those it holds itself."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "New Zealand Society of Anaesthetists", "Anaesthetics", "New Zealand Society of Anaesthetists", "New Zealand", "NZD"
    LISTING_URL = "https://anaesthesia.nz/events/"
    KNOWN_EVENTS = re.compile(r"(?i)auckland city|pain society|SPAM|pacific|SPANZA|world congress")
    EVENTS = (Ev("PANNZ Educational Update Meeting {year}", r"^(?P<when>\d+-\d+ \w+ 20\d\d)$", at=LISTING_URL + "pannz-educational-update-meeting/", city="Blenheim", hall="Marlborough Events Centre", about="This annual meeting, organised"),
              Ev("AQUA {year}", r"^AQUA\n(?P<when>\d+-\d+ \w+ 20\d\d)$", city="Queenstown", hall="QT Hotel"),
              Ev("Perioperative Advanced Communication Skills Workshop {year}", r"^Perioperative Advanced Communication Skills Workshop\n(?P<when>\d+-\d+ \w+ 20\d\d)$", at=LISTING_URL + "perioperative-advanced-communication-skills-workshop/", city="Queenstown",
                 kind="workshop", about="A two-day workshop that combined", lines=(("Registration", r"^Registration\n(\$\d+)$"),)))


class CanadianPainExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Canadian Pain Society", "Pain Medicine", "Canadian Pain Society", "Canada", "CAD"
    LISTING_URL = "https://www.canadianpainsociety.ca/"
    KNOWN = re.compile(r"(?i)nigh")
    KNOWN_EVENTS = re.compile(r"(?i)grant|fellowship|travel|award|art\b")
    EVENTS = (Ev("Canadian Pain Society Annual Scientific Meeting {year}", r"^(?P<when>\w+ \d+ \u2014 \w+ \d+, 20\d\d)$", city="Toronto", hall="Westin Harbour Castle"),
              Ev("National Pain Rounds, {year}", r"^(?P<when>\w+ \d+, 20\d\d)\nNational Pain Rounds", form="online", kind="webinar", lines=(("All delegates", r"^National Pain Rounds\n(?:[^\n]+\n){0,6}?Register for (Free)$"),)))


class CCSSAExtractor(Several):
    """Two one-day symposia and the congress; the course for nurses and the one for doctors run at the same days in Durban."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "CCSSA", "Intensive Care Medicine", "Critical Care Society of Southern Africa", "South Africa", "ZAR"
    LISTING_URL = "https://criticalcare.org.za/ccssa-events/"
    _KZN = "https://velocityvision-2027-ccssa-kzn-symposium.eventsairsite.com/registration"
    EVENTS = (Ev("CCSSA Congress {year}", r"^Save the Dates - (?P<when>.+20\d\d)$", at="https://criticalcare.org.za/"),
              Ev("CCSSA KZN Symposium {year}", r"^(?P<when>\d+ \w+ 20\d\d)\nCCSSA 20\d\d KZN Symposium", city="Umhlanga", hall="Radisson Blu", fees=_KZN, year="CCSSA", lines=(("CCSSA member", r"^CCSSA Member Registration\nR(\d+)$"), ("Non-member", r"^Non-Member Registration\nR(\d+)$"))),
              Ev("CCSSA Egoli Symposium {year}", r"^(?P<when>\d+ \w+ 20\d\d)\nCCSSA 20\d\d Egoli Symposium", city="Johannesburg", hall="WITS School of Public Health, Parktown"),
              Ev("BASIC for Nurses, Durban {year}", r"^Durban:\n(?P<when>\d+ - \d+ \w+ 20\d\d) - TO REGISTER", city="Durban", kind="course", year="BASIC", fees=LISTING_URL, lines=(("CCSSA member", r"Cost: R (\d+) per delegate"), ("Non-member", r"or R (\d+) for non"))),
              Ev("BASIC for Doctors, KZN {year}", r"^(?P<when>\d+ ?- \d+ \w+ 20\d\d)\nBASIC for Doctors KZN", city="Durban", hall="Inkhozi Albert Luthuli Hospital", kind="course"))


class CASEMExtractor(Several):
    """The prices of the annual symposium stand in the list of its booking form, those of the two one-day symposia in the shop's data."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "CASEM", "Sports & Exercise Medicine", "Canadian Academy of Sport and Exercise Medicine", "Canada", "CAD"
    LISTING_URL = "https://casem-acmse.org/news-events/casem-annual-symposium/"
    KNOWN = re.compile(r"(?i)administrative fee|cancellation fee|hotel room|price range|no registration")
    KNOWN_EVENTS = re.compile(r"(?i)AMSSM|huddle")
    _SHOP = "https://www.casem-acmse.org/product/"
    EVENTS = (Ev("CASEM Annual Symposium {year}", r"^(?P<when>\w+ \d+ - \w+ \d+ 20\d\d)$", city="Montreal", hall="Hotel Bonaventure Montreal", fees="https://www.casem-acmse.org/annual_symposium/2027/", year="Registration Type", lines=(("options", ""),)),
              Ev("CASEM Soccer Sport Medicine Symposium {year}", r"^\w+, (?P<when>\w+ \d+, 20\d\d) \u2013 Sandman", at=_SHOP + "soccer-2027/", city="Dartmouth", hall="Sandman Signature Dartmouth Hotel & Suites", lines=(("shop", ""),)),
              Ev("WHISEM Symposium {year}", r"^\w+, (?P<when>\w+ \d+, 20\d\d) \u2013 Bonaventure", at=_SHOP + "whisem-2027/", city="Montreal", hall="Hotel Bonaventure", where="https://casem-acmse.org/news-events/casem-annual-symposium/", lines=(("shop", ""),)))

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        if e.lines[0][0] == "shop":
            kinds = re.search(r'data-product_variations="([^"]+)"', page)
            return [tier([str(next(iter(v["attributes"].values()))).replace("-", " ").capitalize().replace("Casem aqmse", "CASEM").replace("Non member", "Non-member")], float(v["display_price"]), "CAD")
                    for v in json.loads(_html.unescape(kinds[1]))] if kinds else []
        out = []
        for said in re.findall(r"(?s)<option[^>]*>([^<]+)</option>", page):
            m = re.fullmatch(r"(.+?) - \$([\d,]+)", " ".join(_html.unescape(said).split()))
            if m and not m[1].startswith("No Registration"):
                who = re.split(r" ?/ (?=Membre|\u00c9tudiant|R\u00e9sident|ACMSE|Non membre|Professionnel)|/ (?=Non|R\u00e9s|\u00c9tud|Prof)| - (?=Jeudi|Vendredi|Samedi)", m[1])[0]
                out.append(tier([who.replace(" - AQMSE", "").strip()], float(m[2].replace(",", "")), "CAD"))
        return out


class AAPhysiatryExtractor(_America):
    """Its prices show only in the booking form."""
    SOCIETY, SPECIALTY, ORGANISER = "Association of Academic Physiatrists", "Rehabilitation Medicine", "Association of Academic Physiatrists"
    LISTING_URL = "https://www.physiatry.org/event/physiatry-27/"
    KNOWN_EVENTS = re.compile(r"(?i)AAP Summit")
    EVENTS = (Ev("Physiatry {year}", r"^Start: (?P<when>\w+ \d+, 20\d\d) - [^\n]+\nEnd: (?P<end>\w+ \d+, 20\d\d)", at=LISTING_URL, city="Long Beach", about="Join us in Long Beach"),)


class RMSANZExtractor(Several):
    """Registration opens in February 2027."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "RMSANZ", "Rehabilitation Medicine", "Rehabilitation Medicine Society of Australia and New Zealand", "Australia", "AUD"
    LISTING_URL = "https://www.dccam.com.au/rmsanz2027/home"
    EVENTS = (Ev("RMSANZ Annual Scientific Meeting {year}", r"^(?P<when>\d+ - \d+ July 20\d\d)$", at=LISTING_URL, city="Melbourne", hall="Pullman Melbourne Albert Park", about="Our scientific program will showcase", about_at="https://rmsanz.net/asm-conference/"),)


class CAPSExtractor(Several):
    """The winter meeting is for members."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Canadian Association of Paediatric Surgeons", "Paediatric Surgery", "Canadian Association of Paediatric Surgeons", "Canada", "CAD"
    LISTING_URL = "https://www.caps.ca/meetings/annual-meeting"
    EVENTS = (Ev("CAPS Annual Meeting {year}", r"in Calgary at the 58th CAPS Annual Meeting, (?P<when>\w+ [^.\n]*?20\d\d)", at=LISTING_URL, city="Calgary"),)


class ISBIExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ISBI", "Plastic Surgery", "International Society for Burn Injuries", "Egypt", "USD"
    LISTING_URL = "https://worldburn.org/"
    _C = LISTING_URL + "events/14/2027_isbi_regional_conference"
    EVENTS = (Ev("ISBI Regional Conference {year}", r"^Cairo, Egypt\n(?P<when>\w+ \d+ - \d+, 20\d\d)$", city="Cairo", hall="Hilton Cairo Heliopolis", where=_C, fees=_C,
                 rows=r"^(?P<who>[^\n$]+: [^\n$]+|Student [^\n$]+)\n(?P<a>\$[\d,.]+)\n(?P<b>\$[\d,.]+)$", periods=(("Advance", r"^Advance booking is available from .+ until (.+20\d\d)\.$"), ("Late", ""))),
              Ev("ISBI Congress {year}", r"^Bangkok, Thailand\n(?P<when>\w+ \d+ - \d+, 20\d\d)$", city="Bangkok", country="Thailand"))


class APVRSExtractor(Several):
    """Its pages for later years give days and towns. Guests and exhibitors are left out."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "APVRS", "Ophthalmology", "Asia-Pacific Vitreo-retina Society", "Malaysia", "USD"
    LISTING_URL = "https://apvrs.org/congresses/"
    KNOWN = re.compile(r"(?i)reprinting|accompanying|exhibitors|trade")
    _R = "https://2027.apvrs.org/registration/"
    _P = r"(?:[^\n$]+\n)?(?P<a>US\$\d+)\n(?P<b>US\$\d+)\n(?P<c>US\$\d+)$"
    EVENTS = (Ev("Asia-Pacific Vitreo-retina Society Congress {year}", r"\u00b7 (?P<when>\d+\u2013\d+ December 20\d\d) \u00b7", at="https://2027.apvrs.org/program-overview/", city="Kuala Lumpur", hall="Kuala Lumpur Convention Centre", fees=_R,
                 rows=r"(?:^(?P<group>Ophthalmologists|Residents / Trainees)\u2020?\n|^Others\n(?:[^\n]+\n(?:US\$\d+\n){3}){2})?^(?P<who>Category [A-D]|Healthcare Professionals / Administrators)\n" + _P,
                 periods=(("Early bird", r"^Early Bird\n.+ \u2013 (.+20\d\d)$"), ("Advance", r"^Advance\n.+ \u2013 (.+20\d\d)$"), ("Standard", ""))),
              Ev("Asia-Pacific Vitreo-retina Society Congress {year}", r"^Date: (?P<when>.+2028)$", city="Bangkok", country="Thailand"), Ev("Asia-Pacific Vitreo-retina Society Congress {year}", r"^Date: (?P<when>.+2029)$", city="Seoul", country="South Korea"))

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        out = super().tickets(e, page, start)
        for t in out:
            t["tier_label"] = re.sub(r"^.*(?=Healthcare Professionals)", "", t["tier_label"])
        return out + [tier(["Retina Future Forum (2 December)"], 50.0, "USD")] if out and re.search(r"2 December\)\s*(?:<[^>]+>\s*)*US\$50\b", page) else out


class AUSExtractor(_America):
    """The FOCIS course is another society's. Prices of the symposium stand with its booking office."""
    SOCIETY, SPECIALTY, ORGANISER = "American Uveitis Society", "Ophthalmology", "American Uveitis Society"
    LISTING_URL = "https://www.uveitissociety.org/events"
    KNOWN = re.compile(r"\$30|\$150")
    KNOWN_EVENTS = re.compile(r"FOCIS")
    EVENTS = (Ev("Uveitis Fellows Forum {year}", r"^When \w+, (?P<when>\w+ \d+, 20\d\d)$", city="Salt Lake City", hall="John A. Moran Eye Center", kind="meeting", about="A one-day meeting for uveitis fellows", lines=(("Uveitis fellows", r"^Registration is (free) for uveitis fellows"),)),
              Ev("American Uveitis Society Winter Symposium {year}", r"^When (?P<when>\w+ \d+\u2013\d+, 20\d\d)$", city="Park City", about="Join uveitis and retina specialists"))


class AAFPRSExtractor(_America):
    """Abstract days and a meeting of others stand in the same list."""
    SOCIETY, SPECIALTY, ORGANISER = "AAFPRS", "Otolaryngology", "American Academy of Facial Plastic and Reconstructive Surgery"
    LISTING_URL = "https://www.aafprs.org/ERF/Meetings.aspx"
    KNOWN_EVENTS = re.compile(r"(?i)multi-specialty|abstract")
    _F = r"^(?P<year>%s) AAFPRS %s\n(?P<when>\w+ \d+\u2013\d+) \|"
    EVENTS = (Ev("AAFPRS Spring Meeting @ COSM {year}", r"^(?P<year>2027) Spring Meeting @ COSM\n(?P<when>\w+ \d+), 20\d\d\u2013(?P<end>\w+ \d+, 20\d\d)$", city="Seattle", hall="Seattle Convention Center"),
              *(Ev(f"AAFPRS {name} {{year}}", f % (y, name), city=city, hall=hall) for f in (_F,) for y, name, city, hall in (
                  (2027, "Annual Meeting", "Austin", "JW Marriott Austin"), (2028, "Spring Meeting @ COSM", "Chicago", "Hyatt Regency Chicago"), (2028, "Annual Meeting", "New Orleans", "New Orleans Marriott"), (2029, "Annual Meeting", "Los Angeles", "JW Marriott Los Angeles L.A. Live"))))

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        """"4/7/2027\u20134/8/2027", month first."""
        return super().list_events(re.sub(r"\b(\d\d?)/(\d\d?)/(20\d\d)", lambda m: f"{date(2000, int(m[1]), 1):%B} {m[2]}, {m[3]}", html), today)


class ANZAPPLExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ANZAPPL", "Psychiatry", "Australian and New Zealand Association of Psychiatry, Psychology and Law", "", "AUD"
    LISTING_URL = "https://anzapplcongress.com/"
    EVENTS = (Ev("ANZAPPL Congress {year}", r"at the 20\d\d Congress, being held from (?P<when>\d+ \u2013 \d+ \w+ 20\d\d)", at=LISTING_URL),)


class ALAPEExtractor(Several):
    """Its calendar names the congresses of its member societies."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "ALAPE", "Paediatrics", "Asociaci\u00f3n Latinoamericana de Pediatr\u00eda", "Chile", "USD"
    LISTING_URL = "https://alape.org/"
    KNOWN_EVENTS = re.compile(r"(?i)kigali|conferencia internacional|IPA|salvador")
    EVENTS = (Ev("Congreso Latinoamericano de Pediatr\u00eda ALAPE {year}", r"Latinoamericano de Pediatr\u00eda ALAPE[^\n]*\n(?P<when>\d+ al \d+ de \w+ de 20\d\d)$"),)


class APPESExtractor(Several):
    """The Yokohama meeting is the world congress of the children's hormone societies, with the prices on its own site."""
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "APPES", "Paediatrics", "Asia Pacific Paediatric Endocrine Society", "", "USD"
    LISTING_URL = "https://appes.org/"
    _D = r"^(?P<when>\d+ \w+), 20\d\d\n- (?P<end>\d+ \w+, 20\d\d)\n"
    EVENTS = (Ev("APPES Fellows\u2019 School {year}", _D + "APPES Fellows", city="Sanur", hall="Prime Plaza Hotel", where="https://willorganise.eventsair.com/2027-appes-fellows-school", country="Indonesia", kind="course", fees="https://willorganise.eventsair.com/2027-appes-fellows-school", year="17 May", lines=(("Accepted fellows", r"cost to attend of (US\$\d+) per person"),)),
              Ev("International Meeting of Pediatric Endocrinology (IMPE) {year}", _D + "IMPE", city="Yokohama", country="Japan", book="https://www.impe2027.jp/"), Ev("APPES Scientific Meeting {year}", _D + r"20\d\d APPES Scientific Meeting"))


class OceaniaAcademyExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "Oceania Academy", "Paediatrics", "Oceania Academy of Cerebral Palsy and other Childhood-Onset Disabilities", "New Zealand", "NZD"
    LISTING_URL = "https://www.oceaniaacademy.org/"
    KNOWN_EVENTS = re.compile(r"(?i)PPA|general movements")
    EVENTS = (Ev("Oceania Academy Scientific Conference {year}", r"^(?P<when>\d+\w\w-\d+\w\w \w+ 20\d\d) \| [^\n]*Christchurch", city="Christchurch"),)


class SIBENExtractor(Several):
    SOCIETY, SPECIALTY, ORGANISER, COUNTRY, CURRENCY = "SIBEN", "Paediatrics", "Sociedad Iberoamericana de Neonatolog\u00eda", "Brazil", "USD"
    LISTING_URL = "https://siben.net/"
    EVENTS = (Ev("Congreso Anual de SIBEN {year}", r"^(?P<when>\d+-\d+ de \w+ de 20\d\d), Foz do Igua\u00e7u", city="Foz do Igua\u00e7u"),)


class CARRAExtractor(_America):
    """Days without a year, under a heading that has it. Registration opens in January 2027."""
    SOCIETY, SPECIALTY, ORGANISER = "CARRA", "Rheumatology", "Childhood Arthritis and Rheumatology Research Alliance"
    LISTING_URL = "https://carragroup.org/asm2027/"
    EVENTS = (Ev("CARRA Annual Scientific Meeting {year}", r"Annual Scientific Meeting \(ASM\) (?P<year>20\d\d) schedule:\n\w+, (?P<when>\w+ \d+) \u2013 [^\n]+(?:\n[^\n]+){2}\n\w+, (?P<end>\w+ \d+) \u2013", at=LISTING_URL, city="San Diego"),)


class NAPCRGExtractor(_America):
    SOCIETY, SPECIALTY, ORGANISER = "NAPCRG", "General Practice", "North American Primary Care Research Group"
    LISTING_URL = "https://www.napcrg.org/conferences/annual/annualmeeting/"
    EVENTS = (Ev("NAPCRG Annual Meeting {year}", r"^(?P<when>\w+ \d+ - \d+, 2027) in Vancouver", city="Vancouver", country="Canada"), Ev("NAPCRG Annual Meeting {year}", r"^(?P<when>\w+ \d+ - \d+, 2028) in Portland", city="Portland"),
              Ev("NAPCRG Annual Meeting {year}", r"^(?P<when>\w+ \d+ - \d+, 2030) in Baltimore", city="Baltimore"),
              Ev("NAPCRG Practice-based Research Network (PBRN) Conference {year}", r"^(?P<when>\w+ \d+-\d+, 20\d\d) \| Fort Worth, Texas, U\.S\.$", city="Fort Worth", hall="UNT Health Fort Worth", at="https://www.napcrg.org/conferences/pbrn/about-pbrn/"))
