"""Shared location normaliser (UX Brief A section 4.1).

One function, `normalise(venue_name, city, region, address_text, event_format, title)`,
returns clean `city`, canonical `region` and `country`, a possibly moved `venue_name`, a
corrected `event_format`, and a list of reason codes (one per change).

Vocabulary (data/location_vocab.json, mirrored by medconf-website/src/lib/taxonomy/regions.ts):
  * country = English short name, one spelling each ("United Kingdom", "Netherlands", ...)
  * region  = for the UK one of the 12 ONS-style regions; for the United States the state;
              everywhere else null (filters work on country)

Rules that matter:
  * FAIL CLOSED. Unknown stays unknown. The country is never guessed from the society and never
    defaults to the UK; a place name that exists in several countries (Perth, Richmond) stays
    country-less unless the row itself carries a hint (region text, a postcode, a country name).
  * The city field is cleaned: venue names, addresses, placeholders ("TBC"), online tokens, a country
    or a county in the city field are moved to the right column or dropped, each with a reason code.
  * Case, accents and punctuation are ignored when matching ("LONDON", "Kraków"/"Krakow").
  * Online events keep whatever real place they carry; a row is only reclassified as `online` when
    the title or listing says so AND there is no physical venue or place.

The data files carry their source and licence (data/README.md). Pure functions, no network.
"""
from __future__ import annotations

import functools
import html as html_lib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

DATA = Path(__file__).resolve().parent / "data"
UK = "United Kingdom"
US = "United States"
LOCATION_FIELDS = ("city", "region", "country", "venue_name", "event_format")


@dataclass
class LocationResult:
    city: Optional[str]
    region: Optional[str]
    country: Optional[str]
    venue_name: Optional[str]
    event_format: Optional[str]
    reasons: list = field(default_factory=list)


# ---------------------------------------------------------------- text helpers
_CHARMAP = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ß": "ss", "æ": "ae", "œ": "oe", "ı": "i"})


def _key(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().translate(_CHARMAP)
    s = re.sub(r"[​-‏⁠﻿]", "", s)
    s = re.sub(r"\bd\.\s?c\.?", "dc", s)
    s = re.sub(r"['’`]", "", s)
    s = re.sub(r"\bsaint\b", "st", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"^the ", "", s)


def _clean(v) -> Optional[str]:
    if v is None:
        return None
    s = re.sub(r"[​-‏⁠﻿ ]", " ", str(v))
    s = re.sub(r"\s+", " ", s).strip(" \t.,;:|-")
    return s or None


# An online MARKER is a whole segment ("Online", "Microsoft Teams", "Zoom", "Online event", "Livestream"), never a word
# inside a real venue name ("Teams Valley Conference Centre", "Zoom Room, Hilton Hotel", "Remote Medicine Centre").
_MARKER_CORE = {"online", "virtual", "virtually", "webinar", "webinars", "zoom", "teams", "remote", "livestream", "livestreamed",
                "livestreaming", "elearning", "ondemand", "stream"}
_MARKER_FILLER = {"via", "on", "in", "microsoft", "ms", "live", "a", "an", "the", "event", "events", "meeting", "meetings",
                  "session", "sessions", "conference", "course", "only", "platform", "learning", "access", "classroom",
                  "congress", "workshop", "call", "link", "delivery", "and", "or", "hybrid"}


_MARKER_LABELS = {"location", "venue", "format", "delivery", "where", "place", "mode"}


def _is_marker(seg) -> bool:
    """A whole segment made ONLY of online vocabulary (at least one core word): "Online via Zoom", "Live Online",
    "Microsoft Teams". Any other word ("Valley", "Room", "Hotel", "Medicine") makes it a real name."""
    if not seg:
        return False
    toks = re.findall(r"[a-z]+", re.sub(r"(?i)e-learning", "elearning", re.sub(r"(?i)on-demand", "ondemand",
                                          re.sub(r"(?i)live[- ]?stream", "livestream", str(seg)))).lower())
    if len(toks) > 1 and toks[0] in _MARKER_LABELS:  # "Location Online": a leading label word + marker vocabulary
        toks = toks[1:]
    return bool(toks) and all(t in _MARKER_CORE or t in _MARKER_FILLER for t in toks) and any(t in _MARKER_CORE for t in toks)


def _has_marker_seg(text) -> bool:
    """True when the text is, or has a WHOLE comma/slash-separated segment that is, an online marker."""
    return bool(text) and any(_is_marker(sg) for sg in _SPLIT.split(str(text)))


def is_online_location(text) -> bool:
    """EV-L3 (2026-12-14): the event's OWN location / address field says the event is online - the whole value is an online
    marker ("Online", "Location Online", "Virtual", "Webinar", "Zoom", "Microsoft Teams", "Online event", "Live stream"), or
    its first segment is one and every other segment only names a country ("Virtual event, United Kingdom", RCPath
    external-event Address line). A real place anywhere in the value ("London, Online", "Teams Valley Conference Centre")
    is not this (hybrid / a venue name). Extractors call it on the labelled location field ONLY, never on page prose."""
    if not text or not str(text).strip():
        return False
    t = re.sub(r"\s+", " ", str(text)).strip()
    if _is_marker(t):
        return True
    segs = [s for s in _SPLIT.split(t) if s and s.strip(" .")]
    if len(segs) < 2 or not _is_marker(segs[0]):
        return False
    try:
        idx = _get().country_idx
    except Exception:  # noqa: BLE001 - no gazetteer: only the whole-marker form counts
        return False
    return all(_is_marker(s) or _key(s) in idx or _key(s) in _UK_NATIONS for s in segs[1:])


# EV-FX1 LOW-D: "Online, Wales" / "Online, Scotland" / "Online, Northern Ireland" name a UK nation, not a place, exactly
# like "Online, Ireland" / "Online, England" (the country gazetteer has no entry for the three nations).
_UK_NATIONS = frozenset({"england", "wales", "scotland", "northern ireland"})


_TITLE_ONLINE = re.compile(
    r"\b(webinars?|e-?learning|on-?demand|live ?stream(?:ed)?|via zoom|on zoom|zoom webinar|"
    r"online (?:course|event|session|sessions|learning|taster|module|modules|conference|workshop|masterclass|training|meeting|teaching|symposium|series|seminar|lecture|webinar|talk)|"
    r"virtual (?:event|conference|meeting|congress|course|classroom|session|sessions|workshop|grand round|summit|symposium|series|seminar|lecture|talk))\b", re.I)
_HYBRID_TEXT = re.compile(r"\bhybrid\b|\bin[- ]?person\b|(?:&|\band\b|\+)\s*online\b|\bonline\s*(?:&|\band\b|\+)", re.I)
_PLACEHOLDER = re.compile(
    r"^(?:tb[cad]|n/?a|none|unknown|various|multiple|tbc\.?|to be (?:confirmed|announced|determined)|"
    r"venue to be (?:confirmed|announced)|location (?:tbc|tba|to be confirmed)|multiple (?:dates|locations|venues)(?:\s*/\s*\w+)?|"
    r"contact .*|see .*|enquire .*|morning|afternoon|evening|hybrid|in[- ]?person|online|virtual|webinar|live|\W+|[\d\W]+)$", re.I)
# RD2 rule D (owner decision 2026-12-11): a venue / city that is ONLY a notice is no place - APM #2774 venue "RECORDING
# ONLY", "TBC", "To be announced", "Cancelled", "Sold out" ... (case-insensitive, punctuation-tolerant; a leading place label
# "Venue:" / "Location -" and the fillers below may surround it). Level 2 boundary: a value that still names something once the
# notice phrases, place labels and fillers are taken out is NOT notice-only ("Central London - to be confirmed",
# "London (TBC)", "Venue TBC, Manchester" keep their place words). A single lower-case word ("royal", BCS #3767: a fragment of
# "Royal College of Physicians") is no place name either (is_notice_value).
_NOTICE_PHRASE = re.compile(
    r"\b(?:recordings?\s+only|recorded(?:\s+(?:session|sessions|event|webinar|lecture))?|recordings?|on[\s-]?demand|"
    r"tb[cad]|to\s+be\s+(?:confirmed|announced|advised|determined|decided|arranged)|"
    r"(?:details?\s+)?(?:coming\s+soon|to\s+follow)|cancell?ed|postponed|sold[\s-]*out|fully[\s-]+booked)\b", re.I)
_NOTICE_FILLER = {"venue", "location", "address", "place", "where", "details", "detail", "exact", "event", "only", "and",
                  "or", "the", "is", "will", "be", "now", "this", "date", "dates", "time", "times", "please", "note", "status"}


def is_notice_only(text) -> bool:
    """RD2 rule D: `text` holds a notice phrase and nothing else that could name a place (see _NOTICE_PHRASE)."""
    if not text or not str(text).strip():
        return False
    t = str(text)
    if not _NOTICE_PHRASE.search(t):
        return False
    rest = _NOTICE_PHRASE.sub(" ", t)
    words = [w for w in re.findall(r"[^\W\d_]+", rest.lower()) if w not in _NOTICE_FILLER]
    return not words


def is_notice_value(text) -> bool:
    """RD2 rule D: never a venue / city - a notice-only value, or a single lower-case word ("royal")."""
    if not text or not str(text).strip():
        return False
    t = str(text).strip().strip(" .,;:-\u2013\u2014()[]\"'")
    if re.fullmatch(r"[^\W\d_]+", t) and t == t.lower() and not is_known_place(t):
        return True                         # Level 2: a lower-case town name ("warrington", RCGP #1673) is a place, not a fragment
    if is_date_only(t):
        return True                         # RD7 (pre-flight 2026-12-11, BMFMS #3611 venue "December 2026"): a date is not a place
    if _VR_FIELD_LINE.match(str(text).strip()):
        return True                         # OA pre-flight 2026-12-12 (EASL #4242 venue "Dates: 16 December"): another field's
                                            # labelled value ("Dates:", "Price -", "Contact:") is not a place
    return is_notice_only(text)


_MONTH_OR_DAY = re.compile(
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?|mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:rs(?:day)?)?|fri(?:day)?|"
    r"sat(?:urday)?|sun(?:day)?)", re.I)
_DATE_CONNECTORS = {"to", "and", "until", "from", "the", "of", "st", "nd", "rd", "th"}


def is_date_only(text) -> bool:
    """RD7: `text` is only a date ("December 2026", "10-12 March 2027", "Monday 1st February") - month / weekday names, day
    numbers, years and connectors, with at least one digit. A bare month name ("March", a Cambridgeshire town) is NOT a date
    here: without a digit it stays a possible place."""
    if not text or not re.search(r"\d", str(text)):
        return False
    for tok in re.findall(r"[^\W_]+", str(text).lower()):
        if tok.isdigit() or re.fullmatch(r"\d{1,2}(?:st|nd|rd|th)", tok):
            continue
        if tok in _DATE_CONNECTORS or _MONTH_OR_DAY.fullmatch(tok):
            continue
        return False
    return True


_VENUE_WORDS = {"centre", "center", "hotel", "hospital", "college", "university", "hall", "institute", "campus", "suite", "resort",
                "building", "house", "school", "academy", "foundation", "headquarters", "society", "association", "conference",
                "convention", "congress", "arena", "stadium", "museum", "library", "clinic", "laboratory", "lab", "nec", "icc",
                "atrium", "grange", "lodge", "manor", "castle", "inn", "spa", "trust", "course", "training", "meeting", "summit",
                "education", "complex", "facility", "room", "floor", "studio", "intercontinental", "hilton", "marriott", "hyatt",
                "radisson", "sheraton", "novotel", "ibis", "mercure", "sofitel", "crowne", "campanile", "plaza"}
