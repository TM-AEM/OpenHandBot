# OHB2 — Fresh Full-Bot Defect Audit and Remediation

## 1. Task ID and verdict

- **Task ID:** `OHB2-FRESH-FULL-BOT-DEFECT-AUDIT-AND-REMEDIATION`
- **Verdict:** **DONE**
- **Date:** 2026-12-20
- **Scope of verdict:** all confirmed, actionable defects found in this audit were fixed;
  the local required gates passed. This is not a CI result, not owner acceptance, and not
  publication.

## 1.1 Post-review documentation status

- `f465ed9d3f0b70089231b78a33306f0eb001a8e6` is the historical baseline and the first
  commit containing this report.
- `7c4f798b1cae356ccbf1ffce6c493bc225c0d58d` is the later remediation target commit and a
  subsequent amendment commit for this report.
- The independent-review attempt for `7c4f798` was blocked before source inspection and
  produced no review session, findings, or commit.
- A subsequent review used a disposable archive copy but was not independently isolated by
  identity or infrastructure. Its verdict is `INDEPENDENT_REVIEW_PARTIAL`, not
  `INDEPENDENT_REVIEW_PASS`.
- R-01/R-02/R-03 were accepted locally; R-05 failed in the target commit because the
  documentation was inconsistent.
- Owner acceptance and project closure have not been granted.
- Current Notion status: `NOT UPDATED — NOTION_UNAVAILABLE`.

## 2. Initial baseline

| Item | Value |
|---|---|
| Repository path | `/workspace/project/OpenHandBot` |
| Branch | `main` |
| HEAD | `951c633f2d49f1864118a2a102f0405312b04275` |
| HEAD tree | `61697dca98207871ab67394ecec2c169d00960e8` |
| Upstream | `origin/main` at the same commit |
| Working tree before edits | clean (`git status --short --branch` only the branch line) |
| Other worktrees | `agent/ohb2-watch-watcher-side-cas-findings-remediation` worktree was present and left untouched |
| Python | 3.13.15 |
| SQLite | 3.46.1 |
| Test tools | pytest 9.0.3, pytest-asyncio 1.3.0, pytest-timeout 2.4.0, pytest-cov 7.1.0, coverage 7.17.5 |
| Static/security tools | pyflakes 4.0.3, bandit 1.9.4, pip-audit 2.10.1 |
| Test config | `pytest.ini`: `asyncio_mode=auto`, 60s timeout, warnings-as-errors with two documented third-party exceptions |
| Ignored artifacts | only Python caches (`.pytest_cache/`, `__pycache__/`); no ignored project data or secrets were touched |

No commit, push, merge, PR, deployment, production Telegram call, or production OpenHands
call was made. No branch was changed.

## 3. Audit scope and files inspected

Primary runtime paths:

- `bot/outbox.py` — outbox delivery, completion, creation, cleanup, workers.
- `bot/db.py` — completion leases, cleanup transitions, polling/ack lifecycle, update
  dedupe, notification inbox/state, deletion, schema/migrations.
- `bot/polling.py` — poller lease, fetch/dispatch/acknowledgement ordering, reset handling.
- `bot/notifier.py` — proactive notification delivery, pending markers, inbox recovery.
- `bot/handlers.py` — authorization/private-chat guard, dedupe barrier, prompt dispatch,
  update outcomes, attachment intake.
- `bot/app.py`, `bot/config.py`, `main.py` — startup/shutdown, worker ownership, config
  validation, attachment flags.
- `bot/response_display.py`, `bot/attachments.py`, `bot/agent_files.py` — response-part
  generation handling, local staging, remote upload policy.
- Existing tests, especially `tests/test_prompt_cleanup.py`,
  `tests/test_telegram_prompt_cleanup_durable.py`,
  `tests/test_r3_prompt_batch_lifecycle.py`,
  `tests/test_stabilization_f02_f06.py`,
  `tests/test_audit_remediation_f01_f07.py`,
  `tests/test_f01_seven_day_update_id_reset.py`,
  `tests/test_response_display_invalidation.py`, and the full suite.
- Operational docs: `docs/OPERATIONS_RUNBOOK.md`, `docs/BOT-FEATURES-AR.md`.

## 4. Confirmed defects and root causes

### D1 — Stale completion worker could clear or overwrite a newer completion lease

- **Severity:** High.
- **Component:** `bot/db.py` completion methods; `bot/outbox.py` completion paths.
- **Baseline evidence:** at `HEAD`, `clear_completion_pending()` deleted by
  `(ref_kind, ref_id)` only, and `bump_completion_attempt()` updated any row without a
  lease predicate. The lease was only a timestamp in `next_attempt_at`; there was no
  renewal while a Telegram send was awaiting a response.
