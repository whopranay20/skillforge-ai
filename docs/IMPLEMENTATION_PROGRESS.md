# SkillForge implementation progress

Baseline: `068b2de`, clean working tree before this increment. Baseline checks on Windows: 216 Python tests, 989 subtests, and 3 JavaScript tests passed. `pip check` passed.

## Discovery

| Area | Status at baseline | Finding |
| --- | --- | --- |
| Streamlit entry point, résumé review, Job Matcher, and recruiter demo | Functional and tested | The original flow provides snippets, counts recognized required terms, and labels project impact hypothetical. |
| Career Profile, planning, tracker, and exports | Functional and tested | The SQLite workspace supports editable records and separate per-session storage for non-local binds. The career cards and roadmap occupy different, small catalogs. |
| ESCO and learning resource catalog | Functional but incomplete | Three ESCO occupation fixtures expose verified skill relations. Resources cover selected mapped skill gaps. There is no large searchable occupation index. |
| Learning Hub | Functional demonstration | Browser tests from the release audit exercised lesson navigation, quizzes, practice feedback, notes, pause, progress, export, and reset. Authored examples and templated paths have different depth. Quiz feedback is not a portable competency record. |
| Higher education and employment discovery | Functional demonstration | Ask SkillForge compares two verified programmes and opens allowlisted job searches. |
| Assessment, profile evidence, and qualification intelligence | Partially implemented | Résumé mentions, self-report, and learning progress are available in different places. The app needs a clearer bridge from occupational evidence to learning and has no broad qualification or labour-market feeds. |
| Retrieval-grounded AI and authenticated multi-user accounts | Missing | The app has a useful local rules fallback. Session SQLite and browser storage do not establish authenticated durable accounts. |

The main architectural debt is the number of disconnected role catalogs and evidence formats. Index public reference data separately from private records and preserve existing demo pathways while connecting them to the growing catalog.

## Increment plan

1. Verify source releases and reuse terms. Import real public occupational records into a versioned SQLite artifact, preserving regional source IDs and crosswalk semantics. Keep runtime offline.
2. Add an indexed browser with source and occupation-group filters, pagination, title aliases, and a typo fallback. Show source and release on profiles.
3. Connect profiles to comparison, saved occupations, provisional roles from pasted postings, résumé signals, existing career planning, and practical learning links. Keep occupation descriptions separate from employer requirements and professional eligibility.
4. Run regression and Streamlit checks. Record actual counts, performance, build commands, and remaining milestones before calling the increment complete.

### Source review

