# Does the HIFLD Next MCP server pass the CIS benchmark checks for MCP servers?

We ran Cisco and Astrix's open-source
[CIS MCP Benchmark Prober](https://github.com/astrix-security/CIS-MCP-Benchmark-Prober) (36
checks from the new CIS MCP Server Benchmark, graded from the outside) against the
[HIFLD Next](https://hifld.publicenvirodata.org) MCP server, the public infrastructure-data server
we run. We read every verdict, sorted real findings from checks that don't fit a public read-only
server, and added the tool-list drift check the prober lacks. Issue: #361.

Everything is in one marimo notebook, [`cis_check.py`](cis_check.py): the three probe runs, the
verdict counts, a per-check table with evidence, our reading of each failure, and the drift check.

## Run it

```bash
./run.sh          # free, no keys; probes the live server, about 30 seconds
```

To read it with its tables: `uv run marimo edit cis_check.py`. `run.sh` writes `outputs/`:
the prober's raw JSON for each run (`run1_first_contact.json`, `run2_second_run.json`,
`run3_with_inputs.json`), the operator inputs used (`probe_inputs.json`), `summary.json`, and
`tool_fingerprint_baseline.json` (kept between runs, see below). Set `HIFLD_MCP_DOMAIN` to probe
another server you're authorised to test.

The prober sends real requests (tool calls, a resource read, a 1 MiB body, malformed JSON-RPC).
It's pinned to commit `148d2f7` as a uv git dependency.

## Where the data comes from

Only the live server, `https://hifld.publicenvirodata.org/mcp` (named in its
`/.well-known/mcp/server-card.json`), and the portal's home page, for one static file name.

## Results (run of 2026-12-23)

Server: HIFLD Dataset Explorer 3.4.11, protocol 2025-11-25, no authentication, 16 tools, one UI
resource, no prompts.

| Run | PASS | FAIL | UNKNOWN | N/A | NO-REV |
|---|---|---|---|---|---|
| 1, first contact (records baseline) | 2 | 5 | 10 | 17 | 2 |
| 2, against the baseline | 4 | 5 | 8 | 17 | 2 |
| 3, with operator inputs | 4 | 5 | 8 | 17 | 2 |

**Update 2026-12-24.** The server has changed since this run. Re-running `./run.sh` now gives 4 FAIL in run 1
and 3 FAIL in runs 2 and 3: 7.1.2 (null id now answered with HTTP 400 and -32600) and 10.1 (`/mcp` now sends
`no-store`) pass. Only 1.1, 2.3 and 3.1.2 still fail. The table above is the 2026-12-23 run, kept as the baseline
the fixes in #363 were measured against.

**Passes:** hostile `Origin` refused with 403 (2.5), path traversal on the resource refused
(5.4.1), capabilities and identity match the baseline (1.2, 1.4).

**The five FAILs, and what we'd do:**

| Check | What happened | Kind | Fix (server side) |
|---|---|---|---|
| 1.1 | Still negotiates 2024-11-05 and 2025-03-26, below the 2025-06-18 floor; accepts a request with no version header | real, partly: the spec tells servers to fall back to 2025-03-26 when the header is missing | Drop the two old revisions once no client needs them |
| 7.1.2 | A request with `"id": null` got HTTP 202 instead of an error | real: MCP says ids MUST NOT be null | Reject null ids with -32600 |
| 10.1 | `/mcp` replies `Cache-Control: no-cache, no-transform`; benchmark wants `no-store` or `private` (static files pass) | real, low risk: no response is per-user | Send `no-store` on `/mcp` |
| 2.3 | Anonymous requests get answers | by design: it's public open data | None; accept as an exception |
| 3.1.2 | No OAuth or short-lived tokens | by design, same as 2.3 | None |

Not decided: 2.2 (TLS) because our sandbox intercepts TLS; 10.2 because a 1 MiB body was accepted
and the prober fails it only against a limit we state, so the fix is to set one (e.g. 256 KiB) and
re-run; 5.1.1 because bad arguments come back as a tool error, which is what the 2025-11-25 spec
asks for. The notebook has the full table, and stops if a check fails that our reading doesn't
explain.

**Re-run.** The server's code isn't in this repo, so no server fix could be re-run here. The
fixes we could make from our side, supplying operator inputs (run 3), decided one more leg (the
static file passes 10.1a) without changing any verdict. Server fixes are filed for the founders.

**Drift.** The prober's baseline compares tool names only. Our check hashes each tool's name,
description, input schema and annotations, and compares against
`outputs/tool_fingerprint_baseline.json` (recorded 2026-12-23). In a test that appends one
instruction to one tool's description, the name-only comparison sees no change; the fingerprint
flags the tool. Against the live server today: 0 added, 0 removed, 0 changed.

## What a pass or fail does and doesn't tell us

- It's one client's view at one moment. A PASS covers only the part visible from outside.
- 17 of 36 checks are N/A here: they concern the operator's logs, hosts and registries, or OAuth,
  which a public server doesn't use. Benchmark sections 4, 6, 8 and 9 have no checks at all.
- Two checks (1.1c, 5.1.1d) penalise behaviour the MCP spec asks for, and two (2.3, 3.1.2) assume
  every server should require login.
- The benchmark is new and Cisco helped write it; only five servers have published results.

## What I looked at first

The prober itself (the tool the issue names) and the MCP Python SDK. The prober's baseline has no
description-level diff, so the drift check is about 40 lines of our own on top of the SDK.
