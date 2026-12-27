# Which NOAA and NWS data products end in the next six months, and can you still get them?

Which federal weather and climate data products have a published end date before mid-2027, and for each one,
does the replacement NOAA names serve the same data, and does a copy exist anywhere else? Issue: #373.

Everything is in one [marimo](https://marimo.io) notebook, [`retirements.py`](retirements.py). It reads top to
bottom: it downloads the two official notice lists, keeps what's dated in the window, sorts it into retirements
and everything else, checks each notice's wording, runs one replacement test per product, looks for copies, and
writes the table.

## Run it

```bash
./run.sh
```

It needs [uv](https://docs.astral.sh/uv/) and internet access, and no key or account. It takes about 2 to 4
minutes and writes:

- `outputs/retirements.csv`: one row per product that ends, pauses or changes access, with the replacement the
  notice names, the test result and its evidence, and the copies found;
- `outputs/summary.json`: every number below;
- `outputs/last-run.txt`: the printed output.

To also download every map on weather.gov/erh/gis (about 210 MB), run `CAPTURE_ERH_DIR=/some/folder ./run.sh`.
`uv run marimo edit retirements.py` opens it with its tables.

## Where the data comes from

All public, read at run time:

- The NWS list of Service Change Notices and Public Information Statements,
  [weather.gov/notification](https://www.weather.gov/notification), and each notice's PDF.
- NCEI's alerts page, [ncei.noaa.gov/alerts](https://www.ncei.noaa.gov/alerts).
- The replacements: NHC's GIS archive, the erh/gis pages and maps, NDFD grids on tgftp.nws.noaa.gov, NWPS Stage IV
  precipitation, SPC outlooks and storm reports, NWS map services (SRFO and FHO layers), NOMADS, the AWS HRRR
  bucket, api.weather.gov, NCEI's Storm Events files, and the legacy and new GOES-R space weather archives.
- Copies: the Internet Archive's [availability API](https://archive.org/help/wayback_api.php), the Data Rescue
  Project portal's full dataset list (`portal.datarescueproject.org/datasets.json`), and HIFLD Next's public
  [STAC catalog](https://hifld.publicenvirodata.org/stac).

The window runs from the run date to 30 June 2027 (`RUN_DATE` and `WINDOW_END` override it). Sorting notices into
kinds is done by hand in one table in the notebook; each retirement carries a quote that the notebook checks
against the notice's own text, and any new notice in the window shows up as "untriaged".

## Results

From the run of 2026-12-26 (`./run.sh`, numbers from `outputs/summary.json`). Cost $0.

**What's on the lists.** 218 NWS notices from 2026; 16 have an effective date in the window. With 6 open NCEI
alerts and 2 pauses that began on 1 December and end inside the window, that's **24 considered**: **8
retirements**, **3 pauses**, **3 access changes** and 10 that add or upgrade something. All 16 quotes were found
in their notices.

| date | product | kind | replacement NOAA names | works? | Internet Archive |
|---|---|---|---|---|---|
| 2026-12-01 to ~2027-05-03 | NHC Atlantic and East Pacific Tropical Weather Discussions | pause | none | **no** | page, 2026-12-06 |
| 2026-12-01, no end date | WPC Hawaii Extended Forecast Discussion | pause | Honolulu Area Forecast Discussion | partial | page, 2026-10-26 |
| 2026-12-31 | GOES-R SEISS legacy access (data.ngdc.noaa.gov) | retirement | Space Weather Portal / S3 archive | yes | lookup timed out |
| 2026-12-31 | NCEI portals and folders during the cloud move | access | none (temporary) | partial | n/a |
| ~2027-01-01 | Tropical Cyclone Surface Wind Field Graphic | retirement | cone graphic and NHC GIS files | yes | page, 2026-12-23 |
| 2027-01-01 | GOES-R magnetometer legacy access | retirement | Space Weather Portal / S3 archive | yes | lookup timed out |
| 2027-01-01 | High Definition Geomagnetic Model (HDGM, HDGRT) | retirement | Monarch Magnetics (commercial) | **no** | page, 2023-05-01 |
| Jan 2027 | NOMADS moves to nomads.hpc.noaa.gov | access | nomads.hpc.noaa.gov | not yet | n/a |
| 2027-01-20 | Significant River Flood Outlook (SRFO) | retirement | Flood Hazard Outlook | partial | page, 2026-10-29 |
| 2027-01-26 | HRRR/HRRRDAS 08 UTC first-guess files on NOMADS | retirement | the 17 UTC files | partial | listing, 2025-03-24 |
| ~2027-01-26 | Experimental NWS Graphics, weather.gov/erh/gis | retirement | GIS Viewer, NDFD, NWS catalog, WPC | partial | 7 of 20 maps sampled |
| ~2027-02-01 | Central Pacific Tropical Weather Outlook and GIS file | retirement | East Pacific outlook and GIS file | yes | file, 2026-07-14 |
| 2026-12-21 to 2027-02-14 | NCEI Storm Events Database updates | pause | none | partial | listing, 2026-12-24 |
| 2027-03-02 | Older TLS ciphers on 26 NWS hosts | access | newer clients | yes | n/a |

**Retirements: 4 of 8 have a replacement that serves the same data, 3 partly, 1 not at all.** The tests:

- **Wind field graphic:** 36 storms of 2026 are in NHC's GIS archive; the latest advisory checked (EP22, advisory
  35) has initial wind radii, track and wind-swath layers, which is what the graphic drew.
- **GOES-R SEISS:** all 12 legacy GOES-16 SEISS folders are in the new S3 archive, and a sample file is
  byte-identical. The magnetometer folders have already left the legacy directory and are in the new archive.
- **Central Pacific outlook:** the separate GIS archive's newest file is from 1 December 2024; 17 of 40 sampled
  2026 combined files carry genesis areas west of 140°W, with no attribute field missing.
- **erh/gis:** 189 pages, 2,919 map URLs, **2,734 live maps, 211.5 MB**. A full capture took **40 seconds**.
  2,730 of 2,734 maps are drawn from data still published elsewhere (NDFD grids for forecasts, Stage IV for
  observed rain); 4 national maps (altimeter, observed temperatures) we couldn't map. But nobody else publishes
  the drawn maps, and only 7 of 20 sampled map URLs have any Internet Archive snapshot.
- **SRFO → FHO:** no shared fields. SRFO classes areas as possible, likely or occurring over 5 days; FHO gives
  impact levels over day 3 and day 7. Old SRFO maps can't be continued from FHO. The notice doesn't mention the
  SRFO map service (`outlooks/sig_riv_fld_outlk`), which still answers today.
- **HRRR 08 UTC:** today's 08 UTC files are live (all 36 HRRRDAS members); 17 UTC files aren't yet. The AWS HRRR
  bucket holds forecast output, not these first-guess files, so the 08 UTC hour is gone after 26 January.
- **HDGM:** current models come only from a commercial vendor.

**Pauses.** Storm Events: the newest 2026 file was created 19 November and holds 63,151 events through August
2026. SPC's storm reports cover tornado, wind and hail, which are 50% of those events, with 8 columns against
Storm Events' 51 and no deaths, injuries or damage.

**Copies elsewhere.** The Data Rescue Project portal (12,823 datasets) and HIFLD Next (543 collections) hold
**none** of the 11 products. The Internet Archive has a snapshot of 9 of the 11 product pages, but for most
products that's the web page, not the data files behind it.

**Verdict on the argument.** Mostly right. Half the retirements leave a working public replacement. The real gaps
are the erh/gis maps (the data survives, the maps don't, and almost no one has a copy), the geomagnetic model
(now commercial), the flood outlook (a different product, not a continuation), and two pauses. Nobody we checked
holds copies of any of them. The erh/gis maps can be captured in under a minute before 26 January.

## What it doesn't show

- The Internet Archive columns show "error" when archive.org rate-limits the run (HTTP 429); the rest of the numbers don't depend on them. A re-run by the manager hit this and got 0 of 11 pages and 4 of 20 maps instead of the 9 and 7 reported here.

- The Internet Archive's CDX search refused our connections, so we learn only the snapshot closest to the run
  date, not how many there are. Two lookups timed out on every try.
- The Data Rescue Project and HIFLD Next checks are title and description searches; a copy filed under another
  name would be missed.
- The HRRR 17 UTC files can't be tested before 26 January, and the new NOMADS host isn't serving data yet.
- NOAAPort and the NWWS satellite feed (PNS26-63) are proposed for retirement as early as 31 August 2027, outside
  the window, with no named replacement. It's the biggest change on the lists and isn't in the table.
- "Works" means the same fields are published, not the same look, file paths or timing.
- We looked at the two lists the issue names. NESDIS's own notice-of-changes page and NCEI's product pages may
  list more.

## What we looked at first

There's no maintained list of NOAA retirements to reuse: the two agency pages are the source, so the notebook
parses them. It uses httpx, polars, pypdf and pyshp, and the public APIs above rather than scraping where an API
exists.
