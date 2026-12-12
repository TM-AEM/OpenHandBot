# OHB2-DEF001 — Release Readiness Audit and Preparation

- **Task:** `OHB2-DEF001-RELEASE-READINESS`
- **Date:** 2026-12-11
- **Mode:** read-only audit + local preparation
- **Task verdict:** **DONE** — all authorized audit and preparation deliverables are
  complete: baseline, inventory, technical review, fresh local verification, E5 plan,
  E6 requirements, E7 checklist, and Notion unavailability/ready-to-apply text.
- **Release status:** **NOT ESTABLISHED / NOT RELEASED** — E5 (CI) was not run, E6
  (independent review) is blocked, E7 (owner acceptance) is not granted, and the Notion
  tracker is unavailable. No release authorization is implied.

## 0. Authorization boundary

This task did **not** commit, amend, push, tag, merge, open/update a PR, deploy, publish,
trigger a production workflow, or modify remote repository state. The working tree was
preserved exactly as found, apart from this report and the local checks. The only new
file is this report.

The original instruction to prioritize a permanent functional fix is **not** treated as
formal owner acceptance (E7) or release authorization (E8). No production code or test
was modified **by this task**.

## 1. Repository baseline (E0)

| Item | Recorded value |
| --- | --- |
| Repository | `TM-AEM/OpenHandBot` |
| Checkout | `/workspace/project/OpenHandBot` |
| Branch | `main` |
| `HEAD` | `9c8b47569efac773bdcab4dccbf6baa332ee6cd9` |
| Tree | `f9b224b7de1e2714ead5c134f4f1a342b120fbf6` |
| Upstream | `origin/main` at the same SHA |
| Remotes | `origin https://github.com/TM-AEM/OpenHandBot.git` (fetch/push) |
| `HEAD@{0}` | `9c8b47569efac773bdcab4dccbf6baa332ee6cd9 pull --ff-only origin main: Fast-forward` |
| Staged | 0 |
| Modified (tracked) | 7 |
| Deleted | 0 |
| Untracked | 4 test files (pre-existing from the DEF-001 work) |
| Ignored | 289 entries, all `__pycache__/*.pyc`; no non-cache ignored files |
| `git diff --shortstat` | `7 files changed, 477 insertions(+), 52 deletions(-)` |

The expected baseline in the task (`main`, HEAD `9c8b475…`, tree `f9b224b…`) matches
exactly. The local branch `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc` points at the older
coverage-baseline commit `f8bf89a…`; it was not checked out and was not modified.
`origin/agent/ohb2-def001` also points at `9c8b475…`. There is no `.openhands/` directory;
`.openhands/` is in `.gitignore`.

### 1.1 Content hashes of the DEF-001 working set

| SHA-256 | Path |
| --- | --- |
| `05a6395cb81448163e923525db943ce05738d721d85656e677d37ba37e655fde` | `.agent/PROGRESS.md` |
| `175cf6be9c47c035d036cc7dc4bc767f70a3ac7d637dcfe1f3d38cc9250d7ebb` | `bot/db.py` |
| `da041b3990ab7ba598cb08711532c95ffc884f8895039f1f800229b39406a3f7` | `bot/handlers.py` |
| `310d6400331a78084006b3f95767bbb35207b4b61629cec492febb141ba61897` | `docs/OPERATIONS_RUNBOOK.md` |
| `582d51697fa197306cb2a6516b9e6ed2685e2068854dacf5bb1ee0d13603deaa` | `docs/audits/OHB2-DEF001-OWNER-WIDE-BLOCKING-REPORT.md` |
| `e177d7e0bfcaeb5b8b31c77c367f1e7459631d4554b090cf790a95974fd9a6ea` | `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md` |
| `0a0dcbd5eb79e1af60f095c9aab892a39aefc2e2053341c07189b19649d36ff8` | `tests/test_ohb2_def001_conversation_scoped_unresolved.py` |
| `650e6004aaff55b397e830d950feebd7fa5e1f6bab5e480ac7c1317da6fde08a` | `tests/test_ohb2_def001_command_dispatch.py` |
| `607ea70d70979ee79f6793db76fafe3c7cdae3f18b340263a61a6418501e27a0` | `tests/test_ohb2_def001_f5_acceptance_race.py` |
| `2b5911d525c01235ddd1f2019d3a02982ed089bbc590d76f98daa7c37c3144fc` | `tests/test_ohb2_def001_handler_cancel.py` |
| `e4c34876655449ca32d4c11d429b8e258ba7d80f2509a8071017b6277d54c95d` | `tests/test_ohb2_def001_reaper.py` |

## 2. DEF-001 change inventory

