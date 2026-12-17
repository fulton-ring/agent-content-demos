# How much of NSI 2026's critical-facility inventory comes from frozen HIFLD points?

The Army Corps' National Structure Inventory (NSI) 2026 says it used HIFLD's hospital, nursing
home, school, campus and prison layers. HIFLD Open went offline in 2025 and those layers stopped
updating. This spike checks every NSI 2026 hospital, nursing home, school and college record in
all 50 states and DC against HIFLD's points (as preserved by HIFLD Next) and against today's
CMS and NCES rosters. Issue
[#338](https://github.com/fulton-ring/agent-content-demos/issues/338),
[proposal card](https://app.notion.com/p/427cc69045cb81908cc5d217ce06ef35).

**Short answer: NSI 2026's facility list follows HIFLD's, closed facilities included. Most of
HIFLD's points are still right, so the stale share is small: about 1% of the NSI records traced
to HIFLD firmly sit on a gone facility, and 4% for hospitals.**

- **`source = 'H'` does not mean HIFLD.** 22.3 M of NSI's 134.1 M records (16.6%) are tagged H,
  mostly farm buildings (8.5 M), shops and offices, which HIFLD has no layer for. Nearly every
  hospital (99.4%), nursing home (92.9%) and school (99.7%) record is H, so the tag can't tell a
  HIFLD point from a business-data point. The 2022 documentation had separate codes (H = HIFLD
  Hospital, N = HIFLD Nursing Home, S = NCES, E = ESRI business data); 2026 merged them.
- **496,046 NSI records sit within 250 m of a HIFLD facility of the matching type.** 5,626 of
  them (1.1%; 1.1–1.3% at 100–500 m) sit on a facility that is firmly gone: HIFLD marks it
  closed, or the public school's NCES ID is gone with no school at the site. Counting
  facilities missing from incomplete rosters too, the upper bound is 3.7%. By type at 250 m:
  hospitals 3.8% (11.4% upper bound), prisons 8.2%, colleges 2.5%, public schools 0.8%.
- **NSI carries closed facilities as often as open ones.** Of 373 hospitals HIFLD itself marks
  closed, NSI 2026 still has a hospital record within 250 m of 329 (88%), against 87% of
  current hospitals. Closed prisons: 84%, same as open ones. Closed public schools: 89% against
  94%. A hand check found 19 of 20 sampled HIFLD-closed hospitals really have no hospital at
  that point any more (12 closed, 7 moved to a new building).
- **NSI misses facilities HIFLD lacks.** It carries 92% of the CMS nursing homes HIFLD has, but
  only 13% (99 of 788) of the CMS nursing homes HIFLD doesn't have. For public schools on the
  2024–25 NCES list but not in HIFLD, it's 64% against 94%.

![Carry rates](results/carry_rates.png)

## Run it

```bash
./run.sh                  # all 51 states; writes results/
NSI_STATES=DE,RI ./run.sh # a quick run on two states
```

Needs [uv](https://docs.astral.sh/uv/). The first run downloads every NSI state GeoPackage
(about 50 GB in all, four at a time, each deleted after its rows are extracted) and took about
45 minutes on 2026-12-16 (a second reviewer's run saw dropped connections and slower downloads, so allow up to a couple of hours), with failed downloads retried. Extracted rows and rosters (about 165 MB)
are cached in `~/.cache/nsi-hifld` (or set `NSI_HIFLD_CACHE`), so a rerun takes under a minute.
Peak disk use is roughly 15 GB (not re-measured). Read the walkthrough with outputs: `uv run marimo edit
notebook.py`. Cost: $0.

## Data (all public, downloaded at run time)

| Input | Version |
|---|---|
| NSI 2026, `https://nsi.sec.usace.army.mil/nsiapi/files/<ST>.gpkg` | 2026 Base. Only GeoPackage is served; the GeoParquet the documentation mentions isn't yet |
| HIFLD Next hospitals, nursing homes, public and private schools, colleges, prison boundaries | hospitals-3 v1.1.1, the rest v1.0.0. Hospital sources are mostly 2024 (locations checked mostly 2014), nursing homes 2020–2022, schools January 2024 |
| CMS Nursing Home Provider Information | November 2026, with coordinates |
| CMS Hospital General Information | October 2026, no coordinates |
| NCES EDGE public school locations / private school locations | 2024–25 / 2023–24 |

**Which HIFLD vintage did NSI use?** The documentation doesn't say. The NSI FAQ says only that
NSI 2026 "integrates datasets with varying vintages, generally from 2020 to 2025", and the
release notes say "new datasets from HIFLD" were added for college campuses and prisons.

## How it works

`notebook.py` (marimo) reads top to bottom:

1. Download each state, keep records of types COM6, RES6, EDU1, EDU2, RES5 and GOV1, and count
   all records by type and source.
2. Tabulate `source` by occupancy type.
3. Load the HIFLD Next layers and the current rosters.
4. Match each NSI record to the nearest HIFLD point of the matching type, and tabulate which NSI
   types sit inside HIFLD prison boundaries. NSI has no prison type: prisons became RES5
   (dormitory) and GOV1 records.
5. Mark each HIFLD facility **current**, **gone** (HIFLD says closed, or the public school's
   NCES ID is gone with no NCES school within 250 m), **not on roster** (CMS or the private
   school survey doesn't list it), or **unchecked** (assisted living, other hospital types,
   colleges and prisons HIFLD lists as open).
6. Measure how often NSI carries each group, plus facilities on today's rosters that HIFLD lacks.
7. Count the NSI records that sit on gone facilities, at 100, 250 and 500 m.
8. Summarize the hand check (`hand_check.csv`).

**Hand check.** Seventy flagged facilities NSI still carries, sampled from the first 35 states
processed, were looked up on the web (facility sites, state licensing, CMS Care Compare, NCES,
local news). Results:

- **Hospitals HIFLD marks closed:** 19 of 20 are gone from the point (12 closed, 7 moved).
- **Hospitals and nursing homes CMS doesn't list:** 4 of 35 are gone. The rest are mostly
  operating, renamed, never Medicare-certified, or billed under a parent hospital.
- **Private schools missing from the 2023–24 survey:** 0 of 13 confirmed closed (8 operating,
  5 unclear). The survey drops schools that don't respond.
- **Public schools whose NCES ID is gone:** 2 of 2 closed.

That's why "not on roster" is only an upper bound. Each verdict comes with a source URL and a
note.

## Results files

- `results/source_by_occupancy.csv`: H and P counts by occupancy type, nationally.
- `results/nsi_records_near_hifld.csv`: share of NSI records within 100, 250 and 500 m of a
  HIFLD point, by type and source.
- `results/carry_rates.csv` and `results/carry_rates.png`: carry rates by facility group.
- `results/nsi_records_by_check.csv`: NSI records traced to HIFLD, by what the facility check
  says.
- `results/gone_facilities_in_nsi.csv`: 6,615 gone or not-on-roster HIFLD facilities that NSI
  2026 still has records on, with names, so anyone can check their own area.

## What it doesn't show

- **Which records NSI actually took from HIFLD.** We infer it from distance. A business-data
  record that happens to sit near a HIFLD point counts as traced. NSI's COM6 class mixes HIFLD
  hospitals with clinics from business data: only 47% of COM6 records are within 250 m of a
  HIFLD hospital, and the rest are small buildings (in Alaska, a median of about 700 sq ft).
- **That a carried closed facility is wrong in NSI.** A closed hospital building may still
  stand, and NSI models buildings. The error is the use and population NSI gives it.
- **Assisted living (34,000 HIFLD points), psychiatric, rehabilitation and military hospitals,
  colleges and open prisons**, for which there's no national roster here.
- **Closures HIFLD missed.** "Gone" relies on HIFLD's own closed flag and on NCES, so it's a
  floor. CMS's lists aren't complete enough to find the rest by absence.
- **Hand check size.** Seventy facilities give a direction, not a precise error rate.

## What we looked at first

NSI's own API has no filter by source or type, so state files were the only way to count
nationally. We used HIFLD Next's GeoParquet copies rather than our own rebuilds so the
comparison is against what HIFLD published. Matching is `geopandas.sjoin_nearest` plus
`rapidfuzz` name matching, with no custom geocoding.
