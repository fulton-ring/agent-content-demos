# FEMA's National Risk Index and Future Risk Index, county by county

What's the difference between FEMA's National Risk Index (NRI) and its Future Risk Index (FRI),
and can you still use both? This spike puts the two side by side for 3,134 counties, measures
how differently they rank them and why, and checks where each can be downloaded today. It is the
work for [issue #347](https://github.com/fulton-ring/agent-content-demos/issues/347)
([proposal card](https://app.notion.com/p/42bcc69045cb81d09c33f27168913307)).

**Read [`notebook.py`](notebook.py)**, a [marimo](https://marimo.io) notebook, top to bottom.

![NRI percentile against FRI percentile for every county](results/nri_vs_fri_percentiles.png)

## The difference in one paragraph

The **NRI** is today's risk from 18 natural hazards: expected annual loss times a community risk
factor (social vulnerability over resilience), per county and census tract. The **FRI** took
the NRI v1.19 (March 2023) risk value for five of those hazards (coastal flooding, drought,
extreme heat, hurricane, wildfire) and multiplied it by a climate "hazard multiplier" for four
futures: mid or late century, lower or higher warming. FEMA published one FRI score per hazard
and **no overall FRI score**. The notebook confirms that formula reproduces FEMA's published
projected scores exactly (Spearman 1.0000 for all 20 hazard-scenario pairs).

## Results

All numbers come from `results/` after `./run.sh` (late century, higher warming, LOCA2 95th
percentile heat, unless stated).

| Comparison, 3,134 counties | Rank correlation (Spearman) | Same top 100 |
|---|---|---|
| NRI, all 18 hazards vs NRI, just the FRI's 5 hazards | 0.618 | 53 |
| NRI's 5 hazards, v1.20 (today) vs v1.19 (the FRI's baseline) | 0.885 | 75 |
| FRI baseline vs FRI projected | 0.964 | 76 |
| **NRI today vs FRI projected (five hazards summed)** | **0.541** | **49** |

- **They rank counties very differently.** Rank correlation 0.54; half the NRI's top 100 is
  not in the FRI's top 100. Across all four scenarios and four heat variants it stays between
  0.540 and 0.592 (top-100 overlap 44 to 55), so the choice of future barely matters.
- **977 counties** rank more than twice as high (or low) under one index as the other. The main
  reason, from an exact split of the log ratio: **hazards the FRI leaves out** for 718
  (earthquake, inland flooding, tornado and others; the FRI's five hazards are a median 10.7%
  of a county's NRI risk), **the NRI v1.20 update** for 184, **the climate multiplier** for 75.
- **The FRI's baseline is stale.** FEMA never re-based it on NRI v1.20 (December 2025). Within
  one hazard the update reorders counties more than climate does: coastal flooding 0.58, drought
  0.78, heat 0.81 between v1.19 and v1.20, against 0.88-0.995 for the multipliers.
- **Examples** (`results/worked_examples.csv`, `results/biggest_movers.csv`):
  - Los Angeles is #1 on the NRI and #140 on the FRI: earthquake, which the FRI doesn't cover.
    King County WA, Anchorage, Denver and DuPage IL drop for the same reason.
  - Maricopa's heat wave risk is $924M a year in v1.20 against $54M in the baseline the FRI
    multiplied (×4.6, to $247M). The FRI understates it even after climate change.
  - Bergen NJ is #1 on the FRI and #69 on the NRI: the FRI multiplies a v1.19 coastal flood
    risk of $230M a year by 20 ($4.6B), while v1.20 put that risk at $34M. Atlantic, Ocean,
    Hudson and Monmouth NJ climb the same way.
- **Our rebuild gives the same answer.** With our rebuilt multipliers (3,100 contiguous-US
  counties), the five-hazard FRI ranks counties like FEMA's (Spearman 0.986, top-100 overlap
  88), and compares with today's NRI the way FEMA's does (0.53 in both cases).

## Can you still get both? (checked 2026-12-19)

| | NRI | FRI |
|---|---|---|
| FEMA web app | Gone. Every `hazards.fema.gov/nri` address redirects to the [RAPT page](https://www.fema.gov/emergency-managers/practitioners/resilience-analysis-and-planning-tool); FEMA's [NRI page](https://www.fema.gov/flood-maps/products-tools/national-risk-index) says "the National Risk Index application is no longer available" | Gone since February 2025; nothing on fema.gov mentions it |
| Map | [RAPT](https://experience.arcgis.com/experience/b702d290fee84bdf93cc398172b37058) (v1.20) | Our replica, [fulton-ring.github.io/nri-future-risk](https://fulton-ring.github.io/nri-future-risk/), and the [embeddable county map](../fri-datasets-map/) |
| County file | [OpenFEMA: `NRI_Table_Counties.zip`](https://www.fema.gov/about/openfema/data-sets/national-risk-index-data) (CSV, also shapefile and geodatabase); the ArcGIS layer [National Risk Index Counties](https://services.arcgis.com/XG15cJAlne2vxtgt/arcgis/rest/services/National_Risk_Index_Counties/FeatureServer/0) | FEMA's [master datasheet](https://github.com/fulton-ring/nri-future-risk/blob/c5cc0d6686832f809446fc6061a689eff71d09df/public/NRI_Future_Risk_Master_Datasheet_12052024.xlsx) (saved copy); FEMA's and our multipliers in [`fri-datasets-map/data/`](../fri-datasets-map/data/) |
| Method | [v1.20 technical documentation](https://www.fema.gov/sites/default/files/documents/fema_national-risk-index_technical-documentation.pdf) | [FRI technical documentation, archived at Harvard EELP](https://eelp.law.harvard.edu/wp-content/uploads/2025/03/NRI_Future_Risk_Technical_Document.pdf) |

The OpenFEMA zip (downloaded in a browser) and the ArcGIS layer hold the same v1.20 table: 3,232
counties, identical `RISK_VALUE`.

## How to compare a county yourself

1. Download `NRI_Table_Counties.zip` from OpenFEMA and FEMA's FRI master datasheet (links above).
2. Join them on `STCOFIPS` (five-digit county FIPS, as text).
3. FRI projected risk for a hazard = `<HAZARD>_RISKV` × `<HAZARD>_<SCENARIO>_HM` from the
   datasheet, for example `WFIR_RISKV * WFIR_LATE_HIGHER_HM`. Heat has four variants
   (`EXHT_L95_…`, `EXHT_L99_…`, `EXHT_N95_…`, `EXHT_N99_…`). A multiplier of 0 means "No Rating".
4. Compare it with the same hazard's `<HAZARD>_RISKV` in the NRI file (heat is `HWAV` there),
   and with `RISK_VALUE` for all 18 hazards. Remember the FRI side is the 2023 baseline.

Or run this notebook: `uv run marimo edit notebook.py`, and look up a FIPS code in
`results/county_comparison.csv`.

## Run it

```bash
./run.sh
```

Needs [uv](https://docs.astral.sh/uv/). It downloads about 15 MB (FEMA's ArcGIS layer, the
datasheet and our two county files from GitHub at fixed commits) into
`~/.cache/nri-vs-fri-counties` (set `NRI_FRI_CACHE` to move it), runs the notebook as a script
and writes `results/`. About 15 seconds.

## What didn't work, and what it doesn't show

- fema.gov answers scripted requests with HTTP 403, so the notebook can't fetch the OpenFEMA
  zip; it reads the same table from FEMA's ArcGIS layer. The availability checks above were
  made by hand in a browser.
- The five-hazard FRI total is our construction. FEMA never published one; call it "FRI
  projected risk, five hazards summed".
- Where FEMA's multiplier is 0 (No Rating: 120 counties with coastal flood loss, and 614-640 of the 2,219 with hurricane
  loss, as counted in [`fri-datasets-map/`](../fri-datasets-map/)) the
  total carries today's value forward. FEMA's tool showed no projection there.
- `main_reason` is the largest of three log parts after centring each on its median. It is a
  description of the gap, not a causal model.
- Our hurricane multipliers follow FEMA's method on open storm data and run much lower than
  FEMA's (see [`hurloss-public-rebuild/`](../hurloss-public-rebuild/)).
- Tract level, Alaska and Hawaii rebuilds, and the NRI's ratings (rather than values) are not
  compared.