| Path | Git status | Tracked? | Existed before this task? | Purpose | Belongs to DEF-001? | Unrelated modifications? | Required for release verification? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `.agent/PROGRESS.md` | `M` | yes | yes | task log for the hardening | yes | none found | supporting evidence |
| `bot/db.py` | `M` | yes | yes | F-5 atomic acceptance guard + corrected source docs | yes | none found | **yes** |
| `bot/handlers.py` | `M` | yes | yes | F-5 rejection path + corrected source docs | yes | none found | **yes** |
| `docs/OPERATIONS_RUNBOOK.md` | `M` | yes | yes | F-5 operational behaviour | yes | none found | yes (operations) |
| `docs/audits/OHB2-DEF001-OWNER-WIDE-BLOCKING-REPORT.md` | `M` | yes | yes | §9 hardening evidence | yes | none found | supporting evidence |
| `docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md` | `M` | yes | yes | F-2 provenance section | yes | none found | yes (decision record) |
| `tests/test_ohb2_def001_conversation_scoped_unresolved.py` | `M` | yes | yes | T-1/T-2 strengthening + isolation controls | yes | none found | **yes** |
| `tests/test_ohb2_def001_command_dispatch.py` | `??` | no | yes (untracked before task) | T-3 real command dispatch | yes | none found | **yes** |
| `tests/test_ohb2_def001_f5_acceptance_race.py` | `??` | no | yes (untracked before task) | F-5 interleaving tests | yes | none found | **yes** |
| `tests/test_ohb2_def001_handler_cancel.py` | `??` | no | yes (untracked before task) | cancellation handler tests | yes | none found; not modified by this task | **yes** |
| `tests/test_ohb2_def001_reaper.py` | `??` | no | yes (untracked before task) | deterministic reaper races | yes | none found | **yes** |
| `docs/audits/OHB2-DEF001-RELEASE-READINESS.md` | `??` | no | **no — created by this task** | this report | yes | none | **yes (deliverable)** |

No broad staging was performed. No tracked or untracked pre-existing path was deleted,
renamed, reset, cleaned, or overwritten.

`.agent/PROGRESS.md` was **not modified by this task**: its existing hardening section
already records 4245 passed, E5 `NOT RUN`, E6 `INDEPENDENT_REVIEW_BLOCKED`, E7 not
granted, and Notion not connected. The release-readiness status is recorded in this
report instead, so the progress file's current status remains accurate.

## 3. Technical release-readiness review

### A. Conversation isolation — PASS (with one open corruption-only risk)

Source:

- `classify_attachment_routing` (`bot/db.py:3113`) is the single routing decision.
- Unresolved scoping: `blocking_unresolved_attachment_batches` (`bot/db.py:2816`) and
  `_unresolved_batch_blocks_targets` (`bot/db.py:2847`).
- Live / expired / terminal scoping: `list_live_pending_attachment_batches`
  (`bot/db.py:2719`), `has_expired_pending_attachment_batch` (`bot/db.py:2760`),
  `list_terminal_attachment_batches` (`bot/db.py:2897`), and `_conversation_in_scope`
  (`bot/db.py:2748`).

Verified properties:

- An unresolved `intent_recorded` batch in conversation A with matching identity evidence
  does **not** block a prompt for B: `test_unresolved_in_A_does_not_block_text_for_B` and
  `test_unresolved_in_B_does_not_block_text_for_A` pass.
- Same-conversation unresolved still blocks: `test_unresolved_in_A_still_blocks_text_for_A`
  and `test_reply_kind_target_with_unresolved_is_blocked` pass.
- Missing identity evidence and identity rows pointing at another conversation fail
  closed for unresolved batches: `test_missing_identity_evidence_fails_closed_owner_wide`,
  `test_identity_pointing_to_other_conversation_fails_closed`, and
  `test_blank_conversation_id_fails_closed` pass.
- No owner-wide regression for live or terminal batches in another conversation:
  `test_live_pending_in_A_does_not_block_text_for_B`,
  `test_terminal_in_A_does_not_block_text_for_B`, and the per-state scoping tests pass.
- `dispatching` and `uncertain` are conversation-scoped and preserve evidence:
  `test_dispatching_and_uncertain_are_conversation_scoped` passes.

**Open risk R-1 (Low; corruption-only).** The identity-conflict fail-closed check is
implemented in `_unresolved_batch_blocks_targets` for **unresolved** batches. Live,
expired, and terminal scoping trusts `attachment_batches.conversation_id` through
`_conversation_in_scope` and does not compare it with `attachment_message_identity`.
A direct-DB probe showed:

```text
delivered batch in A + identity row in B, target B -> none
delivered batch in A + identity row in B, target A -> terminal_unproven
rejected  batch in A + identity row in B, target B -> none
expired   batch in A + identity row in B, target B -> none
pending   batch in A + identity row in B, target B -> none
pending   batch in A + identity row in B, target A -> live
```