_ROAD_WORDS = {"street", "st", "road", "rd", "lane", "ln", "avenue", "ave", "square", "way", "drive", "close", "gardens",
               "terrace", "crescent", "row", "court", "boulevard", "place", "walk"}
_STOP = {"and", "the", "of", "to", "for", "with", "via", "in", "on", "at", "from", "by", "or", "a", "an", "is", "are", "our",
         "your", "about", "enquire", "book", "booking", "matters"}
# Names that are also ordinary words / surnames: never matched inside longer text, only as a whole segment.
_NO_SUBSTRING = {"reading", "bath", "wells", "march", "barry", "sale", "lincoln", "rugby", "bury", "mold", "neath", "preston",
                 "newry", "ely", "hove", "ayr", "eger", "bled", "split", "lima", "nice", "como", "mendoza", "salem"}


# ---------------------------------------------------------------- data
class _Data:
    pass


_D: Optional[_Data] = None


def _load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def _get() -> _Data:
    global _D
    if _D is not None:
        return _D
    d = _Data()
    vocab, ukp, world, pcs = _load("location_vocab.json"), _load("uk_places.json"), _load("world_cities.json"), _load("uk_postcode_areas.json")
    d.uk_regions = list(vocab["uk_regions"])
    d.countries = list(vocab["countries"])
    d.us_states = dict(vocab["us_states"])
    d.uk_idx = {}          # key -> (canonical, region)
    for name, reg in ukp["places"].items():
        d.uk_idx[_key(name)] = (name, reg)
    for alias, canon in ukp["aliases"].items():
        if canon in ukp["places"]:
            d.uk_idx[_key(alias)] = (canon, ukp["places"][canon])
    d.world_idx = {}       # key -> (canonical, country, state)
    for name, (country, state) in world["cities"].items():
        d.world_idx[_key(name)] = (name, country, state)
    for alias, canon in world["aliases"].items():
        if canon in world["cities"]:
            c, s = world["cities"][canon]
            d.world_idx[_key(alias)] = (canon, c, s)
    d.alts = {}
    for name, lst in world.get("alternates", {}).items():
        d.alts[_key(name)] = [(name, c, st) for c, st in lst]
    d.uk_default = {_key(n) for n in ukp["_meta"]["uk_default_on_collision"]}
    d.counties = {_key(k): v for k, v in ukp["counties"].items()}
    d.areas = {_key(k): v for k, v in world["areas"].items()}
    d.uk_region_alias = {_key(k): v for k, v in ukp["region_aliases"].items()}
    for r in d.uk_regions:
        d.uk_region_alias[_key(r)] = r
    d.country_idx = {_key(c): c for c in d.countries}
    for a, c in vocab["country_aliases"].items():
        d.country_idx[_key(a)] = c
    d.state_name = {_key(s): s for s in d.us_states}
    d.state_abbr = {ab: s for s, ab in d.us_states.items()}
    d.au_states = dict(vocab["au_states"])
    d.ca_provinces = dict(vocab["ca_provinces"])
    d.au_name = {_key(n): n for n in d.au_states}
    d.ca_name = {_key(n): n for n in d.ca_provinces}
    # "Victoria" is a canonical AU region but also a city in Canada / Seychelles: never evidence by itself
    d.au_evidence_name = {k: v for k, v in d.au_name.items() if k != "victoria"}
    d.pc_area = dict(pcs["areas"])
    d.known_venues = {}
    for k, place in ukp["known_venues"].items():
        pk = _key(place)
        if pk in d.uk_idx:
            d.known_venues[_key(k)] = d.uk_idx[pk]
    d.no_default_keys = set()
    _D = d
    return d


def vocab() -> dict:
    """Canonical lists (what the TypeScript mirror must equal)."""
    d = _get()
    return {"uk_regions": list(d.uk_regions), "countries": sorted(d.countries), "us_states": dict(d.us_states),
            "au_states": dict(d.au_states), "ca_provinces": dict(d.ca_provinces)}


# ---------------------------------------------------------------- places
@dataclass(frozen=True)
class Place:
    name: str
    country: Optional[str]
    region: Optional[str]    # UK region
    state: Optional[str]     # US state
    ambiguous: bool = False


def _lookup(k: str, hint: Optional[str], d: _Data) -> Optional[Place]:
    uk, wd = d.uk_idx.get(k), d.world_idx.get(k)
    if hint and k in d.alts and not (wd and wd[1] == hint):
        for name, c, st in d.alts[k]:
            if c == hint:
                return Place(name, c, None, st)
    if uk and wd:
        if hint == UK:
            return Place(uk[0], UK, uk[1], None)
        if hint and hint == wd[1]:
            return Place(wd[0], wd[1], None, wd[2])
        if k in d.uk_default:
            return Place(uk[0], UK, uk[1], None)
        return Place(uk[0], None, None, None, ambiguous=True)
    if uk:
        return Place(uk[0], UK, uk[1], None)
    if wd:
        return Place(wd[0], wd[1], None, wd[2])
    return None


_FULL_PC = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{1,2}\d{1,2}[A-Za-z]?)\s*(\d[A-Za-z]{2})(?![A-Za-z0-9])")
_BARE_PC = re.compile(r"^(?P<rest>.*?)(?:^|\s)(?P<out>[A-Z]{1,2}\d{1,2}[A-Z]?)(?:\s+(?:\d[A-Z]{2}|[0-9O][A-Z]{2}|\d|[A-Z]{2}))?\.?$")
_SPLIT = re.compile(r"\s*[,;|\n\r:()]\s*|\s+[-–—]\s+|\s+&\s+|\s+(?:and|und)\s+|\s*\+\s*|\s*/\s*")


_UNMAPPED_AREAS = {"EN", "KT", "DA", "SY", "JE", "GY", "IM"}   # real areas that straddle regions: UK evidence, no region


def _pc_region(outward: str, d: _Data) -> Optional[str]:
    """Region of a postcode area; "" for a real area that spans regions (UK, region unknown); None if not a postcode."""
    m = re.match(r"^([A-Za-z]{1,2})\d", outward)
    if not m:
        return None
    a = m.group(1).upper()
    return d.pc_area.get(a, "" if a in _UNMAPPED_AREAS else None)


@dataclass
class _Analysis:
    places: list = field(default_factory=list)       # distinct Place
    place_seg: int = -1
    segs: list = field(default_factory=list)
    countries: set = field(default_factory=set)
    uk_evidence: bool = False
    uk_regions: set = field(default_factory=set)     # from region/county mentions
    pc_regions: set = field(default_factory=set)
    state_mentions: set = field(default_factory=set)
    area_countries: set = field(default_factory=set)
    online: bool = False
    partial: bool = False                            # city only PARTLY matches a gazetteer name
    leftovers: list = field(default_factory=list)    # unresolved segments
    known_venue: bool = False
    ambiguous: bool = False
    exact_single: bool = False                       # whole text is exactly one place name
    # Evidence read from INSIDE longer text (state+ZIP, province+postal code, a county word in a venue name).
    # Used only by the conflict cross-check and the hint, never to classify a city field.
    hint_regions: set = field(default_factory=set)   # UK regions (county words)
    hint_states: set = field(default_factory=set)    # US states (state name / state + ZIP)
    hint_countries: set = field(default_factory=set) # Canada (province + postal code), Australia (state name / state + postcode)
    au_states: set = field(default_factory=set)      # Australian states named in the text


_US_ZIP = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2})\s+\d{5}(?:-\d{4})?(?![A-Za-z0-9])")
_CA_POSTAL = re.compile(r"(?<![A-Za-z0-9])(?:AB|BC|MB|NB|NL|NS|NT|NU|ON|PE|QC|SK|YT)\s+[A-Z]\d[A-Z](?:\s*\d[A-Z]\d)?(?![A-Za-z0-9])")
# County words that are also US towns / counties / ordinary words are never read inside longer text:
# Kent State, Cleveland Clinic, Norfolk VA, Suffolk University, Berkshire Medical Center, New Hampshire ...
_COUNTY_SUBSTRING_OK = {"cumbria", "northumberland", "merseyside", "greater manchester", "west midlands", "west yorkshire",
                        "south yorkshire", "north yorkshire", "east riding of yorkshire", "isle of wight"}
_AU_POSTCODE = re.compile(r"(?<![A-Za-z0-9])(NSW|VIC|QLD|WA|SA|TAS|ACT|NT)\s+\d{4}(?![A-Za-z0-9])")
_COUNTY_SUBSTRING_NEVER = {"berkshire", "hampshire", "cheshire"}


def _county_in_text(seg: str, d: _Data) -> set:
    """UK regions named by a county word INSIDE a longer segment ("United Lincolnshire Hospitals NHS Trust")."""
    toks = seg.split()
    found = set()
    for n in (3, 2, 1):
        for j in range(len(toks) - n + 1):
            kk = _key(" ".join(toks[j:j + n]))
            if kk not in d.counties:
                continue
            if not (kk in _COUNTY_SUBSTRING_OK or (kk.endswith("shire") and kk not in _COUNTY_SUBSTRING_NEVER)):
                continue
            if j > 0 and _key(toks[j - 1]) == "new":
                continue
            found.add(d.counties[kk])
    return found


# A trailing ", NC" / ", ON" in a city string is a US state / Canadian province code: hint evidence like a ZIP.
# DE (Germany / Delaware) and PE (Peru / Prince Edward Island) are ISO country codes too: never read as a code.
_CA_CODES = {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "QC", "SK", "YT"}
_CODE_AMBIGUOUS = {"DE", "PE", "DC"}      # DC: "Washington, DC" is its own gazetteer entry
_TRAIL_CODE = re.compile(r"(?<=,)\s*([A-Z]{2})\s*$")
# tokens that make a multi-token city a real institution/venue name (no partial-place doubt)
_STRONG_VENUE = _VENUE_WORDS - {"meeting", "summit", "course", "training", "education", "conference", "congress"}


