# Do the permit, tariff and grid filings for one data center campus agree on its megawatts?

Issue [#346](https://github.com/fulton-ring/agent-content-demos/issues/346). We took 18 data center campuses and read the megawatt figure from each kind of public record we could find: permit-side records (county, city and state approvals, including air permits), utility records (service agreements and the state commission dockets around them) and grid records (PJM planning slides, TVA board resolutions). For every figure we kept the MW, the date, the page and a verbatim quote. The notebook downloads every document again and checks that each quote is on its cited page. It then compares the figures for each campus, across kinds of record.

## Run it

```bash
./run.sh
```

You need [uv](https://docs.astral.sh/uv/). The run takes about a minute. It downloads the tracker CSV and the 40 cited documents into `~/.cache/datacenter-megawatt-filings` (override with `DCMW_CACHE`) and writes `results/`. Nothing is committed except the URLs and quotes in `sources.csv`.

- `notebook.py`: the marimo notebook, which reads top to bottom. Open it with `uv run marimo edit notebook.py`, or read `results/notebook.html`.
- `sources.csv`: one row per figure (campus, kind, what it measures, MW, year reached, date, URL, page, quote, note).
- `results/`: `figures_checked.csv` (each figure with its quote check), `pairs.csv`, `pairs_by_kinds.csv`, `campuses.csv`, `agreement.csv`, `tracker_base_rate.csv`, `run_log.txt`, `screenshot.png`.

## Results (from the run on 2026-12-19)

**Permits rarely state megawatts.** The [Data Center Permit Tracker](https://datacenterpermittracker.com/) publishes its rows as `data.csv`. Only 14 of its 299 US rows (4.7%) give MW, and 8 of those 14 are backup-generator ratings. Acreage (65 rows) and floor area (57) are more common. The exceptions are records that a state requires to give MW: Georgia's Development of Regional Impact forms, whose MW field says "TBD is not an acceptable answer", and Pennsylvania DEP's December 2026 consent orders with Amazon.

**Few campuses appear in two kinds of record.** The issue asked for 10 to 15. We found **10 of 18 campuses in at least two kinds of record, and 3 in all three**: Amazon Salem Township PA, Amazon Falls Township PA and xAI Colossus 1 in Memphis. All 40 quotes were found on their cited pages, and one row (a PILOT term sheet with no MW) has nothing to check.

**Agreement.** The notebook makes 31 pairs of figures from different kinds of record:

| | pairs |
|---|---:|
| Load against load, so comparable | 15 |
| Agree (within 2%, or inside a stated range) | 7 (47%) |
| Differ because one figure is a phase or increment | 4 |
| Differ, with records giving different target years | 3 |
| Differ, unexplained | 1 |
| Not comparable (turbines, supply built, acres, no MW) | 16 |

By kind of record:

| | agree | phase | date | unexplained | not comparable |
|---|---:|---:|---:|---:|---:|
| grid vs utility | 4 | 2 | 0 | 0 | 2 |
| permit vs utility | 3 | 0 | 1 | 1 | 9 |
| grid vs permit | 0 | 2 | 2 | 0 | 5 |

**Causes of the differences.**

- **Utility and grid figures never contradict each other.** That is expected, because the utility writes both from the same service request. Their 2 differences are both phases: TVA approves xAI's power in 150 MW increments, while MLGW gives the 300 MW total. Timing can still differ. PJM shows Muskie's 1,000 MW "by Q4 of 2028", but Kentucky Power's agreement ramps from 100 MW in October 2028 to 1,000 MW in October 2029.
- **Where the permit side states a load, it is the largest figure.** The Pennsylvania DEP orders give projected peak demand of 1,502 MW at Salem (by 2033) and 713 MW at Falls (by 2029). The PUC and PJM records give 1,440 MW and 600 MW. Salem's gap lines up with a later target year. Falls' 113 MW gap is the one difference that nothing in the records explains.
- **Most pairs are not comparable at all.** Air permits rate turbines: 1,330 MW of on-site generation at Stargate Abilene, against 1,200 MW of grid load in the developer's filing at the Texas PUC. Utility dockets for Meta Hyperion (LA) and Google West Memphis (AR) give the generation or batteries built for the campus and redact the load.

The hypothesis was "gaps, largest at the permit stage". It holds only in part. The permit stage mostly says nothing in MW. When it does say something, the figure runs higher and later than the utility's.

## What didn't work

- **Matching Georgia.** The Georgia DRI forms state MW, but Georgia Power's large-load reports to the PSC redact city and county. That leaves Project Indo, 75 South, ATL80 and QTS Blakely with one kind of record each.
- **Downloads.** Some state portals refuse scripted downloads, and some local records are scans with no text:
  - Wisconsin PSC and Minnesota eDockets return 403 or a bot challenge. This kept Microsoft Mount Pleasant, Vantage Port Washington and the Meta and Google campuses in Minnesota out of the table.
  - Saline Township MI and Greenup County KY block downloads.
  - Boyd County KY minutes and Salem Township PA zoning approvals are scans with no text.
- **Customer names.** PJM slides never name the customer. Tying a PJM need to a campus rests on place, size and dates, and for Muskie on Kentucky Power's testimony. Microsoft Granger and both Amazon PA campuses are matched by inference.
- **Bot blocks in the downloader.** DocumentCloud's direct link returns 403, so we use its S3 mirror. Tucson's site rejects a browser User-Agent, so the downloader tries a plain request first.
- **Missing records.** Meta Hyperion has no local record with MW. Stargate Abilene's city and county abatement records give acres only.

## What this doesn't show

- **Not a sample.** These are campuses whose records we could download and read, not a random sample. Ten campuses can't give a rate for the industry.
- **Not every figure.** One or two figures per record, not every number in the record.
- **Hand classification.** `measure` and `by_year` are our reading of each quote, and `notes` says why. The notebook checks that each quote exists on its page, not that our reading of it is right.

## What we looked at first

- [Data Center Permit Tracker](https://datacenterpermittracker.com/) `data.csv`: it is used directly as the base rate.
- The Halcyon Large Load Tariff Tracker: its rows are behind a sign-up, so it isn't used.
- PJM ER27-522: it defines a Large Load (50 MW at one site) but names no campus, so it isn't used.
- Quote matching uses [rapidfuzz](https://github.com/rapidfuzz/RapidFuzz), and PDF text comes from [pypdfium2](https://github.com/pypdfium2-team/pypdfium2).