Normal production writes cannot create this conflict: `record_attachment_intent`
(`bot/db.py:3265`) writes the intent, batch conversation, and identity row in one
`BEGIN IMMEDIATE` transaction, and `accept_attachment_item_into_new_batch`
(`bot/db.py:3525`) does the same for the batch. The conflict therefore requires a
corrupted or externally modified database. It is recorded as an owner/E6 decision:
if invariant 4 is intended to cover every state, this is a gap; if the stored
`conversation_id` is authoritative for terminal/live states, it is an accepted
corruption-only limitation. No code change was made in this task.

### B. F-5 transactional acceptance protection — PASS

Source:

- `AttachmentStateChangedAtAcceptance` (`bot/db.py:503`).
- `add_or_group_outbox` (`bot/db.py:5914`) opens `BEGIN IMMEDIATE` at
  `bot/db.py:5982`.
- The guard is at `bot/db.py:5991-6009`: it calls `classify_attachment_routing` with
  `chat_id`, `message_id`, and `target_conversation_ids={conversation_id}`, inside the
  same write transaction. Any state other than `NONE`/`CANCELLED` rolls back and raises.
- The outer `except Exception` at `bot/db.py:6208-6210` rolls back and re-raises.
- `_send_prompt` (`bot/handlers.py:3786`) passes
  `block_on_attachment_state=update.effective_user.id` (`bot/handlers.py:3871`) and
  catches `AttachmentStateChangedAtAcceptance` (`bot/handlers.py:3873-3881`), converts it
  to `_reject_accompanying_text(..., reason="attachment_state_changed_at_acceptance")`,
  and returns.

Verified properties:

- **Same transaction:** the classification call is inside the `BEGIN IMMEDIATE` block,
  before `consume_awaiting`, `expected_routing`, and the outbox insert. The classification
  helpers are read-only; no nested `BEGIN`/`COMMIT` was found in
  `classify_attachment_routing` or its helpers.
- **Rollback:** a blocking state executes `conn.rollback()` and raises; the outer handler
  also rolls back. No outbox row is written.
- **No prompt send:** `_send_prompt` returns before the acknowledgement, worker wake, or
  any remote dispatch. The F-5 tests assert `count_outbox() == 0` and
  `client.sends == []`.
- **No awaiting consumption:** the guard is before the `consume_awaiting` block. A
  one-off probe with a `reply` awaiting state and a batch injected at acceptance passed:
  the update became `rejected_ineligible`, no outbox row existed, no client send
  occurred, and `awaiting_state()` still returned `(CID_A, "reply", ...)`.
- **No attachment mutation:** the guard only reads. Tests assert the injected batch
  remains `pending`/`intent_recorded`; no cancel/delete/state transition occurs.
- **Conversation identity:** the guard scopes to the actual target conversation.
  `test_pending_batch_in_other_conversation_does_not_block_target` proves a batch in B
  does not block a prompt for A.
- **Non-blocking states:** `NONE` and `CANCELLED` are allowed.
  `test_cancelled_batch_created_before_acceptance_does_not_block` passes.
- **Error path:** `AttachmentBatchIntegrityError` (unknown status) is not converted to a
  normal rejection; it propagates after rollback to the PTB error handler, which records
  a technical failure. This remains fail-closed.

**Semantics note R-3.** The rejection path sends the existing best-effort **rejection
notice** via `update.message.reply_text`. It does **not** send the prompt, does not write
an outbox row, and does not call the OpenHands client. If the release requirement “no
Telegram send on rejection” is intended to mean zero Telegram API calls, that conflicts
with the existing UX and the F-5 tests; it should be clarified before E6/E7.

### C. Cancellation and reaper — PASS

Cancellation:

- `cancel_pending_attachment_batch` (`bot/db.py:2634`) requires both `batch_id` and
  `telegram_id` in the SELECT and UPDATE; another owner receives `not_found`.
- It runs inside `BEGIN IMMEDIATE`; `pending`/`intent_recorded` are the only cancellable
  states (`ATTACHMENT_BATCH_CANCELLABLE_STATUSES`, `bot/db.py:477`).
- A duplicate `update_id` returns `duplicate`; an already-cancelled batch returns
  `already_cancelled`; a lost CAS re-reads once and returns `already_cancelled` or
  `not_eligible`.
- The audit row (`attachment_cancellation_audit:<batch_id>`) is written in the same
  transaction and contains `<owner>|<timestamp>|<old_status>->cancelled`.
- `intent_text`, `attachment_message_identity`, items, bytes, and rows are not deleted or
  moved.