def _analyse(text: str, hint: Optional[str], d: _Data, strict_partial: bool = False) -> _Analysis:
    A = _Analysis()
    mc = _TRAIL_CODE.search(text)
    if mc and mc.group(1) not in _CODE_AMBIGUOUS:
        code = mc.group(1)
        if code in d.state_abbr:
            A.hint_states.add(d.state_abbr[code])
            text = text[:mc.start()].rstrip(" ,")
        elif code in _CA_CODES:
            A.hint_countries.add("Canada")
            text = text[:mc.start()].rstrip(" ,")
    # state + ZIP ("MA 02115") and province + postal code ("ON N6A"): evidence the cross-check must see,
    # whichever place name the same text happens to hold
    def _zip(m):
        st = d.state_abbr.get(m.group(1))
        if st:
            A.hint_states.add(st)
            return " "
        return m.group(0)
    text = _US_ZIP.sub(_zip, text)

    def _ca(m):
        A.hint_countries.add("Canada")
        return " "
    text = _CA_POSTAL.sub(_ca, text)

    def _au(m):
        # state abbreviation + 4-digit postcode ("NSW 2300", "WA 6000"): Australia evidence
        A.au_states.add({v: k for k, v in d.au_states.items()}[m.group(1)])
        A.hint_countries.add("Australia")
        return " "
    text = _AU_POSTCODE.sub(_au, text)
    # an Australian state NAME anywhere in the text (never bare "Victoria": Canadian city)
    tkey = " " + _key(text) + " "
    for kk, name in d.au_evidence_name.items():
        if f" {kk} " in tkey:
            A.au_states.add(name)
            A.hint_countries.add("Australia")
    text = re.sub(r"Washington,?\s*D\.?\s?C\.?", "Washington DC", text, flags=re.I)
    text = re.sub(r"\bBrighton\s*(?:and|&)\s*Hove\b", "Brighton", text, flags=re.I)
    text = re.sub(r"\bManchester (Grand Hyatt)\b", r"\1", text, flags=re.I)              # a San Diego hotel named after its owner
    text = re.sub(r"\bTyne\s*(?:and|&)\s*Wear\b", "Tyne-and-Wear", text, flags=re.I)   # the one county whose name holds "and"
    A.online = _has_marker_seg(text)
    # known well-known venues (RCS England, Royal Society of Medicine ...)
    tk = _key(text)
    pcs = {r for r in (_pc_region(m.group(1), d) for m in _FULL_PC.finditer(text)) if r}
    for vk, (name, reg) in d.known_venues.items():
        for m in re.finditer(rf"(?:^| ){re.escape(vk)}(?= |$)", tk):
            # a known name is a WHOLE venue name: "Royal College of Physicians of Edinburgh / and Surgeons of
            # Glasgow / of Ireland" is another institution, not the London college
            if tk[m.end():].split()[:1] in (["of"], ["and"]):
                continue
            # a postcode in the same text is checked first: it must not contradict the known place
            if pcs and pcs != {reg}:
                continue
            A.places.append(Place(name, UK, reg, None))
            A.known_venue = True
            A.segs = [text]
            A.uk_evidence = True
            A.pc_regions |= pcs
            return A
    # full postcodes anywhere
    def _pc(m):
        r = _pc_region(m.group(1), d)
        if r is not None:
            if r:
                A.pc_regions.add(r)
            A.uk_evidence = True
            return " "
        return m.group(0)
    text = _FULL_PC.sub(_pc, text)
    segs = [s.strip() for s in _SPLIT.split(text) if s and s.strip()]
    cands = []          # (seg_idx, key, exact)
    for i, seg in enumerate(segs):
        # strip a leading numeric postal code ("6900 Lugano", "51000 Rijeka")
        seg = re.sub(r"^\d{3,6}\s+(?=[^\d])", "", seg).strip()
        segs[i] = seg
        k = _key(seg)
        if not k:
            continue
        if re.fullmatch(r"[\d ]+", k):
            A.leftovers.append(seg)
            continue
        # bare outward code at the end of a segment ("EX4", "Surrey KT16 OPZ")
        m = _BARE_PC.match(seg)
        if m and _pc_region(m.group("out"), d) is not None:
            rest = m.group("rest").strip()
            rk = _key(rest)
            if (not rk) or rk in d.counties or rk in d.uk_idx or rk in d.uk_region_alias:
                if _pc_region(m.group("out"), d):
                    A.pc_regions.add(_pc_region(m.group("out"), d))
                A.uk_evidence = True
                seg = rest
                segs[i] = seg
                k = rk
                if not k:
                    continue
        if k in d.uk_idx or k in d.world_idx or k in d.alts:
            cands.append((i, k, True))
        elif k in d.counties:
            A.uk_regions.add(d.counties[k])
            A.uk_evidence = True
        elif k in d.uk_region_alias:
            A.uk_regions.add(d.uk_region_alias[k])
            A.uk_evidence = True
        elif k in d.country_idx:
            c = d.country_idx[k]
            A.countries.add(c)
            if c == UK:
                A.uk_evidence = True
        elif k in d.areas:
            A.area_countries.add(d.areas[k])
        elif k in d.au_name:
            pass                                   # evidence already read above
        elif k in d.state_name:
            A.state_mentions.add(d.state_name[k])
        elif k in d.ca_name:
            A.hint_countries.add("Canada")          # ", Nova Scotia" / ", Ontario": province name = Canada evidence
        else:
            toks = seg.split()
            hit = False
            used = [False] * len(toks)
            found = []
            for n in (4, 3, 2, 1):
                for j in range(len(toks) - n + 1):
                    if any(used[j:j + n]):
                        continue
                    kk = _key(" ".join(toks[j:j + n]))
                    if not kk or (kk not in d.uk_idx and kk not in d.world_idx and kk not in d.alts):
                        continue
                    if n == 1 and kk in _NO_SUBSTRING:
                        continue
                    nxt = _key(toks[j + n]) if j + n < len(toks) else ""
                    if nxt in _ROAD_WORDS:
                        continue
                    for t in range(j, j + n):
                        used[t] = True
                    found.append((i, kk, False))
                    hit = True
            # a 2-3 token CITY that only partly matches a gazetteer name ("New Plymouth", "East London", "Newport Beach",
            # "Plymouth Meeting") is another place: resolve nothing, the caller keeps the stored text
            if (strict_partial and hit and len(toks) <= 3 and len(segs) == 1
                    and not any(_key(t) in _STRONG_VENUE for t in toks)
                    and all(re.fullmatch(r"[A-Z][a-z]+", t) for t, u in zip(toks, used) if not u) and not all(used)):
                A.partial = True
                found = []
                hit = False
            cands.extend(found)
            A.hint_regions |= _county_in_text(seg, d)
            if not hit:
                A.leftovers.append(seg)
    A.segs = segs
    mention = None
    mentions = set(A.countries) | set(A.area_countries) | set(A.hint_countries)
    if A.state_mentions or A.hint_states:
        mentions.add(US)
    if A.uk_evidence:
        mentions.add(UK)
    if len(mentions) == 1:
        mention = next(iter(mentions))
    eff = hint or mention
    seen = {}
    for (i, k, exact) in cands:
        p = _lookup(k, eff, d)
        if p is None:
            continue
        if p.ambiguous:
            A.ambiguous = True
        if (p.name, p.country) not in seen:
            seen[(p.name, p.country)] = (p, i, exact)
    A.places = [v[0] for v in seen.values()]
    if seen:
        first = next(iter(seen.values()))
        A.place_seg = first[1]
        A.exact_single = len(segs) == 1 and first[2]
    for p in A.places:
        if p.country == UK:
            A.uk_evidence = True
    return A


_VENUE_TAIL = re.compile(r"\b(?:also of interest|booking details|view in google maps|pricing notes|time:)", re.I)


def _implied(A: _Analysis):
    """(uk regions, us states, countries) a text points at, from unambiguous evidence only."""
    regs = {p.region for p in A.places if p.country == UK and p.region and not p.ambiguous} | set(A.pc_regions) | set(A.uk_regions)
    regs |= set(A.hint_regions)
    states = {p.state for p in A.places if p.country == US and p.state and not p.ambiguous} | set(A.state_mentions) | set(A.hint_states)
    countries = {p.country for p in A.places if p.country and not p.ambiguous} | set(A.countries) | set(A.area_countries) | set(A.hint_countries)
    if A.pc_regions or A.uk_regions or A.hint_regions:
        countries.add(UK)
    if A.state_mentions or A.hint_states:
        countries.add(US)
    if A.au_states:
        countries.add("Australia")
    return regs, states, countries


def _parse_region(rt: Optional[str], d: _Data):
    """region text -> (country, uk_region, us_state, state_is_weak)."""
    country = ukreg = state = None
    weak = False
    if not rt:
        return country, ukreg, state, weak
    for p in re.split(r"[,/|]", rt):
        p = p.strip()
        k = _key(p)
        if not k:
            continue
        if k in d.au_evidence_name:
            country = "Australia"
        elif k in d.ca_name:
            country = "Canada"
        elif k in d.uk_region_alias:
            ukreg, country = d.uk_region_alias[k], UK
        elif k in d.counties:
            ukreg, country = d.counties[k], UK
        elif k in d.country_idx:
            country = d.country_idx[k]
        elif k in d.state_name:
            state = d.state_name[k]
            if k == "georgia":
                weak = True
            elif country is None:
                country = US
        elif len(p) == 2 and p == p.upper() and p in d.state_abbr:
            state = d.state_abbr[p]
            if country is None:
                country = US
        elif k in d.areas:
            country = d.areas[k]
    if state and country is None and not weak:
        country = US
    return country, ukreg, state, weak


def _newcastle_kinds(texts, rc, rreg, d: _Data) -> set:
    """Which Newcastle the row's OTHER fields name: NE (upon Tyne), WM (under-Lyme), AU (New South Wales).
    Empty = no evidence. More than one kind = contradictory evidence (the caller writes nothing)."""
    blob = " ".join(t for t in texts if t)
    kinds = set()
    ne = bool(re.search(r"(?<![A-Za-z0-9])NE\d{1,2}[A-Z]?(?![A-Za-z0-9])", blob)) or bool(
        re.search(r"\b(?:upon|on)[\s-]+tyne\b|\btyne\s*(?:and|&)\s*wear\b|\bgateshead\b", blob, re.I))
    if ne or rreg == "North East":
        kinds.add("NE")
    if (re.search(r"\bunder[\s-]*lyme\b|\bstaffordshire\b", blob, re.I)
            or re.search(r"(?<![A-Za-z0-9])ST\d{1,2}[A-Z]?(?![A-Za-z0-9])", blob) or rreg == "West Midlands"):
        kinds.add("WM")
    if re.search(
            r"(?<![A-Za-z0-9])BT\d{1,2}[A-Z]?(?![A-Za-z0-9])|\bcounty down\b|\bco\.? down\b|\bnorthern ireland\b|\bmourne\b", blob, re.I) \
            or rreg == "Northern Ireland":
        kinds.add("NI")          # Newcastle, County Down
    bk = " " + _key(blob) + " "
    if (rc == "Australia" or _AU_POSTCODE.search(blob) or " australia " in bk
            or any(f" {k} " in bk for k in d.au_evidence_name)):
        kinds.add("AU")
    return kinds


def _title_hint(title: Optional[str]) -> Optional[str]:
    if title and re.search(r"\b(scotland|scottish|wales|welsh|northern ireland|england|english|uk)\b", title, re.I):
        return UK
    return None


def _is_venue_like(text: str) -> bool:
    toks = {_key(t) for t in text.split()}
    return bool(toks & _VENUE_WORDS)


def _place_like(text: str) -> bool:
    toks = text.split()
    if not 1 <= len(toks) <= 3 or len(text) > 40 or re.search(r"\d", text):
        return False
    if text.isupper() and len(toks) == 1:
        return False  # abbreviation (MECC, ASFFSF); real all-caps cities resolve through the gazetteer first
    for t in toks:
        kt = _key(t)
        if re.fullmatch(r"[dl]['’][A-ZÀ-Ý][\w'’.\-]+", t, re.U):
            continue         # elided article: Val d'Isère, L'Aquila
        if not kt or kt in _STOP or kt in _VENUE_WORDS or (kt in _ROAD_WORDS and not (kt == "st" and t is toks[0])):
            return False
        if not re.fullmatch(r"[A-Z][\w'’.\-]+", t, re.U):
            return False
        if (len(t) >= 3 and t.isupper()) or re.search(r"[a-z][A-Z]", t):
            return False  # EASL, DeepDive: abbreviations / brand names, not towns
    return True


@functools.lru_cache(maxsize=None)
def names_on_a_page(city: str) -> tuple:
    """The other names a town goes by, in its own language: "Lisbon" -> ("Lisboa",)."""
    return tuple(a for a, c in _load("world_cities.json")["aliases"].items() if _key(c) == _key(city) and len(a) > 3)


def is_known_place(text: Optional[str]) -> bool:
    """True when `text` as a whole is a city in the UK gazetteer, the world-cities list or the homonym alternates."""
    if not text:
        return False
    d = _get()
    k = _key(text)
    return bool(k) and (k in d.uk_idx or k in d.world_idx or k in d.alts)


def city_country(city) -> Optional[str]:
    """RD2 rule E: the ONE country `city` (as a whole) names in the gazetteers - None when it names none, or a homonym with
    no default (Perth, Richmond: UK and elsewhere). "London" -> United Kingdom."""
    if not city or not str(city).strip():
        return None
    d = _get()
    p = _lookup(_key(str(city)), None, d)
    return p.country if p is not None and not p.ambiguous else None


