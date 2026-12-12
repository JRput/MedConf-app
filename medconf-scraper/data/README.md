# Location data (read by `location.py`)

All five JSON files are hand-curated by MedConf. Nothing here is a redistributed third-party dataset; place-to-region
and place-to-country assignment is geographic fact. Each file also carries a `_meta` block with the same notes.

| File | Content | Source / licence |
|---|---|---|
| `location_vocab.json` | The canonical vocabulary: 12 ONS-style UK regions, English short country names (+ aliases such as "USA", "The Netherlands", "Türkiye"), the 50 US states + DC with postal abbreviations. **Single source for Python and TypeScript**: `medconf-website/src/lib/taxonomy/regions.ts` reads it and `regions.test.ts` asserts equality. | Own work. Region names follow the ONS "Regions (December 2022)" names (Open Government Licence v3.0), with Wales/Scotland/Northern Ireland added as the three devolved nations. |
| `uk_places.json` | ~450 UK towns/cities that can host a medical meeting -> region, county -> region, aliases ("Newcastle" -> "Newcastle upon Tyne"), a handful of well-known venues -> place (Royal Society of Medicine -> London). Includes every UK city present in the data on 2026-12-04. | Hand-curated from public facts; cross-checked against ONS Open Geography Portal region membership (OGL v3). No dataset copied. |
| `uk_postcode_areas.json` | Postcode area letters -> region. Areas that straddle regions (EN, KT, DA, SY, JE, GY, IM) are omitted on purpose: they count as UK evidence but carry no region (fail closed). | Royal Mail postcode areas (names are public facts) mapped to ONS regions by the authors. |
| `world_cities.json` | ~370 non-UK cities -> country (+ US state where unambiguous), aliases/spellings, sub-national areas -> country ("Kerala" -> India), `alternates` (same-name cities used only when the row names the alternate country: Dublin/Ohio, Alexandria/Virginia). Includes every distinct city present in production on 2026-12-04 that is a real place. | Hand-curated from common geographic knowledge. |
| `nhs_trusts.json` | Curated NHS trust / hospital venue -> town, region (6 entries 2026-12-05: United Lincolnshire Hospitals, Wirral University Teaching Hospital, Medway, University Hospitals Sussex, Royal Sussex County Hospital, Barts Health). Read by `location.fill_session_gaps` only. | Hand-curated from the trusts' own public site lists (facts); own work, nothing redistributed. |

## Maintenance
* A new city that shows up in the dry-run report's "kept as free text, no country" list is added to the right file; the
  change is data only, no code.
* Names that exist in the UK **and** abroad: the UK reading is the default only for `uk_default_on_collision`
  (Birmingham, Cambridge, Durham). Perth and Richmond have no default: they get a country only from a hint on the row.
* **Homonyms (decided 2026-12-04, review FV-loc).** Real places in the UK *and* abroad with no clear default live in
  `world_cities.json` `alternates` only (Richmond, Washington, Portland: each has a United States and a United Kingdom
  entry, no state). Without a hint (region text, country mention, postcode, county in the same text) they stay
  country-less; "Washington, DC" is its own entry, "Washington, Tyne and Wear" resolves to the UK / North East.
  Names that are in both gazetteers stay in `cities` so the collision logic applies (ambiguous without a hint; the UK is
  the default only for `uk_default_on_collision`: Birmingham, Cambridge, Durham): Newark, Worcester, Perth. Boston moved to
  alternates-only on 2026-12-04 (review FV2-loc): a bare "Boston" writes nothing; it resolves to Massachusetts only with a hint
  (region Massachusetts, "MA 02115", the USA). Audit of the reverse direction (US/world names that are also UK towns):
  Boston moved; Rochester, Hillsborough, Hollywood, Glendale, Greenville, Danville stay (the US reading hosts the meetings,
  and any UK county / US state-ZIP in the venue now fails closed through the cross-check).
* **St. Petersburg (2026-12-04).** Russia / Florida homonym, so it left `world_cities.json` `cities` and is alternates-only
  (Russia, United States/Florida); aliases "St Petersburg" and "Saint Petersburg" point at it. A bare name keeps the city and derives nothing;
  Russia needs "Russia"/"RU" evidence, Florida needs "FL"/"Florida"/a 337xx ZIP.
* **Title-only online rule (2026-12-04).** A title marker (webinar, online, virtual, "via/on Zoom", "Zoom webinar", on-demand...) sets
  `event_format='online'` only when the stored format is unset and venue and city are empty; an explicit `in_person` is never overridden by the title.
* **Known venues** (`uk_places.json` `known_venues`) match a WHOLE venue name: a name followed by "of" / "and" is another
  institution ("Royal College of Physicians of Edinburgh / of Ireland / and Surgeons of Glasgow"), and a postcode in the
  same text is checked first (a known name is ignored when the postcode points at another region).
* **Conflicts.** The city, venue and address texts are always cross-checked. When they point at different UK regions, US
  states or countries no region is derived, the stored region is kept, `country` is set only when they agree, and the row is
  listed under "Location conflicts" in the dry-run report (`region_conflict_venue`, `country_conflict_venue`,
  `country_conflict_city_vs_region`). A venue that is a JSON/dict fragment is nulled (`venue_dict_string`).