- `AttachmentService.cancel_pending_batch` (`bot/attachments.py:1240`) waits on
  `cancellation_guard` (`bot/attachments.py:556`), which holds the sync/async store locks
  before the CAS.

Reaper:

- `sweep` (`bot/attachments.py:1379`) and `sweep_async` (`bot/attachments.py:1395`) keep
  database decisions on the owner connection and move filesystem work to a worker thread.
- `_mark_expired` (`bot/attachments.py:1577`) uses the CAS
  `pending -> expired`; a lost race is logged as `skipped`, not forced.
- `_plan_batch` (`bot/attachments.py:1617`) refuses `cancelled` (`_NON_REAPABLE`,
  `bot/attachments.py:1357`) and non-terminal states.
- `mark_attachment_item_reaped` (`bot/db.py:3070`) requires the parent batch to be in
  `ATTACHMENT_BATCH_REAPABLE_STATUSES` in the same SQL statement; a cancelled parent
  cannot have its items marked reaped.
- Deterministic races:
  - `test_race_cancel_wins_when_reaper_is_paused`: cancel commits while the reaper is
    paused before its CAS; final state `cancelled`, audit row present, item `stored`,
    bytes present.
  - `test_race_reaper_wins_when_cancel_is_paused`: the reaper marks `expired` and deletes
    bytes while cancel is paused before its CAS; cancel returns `not_eligible`, no audit
    row, item `reaped`, bytes absent.
- Cancellation tests: 18. Reaper tests: 17. Focused run: all pass.

### D. Command dispatch — PASS

- `attachments_cancel` is in `BOT_COMMANDS` (`bot/app.py:67`) and registered as
  `CommandHandler("attachments_cancel", handlers.attachments_cancel)` (`bot/app.py:153`).
- The handler (`bot/handlers.py:3740`) calls `_guard` (`bot/handlers.py:659`), which uses
  `_allowed` (`bot/handlers.py:97`): owner ID and private chat only.
- Invalid syntax/missing `confirm` is rejected with the usage message; `confirm` is
  case-insensitive; unknown batch reports not found; non-owners receive no reply and no
  state change.
- `tests/test_ohb2_def001_command_dispatch.py` drives the real
  `Application.process_update` path (5 tests), not a direct handler call. The only seam
  is a synthetic bot identity for `CommandHandler.check_update`; no Telegram network is
  used.

### E. Lifecycle limitations — INFO, not expanded

| Status | Producer in current code? | Notes |
| --- | --- | --- |
| `pending` | yes | `accept_attachment_item_into_new_batch` (`bot/db.py:3525`) |
| `intent_recorded` | yes | `record_attachment_intent` (`bot/db.py:3265`) |
| `expired` | yes | reaper `_mark_expired` (`bot/attachments.py:1577`) |
| `cancelled` | yes | `cancel_pending_attachment_batch` (`bot/db.py:2634`) |
| `dispatching` | **no producer** | constant/status sets only; Stage B |
| `uncertain` | **no producer** | constant/status sets only; Stage B |
| `delivered` | **no producer** | constant/status sets only; Stage B |
| `failed` | **no producer** | constant/status sets only; Stage B |
| `rejected` | **no producer** | constant/status sets only; direct-DB tests only |

This corrects an omission in
`docs/audits/OHB2-DEF001-OWNER-WIDE-BLOCKING-REPORT.md` §8.1, which listed
`dispatching`/`uncertain`/`delivered`/`failed` but not `rejected`. No Stage B recovery
behaviour was added or claimed. These states block their own conversation when the
association is reliable; unresolved states fail closed owner-wide when the identity
evidence is missing or conflicting. Evidence is preserved.

## 4. Fresh local verification

Environment: Python `3.13.15`, pytest `9.0.3`, coverage `7.17.5`, pytest-cov `7.1.0`.
The repository's isolated venv was used (`/tmp/e6-venv`). Tests ran with
`PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider`, and a fresh `--basetemp`.

### 4.1 Commands and real results

```text
$ python -m pytest -q tests/test_ohb2_def001_command_dispatch.py \
    tests/test_ohb2_def001_f5_acceptance_race.py \
    tests/test_ohb2_def001_conversation_scoped_unresolved.py \
    tests/test_ohb2_def001_reaper.py \
    tests/test_ohb2_def001_handler_cancel.py \
    tests/test_attachment_batch_state_routing_f1_1a.py \
    tests/test_attachment_batch_lifecycle_a2.py \
    tests/test_attachment_batch_schema.py \
    tests/test_f01_reaper_fs_offload.py \
    tests/test_reaper_thread_affinity.py
202 passed in 26.81s
EXIT=0
```

Per-file counts in the DEF-001 core:

```text
tests/test_ohb2_def001_command_dispatch.py                 5 tests
tests/test_ohb2_def001_f5_acceptance_race.py               4 tests
tests/test_ohb2_def001_conversation_scoped_unresolved.py  39 tests
tests/test_ohb2_def001_reaper.py                          17 tests
tests/test_ohb2_def001_handler_cancel.py                  18 tests
```

```text
$ python -m pytest -q --cov=bot --cov=main \
    --cov-report=term --cov-report=json:coverage.json
4245 passed in 404.69s (0:06:44)
EXIT=0
```

Coverage totals from `coverage.json`:

```text
covered_lines=12962  num_statements=14626  (88.62%)
baseline (Python 3.13): 12905/14570 (88.57%)
coverage-ratchet: PASS (non-decreasing)
```

```text
$ python -m pyflakes bot/ automation/ tools/ main.py tests/
EXIT=0

$ python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613
No issues identified.
High severity: 0
EXIT=0

$ python -m pip_audit -r requirements-dev.txt
No known vulnerabilities found
EXIT=0

$ python3 tools/check_quality_gates.py
quality gates: OK  (G1–G7)
EXIT=0

$ git diff --check
EXIT=0
```

One-off E2 probe for F-5 awaiting preservation (temporary file in `/tmp`, removed after):

```text
1 passed in 0.94s
PROBE_EXIT=0
```

### 4.2 Evidence matrix

| Acceptance item | Class | What was actually run / inspected | Result |
| --- | --- | --- | --- |
| Baseline and identity recorded | E0 | `git rev-parse`, `git status`, `git remote`, `git reflog`, `for-each-ref` | PASS |
| F-1 source documentation corrected | E0 | source review of `bot/db.py` and `bot/handlers.py` | PASS |
| T-1/T-2 assertions effective | E3 | `test_ohb2_def001_conversation_scoped_unresolved.py` (39) | PASS |
| T-3 real command dispatch | E3 | `test_ohb2_def001_command_dispatch.py` (5) | PASS |
| T-4 deterministic races | E3 | `test_ohb2_def001_reaper.py` (17) | PASS |
| F-5 transactional guard | E0 + E2 + E3 | source review; 4 F-5 tests; awaiting probe | PASS |
| Conversation isolation | E0 + E3 | scoping source; 39 DEF-001 isolation tests | PASS (R-1 caveat) |
| Cancellation | E0 + E3 | source; 18 handler tests | PASS |
| Reaper CAS / evidence | E0 + E3 | source; 17 reaper tests | PASS |
| Full regression | E4 | full suite with coverage | PASS (4245) |
| Static checks | E1 | pyflakes, bandit, pip-audit, gates, diff-check | PASS |
| Coverage ratchet | E2/E4 | local 3.13 measurement against baseline | PASS |
| E5 CI | E5 | not run | UNVERIFIED |
| E6 independent review | E6 | not available | BLOCKED |
| E7 owner acceptance | E7 | not granted | NOT GRANTED |
| E8 publication | E8 | not authorized | NOT RUN |
| Notion tracker | — | no connector/token/tool | BLOCKED |

### 4.3 Checks not run, and why

| Check | Not run because | Status |
| --- | --- | --- |
| Python 3.11 pytest + coverage | `python3.11` is not installed in this container | UNVERIFIED (CI matrix) |
| Frontend `npm ci`, `npm run build`, `npm run lint` | `node_modules` is absent; changes are Python/docs only; CI runs the frontend job | UNVERIFIED locally |
| `node --test tests/frontend/*.test.js` | `tests/frontend/` does not exist; CI comment confirms the Mini App tests were removed | N/A |
| CI (`CI` / `Verify agent branch`) | No commit/push authorized | UNVERIFIED |
| Independent review | No separate reviewer identity | BLOCKED |
| Owner acceptance | No formal acceptance record | NOT GRANTED |
| Notion update | No Notion connector/token/tool | BLOCKED |

## 5. E5 — CI execution plan (not executed)

### 5.1 Workflows and triggers

| Workflow | File | Trigger | What it runs | Credentials |
| --- | --- | --- | --- | --- |
| `CI` | `.github/workflows/ci.yml` | push to `main`, PR to `main` | Python 3.11/3.13: pyflakes, pip-audit, bandit, pytest + coverage, coverage ratchet; separate frontend build/lint | `permissions: contents: read`; no production secrets |
| `Verify agent branch` | `.github/workflows/verify.yml` | push to `agent/**` or `openhands-workspace-*`; `workflow_dispatch` with a full 40-char `head_sha` | same Python checks + frontend | `permissions: contents: read`; no production secrets |
| `F-02 Owner Review Evidence` | `.github/workflows/f02-review.yml` | PR paths limited to F-02 files; manual | F-02 evidence | not relevant to DEF-001 |
| `Enzonic SFTP Read-Only Connectivity Check` | `.github/workflows/enzonic-sftp-readonly-check.yml` | manual only | production SFTP connectivity | **production secret**; do not trigger for DEF-001 |