def country_contradicts_city(city, country) -> Optional[str]:
    """RD2 rule E: the city's own country when `country` names a DIFFERENT one (ISUOG #2531: London + Belgium ->
    'United Kingdom'); None when they agree or the city names no single country. The judged country is the lookup hint, so
    a homonym that exists IN that country agrees with it (Cambridge + United States = Cambridge, Massachusetts; Alexandria +
    United States = Alexandria, Virginia - both live rows); an ambiguous name (Perth) never contradicts anything."""
    c = _clean(country)
    if not city or not str(city).strip() or not c:
        return None
    p = _lookup(_key(str(city)), c, _get())
    if p is None or p.ambiguous or not p.country:
        return None
    return p.country if p.country != c else None


def _fix_text(s: str) -> str:
    """Display cleanup for a kept free-text city: all-caps -> Title Case."""
    return s.title() if s.isupper() and len(s) > 3 else s


# ---------------------------------------------------------------- main
# A hotel named after a town it does not stand in: (hotel, its town). Its name says nothing about the country.
_HOTELS_NAMED_AFTER_A_TOWN = {("paris hotel", "las vegas"), ("paris las vegas", "las vegas"), ("paris las vegas hotel", "las vegas")}


def normalise(venue_name=None, city=None, region=None, address_text=None, event_format=None, title=None,
              prior_country=None) -> LocationResult:
    """`prior_country` is the value already stored (optional): it is kept when the texts give no country, so a
    re-run never erases a country that an earlier pass derived from text that has since been cleaned."""
    d = _get()
    if (_key(_clean(venue_name) or ""), _key(_clean(city) or "")) in _HOTELS_NAMED_AFTER_A_TOWN:
        kept = normalise(None, city, region, address_text, event_format, title, prior_country)
        kept.venue_name = _clean(venue_name)
        return kept
    vt, ct, rt, at, tt = _clean(venue_name), _clean(city), _clean(region), _clean(address_text), _clean(title)
    reasons: list = []
    if vt and vt.startswith("{"):          # a scraped JSON/dict fragment, not a venue (ESMO 3504)
        vt = None
        reasons.append("venue_dict_string")
    fmt = event_format if event_format not in ("", None) else None
    rc, rreg, rstate, rweak = _parse_region(rt, d)
    # "Newcastle" alone is three places (upon Tyne, under-Lyme, New South Wales): it is rewritten to Newcastle upon
    # Tyne ONLY when the row's other fields name Tyneside and nothing else; otherwise it stays as stored.
    ct_stored = ct
    if ct and _key(ct) == "newcastle":
        # VP2 item 3 (owner 2026-12-11): the full official name once the evidence names exactly one UK reading - upon Tyne
        # (NE) or under-Lyme (WM; it used to stay a bare "Newcastle"). County Down / New South Wales are officially
        # "Newcastle" and stay so; no evidence or two kinds -> as stored.
        kinds = _newcastle_kinds((vt, at), rc, rreg, d)
        full = {"NE": "Newcastle upon Tyne", "WM": "Newcastle-under-Lyme"}.get(next(iter(kinds))) if len(kinds) == 1 else None
        if full:
            ct = full
            reasons.append("city_newcastle_resolved")
    prior = _clean(prior_country)
    prior = prior if prior in d.countries else None
    hint = rc or prior or _title_hint(tt)

    # ---- analyses
    Ac = _analyse(ct, hint, d, True) if ct else None
    analyses = []
    if Ac:
        analyses.append(("city", Ac))

    place: Optional[Place] = None
    place_src = None
    multi: list = []
    ambiguous_hit = False

    def _consider(src, A):
        nonlocal place, place_src, multi, ambiguous_hit
        if place is not None or multi:
            return
        real = [p for p in A.places if not p.ambiguous]
        amb = [p for p in A.places if p.ambiguous]
        if len(A.places) == 1 and real:
            place, place_src = real[0], src
        elif len(A.places) == 1 and amb:
            place, place_src, ambiguous_hit = amb[0], src, True
        elif len(A.places) > 1:
            multi = A.places
            place_src = src

    if Ac:
        _consider("city", Ac)
    if place is None and not multi:
        for src, txt in (("venue", vt), ("address", at)):
            if not txt:
                continue
            A = _analyse(txt, hint, d)
            analyses.append((src, A))
            _consider(src, A)
            if place is not None or multi:
                break
    # a place hidden in the region field ("Maastricht")
    if place is None and not multi and rt and not (rc or rreg):
        A = _analyse(rt, hint, d)
        analyses.append(("region", A))
        _consider("region", A)

    # a city that is ambiguous on its own (Perth, Worcester ...) is resolved when the venue / address texts name
    # exactly one country (a postcode, a state, "Australia"); contradictory or absent evidence leaves it ambiguous
    if place is not None and place.ambiguous and place_src == "city" and Ac is not None:
        hs = set()
        for txt in (vt, at):
            if txt:
                cut = _VENUE_TAIL.split(txt, 1)[0]
                if cut.strip():
                    A_ = _analyse(cut, None, d)
                    hs |= _implied(A_)[2]
                    if A_.uk_evidence:
                        hs.add(UK)
        if len(hs) == 1:
            A2 = _analyse(ct, next(iter(hs)), d, True)
            if len(A2.places) == 1 and not A2.places[0].ambiguous:
                place, Ac, ambiguous_hit = A2.places[0], A2, False
                analyses = [(s_, A2 if s_ == "city" else A_x) for s_, A_x in analyses]

    # a town the gazetteer doesn't know, stated in the city field, beats a place that is only part of a longer name in the
    # venue ("Hyatt Regency Lake Washington", Renton): there the hall is called after it, it doesn't stand in it
    if place is not None and place_src == "venue" and ct and _key(ct) != _key(place.name) and Ac is not None and not Ac.known_venue \
            and not any(_key(part) == _key(place.name) for part in re.split(r"[,;|()\n]| [-\u2013] ", vt or "")) \
            and _classify_unresolved(ct, Ac, tt, d)[0] == ct:
        place, place_src, ambiguous_hit = None, None, False
        analyses = [(s_, A_) for s_, A_ in analyses if s_ != "venue"]
        reasons.append("city_kept_over_venue_name")

    # a place whose country contradicts a country named in the city field is not trusted
    if place is not None and not place.ambiguous and Ac and (Ac.countries | Ac.area_countries):
        if place.country not in (Ac.countries | Ac.area_countries):
            if place_src == "city":
                multi = [place]
                place = None
                reasons.append("city_conflicting_places")
            else:
                place, place_src = None, None
                analyses = [(s_, A_) for s_, A_ in analyses if s_ == "city"]
                reasons.append("place_from_venue_conflicts_city_field")
    # ---- cross-check: the city, venue and address texts must not point at different places.
    # A venue whose postcode / recognised place implies another region (or US state, or country) than the
    # city must not yield a derived region ("city wins" used to hide that). Fail closed: keep what is stored.
    conflict = None
    if not multi and (place is not None or Ac is not None):
        texts = []
        if Ac is not None:
            texts.append(Ac)
        for src, txt in (("venue", vt), ("address", at)):
            if not txt:
                continue
            A = next((A_ for s_, A_ in analyses if s_ == src), None)
            if A is None:
                cut = _VENUE_TAIL.split(txt, 1)[0]
                A = _analyse(cut, hint, d) if cut.strip() else None
            if A is not None:
                texts.append(A)
        regs, states, countries = set(), set(), set()
        for A in texts:
            r_, st_, c_ = _implied(A)
            regs |= r_
            states |= st_
            countries |= c_
        if rreg and ct_stored and _key(ct_stored) == "newcastle":
            regs.add(rreg)          # a homonym city has no region of its own: the stored region must agree with the venue
        if place is not None and not place.ambiguous and place.country:
            countries.add(place.country)
            if place.country == UK and place.region:
                regs.add(place.region)
            if place.country == US and place.state:
                states.add(place.state)
        if len(regs) > 1 or len(states) > 1:
            conflict = "region_conflict_venue"
        elif len(countries) > 1:
            conflict = "country_conflict_venue"
        if conflict:
            reasons.append(conflict)
            if place is not None and place_src in ("venue", "address"):
                place, place_src = None, None          # a place read from a self-contradicting text is not trusted
            conflict_country = next(iter(countries)) if len(countries) == 1 else None
    # ---- country / region evidence from all texts
    ev_countries = set()
    ev_pc, ev_cty = set(), set()
    uk_ev = False
    ev_states = set()
    ev_au = set()
    for src, A in analyses:
        if src != "region":          # the region field is parsed separately (a bare "Georgia" is not evidence)
            ev_states |= A.state_mentions
            if A.state_mentions and not (A.countries or A.area_countries):
                ev_countries.add(US)
        ev_countries |= A.countries | A.area_countries
        if A.au_states:
            ev_countries.add("Australia")
            ev_au |= A.au_states
        ev_pc |= A.pc_regions
        ev_cty |= A.uk_regions
        uk_ev = uk_ev or A.uk_evidence
    if uk_ev:
        ev_countries.add(UK)

    # ---- city
    city_out: Optional[str] = None
    venue_out = vt
    if place is not None:
        city_out = place.name
        if place_src == "city":
            if _key(ct) == _key(place.name):
                if ct != place.name:
                    reasons.append("city_canonical")
            else:
                reasons.append("city_cleaned")
                if not vt:
                    cand = _venue_from_city_field(ct, Ac, place)
                    if cand:
                        venue_out = cand
                        reasons.append("venue_from_city_field")
        elif place_src == "region":
            reasons.append("city_from_region")
            if ct:
                reasons.append("city_junk_removed")
        else:
            reasons.append("city_from_venue" if place_src == "venue" else "city_from_address")
            if ct:
                reasons.append("city_junk_removed")
        if Ac and Ac.known_venue and not vt and place_src == "city":
            venue_out = ct
            reasons.append("venue_from_city_field")
    elif multi:
        if place_src != "city" and ct_stored and is_known_place(ct_stored):
            city_out = ct_stored      # a real place name stored in the city field, several places in the venue text: keep it
        elif ct and "city_conflicting_places" not in reasons:
            reasons.append("city_multiple_places")
    elif ct:
        city_out, why = _classify_unresolved(ct, Ac, tt, d)
        if city_out is None and why == "venue_like" and not vt:
            venue_out = ct
            reasons.append("venue_from_city_field")
        if city_out is None:
            reasons.append("city_nulled_" + why if why != "venue_like" else "city_nulled_venue_name")
        elif city_out != ct:
            reasons.append("city_canonical")

    # ---- country
    country: Optional[str] = None
    if place is not None and not place.ambiguous:
        country = place.country
        if ev_countries and place.country not in ev_countries and len(ev_countries) == 1:
            reasons.append("country_conflict_kept_city")
        if place.country:
            reasons.append("country_from_city")
    elif multi:
        cs = {p.country for p in multi}
        country = next(iter(cs)) if len(cs) == 1 and "city_conflicting_places" not in reasons else None
        if country:
            reasons.append("country_from_city")
    else:
        if len(ev_countries) == 1:
            country = next(iter(ev_countries))
            reasons.append("country_from_text")
        elif not ev_countries and rc:
            country = rc
            reasons.append("country_from_region")
        elif not ev_countries and (rreg or ev_pc or ev_cty):
            country = UK
            reasons.append("country_from_uk_evidence")
    if country is None and rc and place is not None and place.ambiguous:
        country = rc

    keep_region = False
    if place is not None and not place.ambiguous and rc and place.country and place.country != rc and not conflict:
        country = None           # the city and the stored region name different countries: keep both as stored, report
        keep_region = True
        reasons.append("country_conflict_city_vs_region")
    elif (place is not None and not place.ambiguous and rweak and rstate and not rc and place.country
          and place.country not in (US, "Georgia") and not conflict):
        # a stored region "Georgia" is a canonical US state; a city elsewhere (Athens -> Greece) contradicts it
        country = None
        keep_region = True
        reasons.append("country_conflict_city_vs_region")
    elif country is None and prior and "city_conflicting_places" not in reasons and not ev_countries - {prior}:
        country = prior          # nothing in the texts contradicts the stored country: keep it
    if conflict:
        country = conflict_country or (prior if prior and not (ev_countries - {prior}) else None)
        if conflict_country and "country_from_city" not in reasons:
            reasons.append("country_from_city")
    # a conflict never rewrites the city: keep what is stored (the cleaned/canonical city could be the wrong place)
    if (conflict or "country_conflict_city_vs_region" in reasons) and place_src == "city" and ct_stored is not None:
        city_out = ct_stored
        venue_out = vt
        reasons[:] = [r for r in reasons if r not in ("city_cleaned", "city_canonical", "venue_from_city_field",
                                                    "city_newcastle_resolved")]
    # ---- region
    region_out: Optional[str] = None
    region_src = None
    if keep_region or conflict:
        # keep the stored region only when it is already canonical; anything else is removed (fail closed, `country`
        # untouched) and listed for manual repair. A bare country name moves to `country` once both agree on it.
        canon = set(d.uk_regions) | set(d.us_states) | set(d.au_states) | set(d.ca_provinces)
        region_out = rt if rt in canon else None
        if rt and region_out is None and not (conflict and country and rc and not rreg and not rstate and rc == country):
            reasons.append("region_noncanonical_removed_on_conflict")
    elif country == UK:
        cand_regs = []
        if place is not None and place.region and place.country == UK:
            region_out, region_src = place.region, "city"
        elif multi:
            rs = {p.region for p in multi if p.country == UK}
            if len(rs) == 1 and next(iter(rs)):
                region_out, region_src = next(iter(rs)), "city"
        if region_out is None:
            if len(ev_pc) == 1:
                region_out, region_src = next(iter(ev_pc)), "postcode"
            elif len(ev_cty) == 1 and not ev_pc:
                region_out, region_src = next(iter(ev_cty)), "county"
            elif rreg:
                region_out, region_src = rreg, "region_field"
        if region_out and rreg and rreg != region_out and region_src != "region_field":
            reasons.append("region_conflict_city_wins")
    elif country == "Australia":
        # a stored canonical state is kept; otherwise a single state named in the texts; a bare country-name region
        # ("Australia") or the hint alone never produces a state
        if rt in d.au_states:
            region_out, region_src = rt, "region_field"
        elif len(ev_au) == 1:
            region_out, region_src = next(iter(ev_au)), "text"
    elif country == "Canada":
        if rt in d.ca_provinces:
            region_out, region_src = rt, "region_field"
    elif country == US:
        st = place.state if place is not None else None
        if st is None and rstate and (not rweak or country == US):
            st = rstate
        if st is None and place is None:
            st = next(iter(ev_states)) if len(ev_states) == 1 else None
        region_out = st
        region_src = "city" if (place is not None and place.state) else "region_field"

    if region_out != rt:
        if region_out:
            reasons.append({"city": "region_from_city", "postcode": "region_from_postcode", "county": "region_from_county"}.get(
                region_src, "region_canonicalised" if rt else "region_from_text"))
        elif rt:
            reasons.append("region_is_country" if rc and not rreg else "region_dropped_non_canonical")

    # ---- format
    has_place = place is not None or bool(multi) or bool(ev_pc)
    v_marker = _has_marker_seg(vt)
    venue_real = bool(vt) and not _PLACEHOLDER.match(vt) and not v_marker
    # the venue / city text is itself a marker (explicit in_person is only downgraded for that); a title marker
    # may set online only when venue and city are both empty
    place_marker = bool((Ac and Ac.online and city_out is None) or (v_marker and not venue_real))
    title_marker = bool(tt and _TITLE_ONLINE.search(tt)) and not vt and not ct
    online_signal = place_marker or title_marker
    hybrid_text = bool(ct) and bool(re.search(r"\bhybrid\b", ct, re.I) or
                                    (re.search(r"online|virtual", ct, re.I) and re.search(r"in[- ]?person", ct, re.I)) or
                                    (place is not None and re.search(r"(?:&|\band\b|\+)\s*online\b|\bonline\s*(?:&|\band\b|\+)", ct, re.I)))
    if fmt in (None, "in_person") and hybrid_text:
        fmt = "hybrid"
        reasons.append("format_hybrid_from_text")
    elif ((place_marker and fmt in (None, "in_person")) or (title_marker and fmt is None)) \
            and not has_place and not venue_real:
        fmt = "online"
        reasons.append("format_online_from_text")

    return LocationResult(city_out, region_out, country, venue_out, fmt, reasons)