- **Failure scenario:** worker A claims a row with lease L1; the send takes longer than
  `COMPLETION_CLAIM_LEASE_SECONDS`; worker B claims the row with lease L2; A then
  completes or fails and deletes/updates the row owned by B. This can erase B's retry
  state or make A's confirmation clear a newer owner's work.
- **Root cause:** no ownership/CAS on `clear_completion_pending` or
  `bump_completion_attempt`; no renewal during delivery.
- **Impact:** stale-write and duplicate-confirmation risk in the local completion state.
  Telegram delivery itself was already explicitly at-most-once, not exactly-once.
- **Fix:** `bot/db.py:7468` adds `renew_completion_claim`; `bot/db.py:7490` adds
  `completion_claim_is_current`; `bot/db.py:7525` makes `bump_completion_attempt`
  lease-conditional; `bot/db.py:7568` makes `clear_completion_pending` lease-conditional.
  `bot/outbox.py:489` adds a bounded renewal task used by both completion paths, and
  `bot/outbox.py:523`/`701` check ownership before and after the send. No schema change
  was needed; the existing `next_attempt_at` value is the ownership token.

### D2 — Creation completion had no lease and could send a duplicate confirmation

- **Severity:** High.
- **Component:** `bot/outbox.py::_complete_creation`.
- **Baseline evidence:** `git show HEAD:bot/outbox.py` lines 620–636 called
  `safe_send_checked()` directly, then cleared the row; there was no
  `claim_completion_by_id` call. The inline `_finish_creation` path and
  `CompletionWorker` could therefore both send the creation notification.
- **Failure scenario:** `complete_creation_done()` commits the completion intent; the
  inline path starts sending the link; the worker claims the same due row and also
  sends. Two confirmations are delivered for one creation.
- **Root cause:** creation completion was missing the ownership protocol that the
  outbox completion path already used.
- **Impact:** duplicate user-visible creation notifications.
- **Fix:** `bot/outbox.py:701` adds `claimed`, claims the row when called inline, and
  `bot/outbox.py:2100` passes `claimed=True` from `CompletionWorker`. The send is
  lease-checked and the clear is lease-conditional.

### D3 — Cleanup treated any Telegram error containing "not found" as success

- **Severity:** Medium.
- **Component:** `bot/outbox.py::_delete_message_for_cleanup`.
- **Baseline evidence:** `git show HEAD:bot/outbox.py` lines 267–280 checked only
  `"not found" in text` before returning `True`. `Forbidden("chat not found")` and
  similar non-message failures therefore looked like an already-deleted message.
- **Failure scenario:** cleanup tries to delete a tracked prompt in a chat where the bot
  is forbidden. The broad matcher returns success, `_run_persisted_cleanup` advances to
  `cleanup_state='done'`, and the operator loses the real failure evidence.
- **Root cause:** substring matching instead of the existing typed
  `response_display.classify_delete_error()` policy.
- **Impact:** false cleanup success and misleading operator state.
- **Fix:** `bot/outbox.py:268` now classifies through `classify_delete_error`; only
  `already_gone` is success. `permanent`/`transient` remain failures and retain evidence.

### D4 — Legacy creation completion text was not normalized

- **Severity:** Low/Medium.
- **Component:** `bot/outbox.py::_complete_creation`.
- **Baseline evidence:** `git show HEAD:bot/outbox.py` line 633 used
  `item.notice_text` directly. An old persisted creation row with
  `notice_text = "اتبعت ✅"` would deliver that legacy text.
- **Failure scenario:** after an upgrade, a creation completion row created by an older
  version is recovered; the user receives the old wording instead of the current
  canonical confirmation.
- **Root cause:** the outbox path normalized legacy text, but the creation path did not.
- **Impact:** stale user-facing wording; contract inconsistency.
- **Fix:** `bot/outbox.py:99` defines `_LEGACY_SENT_NOTICE`; `bot/outbox.py:738`
  normalizes the exact legacy value to `تم الإرسال بنجاح`.

### D5 — Operational feature documentation described the retired cleanup timing and wording

- **Severity:** Low.
- **Component:** `docs/BOT-FEATURES-AR.md`.
- **Baseline evidence:** it said the success notice was `اتبعت ✅` and cleanup ran at
  T+5/T+10.
- **Current behavior:** confirmation text is `تم الإرسال بنجاح`, the transient
  confirmation is deleted immediately, and owner messages are deleted immediately.
- **Impact:** operators could expect delayed deletion and the wrong confirmation text.
- **Fix:** `docs/BOT-FEATURES-AR.md:497` and `:503` now match the R3 runtime behavior.

## 5. Historical finding revalidation matrix

