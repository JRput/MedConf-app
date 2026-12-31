# BAETS masterclass fixtures (31 Dec 2026)

Inputs for the BAETS (source 46) venue fix: events 2159 and 2164 are held in Birmingham according to RCSEd's booking
pages, but are stored as London / Edinburgh.

| file | fetched from |
|---|---|
| api_2159.json | https://www.baets.org.uk/wp-json/tribe/events/v1/events?per_page=50&start_date=2026-12-31, item id 7832 (BAETS Thyroid Masterclass 2027) |
| api_2164.json | same listing, item id 7834 (BAETS Parathyroid Masterclass 2027) |
| rcsed_2159.html | https://services.rcsed.ac.uk/events-courses/baets-thyroid-masterclass |
| rcsed_2164.html | https://services.rcsed.ac.uk/events-courses/baets-parathyroid-masterclass |

Both API records have `"venue": []`, `"organizer": []` and `"website": ""`. The RCSEd link is only inside the
`description` HTML (`href="https://services.rcsed.ac.uk/events-courses/..."`). The BAETS event page itself names no
place; its only "London" is BAETS's office address in the site footer.

The line on each RCSEd page that gives the place:

- rcsed_2159.html: "Where is this event held? View locations and dates Birmingham 1 Mar 2027 - Book online"
- rcsed_2164.html: "Where is this event held? View locations and dates Birmingham 2 Mar 2027 - Book online"

The event section gives only the town (Birmingham). The RCSEd footer lists the college's "Birmingham Regional Centre,
The Walker Building, 58 Oxford Street, Birmingham, UK B5 5NR", which is the likely venue but is not stated in the
event section itself.

Scrubbing: every e-mail address is replaced by user@example.com and every phone number by 0000, in all four files.
Pages are the static HTML (httpx); the place line is present without rendering.
