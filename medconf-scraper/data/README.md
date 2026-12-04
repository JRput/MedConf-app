# Location data (read by `location.py`)

All four JSON files are hand-curated by MedConf. Nothing here is a redistributed third-party dataset; place-to-region
and place-to-country assignment is geographic fact. Each file also carries a `_meta` block with the same notes.

| File | Content | Source / licence |
|---|---|---|
| `location_vocab.json` | The canonical vocabulary: 12 ONS-style UK regions, English short country names (+ aliases such as "USA", "The Netherlands", "Türkiye"), the 50 US states + DC with postal abbreviations. **Single source for Python and TypeScript**: `medconf-website/src/lib/taxonomy/regions.ts` reads it and `regions.test.ts` asserts equality. | Own work. Region names follow the ONS "Regions (December 2022)" names (Open Government Licence v3.0), with Wales/Scotland/Northern Ireland added as the three devolved nations. |
| `uk_places.json` | ~450 UK towns/cities that can host a medical meeting -> region, county -> region, aliases ("Newcastle" -> "Newcastle upon Tyne"), a handful of well-known venues -> place (Royal Society of Medicine -> London). Includes every UK city present in the data on 2026-12-04. | Hand-curated from public facts; cross-checked against ONS Open Geography Portal region membership (OGL v3). No dataset copied. |
| `uk_postcode_areas.json` | Postcode area letters -> region. Areas that straddle regions (EN, KT, DA, SY, JE, GY, IM) are omitted on purpose: they count as UK evidence but carry no region (fail closed). | Royal Mail postcode areas (names are public facts) mapped to ONS regions by the authors. |
| `world_cities.json` | ~370 non-UK cities -> country (+ US state where unambiguous), aliases/spellings, sub-national areas -> country ("Kerala" -> India), `alternates` (same-name cities used only when the row names the alternate country: Dublin/Ohio, Alexandria/Virginia). Includes every distinct city present in production on 2026-12-04 that is a real place. | Hand-curated from common geographic knowledge. |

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
* Never add a place to the gazetteer to "make a source look better": an unknown place stays unknown.
