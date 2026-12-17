# Can we build an agent-native Wayback Machine from free archives?

An agent evaluated "as of" a past date should see only the web as it was then, so it can't
find answers published later. This spike builds the smallest version on free public archives.
It gives an agent two tools, `search(query, as_of)` and `fetch(url, as_of)`. Each returns only
pages captured on or before `as_of`, with the capture timestamp. The spike then measures
coverage, latency, how often the obvious APIs leak the future, and whether date-locked answers
differ from today's.

Issue: [#334](https://github.com/fulton-ring/agent-content-demos/issues/334).

## Run it

```bash
./run.sh
```

You need [uv](https://docs.astral.sh/uv/) and network access. No keys and no paid services. It took
21 to 26 minutes (two runs, 2026-12-16 and 2026-12-17) and writes `outputs/coverage.csv`, `outputs/qa.csv` and
`outputs/last-run.txt`. To read it as a walkthrough, run `uv run marimo edit wayback_as_of.py`.
For a quick try on 2 URLs instead of 15, run `WAYBACK_URL_CAP=2 ./run.sh` (about 8 minutes, mostly
the ten questions). Other settings: `WAYBACK_PAUSE_S` (0.5 s between requests),
`WAYBACK_TIMEOUT_S` (30) and `WAYBACK_OUT_DIR`.

## What we looked at first

- **Paid point-in-time search already exists.** General Reasoning's
  [BackSearch](https://www.gr.inc/releases/introducing-backsearch) costs $10 per 1,000 searches
  and gates on crawl date. [Parallel Lookback, Exa Snapshot, Perplexity Time Machine and
  Keenable](https://parallel.ai/articles/point-in-time-search-apis.md) do the same. None is free.
  Parallel reports zero confirmed leaks in 224,550 results, from its own benchmark.
- **Date filters on ordinary search leak.** On 393 forecasting questions, Google's `before:`
  filter returned post-cutoff leakage for 71% and the answer itself for 41%
  ([El Lahib et al. 2026](https://arxiv.org/abs/2602.00758)).
- **Free building blocks.** The Internet Archive's
  [Availability API](https://archive.org/help/wayback_api.php) returns the *closest* capture
  and its CDX API lists captures by URL. Memento (RFC 7089) and the TimeTravel aggregator also
  return the closest capture. Common Crawl has one CDX index per crawl. All of these look up URLs;
  none searches text. [Arquivo.pt](https://github.com/arquivo/pwa-technologies/wiki/Arquivo.pt-API),
  the Portuguese web archive, has a CDX API with `to` dates and a free **full-text search that
  takes a `to` date**. It is the only free date-limited full-text search we found, and it also
  holds English pages.

So `search` runs on Arquivo.pt's text search. `fetch` asks a CDX index for the newest capture on
or before the date. Both check every timestamp before returning anything.

## Where the data comes from

Everything is fetched at run time: Arquivo.pt's text search, CDX and extracted-text endpoints;
the Internet Archive's Availability and CDX APIs; Common Crawl's index. Nothing is committed but
the result tables in `outputs/`.

## Results (run of 2026-12-16, from a clean checkout)

**Coverage and latency.** 15 well-known URLs at 5 dates (2008 to 2024 on 1 January), 75 pairs
per backend (`outputs/coverage.csv`):

| backend | answered | capture on or before the date | closest capture was *after* the date | median s | p90 s |
|---|---:|---:|---:|---:|---:|
| Wayback Availability API (closest) | 75 | 28 | **41** | 1.42 | 4.51 |
| Wayback CDX (on or before) | 0 | 0 | – | 46.9 | 46.9 |
| Arquivo.pt CDX `closest=` | 75 | 35 | **40** | 0.89 | 1.18 |
| **Arquivo.pt CDX, `to` + newest first** | 69 | **63** | 0 | 1.15 | 4.38 |
| Common Crawl index (on or before) | 0 | 0 | – | – | – |

- **Our `fetch` found a capture on or before the date for 63 of 75 pairs (84%).** That rises
  from 5 of 15 URLs in 2008 to all 15 from 2016 on. Six lookups (BBC News, the New York Times,
  gov.uk and epa.gov home pages in 2008 or 2012) got no answer after three 30-second tries:
  sorting a busy URL's long history newest-first times out.
- **Closest-capture APIs hand back the future.** Asked for the capture nearest a date, the
  Wayback Availability API returned a later capture for 41 of 75 pairs. Most were hours or days
  later, but 15 were more than a day later, 6 more than a month and 2 more than a year. Arquivo.pt's
  `closest=` did the same for 40 pairs, 16 of them more than a year later. Example: asked for
  `en.wikipedia.org/wiki/Burj_Khalifa` as of 2008-01-01, the Availability API returns a capture
  from 2010-01-07. The tower wasn't called Burj Khalifa until 4 January 2010. An as-of tool built
  on "closest" leaks without anyone noticing.
- **The Internet Archive's CDX and Common Crawl's index weren't reachable from our cloud
  sandbox.** `web.archive.org` reset every connection (3 tries each, then we stopped calling it).
  `index.commoncrawl.org` answered twice during setup and then reset every index lookup (the crawl
  list loaded in some runs). `archive.org/wayback/available` worked throughout. They may work from another
  network; we didn't measure them.

**Ten known-answer questions** (`outputs/qa.csv`). Each runs the same query through `search` twice:
once locked to the past date, and once limited to pages captured since 2025-01-01 as a stand-in for
today's web. A deliberately simple reader counts mentions of the two candidate answers in the top
five pages' text.

- **Date-locked search gave the as-of answer for 10 of 10.** It never returned the later answer.
  Examples: Gordon Brown as UK prime minister on 2009-06-01, Steve Ballmer as Microsoft CEO on
  2010-06-01, and Taipei 101 as the tallest building on 2008-06-01. Of the results Arquivo.pt returned, 0 were dated after
  the date, so its `to` filter held.
- **Answers differed between locked and recent search for 5 of 10.** Those were UK prime minister,
  US president, UN Secretary-General, Pope and tallest building. For the other 5 the *recent*
  pages still mentioned the old answer more: Steve Jobs, Ballmer, Eric Schmidt, Blatter and
  Sócrates dominate retrospectives. That is a limit of the counting reader and of Arquivo.pt's
  Portuguese-heavy index, not a leak.
- **Latency:** a search call takes a median 2.3 s (max 3.9 s) before reading page text. A CDX
  lookup takes about 1 s.

## What didn't work

- The Internet Archive CDX and Common Crawl index were unreachable from here (above), so the only
  "on or before" index we measured is Arquivo.pt's.
- Arquivo.pt results vary from run to run. Our 2-URL test run an hour earlier found no Ban Ki-moon
  mentions for the locked UN question; the full run found 10. Extracted-text calls sometimes come
  back empty, so per-question counts move even though the locked answers held at 9 or 10 of 10.
- Coverage of exact URLs before 2010 is thin (5 of 15 in 2008), and Arquivo.pt's full-text index
  favours Portuguese sites.

## What it doesn't show

- It doesn't stop a model from recalling later facts from its own training data. The date lock
  covers what retrieval hands the agent, so pick a model whose cutoff predates `as_of`.
- A capture dated before `as_of` is safe, but a page's own claimed publish date is not checked. We
  gate on capture time only, as BackSearch does.
- Ten questions and 15 URLs are a smoke test, not a benchmark. No LLM agent was run; the reader is a
  mention counter.

## Reproducibility

A second full run (the notebook exported to HTML an hour later) gave the same headline counts (a third run on 2026-12-17 matched them too; latency percentiles varied, with the Arquivo.pt `fetch` p90 between 4 and 18 s, so trust the medians):
10 of 10 locked answers, 5 of 10 differing, 63 of 75 on or before the date, and Arquivo.pt
`closest=` later for 40. The Wayback Availability API's count moved from 41 to 39 (28 to 27 on or before, 41 to 44 after across runs), because its
closest capture changes as captures are added. The screenshots are from that second run.

![Coverage per backend](screenshot-coverage.png)
![First ten rows of the answers table](screenshot-answers.png)