- O*NET 31.0 Database, U.S. Department of Labor, Employment and Training Administration. Official public CSV files. [Release and license](https://www.onetcenter.org/license_db.html)
- National Occupational Classification 2021 Version 1.0. Statistics Canada and Employment and Social Development Canada. [Release](https://www.statcan.gc.ca/en/subjects/standard/noc/2021/indexV1) · [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/terms-conditions/open-licence)
- OSCA 2024 Version 1.0. Australian Bureau of Statistics. [Downloadable workbooks](https://www.abs.gov.au/statistics/classifications/osca-occupation-standard-classification-australia/2024-version-1-0/data-downloads) · [Reuse terms](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer)
- ESCO v1.2.0. The existing English fixture remains available. The current full CSV download requests an email address. Use only documented access methods and licensed snapshots. [Official source](https://esco.ec.europa.eu/en/use-esco/download)

## Increment delivered

- The read-only public SQLite index carries source versions, original identifiers, and locale. It contains 2,691 source-scoped profiles, 41 named occupation groups, 73,051 distinct normalized alternative titles, and 1,443 published OSCA-to-ISCO-08 mappings. The official partial-match flag stays available. Records from overlapping classifications keep separate IDs. See [occupation data and architecture](OCCUPATION_DATA.md) for source counts, tables, and attribution.
- Occupation Explorer supports indexed search, filters, pagination, typo suggestions, source-linked descriptions, and up to three profiles in comparison. It saves bookmarks, accepts an unknown occupation from a pasted posting, and passes a selected profile into a saved career goal. The original matcher still separates priority in the actual posting from résumé evidence. Career Planning treats source competency ratings as guidance.
- Résumé review now accepts text-based PDF, DOCX, and TXT. TXT supports UTF-8 and BOM-marked UTF-16. The upload path checks for known binary signatures, invalid encoding, and control characters while keeping processing in the Streamlit session.
- Learning Hub adds a versioned six-lesson SQL path with a worked example and practice activity per lesson, three knowledge checks, and a portfolio deliverable. Browser-local attempt history keeps dates and results independently from completion. Other skill paths use authored examples where available and disclose generic practice templates. The external tab uses 21 curated records across nine named providers or help centers, with the source and access metadata from the existing catalog. The local rules support structured guidance without a provider.
- The README now links the two learning modes, occupation architecture, reproducible import, and implementation status. No active component was removed. The app uses its existing SQLite and Python dependencies.

## Verification on Windows

| Check | Outcome |
| --- | --- |
| Complete Python regression, Python 3.13.7 and real Streamlit | 231 passed plus 989 subtests, zero skips, final runtime 33.00 s. AppTest exercised the Explorer search and filters, comparison, bookmark, custom profile, sourced goal, and TXT upload through Skills Analyzer. |
| Edge on a local Streamlit server | Reached a sourced Australian Electrician profile from Home, saved a bookmark, and persisted a career goal with the source attached. Completed a wrong answer, received revision guidance, retook the check successfully, reloaded the browser to verify persistence, and switched to external resources. A browser check found that the first SQL curriculum change was absent from the Streamlit component payload. The data bridge was corrected and the regression now checks the published payload. |
| Learning JavaScript regression | 4 tests passed, including curriculum versioning, revision suggestions, retakes, attempt round-trip and older data support. |
| Original recruiter workflow | Edge and the automated regression confirmed 3/5 (60%) current coverage and 4/5 (80%) hypothetical coverage with the fictional sample. It also exercises the independent skill confirmation, licensing signpost, job search and master's discovery. |
| Dependency and patch checks | `pip check` reported zero broken requirements. `git diff --check` passed. |
| Reproducible index build | The importer rebuilt the 31,694,848-byte index from matching pinned source inputs in 7.84 s. Tests exercise invalid hashes, corrupt data handling, and protection for the private workspace database. |
| Privacy boundary | AppTest used isolated temporary records. The public SQLite file is opened read-only and stores only public reference material. Uploaded résumé contents and evidence remain local to the active session unless the user explicitly saves a record. Learning notes and checks remain in the browser. |

Median local execution time over 50 samples: occupation search 3.02–8.12 ms for the three measured queries, typo fallback 29.46 ms, and the original sample résumé comparison 6.19 ms. The isolated Python search process reached a peak working set of 21.33 MB. These are local process measurements. They exclude browser rendering and concurrent workloads.

## Release status

**Functional beta for the local portfolio demo.** The public index is real, the desktop workflows use the existing app, and the synthetic recruiter demo is repeatable. The remaining acceptance work includes:

| Area | Scope still open |
| --- | --- |
| Occupations and career intelligence | Full ESCO and additional country sources, reviewed multilingual records, global deduplication with defensible crosswalks, and broader explainable recommendations. There is no verified global count of canonical occupations. The 2,691 count uses source-scoped profiles. |
| Qualification and skill evidence | Credentials, work authorization, local professional licensing, and labour-market information need verified jurisdiction-specific sources. Keyword evidence, learning progress and self-reported experience are distinct signals. Completion or quiz success does not establish professional qualification. |
| Learning | More profession-specific authored curricula, portable assessment records, and a catalogue refresh policy. The local rules and curated quizzes remain available. A retrieval-grounded tutor and account sync require additional integrations. |
| Jobs and postgraduate study | Verified direct listings, wider funded programme coverage, and live official updates. The current Ask flows use clearly labeled job search links and two curated master's examples. |
| Release engineering | Hosted smoke tests, current screen-reader and mobile checks for the expanded console, and authenticated multi-user storage. The README gives the session-only hosting procedure for a fictional-data demo. No deploy has been performed. |

## Reproduction and continuation

Use the Windows setup and test commands in [README](../README.md). The public database is bundled. Career SQLite initializes when the user first saves a record. The pinned importer accepts local sources or its optional official download mode. Verify a future hosted build with fictional résumés, confirm session-only storage under **Your Data**, and retest the latest Explorer and Learning Hub on a narrow viewport before sharing publicly.

Next implementation step: add a version-pinned importer for locally supplied official ESCO occupation, skill and relationship CSVs. Keep the current fixture as a fallback and retain stable source IDs, locale and essential/optional relationships. Use the manifest's SHA-256 checks and validate import, role-to-skill evidence, and search with official source IDs. The full download currently requests an email address. Proceed with an authorized local snapshot when available. Follow with an authored nontechnical curriculum using the same lesson and assessment format as SQL.

Suggested commit message: `feat: add sourced occupation explorer and assessed learning paths`
