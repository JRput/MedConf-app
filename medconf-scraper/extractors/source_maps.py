"""The map of every masterlist v2 source: where each key detail sits on the organiser's site. Written while the site is
explored, BEFORE its reader; the reader then goes to these places. A detail the organiser does not publish says "none: " and
why, so that nothing is left out without somebody having looked. test_society_readers.py fails when a registered source has no
map or a gap in it. Keep it true: when the self-check (self_check.py) finds a detail somewhere else, correct the map and the
reader together.

  events        the list the events come from
  outside_list  where the site keeps events that are not on that list
  dates, venue, prices, abstracts, cpd
  full          where the site says an event is fully booked
"""
KEYS = ("events", "outside_list", "dates", "venue", "prices", "abstracts", "full", "cpd")

_CALENDAR = "event text in the calendar feed"

MAPS = {
    173: dict(events="/events cards", outside_list="none: conferences and courses are all on /events", dates="event card and page", venue="event page",
              prices="event page, fee tables", abstracts="event page and its abstracts page", full="event page", cpd="event page"),
    174: dict(events="courses table", outside_list="annual meeting has a page of its own", dates="courses table; annual meeting page",
              venue="courses table; annual meeting page", prices="course page; annual meeting page", abstracts="annual meeting page", full="course page",
              cpd="course page"),
    175: dict(events="calendar feed (Events Calendar API), all pages", outside_list="none: UK Kidney Week and the courses are in the feed",
              dates="calendar feed", venue="calendar feed venue record", prices="fees heading in the event text; the feed's cost field when it has a value",
              abstracts="event text (courses take posters too); UK Kidney Week's own site", full="the booking page (app.oxfordabstracts.com), then the event text",
              cpd="event text"),
    176: dict(events="calendar feed (Events Calendar API), exams left out", outside_list="conferences and congress: pages of their own in the home page's menu, the next congress linked from the page of all years",
              dates="calendar feed; the 'Join us' or 'Mark your calendars' line of a conference page", venue="calendar feed; that line; the Association of Anaesthetists' booking page for SAFE",
              prices="event text; that booking page for SAFE; none on conference pages: only behind the booking button",
              abstracts="event page and conference page", full="event text", cpd="event text"),
    177: dict(events="year calendar, this year and next", outside_list="none: other societies' congresses on the calendar are left out",
              dates="year calendar", venue="event page, 'held at'", prices="event page, ticket lines (open in late January)", abstracts="event page",
              full="event page", cpd="event page"),
    178: dict(events="meetings table, one-star rows", outside_list="congress site epns-congress.com; next course on /educational-events/",
              dates="meetings table", venue="course page 'Location:'; congress home page", prices="congress registration page; none for courses: not published yet",
              abstracts="congress site", full="course page", cpd="congress and course pages"),
    179: dict(events="/efic<year>/", outside_list="UK and Irish meetings on the month calendar, 13 months", dates="congress registration page; calendar entry",
              venue="congress registration page; calendar entry", prices="congress registration page, fee table; none for calendar entries: link to the organiser",
              abstracts="congress abstracts page", full="congress registration page", cpd="congress pages"),
    180: dict(events="/events cards", outside_list="annual meeting has its own pages (/annual-meeting); later years on /annual-meeting-educational-events", dates="printed day on the card",
              venue="event page fact table and 'Meeting venue'; /annual-meeting/about", prices="fee lines on the event page; /annual-meeting/register table",
              abstracts="annual meeting abstracts page", full="event page", cpd="event page"),
    181: dict(events="annual meeting links on the home page", outside_list="none: one meeting a year", dates="meeting's registration page",
              venue="home page line", prices="registration page, full registration table", abstracts="abstracts page, Important Dates table",
              full="registration page", cpd="meeting pages"),
    182: dict(events="the meeting site's home page", outside_list="none: one meeting a year; pre-conference sessions are add-ons", dates="home page sentence",
              venue="home page sentence", prices="registration page table and its one-day line", abstracts="abstracts page", full="registration page",
              cpd="meeting pages"),
    183: dict(events="/Upcoming cards", outside_list="none: past meetings only", dates="card, checked against the event page", venue="Event Information block",
              prices="lines under Registration Fee on the event page", abstracts="event page", full="event page", cpd="event page"),
    184: dict(events="/annual-conference", outside_list="none: one conference a year", dates="conference page", venue="conference page and its footer address",
              prices="none: on letsreg.com behind a human check, linked instead", abstracts="conference page", full="conference page", cpd="conference page"),
    185: dict(events="society calendar, then the congress page", outside_list="education day: on the congress page, an event of its own",
              dates="congress page", venue="congress site, Congress information", prices="congress site, Registration (both events)",
              abstracts="congress site, abstracts page", full="congress site, Registration", cpd="congress site"),
    186: dict(events="Upcoming Events list", outside_list="none: past events only", dates="list entry", venue="none: the event page does not say where",
              prices="ticket table on the event page", abstracts="event page", full="ticket table on the event page", cpd="event page"),
    187: dict(events="Book an event, dated entries", outside_list="none: conferences are on the same list", dates="Key details, date box",
              venue="Key details, location box", prices="Key details, fees box; How to book page for the Winter Scientific Meeting; none for GasFest: own site bars AI readers",
              abstracts="event page and the meeting's abstracts page", full="event page", cpd="event page"),
    188: dict(events="society's Events page: its own congress, and UK courses named with their date", outside_list="none: webinars have a site of their own, 2027 dates not out",
              dates="congress home page; the course's heading", venue="congress site, Venue; the course's own site, /venues", prices="congress site, 'Registration' menu page; the course's own site, /register",
              abstracts="congress site, 'Registration' and 'Abstract guidelines'", full="congress site, 'Registration'", cpd="congress site, General information (applied for)"),
    189: dict(events="/events cards", outside_list="the symposium itself: in the page header, not on a card", dates="card; header for the symposium",
              venue="/practical-info for the symposium; the meeting's own page for the others",
              prices="none: drawn from an address robots.txt closes, or behind the booking form; linked", abstracts="the meeting's own page", full="card label REGISTRATION FULL",
              cpd="card text and home page (no number yet)"),
    190: dict(events="Forum home page", outside_list="Early Career Summit: selected applicants only, left out", dates="home page line", venue="/travel, Forum Venue",
              prices="/register, fee table", abstracts="/submit", full="/register", cpd="/ce-information (15.5 credits: not a whole number, not stored)"),
    191: dict(events="/events cards", outside_list="annual meeting pages of past years only", dates="card", venue="card: town only",
              prices="none: not published; the UK workshop books on a drug company's site, linked", abstracts="/abstract-submission", full="card", cpd="none: not published"),
    192: dict(events="home page cards", outside_list="online lectures: same page, 'Upcoming courses'", dates="card",
              venue="card and congress page", prices="congress page, 'Registration fee is'; none for courses: behind the log-in", abstracts="congress page, Abstract Submission",
              full="congress page", cpd="congress page (no number given)"),
    193: dict(events="/annual-meeting", outside_list="/events/future-meetings: the years after the next meeting", dates="meeting page", venue="meeting page", prices="/registration, table headed with the year",
              abstracts="/annual-meeting/abstract-submission", full="/registration", cpd="annual meeting CME page (last year's until spring)"),
    194: dict(events="events page rows labelled CFAS Events, plus UK and Irish rows", outside_list="webinars: members only, left out", dates="row", venue="event page, Event Location",
              prices="none: registration opens in May", abstracts="event page", full="event page", cpd="event page"),
    195: dict(events="Events page, dated entries", outside_list="'pipeline' list: months only, not read", dates="entry", venue="entry's Location (online)",
              prices="event page, 'Pricing is GST inclusive'", abstracts="none: webinars", full="event page", cpd="event page (no number given)"),
    196: dict(events="home page cards", outside_list="none: /events lists the same three", dates="card", venue="event page", prices="event page: fee cards, or the fee table with VAT added",
              abstracts="event page, Abstracts & Posters tab", full="event page", cpd="event page (applied for)"),
    197: dict(events="events calendar", outside_list="none: other bodies' congresses on it are left out", dates="calendar entry", venue="calendar entry and its text; 'Conference venue' on the meeting's own site",
              prices="none: behind the booking form of the meetings' own sites; linked", abstracts="the meeting's own site, linked from the event page", full="event page", cpd="event page"),
    198: dict(events="full calendar, /events/list/ (the home page shows only some)", outside_list="annual meeting: a site of its own; picture competition left out", dates="calendar row", venue="meeting site, /information",
              prices="meeting site, /registration, once 'fees will be published soon' is gone", abstracts="meeting site, /abstracts", full="meeting site, /registration",
              cpd="meeting site, /information (applied for)"),
    199: dict(events="conference home page", outside_list="Program Administrators Conference the day before: for office staff, left out", dates="home page line", venue="none: town only until May", prices="/registration, from May 2027",
              abstracts="/program/call-for-abstracts", full="/registration", cpd="/registration"),
}
