# What breaks when USGS WaterServices shuts down, and what to switch to

USGS turns off `waterservices.usgs.gov` on **February 22, 2027**. Most scripts, dashboards and agents that pull
river gage or groundwater data call it. This spike runs each common legacy call and the replacement USGS names
on the new Water Data API (`api.waterdata.usgs.gov`), for the same sites and dates. It compares the values and
times both calls.

Issue: [#360](https://github.com/fulton-ring/agent-content-demos/issues/360).
Notebook: [`migration_check.py`](migration_check.py) (marimo; reads top to bottom).

## Run it

```bash
./run.sh            # needs uv; about 2 minutes today
```

It writes `outputs/results.csv` (one row per call pair), `outputs/summary.txt` and `outputs/last-run.txt`.
You don't need a key. If you set `USGS_API_KEY` (free from <https://api.waterdata.usgs.gov/signup/>), it is
sent as `X-Api-Key` to raise the new API's rate limit. Runs get slower as USGS raises the legacy delay.
To read it interactively: `uv run marimo edit migration_check.py`.

## Data

All of it comes from public USGS endpoints, live at run time. Nothing is committed except outputs.

- 5 stream gages: 01646500 (Potomac, DC), 08158000 (Colorado River, Austin TX), 12113000 (Green River, WA),
  09380000 (Colorado River at Lees Ferry, AZ), 05420500 (Mississippi at Clinton, IA).
- 3 wells with daily water-level recorders, in NY, SC and WA.
- Windows: 7 days of 15-minute data ending 3 days ago, and 61 days of daily means ending 5 days ago.

## The dates, from USGS

The card took its dates from CEWaterHub. USGS's own post,
[Intentional degradations to WaterServices](https://waterdata.usgs.gov/blog/wdfn-waterservices-degradation/)
(2026-09-18, updated 2026-10-27), gives the same dates:

- A 2 s delay per request from 2026-11-16, 10 s from 2027-01-11, 30 s from 01-25 and 60 s from 02-01.
- Every request is redirected for about 24 h on 01-27 and about 48 h on 02-15 to 02-17.
- Permanent redirect on 02-22.

The live WaterServices banner still says February 22nd, 2027 (the notebook checks it).
NWISWeb pages go on their own dates ([Fall 2026 WDFN newsletter](https://content.govdelivery.com/accounts/USDOIGS/bulletins/42f4818)):

- Ratings depot: redirected since 2026-12-07.
- Peaks pages: redirect from 2027-01-11.
- Legacy `/uv` pages: redirect 2027-02-16.

`gwlevels` was retired in 2025 ([USGS](https://waterdata.usgs.gov/blog/api-decom-fall-2025/)).

## Results (run of 2026-12-23)

*Live data moves with the windows. A re-run on 2026-12-24 gave 30 of 44 pairs matching, 9,554 of 9,994 values
(95.6%) and median timings of 1.09 s legacy and 0.18 s new; every finding below held.*

**49 call pairs tested.** 44 of them compare values: **29 of 44 match on every value**, and **9,532 of 9,990
values match (95.4%)**. **Every legacy service we tested has a machine-readable replacement.** The card expected
peaks, groundwater levels and the mapper to have none; they all do.

| Legacy call | Replacement | Pairs | Values matched |
|---|---|---|---|
| `/iv` latest | `/latest-continuous` | 5 | 5 / 5 at the same timestamp |
| `/iv` 7 days | `/continuous` | 5 | 6,344 / 6,347 |
| `/dv` discharge | `/daily` | 5 | 305 / 305 |
| `/dv` groundwater level (72019) | `/daily` | 3 | 183 / 183 |
| `/site` expanded | `/monitoring-locations` | 5 | 37 / 40 fields |
| `/site` series catalog | `/time-series-metadata` | 5 | 94 / 100 series |
| NWISWeb `/peak` | `/peaks` | 5 | 567 / 567 water years |
| `/stat` daily means | Statistics API `observationNormals` | 5 | 1,420 / 1,830 |
| `/stat` annual means | Statistics API `observationIntervals` | 5 | 541 / 576 |
| `/iv?stateCd=ri` | `/latest-continuous?state_code=44` | 1 | 36 / 37 gages |
| `gwlevels`, `/measurements`, ratings depot, NWISMapper | `/field-measurements`, STAC rating files, `monitoring-locations?bbox=` | 4 | legacy already redirects; replacement returns data |

What differs, and why it matters:

- **Statistics are the one place the numbers change.** At the Green River gage, legacy day-of-year means use
  65 years of record and the new API uses 90, so only 29 of 366 match. At Clinton, IA and Austin, TX, the
  number of years behind a day's mean differs on 58 and 21 days. Only 2 of 5 gages match on all 366 days. The new API also adds years legacy leaves out. For water year 2026 at the Potomac, legacy gives 4,623
  cfs from 365 days and the new API gives 2,120 from 6 days: the new API says it uses approved data only. Anyone
  who publishes "percent of normal" will see their numbers move.
- **Legacy "latest" can be an hour stale.** At 3 of 5 gages the legacy `/iv` latest reading was 60 minutes
  older than the new API's, 30 minutes at one, and the same at one. Legacy's own `requestDT` shows the response
  was fresh, so this is not caching. Where the timestamps overlap, the values agree. It's one snapshot.
- **HUC got longer.** `/site` returns 8-digit HUCs; `/monitoring-locations` returns 12-digit ones (the first
  8 digits match). Code that joins on HUC8 breaks.
- **The new API lists more series** (6 extra at 2 gages) and keeps no `siteStatus=active` filter. The Rhode
  Island state query returns 51 gages, not 37, until you filter to recent readings.
- **No-data values** were `-999999` in legacy and are `null` now (one day at the Potomac). Missing readings: 3 at
  Lees Ferry that legacy returns and the new API doesn't.
- **The response shape is the real migration work.** The new API returns one GeoJSON feature per reading, not
  one block per series. Timestamps are UTC. Paging uses `next` links.
- **A doc error:** USGS's migration guide calls the time-series start field `start`; the live API calls it `begin`.
- **Ratings files are unchanged,** at a new URL: `api.waterdata.usgs.gov/stac-files/ratings/USGS.<site>.exsa.rdb`.

**Timings.** Median legacy call 1.56 s; median new call 0.09 s, about 17 times faster. Our first probes of legacy
took 6 to 7 s. During the run, legacy dropped 4 connections without a response; the notebook retries them.
From February every legacy call will take more than 60 s.

**Access gotcha.** `waterdata.usgs.gov`, where the legacy peaks and ratings pages and the new Monitoring Location
Pages live, answers 403 to non-browser user agents such as `python-httpx` from our cloud machine. The notebook
sends `Mozilla/5.0 (compatible; ...)` with the project URL.

## What it doesn't show

- It covers 5 gages and 3 wells with one window each. It is evidence, not proof, for every site.
- Timings come from one machine on one day.
- Water quality (`qwdata`, already 404) moved to the Samples API; not compared.
- Web pages (NWISWeb `/uv`, NWISMapper) are checked only for where they redirect, not for features people use
  on them.
- We call the HTTP endpoints directly so each URL is visible. R and Python `dataRetrieval` users switch from
  the `nwis` functions to `waterdata` ones instead. We looked at `dataRetrieval` first and chose raw URLs
  because the question is which URL replaces which.