* **Evidence inside venue/address text (FV2-loc, 2026-12-04).** The cross-check also reads a US state name or `XX 12345`
  state+ZIP token (United States), a Canadian province + postal code (`ON N6A`, Canada) and a UK county word inside a longer
  segment ("United Lincolnshire Hospitals" -> East Midlands). County words are read inside longer text only when they end in
  "shire" or are listed (Cumbria, Northumberland, Merseyside, Greater Manchester, West Midlands, the Yorkshires, Isle of
  Wight), never Berkshire / Hampshire / Cheshire, never after "New", and never Kent, Cleveland, Norfolk, Suffolk, Essex,
  Surrey, Cornwall ... (Kent State, Cleveland Clinic, Norfolk VA). Disagreeing evidence -> the conflict path above. A stored
  region "Georgia" is a canonical US state: with a city outside the US / Georgia it is a conflict, never junk.
* **Newcastle (review FV3-loc, 2026-12-04).** Bare "Newcastle" is a homonym (upon Tyne / under-Lyme / New South Wales / County
  Down) and has no alias any more; it sits in `world_cities.json` `alternates` (Australia, United Kingdom, no state). It is
  rewritten to "Newcastle upon Tyne" (region North East) ONLY when the row's venue/address text or stored region shows
  Tyneside evidence and no other kind: `NE<digit>` postcode, "upon/on Tyne", "Tyne and Wear", "Gateshead", stored region
  North East. Evidence for the other readings is: West Midlands = "under-Lyme", "Staffordshire", `ST<digit>` postcode, stored
  region West Midlands; Australia = state abbreviation + 4-digit postcode, the word "Australia", an Australian state name
  (never bare "Victoria"), stored Australian region; Northern Ireland = `BT<digit>` postcode, "County Down", "Northern
  Ireland", "Mourne". Two kinds at once = write nothing. Under-Lyme and Australia keep the city as stored; region and
  country come from the evidence (postcode / county / state). A stored region on a Newcastle row must agree with the venue
  postcode or the row is a conflict.
* **Australia / Canada (FV3-loc).** `au_states` and `ca_provinces` in `location_vocab.json` (mirrored in `regions.ts`) are
  canonical regions. Australian evidence: `NSW 2300`-style abbreviation + postcode (NSW VIC QLD WA SA TAS ACT NT), a state
  name in the text or stored region, "Australia". A bare country-name region ("Australia") moves to `country`, never to
  `region`.
* **Conflicts never rewrite the city.** When any conflict reason is set the stored city text is kept (no `city_cleaned`,
  `city_canonical`, `venue_from_city_field`).
* **Ambiguous city + one country in the venue/address** (Perth + `PH1`) resolves to that country's place.
* Never add a place to the gazetteer to "make a source look better": an unknown place stays unknown.

## FV4 decisions (2026-12-04, Level 2)
* **Online markers** (`location.py` `_MARKER_CORE` / `_MARKER_FILLER`): a venue or city counts as online only when a WHOLE
  comma/slash-separated segment is made of marker vocabulary and holds at least one core word. Core: online, virtual,
  virtually, webinar(s), zoom, teams, remote, livestream, e-learning, on-demand. Filler: via, on, in, microsoft, ms, live,
  a/an/the, event(s), meeting(s), session(s), conference, course, only, platform, learning, access, classroom, congress,
  workshop, call, link, delivery, and, or, hybrid. A single leading LABEL word (location, venue, format, delivery, where,
  place, mode) before marker vocabulary is ignored, so "Location Online" is a marker (2026-12-04, UX-B X1; "Location: Online"
  already split into label + marker segments); a label alone, or label + a real place ("Location: Leeds"), is not. "Digital" is not a marker. "Teams Valley Conference Centre", "Zoom Room,
  Hilton Hotel", "Remote Medicine Centre" are real venues. An explicit `in_person` is downgraded only for a venue/city marker
  (or, as before, a title marker when venue and city are both empty).
* **State / province codes in a city string**: a trailing ", XX" is hint evidence (US state code, or Canadian province
  code) like a ZIP; a province or state NAME segment likewise. Not read as codes: DE (Germany / Delaware), PE (Peru / Prince
  Edward Island), DC ("Washington, DC" is its own entry). Conflicting evidence fails closed: the stored city text is kept.
  Canadian codes: AB BC MB NB NL NS NT NU ON QC SK YT.
* **Partial gazetteer match** in a 2-3 token city field ("New Plymouth", "East London", "Newport Beach", "Plymouth Meeting")
  resolves nothing and keeps the stored text. Names holding a strong venue word (hotel, hospital, college ...) are unaffected.
* **Saint names**: a leading "St" / "St." / "Saint" is never a road word. Added cities: St. Gallen, St Moritz, St. Petersburg
  (Russia; alternate US/Florida), Palm Beach Gardens, Hilton Head (SC), Castle Combe (South West). "St Ives" is deliberately
  NOT in a gazetteer (Cornwall and Cambridgeshire): it is kept as free text and takes its region from a county word.