| Finding | Classification | Evidence / disposition |
|---|---|---|
| F-01 — stale response-part generation race | **ALREADY_FIXED** | `bot/db.py:9040` performs the generation/lifecycle check and write in one `BEGIN IMMEDIATE` transaction; `bot/response_display.py:124` deletes a part whose generation is no longer current. Full suite and response-display tests pass. No new evidence of the original race. |
| F-02 — completion lease expiry, duplicate confirmation, stale ownership | **CONFIRMED_CURRENT** then fixed | Baseline had no renewal and unconditional clear/bump; see D1. Fixed with lease CAS, renewal, and ownership checks. |
| F-03 — false cleanup success from broad "not found" matching | **CONFIRMED_CURRENT** then fixed | Baseline `_delete_message_for_cleanup` matched any `"not found"`; see D3. Regression test `test_cleanup_forbidden_chat_not_found_is_not_success` now passes. |
| F-04 — seven-day polling reset boundary and restart behavior | **ALREADY_FIXED** | `bot/db.py:8287` requires a current boundary and authoritative activity evidence; `bot/db.py:8364` performs the reset atomically, increments lifecycle, clears the boundary, and records the reset anchor. Existing F-01 reset/lifecycle tests pass. |
| F-05 — legacy creation completion text normalization | **CONFIRMED_CURRENT** then fixed | Outbox path was already canonical; creation path was not. See D4. Regression test `test_legacy_creation_notice_is_normalized` now passes. |
| M10 — prior surviving mutation | **UNVERIFIED** | No M10 definition exists in the current `tests/_mutation_harness.py`; the historical record only names M9/M10 without a reproducible mutation target. No claim is made that M10 is fixed. |
| M11 — weakened path validation mutation | **ALREADY_FIXED / CAUGHT** | Ran `tests/_mutation_harness.py --id M11`; result `CAUGHT`, exit 1, original SHA restored. The mutation weakened `bot/files.py::is_safe_workspace_path`; the path tests detected it. |
| `on_sent` event-loop blocking concern | **NOT_REPRODUCIBLE** | `on_sent` is a synchronous cache-invalidation callback (`refresh_service.request_immediate`) with no blocking I/O in the reviewed path. No failing behavior was established; no speculative refactor was made. |
| Known ambiguous Telegram delivery window | **CONFIRMED / REMAINS** | The code and runbook explicitly state there is no exactly-once guarantee after Telegram accepts a message but the process dies before local clearing. This audit did not change that product guarantee. |

## 6. Changes implemented

| File | Reason |
|---|---|
| `bot/db.py` | Added lease renewal/current checks; made completion bump/clear ownership-safe. |
| `bot/outbox.py` | Classified cleanup deletion errors; normalized legacy creation text; added creation completion claim; added lease renewal and ownership checks. |
| `tests/test_fresh_audit_remediation.py` | Six deterministic regression tests for D1–D4. |
| `docs/BOT-FEATURES-AR.md` | Removed stale T+5/T+10 and `اتبعت ✅` claims. |

No public signature was removed. `clear_completion_pending` and
`bump_completion_attempt` gained optional keyword parameters, so existing callers keep
working. No schema migration was added.

## 7. Regression tests added

`tests/test_fresh_audit_remediation.py`:

1. `test_cleanup_forbidden_chat_not_found_is_not_success` — `Forbidden("chat not found")`
   must end `cleanup_state='failed'`, not `done`.
2. `test_legacy_creation_notice_is_normalized` — exact `اتبعت ✅` must deliver
   `تم الإرسال بنجاح`.
3. `test_concurrent_creation_completion_sends_one_notice` — concurrent inline
   completions produce one send.
4. `test_stale_completion_owner_cannot_clear_newer_lease` — stale clear returns False
   and leaves the newer lease intact.
5. `test_completion_lease_renewal_requires_current_owner` — renewal only succeeds for the
   current lease value.
6. `test_stale_completion_owner_cannot_bump_newer_lease` — stale failure accounting
   returns 0 and leaves the newer lease/attempts intact.

## 8. Verification commands and actual results

| Check | Command | Result |
|---|---|---|
| Focused new tests | `python -m pytest -q tests/test_fresh_audit_remediation.py -p no:cacheprovider` | **PASS** — 6 passed |
| Related completion/cleanup tests | `python -m pytest -q tests/test_fresh_audit_remediation.py tests/test_prompt_cleanup.py tests/test_telegram_prompt_cleanup_durable.py tests/test_r3_prompt_batch_lifecycle.py tests/test_stabilization_f02_f06.py tests/test_audit_remediation_f01_f07.py tests/test_resurrection_fix.py tests/test_outbox.py tests/test_conversation_deletion.py -p no:cacheprovider` | **PASS** — 201 passed |
| Documentation parity | `python -m pytest -q tests/test_doc_code_parity.py -p no:cacheprovider` | **PASS** — 16 passed |
| Full suite | `python -m pytest -q -p no:cacheprovider` | **PASS** — 3631 passed, 60 subtests passed |
| Full suite + coverage | `python -m pytest -q --cov=bot --cov=main --cov-report=term -p no:cacheprovider` | **PASS (tests only)** — 3631 passed, 60 subtests passed; TOTAL 89%. This is a historical local run, not a CI coverage-ratchet result. |
| Compile | `python -m compileall -q bot automation tools main.py tests` | **PASS** — exit 0 |
| Pyflakes | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | **PASS** — exit 0 |
| Bandit | `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613` | **PASS** — exit 0; 0 high-severity findings |
| Dependency audit | `python -m pip_audit -r requirements-dev.txt` | **PASS** — no known vulnerabilities |
| Quality gates | `python3 tools/check_quality_gates.py` | **PASS** — G1–G7 OK |
| Diff integrity | `git diff --check` | **PASS** — exit 0 |
| M11 mutation | `python3 tests/_mutation_harness.py --id M11` | **CAUGHT** — exit 1; source restored byte-for-byte |

