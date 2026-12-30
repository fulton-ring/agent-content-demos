# What broke when HealthData.gov shut down, and where do its datasets live now?

HHS retired HealthData.gov on December 10, 2026. Its [transition page](https://healthdata.gov/) says the old
addresses and APIs stop working without redirects, that current HHS datasets "remain available" on Data.gov, and
that historical, superseded or inactive datasets go to "official HHS digital archives" instead of the active catalog.
This spike takes the datasets HealthData.gov carried before the shutdown and checks each one: what its old address
returns, whether Data.gov has a record, whether the record's links and APIs work, and whether a public copy exists.

Issue: [#376](https://github.com/fulton-ring/agent-content-demos/issues/376). Walkthrough:
[`healthdata_gov_shutdown.py`](healthdata_gov_shutdown.py) (a marimo notebook).

## Run it

```bash
./run.sh
```

You need [uv](https://docs.astral.sh/uv/) and network access. The run took 68 minutes on 2026-12-27 with the slow
downloads already cached, and about 100 minutes from scratch. Common Crawl's index server often answers 502 or 504;
the notebook retries each index page in up to four rounds, and the archived pages and archive metadata are cached
in `cache/` so a stopped run resumes. Requests are polite: 6 workers, a 0.5 s pause after each request, at most 3
tries. `HD_DATASET_CAP` does not cap the Common Crawl index step, so even a capped cold run can take 10 to 20 minutes
or more when that server fails; set `HD_OUT_DIR` to another folder so a quick try doesn't overwrite the committed
`outputs/last-run.txt`. To read the walkthrough with its tables, run `uv run marimo edit healthdata_gov_shutdown.py`.

Settings come from environment variables: `HD_WORKERS` (6, at most 8), `HD_DELAY` (0.5 s, at least 0.2),
`HD_SEED` (376), `HD_WAYBACK_SAMPLE` (60), `HD_DATASET_CAP` (for a quick try, for example `HD_DATASET_CAP=40`),
`HD_CC_CRAWLS` (`CC-MAIN-2026-51,CC-MAIN-2026-47`), `HD_OUT_DIR`, `HD_CACHE_DIR`, and the base URLs
`HD_LIL_URL`, `HD_DATAGOV_URL`, `HD_CC_INDEX_URL`, `HD_CC_DATA_URL`, `HD_WAYBACK_URL`.

## Where the data comes from

All of it is fetched at run time from public sources:

- **List A, HealthData.gov as of early 2025.** Data.gov used to harvest its HHS records from HealthData.gov's own
  `data.json`. [Harvard LIL's Data.gov archive](https://source.coop/harvard-lil/gov-data) holds every Data.gov record,
  with copies of its files, from November 2024 to February 2025: 2,310 HHS records. We keep the 926 whose landing page
  was on healthdata.gov; the rest already pointed at data.cdc.gov, data.cms.gov and similar sites.
- **List B, HealthData.gov in late 2026.** [Common Crawl](https://commoncrawl.org)'s November and December 2026 crawls
  hold 5,681 healthdata.gov captures. We read the 3,182 dataset pages captured before December 10. Each archived
  page carries Socrata's own record (title, asset type, publisher, and the external address for link-only records).
  Common Crawl samples a site, so List B is a sample of the late-2026 catalog, which HHS said had
  [over 10,000 datasets](https://www.hhs.gov/press-room/living-open-data-plan-healthdatagov-launch.html) by July 2025.
- **Today:** the old healthdata.gov addresses, Data.gov's whole HHS catalog (11,009 records) through its
  [catalog API](https://catalog.data.gov/openapi.json), the resource links in those records, and the Wayback
  Machine's availability API.

The two lists barely overlap: 53 IDs appear in both. By late 2026, 3,119 of the 3,182 pages Common Crawl kept
(98%) were link-only records pointing at other sites, added after HHS's mid-2025 expansion of the catalog.

## Results (run of 2026-12-27)

From `outputs/last-run.txt` and the CSVs next to it.

**Every old address is dead, and none redirect.** All 3,841 healthdata.gov IDs return 404 for both the landing page
`/d/<id>` and the SODA API `/resource/<id>.json`, with the JSON code `healthdata.endpoint.retired`. Common Crawl
caught the switch: on December 10 it fetched 382 healthdata.gov pages that returned 200 and 191 that returned 404;
from December 11 every capture was a 404 except the new home page. Data.gov's HHS records no longer link to healthdata.gov at all (1 of
11,009 mentions it).

| | List A: early 2025 | List B: late 2026 |
|---|---:|---:|
| datasets | 926 | 3,182 |
| Data.gov HHS record today (title match) | 475 (51%) | 334 (10%) |
| ... a resource link in it works | 386 (42%) | 298 (9%) |
| ... it lists an API that works | 1 (0%) | 220 (7%) |
| no HHS record, but another Data.gov publisher has it | 1 | 136 (4%) |
| Harvard LIL file copy (early 2025) | 925 (100%) | 53 (2%) |
| link-only record whose external target works (of the 3,101 with an external address) | – | 1,386 (44%) |
| link-only record whose target blocked our script (403 or 202) | – | 1,592 (50%) |
| found nowhere we looked | 1 | 117 (4%) |

By kind, from the same run:

- **List A's data tables:** 400 of 574 (70%) have a Data.gov HHS record and 369 (64%) have a working link. **None
  lists a working API**, so any script that used HealthData.gov's SODA API for these has no drop-in replacement;
  it has to switch to a file download. Documents and pages fared worse (12 of 70, 63 of 282 with a record).
  Harvard LIL holds an early-2025 copy of all but one of the 926.
- **The tables HealthData.gov served itself in late 2026 (List B `dataset` and `file`):** 0 of 63 have a Data.gov
  record (by title match; we didn't hand-search them). They are mostly the frozen COVID-19 sets HHS said would go to its archives: hospital capacity by state
  (RAW and time series), the HHS COVID-19 monthly outcome and small-area surveys, state profile reports, school
  learning modalities, plus ACF child-maltreatment tables and HHS budget operating plans. Harvard LIL has an
  early-2025 copy of 50 of them; 13 (FY2024 to FY2026 operating plans, the HHS metadata standard, "COVID-19
  Treatments" and others) were found nowhere.
- **Link-only records (List B `href`), 3,119:** the data never lived on healthdata.gov. The targets were PubChem
  (886), NCBI article pages (522), SAMHSA (664), ACF (393), data.cdc.gov (281) and state portals. One sampled record
  pointed at a patent for a ladder. Their targets mostly still exist: PubChem and data.cdc.gov answered, and SAMHSA,
  NCBI and ACF refused our script (403, or a 202 bot-check page), which says nothing about a person in a browser.

**Hand check.** Title matching can miss renamed records. Of 30 seeded misses searched by hand (`hand_check.csv`),
2 had an HHS record under another title ("RePORTER" is now "RePORT"; "State-By-State Estimates Of Adults With SMI…
2022" is now "2022 SMI/SED Estimates"), 1 is on California's portal, and 27 have no Data.gov record. That puts the
matcher's miss rate near 7%, so List A's true share with a record is nearer 54% than 51%.

## What this shows and doesn't

- It shows that every HealthData.gov address and API call broke, that about half of what HealthData.gov hosted in
  early 2025 has a Data.gov record, and that the tables HHS kept serving there until December, mostly COVID-19 sets,
  have no Data.gov record at all. For those, Harvard LIL's early-2025 files are the public copy we found.
- It doesn't give a complete late-2026 count: List B is Common Crawl's sample, not the whole catalog.
- It doesn't check HHS's "official digital archives": we found no public address for them.
- "Works" means the server answered below 400. We did not compare file contents with the old versions.
- Data.gov has no field for the old healthdata.gov IDs, so matching is by title. See the hand check.

## What didn't work

- **The Wayback Machine.** The issue asked for the list from a Wayback capture. `web.archive.org` reset every
  connection from our sandbox (as it did for `agent-native-wayback/`), so we used Harvard LIL and Common Crawl.
  `archive.org/wayback/available` works but timed out for 58 of the 60 sampled `rows.csv` lookups in the final run
  (an earlier run got 4 copies, 13 none, 43 no answer), so Wayback numbers are not reported.
- **A full late-2026 list.** HealthData.gov's catalog API is gone, Socrata's discovery API says "Domain not found",
  and `catalog-old.data.gov` (which had a "healthdata-gov" harvest source) no longer answers.
- **Common Crawl data copies.** Only 2 datasets had a captured data endpoint, so Common Crawl is not a source of
  the data itself here, only of the catalog.

## Prior work

We found no published count of what HealthData.gov's retirement removed. The closest reports are a
[GitHub issue in Epymorph](https://github.com/NAU-CCL/Epymorph/issues/332) (opened December 15) whose three
HealthData.gov hospital feeds broke with no replacement found on Data.gov, and general 2025 coverage of federal
health data removals. Before building this we checked the Wayback CDX API, Socrata's discovery API, the old CKAN
catalog and the HHS Data Inventory (`healthdata.gov/data.json`, 10,483 assets, which carries no old IDs).
