# Occupation data and architecture

## Sources

| Snapshot | Source-scoped profiles | Reuse and provenance |
| --- | ---: | --- |
| O*NET® 31.0 Database | 1,016 | U.S. Department of Labor, Employment and Training Administration. CC BY 4.0. O*NET® is a trademark of USDOL/ETA. [Database license](https://www.onetcenter.org/license_db.html) |
| NOC 2021 Version 1.0 | 516 | Statistics Canada and Employment and Social Development Canada. Adapted from the National Occupational Classification 2021 Version 1.0. [Release](https://www.statcan.gc.ca/en/subjects/standard/noc/2021/indexV1) · [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/terms-conditions/open-licence) |
| OSCA 2024 Version 1.0 | 1,156 | Australian Bureau of Statistics, © Commonwealth of Australia. CC BY 4.0 for the data used here. [Release files](https://www.abs.gov.au/statistics/classifications/osca-occupation-standard-classification-australia/2024-version-1-0/data-downloads) · [Reuse terms](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer) |
| ESCO v1.2.0, English fixture | 3 | This service uses the ESCO classification of the European Commission. The existing role fixture selects a subset of records and skill relations. [ESCO documentation](https://esco.ec.europa.eu/en/use-esco/use-esco-services-api/esco-web-service-api) · [Reuse terms](https://esco.ec.europa.eu/en/use-esco/download/privacy-statement) |

The generated index contains 2,691 source-scoped occupation profiles, 41 named source groups, 73,051 distinct normalized alternative titles, 88,647 occupation-to-title associations, and 1,443 OSCA-to-ISCO-08 correspondences. These counts describe the pinned index. Concept coverage and title overlap differ across classifications.

SkillForge selects fields, normalizes searchable titles, removes duplicate aliases within a profile, splits semicolon-delimited Australian fields, and packages the records into SQLite. The public SQL artifact is an adaptation for search. The Australian and US licensing terms also apply to the relevant derived records. The U.S. classification grouping uses the [2018 Standard Occupational Classification](https://www.bls.gov/soc/2018/major_groups.htm). The app stores occupation groups separately from industry claims.

## Build and validate

The repo includes the generated read-only public database. Starting the app requires no download. To rebuild with the pinned downloader from the repo root in Windows Command Prompt:

```cmd
.venv\Scripts\python.exe -B -m modules.build_occupation_catalog --source-dir ".occupation_sources" --download
```

Omit `--download` to rebuild from files you already have. Use the file names in `public_data/occupation_sources.json`. The manifest lists the URLs, expected sizes, and SHA-256 hashes. A different release needs a reviewed manifest and adapter update. The builder verifies inputs, writes a fresh schema, runs SQLite's integrity check, and replaces the public artifact only after success. It refuses to overwrite an existing file identified as a different database.

## Runtime boundaries

- `modules/occupation_adapters.py` parses the pinned source tables. O*NET contributes occupational descriptions and ratings. NOC contributes duties, title examples, and employment requirement wording. OSCA contributes duties, hierarchy, specialisations, licensing notes and crosswalks. Missing fields stay empty.
- `modules/occupation_directory.py` opens the public artifact with SQLite `mode=ro`. The `source`, `occupation`, `alias`, and `crosswalk` tables contain public data only. The `occupation_fts` index supports token-prefix queries, and `searchable_label` bounds typo suggestions to title-prefix candidates. Profiles use a source-prefixed key with the original source identifier. The OSCA crosswalk preserves the ABS partial-match marker, and it never merges records across jurisdictions.
- Occupation Explorer uses the existing career workspace to store bookmarks, authored custom postings, and references on saved goals. The public index contains no learner session data. Export these private workspace records through **Your Data**. A custom profile is derived only from the posting supplied by the user and is labeled provisional.
- Occupational ratings, résumé mentions, employer requirements, lesson completion and quiz results are independent signals. Use the official source and the actual posting for qualification and licensing decisions.

English evidence and search labels are the initial coverage. The three ESCO fixtures remain available. Full ESCO, India's NCO, French NOC labels, separate ISCO-08 profiles, occupational forecasts and authenticated provider feeds remain outside this snapshot.