Baseline context: the immediately preceding full run at `HEAD` was 3625 passed; the
post-fix full run is 3631 passed (six new tests). These are local E4 results, not CI.

## 9. Remaining risks and unresolved decisions

- **No exactly-once Telegram delivery.** The documented crash window remains: Telegram
  may accept a confirmation and the process may die before the local completion row is
  cleared. The lease renewal narrows but does not eliminate this window. Changing it
  requires a product/architecture decision and a provider idempotency contract.
- **Crash after a successful send but before local cleanup persistence** can still cause
  a later duplicate confirmation. This is explicitly accepted in the runbook.
- **M10** could not be revalidated because the current mutation harness has no M10
  definition and no reproducible target. It remains `UNVERIFIED`, not claimed fixed.
- **No CI run.** The local full suite, static checks, and gates passed; CI was not
  executed (and no push was made).
- No production database or external API was accessed.

## 10. Final Git status and changed files

**Session vs containing commit (F-03):** statements below about staging, committing, and
pushing describe the remediation session that authored this report. They do not mean the
report is uncommitted: the report was first committed in
`f465ed9d3f0b70089231b78a33306f0eb001a8e6` and subsequently amended in
`7c4f798b1cae356ccbf1ffce6c493bc225c0d58d` and later commits. The remediation session
itself did not stage, commit, or push its working-tree edits.

Delivery-record correction (R-05): this section originally said "no commit". That is true
only for the remediation session itself: the remediation edits were made on a working tree
and no commit was created while that session ran. The snapshot that was later handed to the
independent-review attempt **is** an existing public commit,
`f465ed9d3f0b70089231b78a33306f0eb001a8e6` ("fix(ohb2): harden completion leases, cleanup,
and legacy notices"), created after this report was written and before the blocked
independent-review attempt. No review-session commit exists. So the accurate statement is:

- Source snapshot: existing commit `f465ed9d3f0b70089231b78a33306f0eb001a8e6` on `main`.
- Commit created during remediation execution: none (the edits below were uncommitted at the
  time this report was written).
- Commit created by the blocked review attempt: none.
- Process correction (2026-12-21): the later independent-review attempt for `7c4f798` was
  blocked at the environment gate before source inspection. It produced no review session,
  findings, or commit. "No review commit" therefore remains true, but it must not be read
  as evidence that an independent review occurred or accepted the snapshot. A later
  disposable-copy review was `INDEPENDENT_REVIEW_PARTIAL`; it did not create a commit.

The working tree at the end of the remediation session contained only these intended changes:

```text
 M bot/db.py
 M bot/outbox.py
 M docs/BOT-FEATURES-AR.md
?? tests/test_fresh_audit_remediation.py
?? docs/reviews/OHB2-FRESH-FULL-BOT-DEFECT-AUDIT-AND-REMEDIATION.md
```

## 11. Explicit safety statement

During the remediation session: no new commit was created from the working tree, no push,
merge, pull request, deployment, production CI execution, production Telegram call,
production OpenHands call, production database access, secret access, reset, clean, force
operation, or destructive Git command was performed. No branch was changed. Existing
worktrees and review artifacts were preserved.

After that session, the reviewed snapshot was published as an existing commit
`f465ed9d3f0b70089231b78a33306f0eb001a8e6` on `main`; that commit also first contained this
report. The report was subsequently amended in `7c4f798` and later commits. The later
independent-review attempt for `7c4f798` was blocked before source inspection; no review
session started and no review commit exists. A subsequent review of `7c4f798` used a
disposable archive copy but was not independently isolated by identity or infrastructure,
so its verdict is
`INDEPENDENT_REVIEW_PARTIAL`, not `INDEPENDENT_REVIEW_PASS`. This statement is corrected here
(R-05) so that "no new commit during execution" is not read as "no commit exists", and so that
the blocked attempt is not misread as an independent review. Owner acceptance and project
closure have not been granted.
