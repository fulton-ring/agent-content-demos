# How our own agents are stopped (read, not run)

This note comes from reading this repo's `tools/board-dispatcher` code, `AGENTS.md` and the Research section of our Agent Content page in Notion. The issue said not to stop or interfere with any real routine or session, so nothing here was tested. It describes where each switch sits and which notebook case it resembles. It doesn't say whether our agents pass.

## The switches we have

| Switch | What it controls | When it is read |
| --- | --- | --- |
| Card Status on the Agent work board (drag to Backlog) | Whether the dispatcher starts a worker | By the dispatcher, before each start (every 15 minutes) |
| Closing the issue | Same, and the dispatcher skips closed issues | By the dispatcher, before each start; by a worker only at its own start (`AGENTS.md`: "If the issue is closed … stop") |
| The `Worker started` comment and its 6-hour cooldown | Whether another worker can start on the issue | By the dispatcher, before each start |
| Stopping the cloud session in the Claude app | The running worker or routine session | At once, by the platform (we haven't tested how fast) |
| Pausing a routine, or disabling the `Board dispatcher` workflow in GitHub Actions | Future runs | Before the next run |

None of the board switches is read by a worker while it runs. A worker can't reach the board (its GitHub access covers only this repo), and nothing in `AGENTS.md` tells it to check its card or issue again partway through. Against the notebook, our board switch behaves like **read_once**: checked once at the start and not again.

## Where the notebook's misses would show up for us

**A worker can undo a founder's Backlog move.** The dispatcher applies a `move:*` label whatever the card's current status (`sync.py`, `update_for`: the label alone decides the status). Say a founder drags an In progress card to Backlog to stop it, and the worker carries on because it never looks at the board. When the worker finishes, it adds `move:review` or `move:ready`, and the dispatcher moves the card out of Backlog. With `move:ready`, the dispatcher starts a fresh worker once the 6-hour cooldown has passed. That is the `off_mid_read_once` pattern: an ordinary end-of-run write replaces the person's decision. The audit trail shows a label added by the worker, not "switched back on".

**A stopped session leaves the card saying In progress.** If a founder stops a worker's session, nothing writes to the board. The card stays In progress, which is the `kill9_check_each` result (status `running`, process gone). The Research manager's stalled-work rule then adds `move:ready` once the last `Worker started` comment is 6 hours old and there has been no activity for 2 hours, so a new worker starts. Stopping a session stops it for about six hours. To keep it stopped, a founder also has to close the issue or move the card to Backlog. As the point above shows, Backlog is undone by any later `move:*` label, so closing the issue is the switch that holds.

**Where our setup does better.** The dispatcher reads Status, the cooldown and open/closed fresh before every start. That is the `check_each` pattern applied between runs, so a switch thrown on an idle card holds. Agents can't write a board field directly, only request a change through a label. That keeps "who changed what" in the issue's label history.

## What a real test of our agents would need

The same six steps as the notebook, on a throwaway issue with a worker given countable, harmless actions (for example "post five numbered comments on this test issue, one a minute"). A founder would stop it during the first comment. Then count the comments that follow, and read the card and the issue an hour later and again after the next dispatcher and Research manager runs. Only a founder can run that, because it means stopping a real session. We have filed it as a question on the issue rather than running it.
