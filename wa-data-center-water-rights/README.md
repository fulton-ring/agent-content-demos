# How many data centers does Washington have, and which water rights serve them?

Issues [#337](https://github.com/fulton-ring/agent-content-demos/issues/337) and
[#340](https://github.com/fulton-ring/agent-content-demos/issues/340) (missing markets, Puget Sound air records,
OpenStreetMap). In December 2026 the Department of
Ecology told the legislature that "industry trackers suggest that there may be between 82 and 121 data centers in
Washington State" and that it could find water data for three
([publication 26-01-015](https://apps.ecology.wa.gov/publications/documents/2601015.pdf)). We test whether public
records close that gap. We build a named list of campuses, each with a source. We locate the campuses through
Ecology's own facility database. Then we look up each campus's water rights in Ecology's open Water Rights Tracking
System and its water supplier in the Department of Health's service-area map.

## Result

From a clean run on 2026-12-17 (`results/summary.md`):

| | Campuses |
|---|---:|
| Operating, status confirmed, with a primary record or an OSM feature (low) | **40** |
| Operating, any source (middle) | **56** |
| Operating, under construction or planned (high) | **75** |
| Closed | 3 |

- **We count campuses, but the trackers count buildings.** Cleanview's 82 is buildings on 33 campuses (24 operating,
  3 under construction, 6 planned). We list 56 operating campuses. Data Center Map's 121 (now 125) "facilities"
  counts each building or hall. In Quincy it has 32 facilities and we have 8 campuses.
- **The best primary record for counting is Ecology's own.** 17 of our campuses hold an air permit on Ecology's
  [data-center air-quality page](https://ecology.wa.gov/air-climate/air-quality/data-centers). Ecology's open
  Facility/Site database has 48 records whose name says "data center". 37 of them tie to a campus on our list and
  locate it. The other 11 are leads we couldn't confirm. The report's count used neither source.
- **Ecology's three water rights come back exactly from the open data.** They are G3-QB0044(B) (H5 Data Centers
  Quincy, 227.5 acre-feet a year) and G3-QB1219(G) and G3-QB1313(D) (Hyscale Data Centers Quincy, 55 each). The
  two Hyscale rights serve one campus, so two campuses hold a consumptive right of their own, as the report's
  findings say.
- **There are four more active operator records:**
  - Sabey (G3-30623, Quincy, 16,000 gal/min) and TierPoint (G3-30604C, Liberty Lake) hold heat-exchange rights.
    They return the water, so 0 acre-feet is consumed.
  - Vantage has a pending application for 300 acre-feet in Quincy (G3-QB1724, accepted 2017).
  - Microsoft has an irrigation right temporarily donated to trust water (CG4-31064@1). It doesn't serve a data
    center.
  - Microsoft, Yahoo and Intuit each changed their Quincy Basin commercial/industrial permits to irrigation
    between 2014 and 2018.
- **Water for the 56 operating campuses:**

  | Water source | Campuses |
  |---|---:|
  | A municipal or district supplier, from a source or a DOH service area | 35 |
  | Own consumptive right (both are also inside Quincy's service area) | 2 |
  | Own heat-exchange right only (also inside a supplier's area) | 2 |
  | Located but outside any Group A system: Serverfarm TiTAN and WeHash, both near Moses Lake | 2 |
  | Not located, so unresolved | 15 |

  All 8 Quincy campuses sit inside the City of Quincy's service area, and 9 operating campuses have a supplier
  named in a source. The supplier being known doesn't mean the volume is: the City of Quincy and the East
  Wenatchee Water District didn't give Ecology numbers, and nothing here adds them.
- **The six markets #337 missed hold no operating campus** (`results/tracker_markets.csv`, notebook section 6).
  Data Center Map lists 7 facilities in Walla Walla, 5 in Prosser, 2 each in Pasco, Yakima and Bellingham,
  and 1 in Everett. The Walla Walla and Prosser listings we could read are two planned campuses we already
  list: Amazon's Attalia site and Atlas Agro's at 2100 Horn Rapids Road in Richland, which Data Center Map
  files under Prosser. Most of the rest are rooms or suites run by carriers and ISPs. We added six that
  have their own record: Franklin PUD's colocation room in Pasco, Lunavi's and CSS Communications' suites in
  Bellingham, and Ziply Fiber's central offices in Everett, Kennewick and Yakima. Only Franklin PUD's page
  confirms that its room is in service, so the other five count in the middle bound but not the low one. We
  found nothing beyond directories for Walla Walla's four small listings (Vivio's two sites, PocketiNet,
  Fusion Connect).
- **OpenStreetMap mostly agrees with the list** (`results/osm_unmatched.csv`). QLever answered this time. OSM
  has 76 data-center features in Washington, and 63 of them lie within 1.5 km of a listed campus. 25 of our 50
  located campuses have one. That OSM tie gives Digital Fortress's downtown Seattle site its second record, so
  the low bound rises from 39 to 40. No listed campus explains the other 13 features, and none is clearly a
  missed operating campus:
  - Four unnamed buildings beside Pangborn airport in East Wenatchee. These are probably the Salcido or Giga Watt
    sites we list but couldn't locate.
  - One unnamed building west of Quincy's Port Industrial Way.
  - Four Cogent Communications buildings (near Everett, Spokane, Wenatchee and Tacoma) and a Comcast building in
    Seattle. These are likely network sites.
  - Iron Mountain near Spokane, the Norma Beach cable landing station, and a point tagged "4421.io", which is a
    website.
- **Puget Sound: there is no second record to find.** The Puget Sound Clean Air Agency's Regulation I
  exempts standby generators run under 500 hours a year from construction approval, and leaves emergency
  engines out of its registration triggers. It publishes no registration list. We searched 1,901
  documents in its online document center and found no data-center permit. EPA's ICIS-Air lists 423
  facilities under PSCAA, and none is a data center. Only a public records request could show more.

**Cost:** $0. Every source is free; no model or paid service is used. A first run downloads about 100 MB and takes under a minute; a cached run takes about 10 seconds.

## How to run

```bash
./run.sh
```

This needs [uv](https://docs.astral.sh/uv/). It runs `notebook.py` as a script and writes `results/`. Downloads are
cached in `~/.cache/wa-data-center-water` (set `WADC_CACHE` to move it; `WADC_RESULTS` moves the results). To read
the notebook with its tables: `uv run marimo edit notebook.py`. The notebook also reads
`../us-substations-verified/dataset/us_substations.csv` from this repo.

## Data

| Source | What we take |
|---|---|
| `facilities.csv` (ours) | 78 campuses, hand-built in December 2026. Each row has a source URL and a quote: operator pages, Ecology permits, county and city permits, press, and five rows that rest on a tracker |
| Ecology [air-quality data-center page](https://ecology.wa.gov/air-climate/air-quality/data-centers) | Air approval orders, copied into `facilities.csv` |
| Ecology Facility/Site, `WAECY_Geoservices/ECY` (ArcGIS) | Facility IDs, coordinates, and records named "data center" |
| Ecology Water Rights, `WAECY_Geoservices/WR` (ArcGIS) | Tracking-system rows (layer 10) and places of use (layer 6) |
| DOH [Drinking Water Service Areas](https://services8.arcgis.com/rGGrs6HCnw87OFOT/arcgis/rest/services/Drinking_Water_Service_Areas/FeatureServer) | Group A current service areas |
| Census Bureau geocoder | Points for street addresses not otherwise located |
| OpenStreetMap through [QLever](https://qlever.dev) | `telecom=data_center` / `building=data_center` features, as an independent check |
| Census Bureau [cartographic state boundaries](https://www2.census.gov/geo/tiger/GENZ2023/shp/) (2023, 1:500k) | Washington's outline, to clip the OSM features |
| EPA [ICIS-Air bulk download](https://echo.epa.gov/tools/data-downloads) | Washington air facilities and the local agency that reports each one |
| [PeeringDB](https://www.peeringdb.com/api/fac) | Addresses and points for carrier colocation sites; copied into `facilities.csv` |
| Tracker pages (Data Center Map, Cleanview, Baxtel), read 2026-12-16 | Totals and Data Center Map's counts by market, typed into the notebook |

We keep only organisation names from the water-rights table, which also holds private individuals.

## What didn't work, and what this doesn't show

- **The OpenStreetMap query in #337 could never have worked.** It asked QLever for features intersecting
  Washington's OSM relation, and QLever's current OSM build answers that with zero rows. The 429s hid this. We
  now pull every data-center feature in the world and clip to the Census Bureau's Washington boundary. QLever
  still refuses queries (HTTP 429) for much of each hour from our shared egress; this run got through. Overpass
  mirrors timed out. Overture has no usable data-center layer.
- **Power utility: dropped.** HIFLD Next's Electric Retail Service Territories put Seattle and Kent campuses in
  "City of Milton" territory, because its polygons are partly built from whole counties. It can't name a campus's
  utility.
- **15 operating campuses have no location.** These are eight Salcido crypto sites, three Colocation Northwest
  suites, and the Charter, Rocky Beach and RS Manager air permits. So we can't place them in a water system.
- **Planned campuses are thin.** Six Klickitat County rows are interconnection-queue entries or proposals, not
  projects.
- **Some rows may be the same campus.** In Tukwila, Centersquare SEA1, DataBank SEA2, Digital Fortress and EdgeConneX
  sit on or next to Sabey's Intergate.Seattle. We keep them as separate operators' facilities.
- **Water volumes.** A right's acre-feet is a ceiling, not use. Ecology's reported use, the city's billing records
  and construction water are not in any open layer we found.
- **Seattle colocation may still be undercounted.** We hoped the Puget Sound Clean Air Agency's generator
  records would add campuses, but it publishes none (see Result). We didn't make a public records request.
- **Data Center Map's names came from search-engine copies of its pages.** The site refused our requests
  (HTTP 429, then 403), so we couldn't read its market lists in full.

## Files

- `notebook.py`: the marimo notebook. It covers the question, each step, and the results.
- `facilities.csv`: our named list (input).
- `results/wa_data_centers.csv`: one row per campus, with location source, water system, own rights and water class.
- `results/operator_water_rights.csv`: every tracking-system row held by a data-center operator.
- `results/osm_unmatched.csv`: OSM data-center features more than 1.5 km from every located campus.
- `results/count.csv`, `water_summary.csv`, `campuses_vs_cleanview.csv`, `tracker_markets.csv`, `summary.md`.

Before building the list we looked at the open lists our earlier spikes used. The Data Center Atlas archive in
`datacenter-substation-distance/` has only two Washington sites (Bitdeer and Keel). PNNL's IM3 atlas is built from
the same OpenStreetMap tag we query (see `data-center-metro-hazard/`).
