# Company brain demo: a staff assistant from a public site plus sample documents

**Question.** Can a staff assistant, built per company from its public website plus a few internal documents we
write in its shape (an SOP, a price list, a project log), show an owner what a company brain would do for them?
Can the support agent demo serve it, and what does it cost per company?

**Short answer.** It answers well, and building one is cheap. Writing the three sample documents and drafting 24
staff questions took about 70 seconds and $0.12 to $0.14 of model calls per company. The sample documents came out
internally consistent, which makes them believable. With the support demo's model and its settings unchanged
(reasoning off), it got **85 to 90%** of the questions right over three runs and fell down on roll-ups. With
reasoning on it got **96%** in all three runs. Every answer but one cited the documents it needed. The support app
can serve it, but not with "a different prompt and page" alone. It also needs reasoning turned on for chat, a way to
carry citations through its streamed text, and a question schema whose sources aren't URLs (see Reuse below).

## Run it

```bash
export OPENROUTER_API_KEY=...   # never committed or printed
./run.sh                        # about 1.5 minutes and $0.50 on OpenRouter (a rerun scores a few points differently, e.g. 88% off and 100% on)
```

`run.sh` runs `build.py` (it skips companies already built; `REBUILD=1` writes new documents and questions, which
then need checking by hand), then `eval.py`, then screenshots the pages with Playwright for Node, if it's installed.
Both notebooks open in marimo: `uv run marimo edit eval.py`.

