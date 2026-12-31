# Which hospitals and schools sit near the chemical accidents EPA's plane didn't fly to?

Issue [#390](https://github.com/fulton-ring/agent-content-demos/issues/390), [proposal card](https://app.notion.com/p/446cc69045cb8154afaadba5be895416).

Floodlight ([Nov 16, 2026](https://floodlightnews.org/aspect-plane-epa-chemical-emergencies)) reports that EPA's chemical-detection plane, ASPECT, has responded to 7 emergencies since early 2021 and did not respond to "at least 80 chemical emergencies this year". We asked whether public records can say which incidents those were, and which hospitals, nursing homes and schools sit near them.

**In short:** no one publishes the list, so Floodlight's 80 can't be identified. The CSB's accidental release list is the file behind Floodlight's chart (its 2021 and 2025 counts match exactly), but it holds 111 events for 2026 before publication, and it leaves out one of the incidents Floodlight named. Floodlight's three named 2026 incidents can all be found in public records, and so can two broader candidate sets. Around nearly every candidate incident there is at least one school, nursing home or hospital within 3 miles. Neither database records what was in the air.

Read [`notebook.py`](notebook.py) top to bottom (`uv run marimo edit notebook.py`, or read it as plain Python).

## Run it

```
./run.sh
```

You need [uv](https://docs.astral.sh/uv/). It runs in about a minute and writes `results/`. Downloads (about 35 MB) are cached in `~/.cache/chemical-plane-skipped-incidents`; set `CHEM_PLANE_CACHE` to change that. No keys, no paid services.

## Data

All public, downloaded at run time:

- **CSB accidental release list** ([csb.gov](https://www.csb.gov/news/incident-report-rule-form-/), version dated 2026-12-01): every release reported under the CSB's rule since March 2020, with date, company, city, state and outcome. No address, no chemical.
- **National Response Center 2026 reports** ([nrc.uscg.mil](https://nrc.uscg.mil/), `CY26.xlsx`): every call to the NRC this year, with the caller's description, address, medium, evacuations, injuries and material. **The Coast Guard updates this file weekly**, so NRC counts can move a little between runs. The notebook prints each input's hash.
- **Census Bureau** [batch geocoder](https://geocoding.geo.census.gov/geocoder/) for NRC street addresses, and the 2024 [place Gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html) for city centroids.
- **HIFLD Next** ([portal](https://hifld.publicenvirodata.org)): hospitals (open), nursing homes (open, type nursing home), public schools (open) and private schools, newest version of each.

## Results

From the run on 2026-12-31.

**Step 1: a published list.** Neither Floodlight nor EPA publishes one. Floodlight gives no source or method for "at least 80". Its chart cites CSB data, and the CSB list reproduces it: 83 events in 2021, 133 in 2025. EPA's ASPECT page lists no 2026 deployment.

**Step 2: can public records identify the skipped incidents?**

| | Found |
|---|---|
| Of Floodlight's 80, identified as skipped by a public source | 3 (the ones Floodlight names) |
| Named incidents in the CSB list | 2 of 3 (not the Toledo tank leak) |
| Named incidents in our NRC frame | 2 of 3 (not the Valero fire: no evacuation or injury flagged) |
| CSB events, 2026-01-01 to 11-15 | 111 |
| NRC frame: air releases with evacuation, injury or death, not only fuel gas, one per city per day | 302 (from 19,219 reports) |
| CSB events that also appear in the NRC frame | 9 of 111 |
| CSB events tied to any NRC report (and so to an address) | 57 of 111 |

For the Toledo tank leak, which the city and news reports describe as glycidyl methacrylate, the NRC report names ethyl acrylate. That is the caller's first guess, kept as the record.

**Step 3: facilities near the candidate incidents** (hospitals, nursing homes and schools; straight-line distance):

| Frame | Placed | Median ≤1 mi | Median ≤3 mi | Median ≤5 mi | None ≤1 mi | None ≤3 mi | None ≤5 mi |
|---|---|---|---|---|---|---|---|
| CSB, all points | 100 | 3 | 10 | 25 | 22% | 5% | 4% |
| CSB, street address only | 39 | 1 | 16 | 31 | 31% | 5% | 3% |
| NRC, all points | 279 | 2 | 19 | 39 | 24% | 5% | 3% |
| NRC, street address only | 214 | 2 | 19 | 42 | 26% | 4% | 1% |

A school is within 3 miles of 94% of CSB events and 95% of NRC incidents; a hospital, 50% and 60% (`results/by_layer.csv`). Floodlight's named incidents: the Toledo recycling plant had 2 hospitals, 4 schools within 1 mile and 33 schools within 3; the Toledo tank leak had 17 schools and 5 nursing homes within 3 miles; the Valero fire, placed only at the Port Arthur city centroid, had 9 schools within 3 miles.

Points: 253 of 413 incidents placed by street address, 15 by NRC coordinates, 111 by city centroid, 34 not placed (`results/location_precision.csv`).

## What it doesn't show

- **Which 80.** The spike can't name Floodlight's incidents beyond the three it names. Both frames are candidates, not the list.
- **Exposure.** Distance is not exposure: wind, release size, duration and chemical decide who breathed what.
- **Precise locations for half the CSB events.** 56 of 111 sit at a city centroid, which can be miles from the plant, so their 1-mile counts mean little. Matching CSB companies to EPA's RMP facility points would place more of them; we didn't try it.
- **Clean NRC records.** NRC reports are unverified first calls, with wrong chemicals, wrong ZIP codes and duplicates. The NRC frame is our definition, not EPA's.
- We looked first for an existing list (Floodlight, EPA's ASPECT pages, the EPA Inspector General's reports) and for an existing CSB–NRC crosswalk, and found none. The CSB–NRC match is a plain same-city, ±2-day lookup.