* **Session gap fill (RDISP D2d, 2026-12-05).** `location.fill_session_gaps` + `tools/repair_session_locations.py` (dry run
  default, `--apply` compare-and-swap on `IS NULL`) fill NULL city / region / country on future `course_sessions`, never
  overwriting a stored value. Towns added to `uk_places.json`: Cosford (Shropshire -> West Midlands; RAF Cosford),
  Leytonstone (Waltham Forest -> London), Wirral (Merseyside borough -> North West). Homonyms live in `uk_places.json`
  `evidence_homonyms` and resolve ONLY when the venue/address/region text carries evidence for exactly one reading
  (words or a postcode outward code); two readings or none writes nothing: Gillingham (Kent -> South East on "Medway" /
  "Kent" / ME7 / ME8; Dorset -> South West on "Dorset" / SP8), Perth (Scotland on "Scotland" / "Perth and Kinross" / PH1 / PH2),
  Boston (Lincolnshire -> East Midlands on "Lincolnshire" / PE21 / PE22). Bare "Newcastle" on sessions with no venue stays
  unresolved (no evidence). **NHS trust table:** matched on the whole normalised venue name (NHS / Foundation / Trust / The
  dropped) or on a whole comma-separated segment, never fuzzy; supplies the town ONLY when the session has none (and the trust
  has a single town), supplies the region only when it agrees with the stored region and with the stored town's gazetteer
  region, otherwise `trust_conflict_ignored`. Multi-site trusts (United Lincolnshire, University Hospitals Sussex, Barts)
  write the region, town stays NULL. Wirral rows get town "Wirral" (the borough, true for Arrowe Park and Clatterbridge).

## VP2 decisions (2026-12-12, owner ticket "Venue - full and clear", Level 2)
* **Full official names** (`uk_places.json`): "Stoke on Trent" -> **Stoke-on-Trent** (old spelling kept as an alias); bare
  "Newcastle" + under-Lyme-only evidence (`ST<n>`, Staffordshire, "under-Lyme") -> **Newcastle-under-Lyme** (it used to stay
  "Newcastle"); upon-Tyne evidence -> Newcastle upon Tyne as before. A bare "Newcastle" with no evidence stays as is; County
  Down and New South Wales are officially "Newcastle". Hull stays "Hull" (alias Kingston upon Hull): renaming every stored Hull
  is the owner's call. Region values / `location_vocab.json` are unchanged.
* **`short_forms`** (`uk_places.json`): the everyday short form of a stored full name (Newcastle, Stoke, Burton, Berwick,
  Stockton, Stratford, Kingston, Henley, Southend, Weston). Read ONLY by `location.city_reading_consistent`: a re-read that finds
  the short form keeps the stored full name while the event's venue context gives no evidence of another reading. Never used to
  rewrite a bare short form.
* **The venue reader** (`location.read_venue`, called once per page read by `llm_agent._complete_venue`): schema.org
  `Event.location` first (one physical Place; a `Place.name` that is only the town is no venue name and the labelled line
  supplies it when its town agrees); otherwise the ONE labelled venue value - `Venue:` / `Location -` / `Where:` lines, the line
  block under a label-only `Venue` / `Location` heading (name line + address-block lines), a `held at ...` clause that is not
  about the past (`was/were/been held at` never counts) - plus the ONE `Address:` value. Kept whole, cut only where the place
  ends (a sentence, a date, a notice, an online marker). Split: leading name segments = venue name (never dropped), the
  street / postcode / county segments after it = `venue_address`, a trailing bare city / country go to their columns. Lines under
  a past-edition / hotel / travel / contact heading are not read. Several different places = no reading.
* **The extractor's value is completed, not overridden**: the reading replaces it only when it is empty, only a town, or a
  fragment of the reading's whole text; a different extractor value stays. Courses with sessions, `schedule_type` rows and
  extractors that declare `_location_authoritative` are left alone. An extractor's own `venue_address` key is kept.
* **Venue context** (`data_contract._vp2_context`): the structured location (handed over as an own_page `structured` text
  opening with `location.STRUCTURED_VENUE_MARK`) and the labelled venue / address values of own_page / STRONG texts. Never the
  whole page. A shorter / contained venue, address or city (incl. a town-only or street-only venue) that loses words the row
  keeps nowhere else is refused (`location_kept_fuller`) while the stored value is still in the context, or while no venue item
  names a place at all; otherwise (another venue named, or a change notice naming the stored place) the new value is taken and a
  town-only one takes the stored venue with it (`location_venue_moved`, specific).
* **City-as-venue** (`location.is_city_as_venue`): every segment a town that IS the row's city (or its short form), a region /
  county / state, a country or a postcode; no venue / road word, no known venue. A different town ("Harrogate" beside Leeds) is
  not this rule.
* **Migration scope**: `conferences.venue_address` only (`course_sessions` keep their venue strings). Until the migration is
  applied `database.py` drops `venue_address` from the write before the contract, so a split that would move words into it is
  refused and the stored venue stays whole. The brake counts a venue_address FILL as a companion of its venue (held only with it);
  a replaced / removed address counts like any field.