| File | What it is |
| --- | --- |
| `build.py` | Notebook: writes each company's sample documents and drafts its staff questions; records time and cost |
| `eval.py` | Notebook: asks every question in two settings, grades the answers, checks citations, builds the page |
| `brain.py` | What both notebooks share: document and question shapes, models, loading |
| `staff_prompt.md` | The staff-facing prompt (the support demo's rules, rewritten for colleagues, with citations) |
| `page.html.j2` | The first-minute page template |
| `companies/<slug>/` | `site.md` (stand-in public site), `samples/` (sample documents), `questions.json` (answer key) |
| `results/` | `answers.json` (every answer, grade and note from the reported run), the pages and their screenshots |

## Data

Both companies are **fictional**, because this repo is public and must name no prospect. Ostrander Valve Works is a
320-person valve manufacturer with two plants, standing in for the larger manufacturers on the Company brain play.
Hollis Creek Engineering is an 85-person civil engineering firm, standing in for the professional-services firms. Each
`site.md` stands in for the knowledge base the support demo crawls from a real site. These are 360 to 540 words,
smaller than real crawls (15 to 23 KB).

The sample documents were written by `anthropic/claude-sonnet-5.6`, which saw only `site.md` and a one-paragraph brief
per document. For example: "open order log, 20 to 25 orders, some late, one or two on hold". Code, not the model,
adds the label to the top of every document. The same model drafted 24 questions per company: 4 site facts,
8 single-document lookups, 4 that join two documents, 4 manager roll-ups over the log, and 4 it should decline.
**I checked every expected answer by hand against the documents**: I recomputed each roll-up and fee and counted
each total. One of the 48 needed a fix (Ostrander q23: the documents do say actuators carry the maker's warranty).

## Results (from the clean-checkout run in `results/answers.json`)

Answers come from `deepseek/deepseek-v4.1-flash-1214`, the support demo's model. "Reasoning off" is how that demo runs
it, for fast voice replies. `claude-sonnet-5.6` grades each answer against all the documents and the answer key,
using the support demo's grades (correct, declined_ok, wrong, made_up, unanswered). Citations are checked exactly,
without a model.

| Setting | Accuracy | Wrong or made up | Cites every needed doc | Cites exactly | Median seconds |
| --- | --- | --- | --- | --- | --- |
| Reasoning off, both companies (48) | 85% | 7 | 100% | 90% | 1.2 |
| Reasoning on, both companies (48) | **96%** | 2 | 98% | 92% | 1.2 |

By kind of question (both companies, 8 questions per kind except lookup, which has 16):

| Kind | Reasoning off | Reasoning on |
| --- | --- | --- |
| Site fact | 88% | 100% |
| Lookup in one document | 100% | 100% |
| Joins two documents | 75% | 88% |
| Manager roll-up over the log | **50%** | 88% |
| Should decline | 100% | 100% |

**Run-to-run spread.** I ran the eval three times on the same documents and questions. The overall accuracy was 90%,
90% and 85% with reasoning off, and 96% each time with reasoning on. Which questions missed changed from run to run.
With 48 questions, one miss moves the score 2 points.

**Cost and time per company.**

| | Ostrander Valve | Hollis Creek |
| --- | --- | --- |
| Build: sample documents + draft questions (model time) | 71 s | 68 s |
| Build: model cost | $0.139 | $0.121 |
| Answering 48 questions (both settings) | $0.007 | $0.006 |
| Grading 48 answers | $0.112 | $0.096 |

Answering is about $0.0001 a question, so a visitor's chat costs nothing worth counting. Not counted: crawling the
site (which the support demo pipeline already does) and checking the answer key by hand, which I estimate at
20 minutes per company for a person and is the real per-company cost. All OpenRouter spend in this spike, debugging runs
included, was about $1.30.

## What failed

Every miss is in `results/answers.json` with the grader's note. The patterns:

- **Reasoning off, the answer becomes scratch paper.** On roll-ups the model starts writing before it has counted:
  "10 lines are Lufkin's ... so 6 lines, not 9", or "$905,100" for five fees that add to $747,400. A demo can't show
  that to an owner. Turning reasoning on fixed almost all of these, at about the same median time.
- **A rule that overrides a table.** Asked what expedite fee to quote on an order that is already late, the model
  priced it from the fee table ($2,407.20). It missed the SOP line that says no fee is charged when we missed the date.
  It got this right with reasoning on.
- **Small embellishments.** In about 1 answer in 25 it added a detail no document states. Examples: an order "already
  repoured", approval that "goes in the contract terms", or "SO-26-4547 is past promise" when it isn't.
- **Which submittal is a "bid set".** Asked about a "bid set" (the log's next milestone, which is the Final set), it
  answered for the current 90% stage instead.
- **Over-citing.** It cites an extra document in about 1 answer in 10 (exact match 90 to 92%). That's harmless on the
  page.

## The first minute, and labeling samples

`results/page-*.png` is what an owner would see first. It shows their company's name, four staff questions already
asked and answered, a source chip naming the document under each answer, and the documents listed as **Public** or
**Sample**. The four questions are a lookup, an answer joining two documents, a manager's roll-up and an honest
"I don't have that". Each is the first answer in the run that passed the eval for its kind, so the page never shows
an answer that failed. The labeling is used three times: a banner ("samples we wrote in the shape of yours. They
did not come from [company]"), a note at the top of every sample document, and a badge in the document list. This is a
static page rendered from the eval, not the live app. Showing answers that are already recorded follows the demo
practice the card cites.

What a viewer needs to see first is a judgment here, not a measurement. The page shows the choice: work they
recognize (their part numbers, project numbers, roles), a number joined across two documents, a manager's roll-up,
and a refusal. Each comes with the document it came from.

## Reuse of the support agent demo (read from `fulton-ring/support-agent-demo`, nothing copied)

| Part | Carries over? |
| --- | --- |
| Whole knowledge base in the prompt, one cheap model, the eval and its grades | Yes. The prompt with site and three samples is 4,500 to 5,500 tokens |
| Per-prospect folder (`config.json`, `kb.md`), one Worker, Turnstile, limits | Yes. The samples can go in `kb.md` as tagged sections |
| `prompt.md` | Needs a second prompt. It is shared by every prospect and tells the agent never to mention sources |
| Citations | `respond()` streams only text. Either the prompt ends answers with source tags the page turns into chips, or chat uses a structured call like this spike's |
| Reasoning | The app runs reasoning off (`effort: "none"`, 400 max tokens). Staff chat needs it on, and the token cap raised |
| Question schema | `source` must be a URL and `kind` has no roll-up or cross-document kinds. Both need widening |
| Page and voice | New copy and the samples panel. Voice can stay off: staff questions with numbers suit chat |

## What this doesn't show

- **That owners believe it.** Nobody outside Fulton Ring has seen these pages. Whether labeled samples persuade or
  put an owner off is untested, and that is the card's main open question. It needs a send to a couple of prospects.
- **A real company.** Fictional sites are smaller and tidier than a crawl. With a real prospect, the samples would use
  invented part numbers, people and customers next to their real catalog, and that mix is untested.
- **Integration**, training, or anything that beats a $20-a-month generic agent. This shows only the "ask the firm"
  track over documents in a prompt. Documents too large for a prompt would need retrieval, which isn't tested here.
- **One build for all three card variants.** It covers lookups (stock, lead time, rates) and a manager's roll-up from
  one build. It does not cover live order lookups across systems or a dashboard.

Code: about 800 lines of Python across the two notebooks and `brain.py`. Checked with `ruff`, `ty` and `marimo check`.