def _venue_from_city_field(ct: str, A: _Analysis, place: Place) -> Optional[str]:
    """When the city field held a venue/address, what part is the venue name?"""
    segs = [s for s in (A.segs if A else []) if s]
    if not segs:
        return None
    idx = A.place_seg
    if idx > 0:
        prefix = ", ".join(s for s in segs[:idx] if not re.fullmatch(r"[\d\W]+", s))
        if len(prefix) >= 4 and not _has_marker_seg(prefix) and not _PLACEHOLDER.match(prefix):
            return prefix
        return None
    seg = segs[0] if idx == 0 else ""
    if idx == 0 and _key(seg) != _key(place.name) and _is_venue_like(seg):
        if not _is_marker(seg):
            return seg
    return None


def _classify_unresolved(ct: str, A: Optional[_Analysis], title: Optional[str], d: _Data):
    """(kept city or None, reason). A city field with no gazetteer place."""
    if A is not None:
        if A.partial and not A.online:
            return _fix_text(ct), "kept"        # "New Plymouth": a real name we cannot place; stays as stored
        if A.online:
            return None, "online_token"
        if A.state_mentions:
            return None, "state_in_city_field"
        if A.countries or A.area_countries:
            return None, "country_in_city_field"
        if A.uk_regions:
            return None, "region_or_county_in_city_field"
        if A.pc_regions:
            return None, "postcode_in_city_field"
    if _PLACEHOLDER.match(ct):
        return None, "placeholder"
    if title and len(ct.split()) >= 2 and _key(ct) and _key(ct) in _key(title):
        return None, "title_fragment"
    # a leading "St"/"St."/"Saint" is a saint's name, not a street ("St. Gallen", "St Ives")
    road = any(_key(t) in _ROAD_WORDS for i_, t in enumerate(ct.split()) if not (i_ == 0 and _key(t) == "st"))
    if _is_venue_like(ct) or road:
        return None, "venue_like" if _is_venue_like(ct) else "junk"
    if _place_like(ct):
        return _fix_text(ct), "kept"
    return None, "junk"


# ---------------------------------------------------------------- row helper
def normalise_row(row: dict, include_country: bool = True, title_key: str = "conference_name") -> tuple:
    """Run the normaliser on a conferences/course_sessions-shaped dict.

    Returns (patch, result): `patch` holds only the columns whose normalised value differs from
    the row (and `country` only when include_country)."""
    res = normalise(row.get("venue_name"), row.get("city"), row.get("region"), row.get("address_text"),
                    row.get("event_format"), row.get(title_key), prior_country=row.get("country"))
    patch = {}
    for col in LOCATION_FIELDS:
        if col == "country" and not include_country:
            continue
        if col == "event_format" and row.get("event_format") is None and res.event_format is None:
            continue
        new = getattr(res, col)
        old = row.get(col)
        if (old or None) != (new or None):
            patch[col] = new
    return patch, res


# ---------------------------------------------------------------- session gap fill (RDISP D2d)
_TRUST_DROP = {"nhs", "foundation", "trust", "the"}
_GAP_CACHE: dict = {}


def _trust_key(s: str) -> str:
    return " ".join(w for w in _key(s).split() if w not in _TRUST_DROP)


def _gap_data() -> dict:
    if _GAP_CACHE:
        return _GAP_CACHE
    trusts: dict = {}
    for ent in _load("nhs_trusts.json").get("trusts", []):
        for nm in ent["names"]:
            trusts[_trust_key(nm)] = ent
    ev = {_key(k): v for k, v in _load("uk_places.json").get("evidence_homonyms", {}).items() if not k.startswith("_")}
    _GAP_CACHE.update(trusts=trusts, evidence=ev)
    return _GAP_CACHE


def trust_for_venue(venue: Optional[str]) -> Optional[dict]:
    """The curated NHS trust / hospital entry for a venue name: exact match of the whole normalised name, or of one
    whole comma-separated segment ('LMB, Royal Sussex County Hospital'). Never fuzzy."""
    v = _clean(venue)
    if not v:
        return None
    trusts = _gap_data()["trusts"]
    for cand in [v] + [s for s in v.split(",") if s.strip()] if "," in v else [v]:
        hit = trusts.get(_trust_key(cand))
        if hit:
            return hit
    return None


def evidence_region(city: Optional[str], *texts) -> Optional[str]:
    """Region of a UK homonym town (Gillingham, Perth, Boston) when the venue/address/region texts carry evidence for
    exactly ONE reading; None when there is none or the evidence disagrees."""
    ck = _key(city or "")
    readings = _gap_data()["evidence"].get(ck)
    if not readings:
        return None
    blob = " ".join(_key(t) for t in texts if t)
    outwards = {m.group(1).upper() for t in texts if t for m in _FULL_PC.finditer(t)}
    hits = set()
    for r in readings:
        if any(re.search(r"(?<![a-z0-9])" + re.escape(_key(w)) + r"(?![a-z0-9])", blob) for w in r["words"]) or \
                any(o in outwards for o in r.get("outward", [])):
            hits.add(r["region"])
    return hits.pop() if len(hits) == 1 else None


def fill_session_gaps(row: dict) -> tuple:
    """Fill-only patch for a course_sessions row ({venue_name, city, region, country}): city / region / country that are
    NULL and that the evidence supports. Returns (patch, reasons). A stored value is never overwritten.

    Order: (1) the shared normaliser (a known town gives region + country), (2) a homonym town (Gillingham ...) with
    evidence in the venue/address/region text, (3) the curated NHS trust table: its town only when the session has no
    town, its region only when it agrees with the region already known for the stored town."""
    city, region, country, venue = (_clean(row.get(k)) for k in ("city", "region", "country", "venue_name"))
    patch: dict = {}
    reasons: list = []
    norm, _res = normalise_row({k: row.get(k) for k in ("venue_name", "city", "region", "country", "address_text")}, include_country=True)
    for col in ("city", "region", "country"):
        if norm.get(col) and not _clean(row.get(col)):
            patch[col] = norm[col]
            reasons.append(f"normaliser_{col}")
    cur = {"city": city or patch.get("city"), "region": region or patch.get("region"), "country": country or patch.get("country")}
    if cur["city"] and not cur["region"]:
        er = evidence_region(cur["city"], venue, row.get("address_text"), region)
        if er:
            patch["region"] = cur["region"] = er
            reasons.append("homonym_evidence_region")
            if not cur["country"]:
                patch["country"] = cur["country"] = UK
    trust = trust_for_venue(venue)
    if trust:
        d = _get()
        town_region = None
        if cur["city"]:
            ent = d.uk_idx.get(_key(cur["city"]))
            town_region = ent[1] if ent else None
        agrees = (not cur["region"] or cur["region"] == trust["region"]) and (not town_region or town_region == trust["region"])
        if agrees:
            if not cur["city"] and trust.get("town"):
                patch["city"] = cur["city"] = trust["town"]
                reasons.append("trust_town")
            if not cur["region"]:
                patch["region"] = cur["region"] = trust["region"]
                reasons.append("trust_region")
            if not cur["country"] and trust.get("country"):
                patch["country"] = cur["country"] = trust["country"]
                reasons.append("trust_country")
        else:
            reasons.append("trust_conflict_ignored")
    return patch, reasons


