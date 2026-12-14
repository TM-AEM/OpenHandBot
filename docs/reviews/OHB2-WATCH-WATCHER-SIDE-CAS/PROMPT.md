# Task: OHB2-WATCH-WATCHER-SIDE-CAS-REMEDIATION

Repository: TM-AEM/OpenHandBot
Base: current `main`. The reviewed code is `26127898cab42ceb4ac5a73865492f22db494fc5`
(contains `21987bd`); later commits should only add this prompt and the probes.
If any file under `bot/` or `tests/` differs from it, report that and inspect
the difference before editing.

## Context

An independent review returned FAIL. The handler-side atomic snapshot
(`get_watch_snapshot` + generation CAS) is correct and must be preserved.
The defects are on the Watcher side: decisions and writes made after an
`await` are applied to a watch that changed during that `await`.

Reproduction scripts from the review are in
`docs/reviews/OHB2-WATCH-WATCHER-SIDE-CAS/probes/`.

## Step 1 - Reproduce first

Before changing code, add failing regression tests for WR-01 and WR-02
using the real Database, Watcher and handler/outbox code, temp SQLite and
fake clients. Show that they fail on the base commit.

**WR-01 (High)** - `bot/watcher.py::_process_submitted`
A new prompt completes (`complete_outbox_sent` + `_complete_outbox`) while
the watcher is awaiting `get_reply_since` OR sending the previous report.
The watcher then writes `report_state=DELIVERED` onto the NEW lifecycle
(writes are keyed by `conversation_id` only), and the next tick removes the
new watch. The new task's report is never sent.
Test both interleaving points separately.

**WR-02 (Medium)**
While the watcher is sending, the chat is resumed and the user presses
watch again. The handler keeps `watch_seq` (`new_lifecycle=False`) and
reports success, then `remove_watched_if_seq(old seq)` deletes that watch.

## Step 2 - Fix

- Audit EVERY write or removal that follows an `await` in `bot/watcher.py`
  (`_process_submitted`, `_process_legacy`, `_notify`, timeout paths,
  `_handle_missing`, `_handle_notify_failure`, pending-delivery recovery).
  Include `set_report_state`, `advance_watched_state`,
  `set_pending_delivery`, `clear_pending_delivery`, retry deadlines and
  removals.
- Make each one conditional on the lifecycle captured before the `await`,
  checked atomically inside the database (not read-then-write).
- `watch_seq` alone does not cover WR-02. Use the lifecycle generation or an
  equivalent, without breaking double-tap idempotency (NTF-19).
- A delivery that already happened must still be recorded, so the old report
  is not sent again. It must not mark or remove the newer watch.

## Acceptance criteria

- WR-01 and WR-02 tests pass after the fix and failed before it.
- In the no-crash case, old and new reports are each delivered exactly once.
- A test fails if the generation bump is removed from
  `_remove_watched_completing_nocommit` (no current test does).
- All existing watcher/lifecycle tests still pass. Do not weaken, skip or
  rewrite an existing assertion to get a pass; if one conflicts with the fix,
  stop and explain.
- Full suite on Python 3.11 and 3.13, pyflakes, bandit (CI settings),
  `git diff --check`, coverage ratchet.

## Out of scope (do not change)

WR-03, WR-04, WR-05, F-02 historical rows, F-03 retention/TTL, DEF-001,
DEF-011, file upload, Mini App.

## Git

Work on a new branch `agent/watcher-side-cas` from main. Commit and push that
branch only, so CI runs. Never use `git add .` or `git add -A`. No merge, no
push to main, no PR, no deploy, no production APIs or database.

## Report

Changed files and why, a table of every post-await write and its guard,
before/after test output, exact commands and exit codes, commit SHA, CI
result, and remaining limitations. Do not claim independent review or closure.

Append the result to the Notion page "قائمة" without altering older entries.
If Notion is unavailable, report NOTION_BLOCKED and include the ready-to-append
entry.
