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
* Never add a place to the gazetteer to "make a source look better": an unknown place stays unknown.