# ---------------------------------------------------------------- VP2: the venue reader (ticket VP2, owner 2026-12-11)
# "Venue - full and clear": read the WHOLE venue - schema.org Event.location (Place.name + PostalAddress) first, otherwise the
# page's labelled venue line ("Venue:", "Location:", "Where:", "Held at", "Address:"), kept whole (never trimmed to the matched
# token) and cut only where the place text ends (a sentence, a date, a notice) - then split into venue name (building / place,
# never dropped), address and city. Pure: no network, no AI. Used by llm_agent (complete an extractor's fragment from the page)
# and data_contract (the event's "venue context" for the shortened-value comparison). Level 2 choices: data/README.md "VP2".
STRUCTURED_VENUE_MARK = "schema.org Event.location"


@dataclass
class VenueReading:
    venue_name: Optional[str]
    address: Optional[str]
    city: Optional[str]
    country: Optional[str]
    source: str                      # 'structured' | 'labelled'
    whole: str = ""                  # the whole venue text read (name, address, city, country)


_VR_STOP = {"the", "of", "and", "at", "in", "on", "a", "an", "de", "la", "le", "du", "des", "der", "di", "for", "by", "to", "&",
            "located", "situated", "based"}
# a segment that names the format, not a place ("Location: In person - Bristol", RCR #3290)
_VR_FORMAT_SEG = re.compile(r"^(?:in[- ]?person|face[- ]to[- ]face|on[- ]?site|onsite|hybrid|live|venue|location)$", re.I)
_ROAD_ABBR = _ROAD_WORDS | {"sq", "blvd", "bd", "rue", "via", "strasse", "str", "straat", "laan", "weg", "plein", "calle",
                            "avenida", "piazza", "platz", "quai", "chaussee", "parade", "promenade", "embankment", "dock",
                            "quay", "wharf", "highway", "hwy", "pkwy", "parkway", "dr", "pl", "ct", "cres"}
_VR_SEG = re.compile(r"\s*[,;|•·]\s*|\s+[-–—]\s+|\s+/\s+")
_VR_LABEL_MOD = r"(?:(?:event|course|conference|meeting|congress|primary|main|workshop|symposium)\s+)?"
_VR_INLINE = re.compile(r"^\W*" + _VR_LABEL_MOD + r"(?P<lab>venue|location|where|address)\s*(?:[:–—\t]|-(?=\s))\s*(?P<val>\S.*)$",
                        re.I)
_VR_LABEL_ONLY = re.compile(
    r"^\W*" + _VR_LABEL_MOD + r"(?P<lab>venue|location|where|venue\s+details|venue\s+(?:and|&)\s+(?:travel|location)|held\s+at|"
    r"address|(?:venue|location)\s+(?:of|for)\s+the\s+(?:event|course|conference|meeting|congress|day))\W*$", re.I)
_VR_HELD_AT = re.compile(r"\bheld\s+at\s+(?P<val>\S.*)$", re.I)
_VR_NOT_NOW = re.compile(r"\b(?:was|were|been|had|previously|formerly|last\s+year|past)\s+(?:\w+\s+){0,2}$", re.I)
# a heading above a labelled line that puts it in another section: past editions, hotels / travel (FR final review: ExCeL
# listed under past congresses / hotels must never count as this event's venue)
_VR_OTHER_SECTION = re.compile(
    r"^\W*(?:past|previous|earlier|former|archived?|other|upcoming|related|future)\s+(?:\w+\s+){0,2}"
    r"(?:congress(?:es)?|conferences?|meetings?|editions?|events?|courses?|venues?|years?)\b|"
    r"^\W*(?:hotels?|accommodation|where\s+to\s+stay|nearby\s+hotels?|partner\s+hotels?|official\s+hotels?|travel|"
    r"getting\s+there|parking|transport|contact(?:\s+us)?|our\s+office|head\s+office|registered\s+office)\b", re.I)
# FX1 H2 (Level 2 word list): a heading right above a labelled line that puts it in a SOCIAL / SIDE section - the dinner,
# reception, drinks, gala, social programme, a satellite, a pre- / post-congress or qualified workshop - whose venue is not
# the event's venue ("Conference dinner" / "Venue: The Ivy"). A bare "Workshop(s)" heading is NOT on the list: a workshop is
# itself an event type and its own page heads its venue line with it. Only a heading within the 3 non-empty lines above
# counts, and never past another labelled venue line (that heading belongs to the earlier line).
_VR_SOCIAL_SECTION = re.compile(
    r"^\W*(?:(?:the|our|annual|official|conference|congress|course|meeting|faculty|gala|formal|informal|networking|welcome|"
    r"evening|drinks|social|speakers?'?|delegates?'?|president'?s'?|black[- ]tie)\s+)*"
    r"(?:dinners?|receptions?|drinks|socials?(?:\s+(?:events?|programme|program|evenings?|activities))?|gala(?:\s+dinner)?|"
    r"satellites?(?:\s+(?:symposi(?:um|a)|meetings?|events?|sessions?|courses?|workshops?))?|"
    r"(?:pre|post)[- ]?(?:congress|conference|course|meeting|symposium)(?:\s+(?:workshops?|courses?|sessions?|events?|"
    r"meetings?|programme|activities))?|"
    r"(?:satellite|optional|parallel|breakout|additional|hands[- ]on|practical)\s+workshops?|"
    r"workshops?\s+(?:and|&)\s+(?:dinner|social))\b[^.!?]{0,40}$", re.I)
# the subject of a "held at" clause that is a dinner / reception / social event, not the event itself
_VR_SOCIAL_SUBJECT = re.compile(
    r"\b(?:dinners?|receptions?|drinks|gala|socials?|social\s+(?:event|programme|evening)|banquet|party|ceilidh|"
    r"networking\s+(?:event|evening)|satellite|(?:pre|post)[- ]?(?:congress|conference|course|meeting)|lunch(?:eon)?|"
    r"awards?\s+(?:ceremony|evening|night))\b", re.I)
_VR_CHANGE = re.compile(r"\b(?:chang(?:e|ed|es|ing)|mov(?:e|ed|es|ing)|previously|last\s+year|formerly|instead\s+of|no\s+longer|"
                        r"new\s+venue|relocat(?:e|ed|es|ing|ion))\b", re.I)
_VR_VERBS = {"is", "are", "was", "were", "will", "be", "been", "being", "has", "have", "had", "brings", "bring", "supports",
             "support", "drive", "drives", "takes", "take", "offers", "offer", "provides", "provide", "aims", "includes",
             "include", "welcomes", "welcome", "join", "joins", "meets", "meet", "learn", "exchange", "explore", "discover",
             "see", "visit", "please", "register", "book", "click", "find", "can", "may", "should", "must", "would", "could",
             "gives", "give", "features", "feature", "returns", "return", "hosts", "host", "invites", "invite"}
_VR_DATE_TAIL = re.compile(
    r"\s+(?:on|from|between|until|during)\s+(?=\d|(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\b|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b).*$", re.I)
# a placeholder segment (narrower than _PLACEHOLDER: "Contact Theatre" / "See Hall" are names, FR re-review N3)
_VR_PLACEHOLDER = re.compile(r"^(?:n/?a|none|unknown|(?:various|multiple|several|different)(?:\s+(?:locations|venues|sites|"
                             r"dates|hospitals|centres|centers))?|\W+)$", re.I)
# OA dry run 2026-12-12 (EUSEM #2793 "Dates - From 17 to 19 June 2027" under a "VENUE DETAILS" heading; BSGE "Price £406.98"
# and "contact number: +386 ..." after the address): another field's label / a price / a phone number is never part of a place.
_VR_FIELD_WORDS = (r"dates?|times?|when|duration|cost|costs|price|prices|fees?|registration|booking|tickets?|contact(?:\s+(?:number|details|us))?"
                   r"|phone|telephone|tel|mobile|e-?mail|faculty|speakers?|organi[sz]ers?|cpd|programme|program|agenda|parking")
_VR_NOT_PLACE_FIELD = re.compile(r"^\W*(?:(?:" + _VR_FIELD_WORDS + r")\b\s*(?:[:\-–—£€$\d]|number\b|$)|[£€$]\s?\d|\+\d[\d\s]{6,})"
                                 r"|[£€$]\s?\d", re.I)
_VR_FIELD_LINE = re.compile(r"^\W*(?:" + _VR_FIELD_WORDS + r")\s*(?:[:–—\t]|-(?=\s)|$)", re.I)
_VR_SENT_END = re.compile(r"[.!?](?=\s+[A-Z0-9])")
_VR_ABBR_END = re.compile(r"(?:^|\s)(?:[A-Z][a-z]{0,2}|[A-Z])$")


def place_words(v) -> set:
    """The comparison words of a place text: folded (case / accents / punctuation ignored, Saint = St), articles and
    prepositions left out."""
    return {t for t in _key(v or "").split() if t not in _VR_STOP}


def _city_keys(d: _Data) -> set:
    return set(d.uk_idx) | set(d.world_idx) | set(d.alts)


def _seg_kind(seg: str, d: _Data) -> str:
    """country | region | postcode | city | city_pc ("London NW1 4LE", "1000 Brussels") | street | name."""
    s = (seg or "").strip(" .")
    k = _key(s)
    if not k:
        return "empty"
    if k in d.country_idx:
        return "country"
    if _FULL_PC.fullmatch(s) or (re.fullmatch(r"[A-Z]{1,2}\d{1,2}[A-Z]?", s) and _pc_region(s, d) is not None) or \
            re.fullmatch(r"(?:[A-Z]{2}\s+)?\d{4,5}(?:-\d{4})?", s):
        return "postcode"
    if k in d.uk_idx or k in d.world_idx or k in d.alts:
        return "city"
    if (k in d.counties or k in d.uk_region_alias or k in d.state_name or k in d.au_name or k in d.ca_name
            or k in d.areas or (re.fullmatch(r"[A-Z]{2}", s) and (s in d.state_abbr or s in _CA_CODES))):
        return "region"
    toks = k.split()
    if any(t in _VENUE_WORDS for t in toks):
        return "name"
    rest = _key(_FULL_PC.sub(" ", s))
    if rest != k and rest in _city_keys(d):
        return "city_pc"
    m = re.match(r"^\d{4,5}\s+(.+)$", s) or re.match(r"^(.+?)\s+\d{4,5}$", s)
    if m and _key(m.group(1)) in _city_keys(d):
        return "city_pc"
    if re.search(r"\d", s) or any(t in _ROAD_ABBR for t in toks):
        return "street"
    return "name"


def _city_of_seg(seg: str, kind: str, d: _Data) -> Optional[str]:
    if kind == "city":
        return _clean(seg)
    if kind == "city_pc":
        rest = _clean(re.sub(r"^\d{4,5}\s+|\s+\d{4,5}$", "", _FULL_PC.sub(" ", seg)))
        return rest
    return None


def _merge_split_lines(lines: list, d: _Data) -> list:
    """A county / city split over two lines ("Greater" / "Manchester", BSSH #4028) is one segment."""
    out: list = []
    i = 0
    while i < len(lines):
        a = lines[i]
        if i + 1 < len(lines) and len(a.split()) == 1:
            k = _key(a + " " + lines[i + 1])
            if k in d.counties or k in d.uk_region_alias or k in d.uk_idx or k in d.world_idx or k in d.state_name:
                out.append(a + " " + lines[i + 1])
                i += 2
                continue
        out.append(a)
        i += 1
    return out


