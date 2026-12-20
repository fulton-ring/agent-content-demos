# Rebuilding EPA's RSEI harm scores for 2023–2025

EPA's **Risk-Screening Environmental Indicators (RSEI)** turn the pounds of chemicals facilities
report to the Toxics Release Inventory (TRI) into a harm score: pounds × toxicity × how much
reaches people × how many people live there. The last release (v2.3.12, March 2024) stops at TRI
year 2022. Per Bloomberg (via Claims Journal, 2026-12-11) EPA has 2023 and 2024 scores it has
not published.

This spike asks whether the scores can be rebuilt from public data, tests the method on a year
EPA did publish, and then produces county scores for 2023, 2024 and 2025.

Issue: [#349](https://github.com/fulton-ring/agent-content-demos/issues/349).

## Run it

```bash
./run.sh
```

Needs [uv](https://docs.astral.sh/uv/). The first run downloads about 1.3 GB into `data/` (two
RSEI public release zips of ~430 MB each and eight TRI yearly files of ~63 MB each; about 5 GB
on disk once the zips are extracted). A clean checkout took 9.5 to 10.5 minutes in two runs. Rerunning overwrites `results/`; tiny diffs in row order and Wayback timestamps are expected. Later runs reuse `data/` and take about 30 seconds. Set `RSEI_DATA_DIR`
or `RSEI_RESULTS_DIR` to put files elsewhere.

To read it step by step: `uv run marimo edit notebook.py`.

## Data

All public, all downloaded at run time:

- **RSEI public release v2.3.12** (TRI 1988–2022) and **v2.3.11** (1988–2021) from
  [EPA's RSEI FTP](https://gaftp.epa.gov/rsei/): per-release scores, hazards, facilities with
  county FIPS, stack parameters and chromium fractions, and chemical toxicity weights.
- **TRI Basic Data Files** 2018–2025 from `data.epa.gov/efservice/downloads/tri/...`.
- **RSEI method documents**: fetched, hashed and checked against the Internet Archive
  (`results/method_sources.csv`).

## Answers

| Question | Answer |
|---|---|
| 1. Are the method, toxicity weights and fate-and-transport inputs public? | **Partly.** The methodology, all six technical appendices and the toxicity weights are public and archived (12 of 12 documents return 200; all 12 had Wayback copies in the committed run; the Wayback lookup is flaky, so a rerun can show fewer). Per-facility model inputs (location, stack parameters, weather station, stream reach, chromium fraction) are in the public release. The **pipeline that runs AERMOD and the water model** for every facility is not published, so the score can't be recomputed from scratch without rebuilding that. |
| 2. Are TRI 2023 and 2024 releases still downloadable? | **Yes**, and **2025 is out too** (21,387 facilities). EPA has released TRI data but not the RSEI scoring of it. |
| 3. Does a rebuild of a published year match closely enough? | **Yes at county level**, using EPA's own modelled exposure carried forward (below). |

## Method

- **Hazard** (pounds × toxicity weight, with only the hexavalent share of chromium scored) needs
  no modelling, and we recompute it directly from TRI.
- **Score** needs modelled exposure. Within one RSEI version, the score a facility earns per pound
  of a chemical to a medium depends on its location, stack and neighbours, which barely move year
  to year. So we carry EPA's published ratios forward:
  1. the facility's own score per pound for that chemical and medium (most recent base year);
  2. else the facility's score per unit of hazard for that medium, from its other chemicals;
  3. else the county's, then the nation's, score per unit of hazard for that medium.
- **Backtest:** to predict 2024 from 2022 skips a year, so the test skips one too: RSEI 2018–2020
  ratios × TRI 2022 pounds → compare with EPA's published 2022, county by county.
- **Noise floor:** the same TRI year (2021) as scored by two EPA versions, v2.3.11 and v2.3.12.

## Results

From `results/summary.json`, produced by `./run.sh`.

Hazard, 2022 air, rebuilt vs published (2,315 counties): national total 1.007×, Spearman 0.986,
93.6% of counties within ±10%.

Score, 2022, rebuilt vs EPA published (counties with any score):

| | Spearman (rank) | Median county error | Within ±10% | Within ±25% | Top-100 overlap | National total |
|---|---|---|---|---|---|---|
| Skip one year (2018–20 → 2022) | 0.966 | 3.0% | 72.1% | 80.5% | 89 | 1.000× |
| Adjacent year (2019–21 → 2022) | 0.964 | 1.7% | 75.8% | 83.5% | 92 | 1.029× |
| *EPA v2.3.11 vs v2.3.12, same year 2021* | *0.979* | *9.4%* | *52.8%* | *80.2%* | *92* | *1.036×* |

The rebuild disagrees with EPA about as much as EPA's own version update disagrees with itself:
better on the typical county, slightly worse on rank order and the top 100.

Rebuilt national score (four scored media, facility counties): 2022 published **379.0M**; rebuilt
2023 **404.8M**, 2024 **333.3M**, 2025 **304.0M**. Share of rebuilt score from the facility's own
history: 83% (2023), 76% (2024), 70% (2025); the rest is estimated from fallbacks.

Outputs in `results/`:

- `county_scores_2022_2025.csv`: every county, published 2022 and rebuilt 2023–2025, with
  `pct_estimated_2024` (the share of the county's 2024 score from fallback ratios).
- `top_county_chemicals_2024.csv`: the 50 biggest county × chemical scores in 2024.
- `backtest_2022_scatter.png`: rebuilt vs published 2022 county scores.
- `method_sources.csv`: method documents with status, size, SHA-256 and Wayback snapshot.

## What didn't work

- **Score per pound with national-average fallbacks.** A first version filled gaps with the
  chemical's national score per pound. One Ohio facility's 2023 chromium report (94,323 lb
  fugitive, with no fugitive chromium in 2020–2022) then added 55M, 12% of the national total. Switching fallbacks to the facility's
  own score per unit of hazard fixed it.
- **Dioxins.** TRI reports them in grams, and EPA's public release scores them at zero. Scoring
  them with their toxicity weight put the 2022 backtest at 1.23× EPA's total; we now drop them.
- **Chromium without its hexavalent fraction.** Hazard came out at 2.1× EPA's until we applied
  the per-facility fraction from the facility table.
- **Downloading from EPA's FTP** runs at ~120 KB/s per connection (an hour for one zip). The
  notebook fetches large files as parallel byte ranges (~2 minutes). We also tried `remotezip`
  to read only some members, but the table we need is most of the zip.

## What this does not show

- **It is not a re-run of RSEI.** It carries 2020–2022 modelled exposure forward. New stacks,
  weather stations, toxicity updates or 2023+ population changes are not in it.
- **New reporters get averaged exposure.** Counties whose score is mostly `pct_estimated_2024`
  should be checked against the TRI filing before quoting. Example: Wilkes County, NC jumps from
  0.5M to 21M in 2024 because one facility's reported stack chromium went 1,511 → 3,258 →
  65,895 → 6,086 lb over 2022–2025. That is a real filing, but possibly a reporting error.
- **County = where the facility is**, not where exposed people live. RSEI's Geographic
  Microdata does the latter; we didn't rebuild it.
- **Off-site incineration** (~0.2% of the national score) is left out.
- **TRI data gets revised.** The backtest uses today's 2022 TRI file, which includes revisions
  filed after EPA froze v2.3.12, so part of the backtest error is revisions, not method.

## What an article could claim

A free, county-level rebuild of RSEI for 2023–2025 is possible from public data, with errors on
a published year about the size of EPA's own version-to-version changes. It's a screening
estimate built from EPA's last modelled exposure, not EPA's score, and it flags which counties'
numbers rest on estimates.
