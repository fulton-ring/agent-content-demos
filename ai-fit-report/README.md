# AI fit report from a company's public site

**Question.** Can a report built only from a company's public site and job posts name the three tasks AI
could take on first, what a person checks and a rough cost, well enough that an owner wants to talk?

**Short answer from three companies.** The facts hold up, and the tasks look specific. But the tasks
mostly restate the job post, and 3 of the 9 propose something the company's own software already sells.
No model check caught that. As written, the report is better as call prep than as something to send.

## What it shows

[`report.py`](report.py) is a marimo notebook that reads top to bottom. For three real, public,
owner-led companies in different industries (none of them a prospect), it:

1. fetches the homepage, two site pages and a current job post (text plus the other sites each page links to);
2. has a writer model (Claude Sonnet 5.6 on OpenRouter) write the report as a typed object: three tasks,
   each with what the AI does, what a person checks, rough cost, a verbatim quote and URL for every fact,
   and labeled assumptions, plus questions for the call;
3. checks every quote against its page by string matching, with no model;
4. has a checker from another family (Gemini Helium) split the report into claims, mark each one
   supported, assumption or unsupported, and run Ideas tests 2 to 7 from the Prospecting page;
5. writes a baseline list from the industry name alone and asks whether each task is just that baseline;
6. writes [`review/findings.csv`](review/findings.csv) (one row per claim and per task) for a person to mark.

The reports are in [`output/`](output/): [distributor](output/plumbing-hvac-distributor.md),
[bank-audit CPA firm](output/bank-audit-cpa-firm.md), [property manager](output/apartment-property-manager.md).
[`output/report.html`](output/report.html) is the notebook with its outputs, readable without Python.

## Run it

```bash
./run.sh            # needs uv; reuses saved model answers in runs/, so no API key is needed
REFRESH=1 ./run.sh  # calls the models again (needs OPENROUTER_API_KEY, about $0.55)
```

It fetches the public pages each time (they aren't committed) and prints every number below to
`output/run_output.txt`. To try other companies, point `COMPANIES_FILE`, `RUNS_DIR`, `OUT_DIR` and
`REVIEW_FILE` at your own files. Held prospects can be run this way locally; don't commit them.

## Data

Public pages only, fetched at run time: a family-owned plumbing and HVAC distributor (its BambooHR
inside-sales post, dated 2026-11-16, and its showroom site), a CPA firm that audits banks (its
Operations Officer post and site), and an apartment property manager (its BambooHR bookkeeper post,
dated 2026-12-16, and its site). Company names appear because their pages are public. People's names
are kept out of the reports and the review file.

## Results (from `output/run_output.txt`)

| | Distributor | CPA firm | Property manager |
|---|---|---|---|
| Pages read | 3/4 (main site blocked) | 4/4 | 4/4 |
| Quotes found on the cited page | 7/7 | 8/8 | 9/9 |
| Task quotes that come from the job post | 5/5 | 3/5 | 5/6 |
| Claims the checker marks supported / assumption / unsupported | 15 / 13 / 4 | 17 / 13 / 3 | 18 / 14 / 1 |
| Ideas tests 2 to 7 passed (checker) | 17/18 | 17/18 | 18/18 |
| Tasks not in the industry-only list | 2/3 | 2/3 | 2/3 |
| Writer: seconds and cost per report | 15.4 s, $0.036 | 16.3 s, $0.038 | 18.2 s, $0.040 |
| All four calls with checks: seconds and cost | 127 s, $0.19 | 126 s, $0.19 | 111 s, $0.18 |

Agent pre-review in the review file (the agent that built this read each claim against the pages;
this is not the founder review):

- **Factual claims correct: 50/58 (86%).** The agent agreed with the checker on every claim. The 8
  wrong ones are details the writer filled in as fact: "reviewers decide risk ratings", "the firm has
  recorded walkthroughs", "regional managers", "warranty claims include photos".
- **Tasks specific to the company: 6/9.**
- **Tasks not already sold by software they use: 6/9.** This is the finding that matters most. The CPA
  firm's "Client Portal" button goes to Suralink, which sells a Document Prescreen Agent that checks each
  upload against the request list. That is the firm's task 1. The property manager's resident login
  runs on AppFolio, which sells Smart Bill Entry (reads and codes invoices) and Bank Feed (auto-matches
  most bank lines). Those are its tasks 1 and 2. The writer named both systems but only hedged with an
  assumption, and the checker passed "not already done" on all three.

Spike spend on OpenRouter: about $1.40 of the $5 cap, including the text-only run and a discarded
checker run.

## What didn't work

- **Text extraction drops links**, and with them the systems a company runs on. The first, text-only
  run never saw Suralink or AppFolio. That run is kept in [`runs-text-only/`](runs-text-only/) and
  [`output-text-only/`](output-text-only/). Adding each page's outbound link hosts fixed it.
- **Models don't know what vendors sell.** Spotting the overlap took a search of Suralink's and
  AppFolio's own product pages. A vendor-feature lookup step is the obvious next piece.
- **The distributor's main site** is behind a bot check that a plain fetch and a headless Chromium both
  failed to pass, so its report rests on the job post and the showroom site.
- **The checker varies between runs.** Rerunning it on the same reports moved its unsupported count
  from 10 to 11 (text-only run). Treat its counts as a screen, not a measurement.

## The questions the issue asked

- **Is public information enough?** For correct facts, yes: every quote was found on its page. For
  *useful* tasks, only partly. The job post carries most of it (13 of 16 task quotes come from the post),
  so the report turns the post's duties into tasks. That is what the card's evidence against predicted.
  The site adds the summary and, with links, the systems they run on. And knowing their systems is
  exactly what exposes the "already sold by their vendor" problem.
- **Does sending it remove the reason to talk?** The report gives away the call's free offer (the
  three-task list). Its strongest part is the questions it can't answer: volumes, which steps their
  software already handles, who approves. Our read, for founders to decide: don't send it whole. Use it
  as call prep, or send only the first task with the one question that decides it.
- **Format and build cost.** A one-page Markdown report. Building the notebook took one working session.
  Each report costs about $0.04 and 16 seconds to write, or $0.18 and 2 minutes with the checks.
  The person-hours go into the vendor check and the review, not the writing.
- **Ideas tests.** 1 (verified): 24/24 quotes found. 2 (not already done): fails on 3/9 tasks in the
  agent review, though the checker passed it 9/9. 3 to 7: the checker passed 43/45 (with test 2 passing 9/9, tests 2 to 7 are 52/54, as in the table). 8 (specific): 6/9 tasks
  were not in the industry-only list (by the checker's comparison), and 6/9 by the agent review.

## What it doesn't show

- Whether an owner replies. That needs sending, and `reviewer_would_talk` is a founder's guess until then.
- Held prospects: the issue keeps them out of a public repo. Running them locally is one command.
- A founder's review: the `reviewer_*` columns in `review/findings.csv` are empty until one fills them in.
- Same-industry companies, which would be a harder test of whether the pages add anything.

## What we looked at first

`trafilatura` for page text, BambooHR's public `<post>/detail` JSON for posts its pages draw with
JavaScript, Pydantic AI's OpenRouter provider for typed output and its reported cost, and `rapidfuzz` for
quote matching. We tried Playwright on the blocked site and dropped it when that failed too. Everything
else is about 880 lines in the notebook.