def _sentence_seg(seg: str) -> bool:
    words = re.findall(r"[A-Za-z][\w'’-]*", seg)
    low = {w.lower() for w in words}
    return len(words) > 12 or (len(words) >= 3 and bool(low & _VR_VERBS))


def _first_sentence(v: str) -> str:
    for m in _VR_SENT_END.finditer(v):
        if _VR_ABBR_END.search(v[max(0, m.start() - 4):m.start()]):
            continue                      # St. / Sq. / Dr. / Rd. close an abbreviation, not a sentence
        return v[:m.start()]
    return v


def cut_place_value(raw) -> Optional[str]:
    """The place text of a labelled value, whole: up to the end of its sentence, and segment by segment (commas) until one
    is no place - a sentence ("ACNAP 2027 brings together ..."), a date, a notice or an online marker. A lower-case
    leading article goes ("held at the European Heart House" -> "European Heart House ..."); a trailing date phrase
    ("... on 12 May 2027") goes."""
    v = _clean(raw)
    if not v:
        return None
    v = _first_sentence(v)
    kept = []
    for seg in re.split(r"\s*[,;|]\s*", v):
        seg = seg.strip()
        if not seg:
            continue
        seg = _VR_DATE_TAIL.sub("", seg).strip()
        m = _FULL_PC.search(seg)
        if m and re.match(r"\s+[A-Za-z]", seg[m.end():]):
            seg = seg[:m.end()]                         # "Merseyside L8 8BN Free parking available": the address ends there
            kept.append(seg)
            break
        if not seg or _sentence_seg(seg) or is_date_only(seg) or is_notice_only(seg) or _is_marker(seg) \
                or _VR_PLACEHOLDER.match(seg) or _VR_NOT_PLACE_FIELD.match(seg):
            break
        kept.append(seg)
    out = ", ".join(kept)
    out = re.sub(r"^(?:the|a|an)\s+", "", out)          # lower-case article only ("The Lowry" keeps its "The")
    out = _clean(out)
    return out if out and len(re.findall(r"[A-Za-z]", out)) >= 3 else None


def split_venue(value, kind: str = "venue") -> "VenueReading":
    """Split a whole venue text into venue name (the leading name segments - a building / place, never dropped), address
    (the street / postcode / county segments after it) and city / country. "European Heart House in Sophia Antipolis,
    France" -> European Heart House | - | Sophia Antipolis | France; "Clayton Hotel Manchester City Centre, 55 Portland St,
    Greater Manchester, M1 3HP" -> Clayton Hotel Manchester City Centre | 55 Portland St, Greater Manchester, M1 3HP.
    kind='address': the whole value is an address line (no name)."""
    d = _get()
    v = _clean(value) or ""
    # "Josephinum in Vienna (Austria)": a bracketed place is a segment of its own
    v = re.sub(r"\s*\(([^()]{2,40})\)", lambda m: (", " + m.group(1)) if _seg_kind(m.group(1), d) in (
        "country", "region", "city", "city_pc") else m.group(0), v)
    segs = [s.strip() for s in _VR_SEG.split(v) if s and s.strip() and not _VR_FORMAT_SEG.match(s.strip())]
    out = []
    for s in segs:
        m = re.match(r"^(.*\S)\s+in\s+(.+)$", s)
        head = re.sub(r"\s+(?:located|situated|based)$", "", m.group(1)) if m else ""
        if m and _seg_kind(m.group(2), d) in ("city", "region", "country", "city_pc") and _seg_kind(head, d) == "name":
            out += [head, m.group(2)]
        else:
            out.append(s)
    segs = _merge_split_lines(out, d)
    kinds = [_seg_kind(s, d) for s in segs]
    i = 0
    if kind != "address":
        while i < len(segs) and kinds[i] == "name":
            i += 1
    name = ", ".join(segs[:i]) or None
    city = country = None
    for j in range(i, len(segs)):
        if kinds[j] == "country":
            country = d.country_idx[_key(segs[j])]
        elif kinds[j] in ("city", "city_pc"):
            city = _city_of_seg(segs[j], kinds[j], d) or city
    tail = [j for j in range(i, len(segs)) if kinds[j] != "country"]
    if tail and kinds[tail[-1]] == "city":
        tail = tail[:-1]                     # a trailing bare city is the city column, not the address
    # an address has a street / postcode part; a bare "Las Vegas, NV" tail is the city + region, not an address
    address = ", ".join(segs[j] for j in tail) if any(kinds[j] in ("street", "postcode", "city_pc") for j in tail) else None
    whole = ", ".join(segs)
    return VenueReading(name, address, city, country, "labelled", whole)


def _place_ish(line: str, d: _Data) -> bool:
    """An address-block line: a street / postcode / county / city / country segment."""
    segs = [s for s in _VR_SEG.split(line) if s and s.strip()]
    if not segs or _sentence_seg(line) or len(segs) > 6:
        return False
    kinds = [_seg_kind(s, d) for s in segs]
    # every segment a place part, or a street / postcode line with a locality we do not know ("Phoenix Way, Urmston, ...")
    return all(k in ("street", "postcode", "city", "city_pc", "region", "country") for k in kinds) or \
        any(k in ("street", "postcode", "city_pc") for k in kinds)


def _kind_of(lab: str) -> str:
    return "address" if lab.lower() == "address" else "venue"


def _other_section(lines: list, i: int) -> bool:
    seen, social = 0, True
    cm = _VR_INLINE.match(lines[i].strip()) if 0 <= i < len(lines) else None
    cur_kind = _kind_of(cm.group("lab")) if cm else "venue"
    for j in range(i - 1, max(-1, i - 11), -1):
        ln = lines[j].strip()
        if not ln:
            continue
        seen += 1
        if _VR_OTHER_SECTION.match(ln):
            return True
        if social and seen <= 3 and _VR_SOCIAL_SECTION.match(ln):
            return True                      # FX1 H2: a dinner / reception / satellite / pre-congress heading right above
        im = _VR_INLINE.match(ln)
        if im and _kind_of(im.group("lab")) == cur_kind:
            social = False                   # a social heading further up belongs to that earlier venue line (an "Address:"
                                             # line under the dinner's "Venue:" line stays in the dinner's block)
        if _VR_LABEL_ONLY.match(ln) and j != i - 1:
            return False                     # a venue heading of its own above: this section
    return False


def venue_values(text) -> list:
    """[(kind, whole value)] of every labelled venue / address text of `text` (the event page's main content, excluded
    lines already blanked - evidence.venue_text): "Venue: ..." / "Location - ..." / "Where: ..." lines (rest of the line),
    the line(s) under a label-only line ("Venue" / "Location of the event" / "Address": the name line plus the address-block
    lines under it), and a "held at ..." clause that is not about the past ("was held at" never counts). Values are cut by
    cut_place_value; online markers, notices, dates and placeholders are no venue. kind: 'venue' | 'address'. Lines under a
    past-edition / hotel / travel / contact heading are left out."""
    d = _get()
    lines = [ln.strip() for ln in str(text or "").split("\n")]
    out: list = []

    def add(kind, raw, named=False):
        v = cut_place_value(raw)
        if named and v and not re.match(r"[A-Z0-9\u00c0-\u00de]", v):
            return                           # "held at the hospital" / "held at various sites": no named place
        if v and not _VR_CHANGE.search(raw or "") and not is_notice_value(v) and not _has_marker_seg(v):
            out.append((kind, v))

    for i, ln in enumerate(lines):
        if not ln or _other_section(lines, i):
            continue
        m = _VR_INLINE.match(ln)
        if m:
            add("address" if m.group("lab").lower() == "address" else "venue", m.group("val"))
            continue
        m = _VR_LABEL_ONLY.match(ln)
        if m:
            kind = "address" if m.group("lab").lower() == "address" else "venue"
            block = lines[i + 1:i + 8]
            fi = next((j for j, x in enumerate(block) if x), None)
            first = block[fi] if fi is not None else ""
            if not first or _VR_LABEL_ONLY.match(first) or _VR_INLINE.match(first) or _sentence_seg(first) \
                    or _VR_FIELD_LINE.match(first):
                continue                     # OA: "VENUE DETAILS" / "Dates - From 17 to 19 June 2027": the labelled venue line below
                                             # is read on its own
            rest = []
            for j in range(fi + 1, len(block)):
                x = block[j]
                if not x or _VR_FIELD_LINE.match(x) or _VR_INLINE.match(x) or _VR_NOT_PLACE_FIELD.match(x):
                    break
                if _place_ish(x, d):
                    rest.append(x)
                    continue
                # one word that only makes a place with the next line ("Greater" / "Manchester", BSSH #4028)
                nxt = block[j + 1] if j + 1 < len(block) else ""
                if len(x.split()) == 1 and nxt and len(_merge_split_lines([x, nxt], d)) == 1:
                    rest.append(x)
                    continue
                break
            rest = _merge_split_lines(rest, d)
            name_ok = (kind == "address" or bool(rest) or _seg_kind(first, d) != "name"
                       or bool({_key(t) for t in first.split()} & _VENUE_WORDS)
                       or any(_seg_kind(s, d) in ("city", "city_pc") for s in first.split(",")))
            if not name_ok:
                # a heading followed by a line that is neither a venue nor an address ("Course Venue" / "Terms & Conditions")
                toks = first.split()
                name_ok = any(_key(" ".join(toks[j:j + n])) in _city_keys(d)
                              for n in (3, 2, 1) for j in range(len(toks) - n + 1))
            if name_ok:
                add(kind, ", ".join([first] + rest))
            continue
        for hm in _VR_HELD_AT.finditer(ln):
            if _VR_NOT_NOW.search(ln[:hm.start()]):
                continue                     # "was held at", "previously held at": another edition
            subj = re.split(r"[.!?](?:\s|$)", ln[:hm.start()])[-1]
            if _VR_SOCIAL_SUBJECT.search(subj):
                continue                     # FX1 H2: "The gala dinner will be held at ...": not the event's venue
            add("venue", hm.group("val"), named=True)
            break
    seen, uniq = set(), []
    for k, v in out:
        if (k, _key(v)) not in seen:
            seen.add((k, _key(v)))
            uniq.append((k, v))
    return uniq


def _ld_objects(html: str) -> list:
    out = []
    for m in re.finditer(r"(?is)<script[^>]*type\s*=\s*[\"']?application/ld\+json[\"']?[^>]*>(.*?)</script>", html or ""):
        try:
            out.append(json.loads(m.group(1).strip(), strict=False))
        except Exception:  # noqa: BLE001 - a broken block is skipped
            continue
    return out


def _types(o: dict) -> list:
    t = o.get("@type")
    return [str(x) for x in (t if isinstance(t, list) else [t]) if x]


_LABEL_ONLY = frozenset({"venue", "location", "address", "place", "venue name", "where"})


def _label_key(s: str) -> str:
    """Like _key but keeps a leading "The": "The Place" is a name (a hotel), "Place" is a label."""
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def _txt(v) -> Optional[str]:
    if isinstance(v, dict):
        if isinstance(v.get("value"), str) and str(v.get("type") or "").endswith("text"):
            # A CMS element dumped into the JSON-LD (ESMO/Kontent: {"name": "Venue", "type": "rich_text",
            # "value": "<p>Palazzo dei Congressi Lugano</p>"}): its "name" is the field's label, the value is the text.
            v = html_lib.unescape(re.sub(r"<[^>]+>", " ", v["value"]))
        else:
            v = v.get("name") or v.get("@value")
    if isinstance(v, str) and _label_key(v) in _LABEL_ONLY:
        return None                          # a field label is never a value
    if isinstance(v, list):
        v = next((x for x in v if isinstance(x, str) and x.strip()), None)
    return _clean(v) if isinstance(v, str) else None


