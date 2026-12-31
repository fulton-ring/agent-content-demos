# Can FEMA's removed list of pending disaster declaration requests be rebuilt, and how far back?

Issue [#375](https://github.com/fulton-ring/agent-content-demos/issues/375). FEMA's Daily Operations Briefing carried a table, **Declaration Requests in Process**, listing every request for a disaster or emergency declaration still waiting on the President. It stopped after the October 29, 2026 briefing. We counted how many briefings from 2012 to that date can still be downloaded, read the table out of 2,058 of them with a model and checked it against a hand-keyed answer key, then joined the requests to OpenFEMA.

**In short:**
- **Yes, it can be rebuilt.** A copy of 87% of the 5,416 briefings from 2012 to October 29, 2026 can still be downloaded, and 91-100% of every year from 2014 on. Most come from disastercenter.com, which has kept them since 2013. 2012-2013 is thin (15-27%).
- **The table reads cleanly.** All 194 rows in a 28-briefing answer key came out right (requester, request date, type, appeal, printed outcome). It cost $1.33 for all 2,058 briefings read.
- **OpenFEMA alone is enough for decided requests.** Its `declarationRequestDate` agrees with the briefing within 3 days for 96% of decided original requests. What the list adds is the requests still waiting on a given day, and the requests that left it with no OpenFEMA record (23 here).
- **POLITICO's split is in the same direction but doesn't reproduce exactly.** For requests filed January 20, 2025 to March 23, 2026 and decided by March 23, we get 81-86% approved for Republican-led states and 25-38% for Democratic-led states, against POLITICO's 89% and 23%. Only 8-12 Democratic-led requests had been decided, so one request moves the rate by 8-12 points.

**disasterdata.io doesn't make this redundant.** Its [Declaration Tracker](https://disasterdata.io/declaration-tracker) reads the table out of the 69 briefings it archived (July 19 to October 29, 2026) and tracks 81 requests filed since March 25, 2026. Everything before that is new here. The tracker and this rebuild agree on the two requests still waiting today (Tennessee's appeal of October 12 and New York's request of October 27).

Read the notebook top to bottom: [`pending_declarations.py`](pending_declarations.py) (`uv run marimo edit pending_declarations.py`, or read it as plain Python).

## Run it

```
./run.sh
```

You need [uv](https://docs.astral.sh/uv/). Every model answer is committed in `answers/briefings/`, so a run makes no model calls and needs no key. It still downloads the Data Liberation Project's link log, disasterdata.io's sitemap and two OpenFEMA datasets (about a minute) into `output/` (set `FEMA_PENDING_OUTPUT_DIR` to change that). Results go to `results/`. To read a briefing again, delete its answer, set `OPENROUTER_API_KEY` and run: the notebook downloads that PDF from GovDelivery and calls Claude Haiku 5.5. Reading all 2,058 from scratch downloads about 5 GB, one PDF at a time, and keeps only the table page's text.

[`collect_sources.py`](collect_sources.py) made the two lists in `sources/` on 2026-12-27. The machine this was built on couldn't reach web.archive.org or disastercenter.com, so the script drives a browser (`BROWSER_CDP_URL` for a remote one). You don't need to run it; it skips years it already has.

## Where the briefings are

FEMA emailed the briefing through GovDelivery. Each PDF sits at `content.govdelivery.com/attachments/USDHSFEMA/<date>/file_attachments/<id>/<name>.pdf`, and the links still work, but the `<id>` can't be guessed and FEMA never published an index. Briefings with a copy, from [`results/coverage_by_year.csv`](results/coverage_by_year.csv):

| Year | Days | disastercenter.com | GovDelivery link known | Any copy |
|---|---|---|---|---|
| 2012 | 366 | 0 | 55 (Wayback) | 55 (15%) |
| 2013 | 365 | 54 | 52 (Wayback) | 98 (27%) |
| 2014-2018 | 1,826 | 1,775 | 517 (Wayback) | 1,780 (97%) |
| 2019-2021 | 1,096 | 1,070 | not collected | 1,070 (98%) |
| 2022 | 365 | 346 | 94 (DLP, from Sep 29) | 349 (96%) |
| 2023-2026 (to Oct 29) | 1,398 | 1,302 | 1,340 (DLP) | 1,386 (99%) |
| **All** | **5,416** | **4,547** | **2,058** | **4,738 (87%)** |

- **disastercenter.com** has its own copy of nearly every briefing since 2013, one archive page a year. 4,547 links answered HEAD with a PDF.
- **The Data Liberation Project** ([fema-daily-ops-email-to-rss](https://github.com/data-liberation-project/fema-daily-ops-email-to-rss)) has logged every briefing email's GovDelivery link since September 29, 2022 (DLP in the table).
- **The Wayback Machine** saw 52-165 briefing links a year in 2012-2018. Its index for 2019-2022 wasn't collected: the browser service we used ran out of free minutes. Those years are covered by disastercenter.com anyway.
- **disasterdata.io** has archived each briefing since July 19, 2026 (69 up to October 29).

This run reads the 2,058 briefings with a GovDelivery link, the copy FEMA sent. So the rebuilt request list covers 2012-2018 in patches and September 2022 to October 2026 nearly daily. The disastercenter.com copies would fill 2014-2022; reading them is [split off as a sub-issue](#what-it-doesnt-show).

## Reading the table

Step one needs no model. The table is born-digital, so we keep the text of each page whose text layer says "Requests in Process". Step two gives that text to Claude Haiku 5.5 (OpenRouter, temperature 0) with a fixed Pydantic schema: requester, incident, type, appeal, request date as printed, and the outcome printed on the row. Python then adds the year to dates printed without one.

**Answer key** ([`answer_key.json`](answer_key.json)): every row of 28 briefings, two each from 2012, 2013 and 2022 and three a year from 2023 to 2026, drawn with `random.Random(375)`, plus two a year from 2014 to 2018 drawn with `random.Random(386)` from briefings with a table page ([#386](https://github.com/fulton-ring/agent-content-demos/issues/386); this brings in the 2017-2018 layout with IA/PA/HM columns, which the schema doesn't read). It was keyed by eye from the rendered page images, not from the text the model read, by the AI worker, and not checked by a person.

| | Result |
|---|---|
| Key rows found (same requester and request date) | 194 of 194 |
| Extra rows | 0 |
| Type, appeal flag and printed outcome right | 194 of 194 each |
| Briefings exactly right | 28 of 28 |
| Printed count read | 24 of 28 (the model returned none on 4; the rows were still right) |
| Model cost, all 2,058 briefings | $1.33, about 4 s each |

65 briefings (all 2012-2015) have no page that names the table: those editions left the slide out.

## Joined to OpenFEMA

The 18,123 rows group into 996 requests (one per requester, type, appeal flag and request date, with its first and last day listed). State and territory requests are matched to OpenFEMA's **Disaster Declarations Summaries** and **Declaration Denials**. Originals are matched by request date within 3 days. Appeals are matched by decision date, because OpenFEMA overwrites a request's date when its appeal is decided. Tribal requests (136) aren't joined, nor 23 rows where the model found no DR or EM type.

- **OpenFEMA's request date matches the briefing's** for 723 of 752 decided original requests (96%). Where the briefing marked an original approved or denied, OpenFEMA agrees on 467 of 477. The 7 marked denied that OpenFEMA shows as declared are mostly denials later won on appeal. Appeals match badly: 17 of 24.
- **Waits got longer.** Median days from request to declaration, by year requested: 7-14 in 2012-2018, 6 in 2022, 14 in 2023, 16.5 in 2024, 34 in 2025, 25 in 2026. Turndowns took 15-67 days in 2012-2018 and 46-104 days since 2022 (`results/wait_days_by_year.csv`).
- **More requests waiting at once.** The median number pending on a briefing was 2-6 in 2012-2018, 9-11 in 2023-2025 and 18 in 2026, with a peak of 30 (`results/pending_per_briefing_by_year.csv`).
- **On October 29, 2026, 14 requests from 10 states and 3 tribes were waiting** (`results/pending_at_removal.csv`). That matches the senators' December 9 letter ("ten states and three Tribes"). By today, 4 of those state requests had no OpenFEMA outcome, including Nebraska's appeal filed August 31.
- **23 requests left the list with no OpenFEMA record** (`results/no_openfema_record.csv`): withdrawn, folded into another request, or a turndown not yet posted. Only the list shows them.

## POLITICO's 89% and 23%

POLITICO's [March 23, 2026](https://www.politico.com/news/2026/03/23/trump-denies-disaster-aid-for-democratic-led-states-00831199) piece compared requests from states whose governor and both senators are Republicans with states where all three are Democrats. Its [November 5](https://www.politico.com/news/2026/11/05/fema-trump-disaster-aid-data-01151704) follow-up says it was built from the briefings. Major disaster requests by states, filed January 20, 2025 to March 23, 2026:

| Source | Decided by | Republican-led | Democratic-led |
|---|---|---|---|
| Briefings, original requests | Mar 23, 2026 | 24/29 = 83% | 3/8 = 38% |
| Briefings, originals and appeals | Mar 23, 2026 | 25/31 = 81% | 3/12 = 25% |
| OpenFEMA alone | Mar 23, 2026 | 24/28 = 86% | 3/8 = 38% |
| Briefings, originals and appeals | today | 31/37 = 84% | 10/25 = 40% |
| OpenFEMA alone | today | 30/34 = 88% | 7/16 = 44% |
| POLITICO | Mar 23, 2026 | 89% | 23% |

The gap is wide either way. How close the Democratic-led figure lands depends on counting appeals, and on 8-12 decisions. POLITICO didn't publish its list or denominator, so this shows how close a rebuild gets, not whether POLITICO was right. Since March, more Democratic-led requests were approved, which raises the rate to 40-44%.

## What it doesn't show

- **2014 to mid-2022 is mostly unread.** Those briefings are on disastercenter.com but couldn't be downloaded from this machine; the coverage count is from HEAD checks only. On 2026-12-31 the #386 worker's sandbox got 403 from disastercenter.com and couldn't reach web.archive.org either, so reading them is still open ([#386](https://github.com/fulton-ring/agent-content-demos/issues/386)).
- **The key is small and AI-keyed:** 194 rows on 28 briefings, with no 2019-2021 briefing in it (none of those has been read).
- **Party control is ours.** Governor on the request date, senators in the 119th Congress; Virginia counts as Democratic-led from January 17, 2026. POLITICO excluded non-natural disasters and we don't.
- **OpenFEMA moves.** Turndowns post in batches weeks after the decision, so a rerun later will move requests out of "no OpenFEMA record". The OpenFEMA files are downloaded at run time, not pinned.
- **What we looked at first.** disasterdata.io's tracker (above). [Pospisil's dataset](https://johnpospisil.github.io/disaster-aid-politics/data/) and [Rumbach's chart](https://andrewrumbach.com/viz/viz_processing_time.html) compute waits from OpenFEMA alone, which our 96% match supports for decided requests. The extraction reuses the typed-call-and-saved-answer pattern of `fema-nrc-extraction-accuracy/`, which found the text layer reliable on born-digital FEMA pages, so we didn't send images.