The minimal safe E5 path is a push to an `agent/**` branch, which runs
`Verify agent branch` without opening a PR or touching `main`. If the release gate
requires the workflow named `CI` specifically, open a PR from the agent branch to
`main`; `CI` runs on `pull_request`. Do **not** push directly to `main`.

### 5.2 Exact minimal plan (after explicit owner approval)

Preconditions: owner approval for commit + push (and for a PR if the `CI` workflow is
required); no secrets in the staged diff; no force-push.

```bash
cd /workspace/project/OpenHandBot
git switch -c agent/ohb2-def001-release-candidate

git add -- \
  bot/db.py \
  bot/handlers.py \
  tests/test_ohb2_def001_conversation_scoped_unresolved.py \
  tests/test_ohb2_def001_command_dispatch.py \
  tests/test_ohb2_def001_f5_acceptance_race.py \
  tests/test_ohb2_def001_handler_cancel.py \
  tests/test_ohb2_def001_reaper.py \
  docs/OPERATIONS_RUNBOOK.md \
  docs/decisions/OHB2-DEF001-FINAL-CONVERSATION-SCOPE-AMENDMENT.md \
  docs/audits/OHB2-DEF001-OWNER-WIDE-BLOCKING-REPORT.md \
  docs/audits/OHB2-DEF001-RELEASE-READINESS.md \
  .agent/PROGRESS.md

git diff --cached --check
git commit -m "fix(attachments): harden conversation-scoped routing (OHB2-DEF001-POST-AUDIT-HARDENING)"
git push -u origin agent/ohb2-def001-release-candidate
```

`Verify agent branch` then runs automatically. Read the result with:

```bash
gh run list --repo TM-AEM/OpenHandBot --workflow verify.yml \
  --branch agent/ohb2-def001-release-candidate --limit 1
gh run watch <run-id> --repo TM-AEM/OpenHandBot
gh run view <run-id> --repo TM-AEM/OpenHandBot --log-failed
```

If `CI` is required by name, after separate PR authorization:

```bash
gh pr create --repo TM-AEM/OpenHandBot --draft \
  --base main --head agent/ohb2-def001-release-candidate \
  --title "OHB2-DEF001 post-audit hardening" \
  --body "Release-readiness candidate; do not merge without E6/E7."

gh run list --repo TM-AEM/OpenHandBot --workflow ci.yml \
  --branch agent/ohb2-def001-release-candidate --limit 1
gh run view <run-id> --repo TM-AEM/OpenHandBot --log-failed
```

Do not merge, tag, deploy, or trigger the Enzonic workflow. Do not use
`workflow_dispatch` on `CI` (it has no manual trigger). If using
`Verify agent branch` by dispatch, the commit must already be pushed and the input must
be the full 40-character SHA.

### 5.3 What CI adds beyond local

- Python 3.11 matrix (local only 3.13).
- Coverage ratchet on both 3.11 and 3.13.
- Fresh GitHub runner with `pip install -r requirements-dev.txt`.
- Frontend `npm ci`, `npm run build`, `npm run lint`.
- pip-audit against the GitHub runner's advisory database (local run also passed).

**Risk R-4:** `CI` has `timeout-minutes: 10`. The local Python suite with coverage took
6:44; install, static checks, and pip-audit consume additional time. Monitor the first
run; if it times out, the owner decides whether to change the timeout (not in this task).

## 6. E6 — Independent review plan and checklist

E6 is **BLOCKED** until a genuinely separate reviewer is available. A self-review, a
second pass by the same agent, or a sub-agent in the same runtime/identity is **not**
E6.

Requirements:

1. **Separate identity** — a different human reviewer or a separate agent account/session
   that did not author or modify the candidate. Disclose any organizational or personal
   conflict of interest.
2. **Read-only scope** — the reviewer must not edit code, tests, or docs; findings only.
3. **Pinned target** — the exact candidate commit SHA (not a moving branch, not the
   working tree). The commit does not exist yet; E6 starts only after the E5 commit is
   pushed.
4. **Full access** — the candidate commit, the changed files, the tests, and the CI run.
5. **Evidence format** — severity (`Critical`/`High`/`Medium`/`Low`/`Info`), `file:line`,
   exact command/result, and disposition (`fixed`/`accepted`/`rejected`/`deferred`).
6. **Verdict** — `APPROVE`, `APPROVE WITH COMMENTS`, or `CHANGES REQUIRED`, with a signed
   identity and date. If no separate reviewer exists, record
   `INDEPENDENT_REVIEW_BLOCKED`; do not substitute self-review.