def structured_places(html) -> list:
    """Every physical schema.org Event.location of the page's JSON-LD: [{name, street, locality, region, postcode, country}]
    (VirtualLocation / URL locations are not places)."""
    places: list = []

    def walk(o):
        if isinstance(o, list):
            for x in o:
                walk(x)
            return
        if not isinstance(o, dict):
            return
        if any(t.endswith("Event") for t in _types(o)):
            locs = o.get("location")
            for loc in (locs if isinstance(locs, list) else [locs]):
                if not isinstance(loc, dict) or any("Virtual" in t for t in _types(loc)):
                    continue
                addr = loc.get("address")
                p = {"name": _txt(loc.get("name")), "street": None, "locality": None, "region": None, "postcode": None,
                     "country": None}
                if isinstance(addr, dict):
                    p.update(street=_txt(addr.get("streetAddress")), locality=_txt(addr.get("addressLocality")),
                             region=_txt(addr.get("addressRegion")), postcode=_txt(addr.get("postalCode")),
                             country=_txt(addr.get("addressCountry")))
                elif isinstance(addr, str):
                    p["street"] = _clean(addr)
                if any(p.values()):
                    places.append(p)
        for k, v in o.items():
            if k != "location":
                walk(v)

    for obj in _ld_objects(html):
        walk(obj)
    uniq, seen = [], set()
    for p in places:
        key = tuple(_key(p.get(k) or "") for k in ("name", "street", "locality"))
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    return uniq


def structured_text(place: dict) -> str:
    """The structured venue context as a text (data_contract reads it back): first line STRUCTURED_VENUE_MARK."""
    lines = [STRUCTURED_VENUE_MARK]
    for lab, k in (("Venue", "name"), ("Address", "street"), ("Postcode", "postcode"), ("City", "locality"),
                   ("Region", "region"), ("Country", "country")):
        if place.get(k):
            lines.append(f"{lab}: {place[k]}")
    return "\n".join(lines)


def structured_whole(text) -> Optional[str]:
    """The whole place of a structured_text (None for any other text)."""
    lines = str(text or "").split("\n")
    if not lines or lines[0].strip() != STRUCTURED_VENUE_MARK:
        return None
    vals = [ln.split(":", 1)[1].strip() for ln in lines[1:] if ":" in ln]
    return ", ".join(v for v in vals if v) or None


def _structured_reading(p: dict) -> VenueReading:
    d = _get()
    name = p.get("name")
    city = p.get("locality")
    country = p.get("country")
    if country and _key(country) in d.country_idx:
        country = d.country_idx[_key(country)]
    if name and is_city_as_venue(name, city=city, region=p.get("region"), country=country):
        name = None                          # Place.name that is only the town (ESC ACNAP 2027: "Sophia Antipolis")
    address = ", ".join(x for x in (p.get("street"), p.get("postcode")) if x) or None
    whole = ", ".join(x for x in (p.get("name"), p.get("street"), p.get("postcode"), city, p.get("region"), p.get("country"))
                      if x)
    return VenueReading(name, address, city, country, "structured", whole)


def _agrees(a, b) -> bool:
    if not a or not b:
        return True
    wa, wb = place_words(a), place_words(b)
    return wa <= wb or wb <= wa


def _distinct(vals: list) -> list:
    """Values with the ones contained in another dropped (the longer, fuller one stays)."""
    out = []
    for v in sorted(vals, key=lambda x: -len(place_words(x))):
        if not any(place_words(v) <= place_words(o) for o in out):
            out.append(v)
    return out


def read_venue(html=None, text=None) -> Optional[VenueReading]:
    """The event's venue, read whole: the ONE schema.org Event.location of the page first (a Place.name that is only the town
    is no venue name: the labelled line supplies it when its town agrees), otherwise the ONE labelled venue value of `text`
    (+ the ONE "Address:" value). Several different places = no reading (fail closed). `text` defaults to the main content of
    `html` (evidence.venue_text)."""
    if text is None and html:
        try:
            import evidence
            text = evidence.venue_text_from_html(html)
        except Exception:  # noqa: BLE001
            text = ""
    vals = venue_values(text or "")
    venues = _distinct([v for k, v in vals if k == "venue"])
    addrs = _distinct([v for k, v in vals if k == "address"])
    lab: Optional[VenueReading] = None
    if len(venues) == 1:
        lab = split_venue(venues[0])
        if len(addrs) == 1:
            a = split_venue(addrs[0], "address")
            if not lab.address:
                lab.address = a.address
            lab.city = lab.city or a.city
            lab.country = lab.country or a.country
            lab.whole = ", ".join(x for x in (lab.whole, addrs[0]) if x)
    elif not venues and len(addrs) == 1:
        a = split_venue(addrs[0], "address")
        lab = VenueReading(None, a.address, a.city, a.country, "labelled", addrs[0])
    places = structured_places(html) if html else []
    if len(places) == 1:
        st = _structured_reading(places[0])
        if lab is not None and _agrees(st.city, lab.city):
            if not st.venue_name and lab.venue_name:
                st.venue_name = lab.venue_name
            if not st.address and lab.address:
                st.address = lab.address
            st.whole = ", ".join(x for x in (st.whole, lab.whole) if x)
        if st.venue_name or st.address or st.city:
            return st
    return lab if lab is not None and (lab.venue_name or lab.address) else None


def venue_context_items(text=None, html=None) -> list:
    """[(kind, whole venue text)] of the event's venue context: each structured Event.location of `html` ('venue') and each
    labelled venue / address value of `text` (venue_values: 'venue' | 'address'). The comparison (data_contract) asks whether a
    stored venue is still in it; only a 'venue' item can show that the event moved (an address line alone names no venue)."""
    out = []
    for p in (structured_places(html) if html else []):
        out.append(("venue", ", ".join(x for x in (p.get("name"), p.get("street"), p.get("postcode"), p.get("locality"),
                                                   p.get("region"), p.get("country")) if x)))
    out += list(venue_values(text or ""))
    return [(k, v) for k, v in out if v]


def venue_context(text=None, html=None) -> list:
    """The whole texts of venue_context_items."""
    return [v for _k, v in venue_context_items(text, html)]


def is_address_only(v) -> bool:
    """A street address with no name ("Sq. de Meeûs 18", "55 Portland St"): a house number or a road word, no venue word."""
    s = _clean(v)
    if not s:
        return False
    d = _get()
    kinds = [_seg_kind(x, d) for x in _VR_SEG.split(s) if x and x.strip()]
    return bool(kinds) and "street" in kinds and "name" not in kinds


def is_city_as_venue(venue, city=None, region=None, country=None) -> bool:
    """VP2 item 4: a venue_name that is only a city / region / country (ACEP #2562 "Irving, Texas" with city Irving; ESC
    "Sophia Antipolis"). Every segment is a place - a gazetteer city that IS the row's city (or a short form of it), a region /
    county / state, a country, a postcode, or a value equal to the row's own city / region / country - and none holds a venue
    or road word. A city that differs from the row's city is not this rule (fail closed: "Harrogate" beside city Leeds stays)."""
    v = _clean(venue)
    if not v:
        return False
    d = _get()
    row = {_key(x) for x in (city, region, country) if _clean(x)}
    ck = _key(city) if _clean(city) else ""
    segs = [s for s in _VR_SEG.split(v) if s and s.strip()]
    if not segs:
        return False
    for s in segs:
        k = _key(s)
        if not k:
            continue
        toks = k.split()
        if any(t in _VENUE_WORDS or t in _ROAD_ABBR for t in toks) or k in d.known_venues:
            return False
        kind = _seg_kind(s, d)
        if kind in ("country", "region", "postcode"):
            continue
        if kind in ("city", "city_pc"):
            c = _key(_city_of_seg(s, kind, d) or "")
            if ck and c != ck and not ck.startswith(c + " ") and not (c in d.uk_idx and ck in d.uk_idx
                                                                   and d.uk_idx[c][0] == d.uk_idx[ck][0]):
                return False
            continue
        if k in row:
            continue
        return False
    return True


def short_form_readings(short) -> list:
    """The full official names a UK short form stands for (uk_places.json short_forms: Newcastle -> upon Tyne / under-Lyme)."""
    k = _key(short or "")
    if not k:
        return []
    data = _gap_short_forms()
    return list(data.get(k, []))


_SHORT_FORMS: dict = {}


def _gap_short_forms() -> dict:
    if not _SHORT_FORMS:
        raw = _load("uk_places.json").get("short_forms", {})
        _SHORT_FORMS.update({_key(k): v for k, v in raw.items() if not k.startswith("_")})
        _SHORT_FORMS.setdefault("\x00", [])
    return _SHORT_FORMS


def city_reading_consistent(short, full, texts) -> bool:
    """VP2 items 2+3: tonight's `short` city ("Newcastle") still means the stored `full` one ("Newcastle upon Tyne") - `full`
    is one of the short form's readings and the event's venue texts give no evidence of another reading (Newcastle: the
    upon-Tyne / under-Lyme / Australia / County Down evidence of _newcastle_kinds; any other short form: the texts' own
    country / UK region must agree with the full name's)."""
    if not short or not full or _key(full) not in {_key(x) for x in short_form_readings(short)}:
        return False
    d = _get()
    texts = [t for t in (texts or []) if t]
    if _key(short) == "newcastle":
        want = {"newcastle upon tyne": "NE", "newcastle under lyme": "WM"}.get(_key(full))
        kinds = _newcastle_kinds(texts, None, None, d)
        return bool(want) and kinds <= {want}
    if not texts:
        return True
    ent = d.uk_idx.get(_key(full))
    for t in texts:
        res = normalise(None, None, None, t, None, None)
        if res.country and res.country != UK:
            return False
        if res.region and ent and res.region != ent[1]:
            return False
    return True


def merge_venue(ext_venue, ext_city, reading: Optional[VenueReading]) -> dict:
    """VP2 item 1 (llm_agent, every source with a page read): complete the extractor's venue from the page's whole venue.
    The page reading's name (+ address, + city) replaces the extractor's value only when that value is empty, only a town
    (is_city_as_venue), or a fragment of the reading (every word of it is in the reading's whole text: "Clayton Hotel
    Manchester City Centre, 55 Portland St, Greater" -> the hotel + its address; "Sq. de Meeûs 18" -> European Society of
    Pathology Headquarters + Sq. de Meeûs 18, 1000 Brussels). A different value of the extractor's own stays (the address is
    added only when the names agree). The city is filled, or replaced by the reading's fuller form of it ("Newcastle" ->
    "Newcastle upon Tyne"). Returns the columns to set (possibly empty)."""
    out: dict = {}
    if reading is None:
        return out
    rn = _clean(reading.venue_name)
    ev = _clean(ext_venue)
    take = False
    same = bool(ev and rn and _key(ev) == _key(rn))
    if rn and not same:
        if not ev or is_city_as_venue(ev, city=ext_city or reading.city, country=reading.country):
            # filling an empty / town-only venue needs the page's structured location, or a labelled venue in the town the
            # extractor read (a labelled line elsewhere on the page may be a dinner / satellite venue: RCPsych #1436)
            take = reading.source == "structured" or bool(
                ext_city and (place_words(ext_city) <= place_words(reading.whole)
                              or (reading.city and _agrees(reading.city, ext_city))))
        elif place_words(ev) and place_words(ev) <= place_words(reading.whole):
            take = True
    if take:
        out["venue_name"] = rn
    if (take or same) and reading.address:
        out["venue_address"] = reading.address
    rc = _clean(reading.city)
    if rc and (take or same):
        ec = _clean(ext_city)
        if not ec:
            out["city"] = rc
        elif place_words(ec) < place_words(rc) and (_key(rc) in {_key(x) for x in short_form_readings(ec)}
                                                   or _key(rc).startswith(_key(ec) + " ")):
            out["city"] = rc
    return out