Checklist:

| # | Review item | Expected evidence |
| --- | --- | --- |
| 1 | F-1 source docs match the actual conversation-scoped behaviour | `bot/db.py`, `bot/handlers.py`; no stale owner-wide claims |
| 2 | F-2 provenance is honest; no fabricated approval | amendment document; F-2 status remains `UNVERIFIED` |
| 3 | T-1 assertions are effective, not dead code | mutation of unresolved scoping makes the control fail |
| 4 | T-2 has no silent skip | signature assertions; renamed `message_id` fails |
| 5 | T-3 uses real dispatch | `Application.process_update` + registered `CommandHandler` |
| 6 | T-4 races are deterministic and both outcomes covered | cancel-wins and reaper-wins tests; no sleeps/barriers |
| 7 | F-5 classification is inside the outbox `BEGIN IMMEDIATE` | `bot/db.py:5982-6009` |
| 8 | F-5 rejection rolls back; no outbox row; no prompt send | tests + transaction trace |
| 9 | F-5 preserves awaiting state and attachment evidence | probe + source; no consume/cancel/delete |
| 10 | F-5 conversation scope is correct | target set; other-conversation control |
| 11 | Non-blocking states (`NONE`, `CANCELLED`) remain non-blocking | F-5 cancelled test; classification source |
| 12 | Conversation isolation A/B and same-conversation blocking | 39 DEF-001 tests; source |
| 13 | Missing/conflicting identity fails closed | unresolved tests; R-1 terminal/live caveat |
| 14 | Cancellation authorization, CAS, idempotency, audit | `bot/db.py:2634`; 18 tests |
| 15 | Reaper CAS and evidence preservation | `bot/attachments.py`; 17 tests |
| 16 | Data preservation (intent, identity, bytes, audit) | tests + direct inspection |
| 17 | Lifecycle limitations are documented, not invented | `dispatching`/`uncertain`/`delivered`/`failed`/`rejected` no producer |
| 18 | CI evidence and coverage ratchet | E5 run logs + coverage output |
| 19 | No unrelated changes or secrets in the candidate | `git diff`, secret scan |

## 7. E7 — Owner acceptance checklist (separate from technical completion)

E7 is **NOT GRANTED**. The original instruction to solve the functional problem is not
formal acceptance. Keep these layers separate:

| Layer | Current status | Evidence required |
| --- | --- | --- |
| Technical implementation completion | implemented; local E3/E4 green | this report + code |
| Local test verification | E3/E4 green | commands in §4 |
| External CI verification | E5 **NOT RUN** | CI run URL/ID, SHA, conclusion |
| Independent review | E6 **BLOCKED** | separate reviewer report |
| Formal owner acceptance | E7 **NOT GRANTED** | owner-signed decision |
| Release authorization | E8 **NOT AUTHORIZED** | explicit release/deploy decision |

Owner acceptance checklist:

- [ ] Owner identity, date, and exact candidate SHA recorded.
- [ ] Owner has read the E3/E4 evidence and accepts the local results.
- [ ] E5 CI is green on the exact candidate SHA (or the owner explicitly accepts a
      documented CI limitation).
- [ ] E6 independent review is complete; every finding has a disposition.
- [ ] Owner accepts or rejects open risks R-1 (terminal/live identity conflict),
      R-3 (rejection notice semantics), R-4 (CI timeout), and the lifecycle limitations.
- [ ] Owner resolves F-2 provenance: supplies a verifiable approval record or explicitly
      accepts `UNVERIFIED`.
- [ ] Owner confirms data-retention/evidence-preservation expectations.
- [ ] Owner authorizes (or denies) release separately, with target, tag/commit, rollback,
      monitoring, and deployment window.
- [ ] Decision is recorded in the repository and (if available) the Notion tracker.
- [ ] E8 publication is not started before E7.

## 8. Notion tracker — BLOCKED, not updated

Availability check:

- No Notion tool is exposed in this session.
- `NOTION_TOKEN`, `NOTION_API_KEY`, `NOTION_API_TOKEN`, and `NOTION_MCP_TOKEN` are all
  **UNSET**.
- No `notion` CLI is installed.
- No `.openhands/` directory or MCP configuration is present.
- No Notion server is connected.

The «قائمة» tracker was **not** read or updated. Do not create a duplicate tracker or a
duplicate task entry. Paste the following block into the existing entry when a Notion
connector is available:

```text
OHB2-DEF001 — release readiness (2026-12-11)
- POST-AUDIT-HARDENING: implementation DONE (local)
- Tests: 4245 passed, 0 failed, 0 skipped (Python 3.13.15; 404.69s)
- Coverage: 12962/14626 (88.62%) — ratchet PASS on 3.13; 3.11 UNVERIFIED locally
- F-5: transactional acceptance guard; rollback, no outbox row, no prompt send,
  awaiting state preserved, attachment evidence untouched
- T-1..T-4: strengthened; mutation controls documented
- E5 CI: NOT RUN — requires owner-approved commit/push
- E6: INDEPENDENT_REVIEW_BLOCKED — no separate reviewer identity
- E7: NOT GRANTED — no formal owner acceptance
- Notion sync: this block is ready to apply; it has NOT been applied
- TASK: DONE (preparation) — local preparation complete
- RELEASE-READINESS: NOT ESTABLISHED — E5/E6/E7/Notion outstanding
```

## 9. Open risks and blockers

| ID | Risk / blocker | Severity | Impact | Next owner |
| --- | --- | --- | --- | --- |
| R-1 | Identity-conflict fail-closed is enforced for unresolved batches only; live/terminal scoping trusts the stored `conversation_id` | Low (corruption-only) | A corrupted DB could associate a terminal/live batch with a different conversation without blocking it | Owner/E6 decide whether to extend fail-closed |
| R-2 | `rejected` also has no producer; the prior audit report §8.1 omitted it | Low/Info | Documentation only; no current behaviour change | Update the audit report in a later task |
| R-3 | F-5 rejection sends a best-effort Telegram rejection notice | Info | No prompt/outbox send; clarify if “no Telegram send” means zero API calls | Owner/E6 |
| R-4 | `CI` timeout is 10 minutes; local suite is 6:44 | Low | First CI run may time out | Owner decides on timeout if needed |
| R-5 | Python 3.11 and its coverage ratchet were not run locally | Info | CI must verify | E5 |
| R-6 | Frontend build/lint not run locally (no `node_modules`) | Info | CI must verify; changes are Python/docs only | E5 |
| R-7 | `dispatching`/`uncertain`/`delivered`/`failed`/`rejected` have no producer; Stage B not implemented | Info | No recovery path for those states | Stage B / owner |
| R-8 | E5/E6/E7/Notion are outstanding | **Blocker** | Release readiness is not established | Owner |
| R-9 | F-2 formal approval is `UNVERIFIED` | **Blocker** for formal acceptance | No verifiable approval record in-repo | Owner |

## 10. Release-readiness checklist

| Gate | Status |
| --- | --- |
| E0 baseline and inventory | ✅ |
| E1 static checks | ✅ |
| E2 probes | ✅ |
| E3 focused tests | ✅ |
| E4 full suite | ✅ |
| E5 CI | ❌ NOT RUN |
| E6 independent review | ❌ BLOCKED |
| E7 owner acceptance | ❌ NOT GRANTED |
| E8 publication | ❌ NOT AUTHORIZED |
| Notion tracker | ❌ BLOCKED |
| Release readiness | ❌ NOT ESTABLISHED |

## 11. Final Git state and authorization confirmation

Final state after creating this report:

| Item | Baseline | Final | Delta |
| --- | --- | --- | --- |
| Branch / `HEAD` / tree | `main` / `9c8b475…` / `f9b224b…` | same | none |
| Staged | 0 | 0 | 0 |
| Modified | 7 | 7 | 0 |
| Untracked | 4 | 5 (4 tests + this report) | +1 report |
| Deleted | 0 | 0 | 0 |
| Ignored | 289 | 289 | 0 |
| `git diff --shortstat` | 7 files, +477/−52 | same | none |

**Preservation proof:** no `git add`, `git commit`, `git push`, `git merge`, `git reset`,
`git clean`, `git restore`, tag, PR, or deployment command was executed. The four
pre-existing untracked test files were not edited by this task; their SHA-256 values are
recorded in §1.1. The only new path is
`docs/audits/OHB2-DEF001-RELEASE-READINESS.md`. No remote state was changed.

**Authorization confirmation:** no commit, amend, push, merge, PR, deployment, publication,
production workflow trigger, or remote repository modification occurred.

## 12. Handover — exact next action

1. **Owner decision (E7 prerequisite):** approve or reject a commit/push of the DEF-001
   working set. If approved, run the E5 plan in §5.2 on an `agent/**` branch; do not push
   `main`.
2. **E5:** record the workflow run ID, exact SHA, conclusion, and failed-step logs.
3. **E6:** appoint a separate reviewer with read-only access to that exact SHA and the
   checklist in §6. If none exists, keep `INDEPENDENT_REVIEW_BLOCKED`.
4. **E7:** use the checklist in §7; do not infer acceptance from this report, from green
   tests, or from the original instruction.
5. **E8:** only after E5, E6, and E7; separate explicit release authorization.

Until those steps are complete, the task is **DONE (preparation)** but the release
status is **NOT ESTABLISHED / NOT RELEASED**.
