# OHB2 — Targeted Remediation of Independent-Review Findings R-01, R-02, R-03 (and R-05 report correction)

## 1. Task ID and verdict

- **Task ID:** `OHB2-FRESH-AUDIT-R01-R02-R03-TARGETED-REMEDIATION`
- **Verdict:** **DONE (LOCAL)**
- **Date:** 2026-12-21
- **Scope of verdict:** the four findings are remediated and locally verified (E0–E4 plus
  disposable-copy mutation checks). This is not CI, not independent review, not owner
  acceptance, and not publication. No commit, push, PR, deploy or production call was made.

## 1.1 Review-status and chronology correction

This section is a documentation correction; it does not change the historical test results.

- **Historical baseline:** `f465ed9d3f0b70089231b78a33306f0eb001a8e6`
  (`2026-12-21T01:27:42Z`, tree `74088ad072f7a6d69c8e28db7c0e1d53869f00c3`) is the
  parent/historical snapshot for the R-01/R-02/R-03 findings.
- **Remediation target:** `7c4f798b1cae356ccbf1ffce6c493bc225c0d58d`
  (`2026-12-21T02:43:37Z`, tree `6e5e359e8e9e614e6462957a082ba25e7b5dc4f2`) is the
  commit that contains the R-01/R-02/R-03 remediation.
- **Historical mutation evidence:** the MUT3 statement below is historical evidence recorded
  for the earlier remediation. It is not the later `7c4f798` review and is not an independent
  PASS.
- **Blocked independent-review attempt:** the attempt for `7c4f798` was blocked before source
  inspection. It produced no review session, findings, or commit.
- **Subsequent review:** `7c4f798` was reviewed against a disposable archive copy. The review
  was not independently isolated by identity or infrastructure. Its verdict is
  **`INDEPENDENT_REVIEW_PARTIAL`**, not `INDEPENDENT_REVIEW_PASS`.
- **Outcome:** R-01, R-02, and R-03 were accepted locally based on the available code, tests,
  and mutations. R-05 failed in the target commit because the documentation was inconsistent.
- **Owner acceptance / closure:** not granted.

## 2. Baseline

| Item | Value |
|---|---|
| Repository | `/workspace/chats/01847c327839a1ac945c518b/OpenHandBot` (fresh clone of `TM-AEM/OpenHandBot`) |
| Branch | `main`, tracking `origin/main` |
| HEAD | `f465ed9d3f0b70089231b78a33306f0eb001a8e6` |
| HEAD timestamp | 2026-12-21 01:27:42 +0000 |
| HEAD subject | `fix(ohb2): harden completion leases, cleanup, and legacy notices` |
| Historical reviewed snapshot (parent) | same commit (verified by `git rev-parse HEAD`) |
| Working tree before edits | clean: staged 0 / modified 0 / untracked 0 / deleted 0 / ignored 0 |
| Diff before edits | empty (`git diff --shortstat` produced no output) |
| Python used | 3.12.3 in a dedicated virtualenv built from `requirements-dev.txt` |

The checkout is exactly the reviewed commit (archive SHA-256
`5aadc59d64d0dcdfee68726da0aa6982a726c476fab7c62119e60424602d3484`), so no reconciliation
was needed and no pre-existing user change had to be preserved.

## 3. Root cause of each finding

### R-01 — renewal-expiry predicate was not covered
`bot/db.py:7468` `renew_completion_claim` is fenced by two conditions: lease equality
(`next_attempt_at=?`) and expiry (`next_attempt_at > ?`). The only committed renewal test handed
in a lease value that no longer matched the row, so the equality predicate alone rejected it and
the expiry predicate was never exercised. Removing `AND next_attempt_at > ?` therefore kept the
suite green in the historical MUT3 mutation evidence. This is historical remediation evidence,
not the later `7c4f798` review and not an independent PASS.

### R-02 — creation send had no pre-send ownership check
`bot/outbox.py::_complete_creation` verified the lease was non-null and checked ownership only
*after* the send, before clearing. With `claimed=True` (the `CompletionWorker` path) the function
trusted the caller completely, so an expired or superseded claim could still authorize a Telegram
send. `_complete_outbox` already had the pre-send `completion_claim_is_current` check, so the two
parallel paths disagreed.

### R-03 — concurrency test could hang instead of failing
`tests/test_fresh_audit_remediation.py::test_concurrent_creation_completion_sends_one_notice`
waited with an unbounded loop:
`while not bot.send_calls: await asyncio.sleep(0)`.
When the claim is removed, the row has no lease, `_complete_creation` returns at the
"no valid lease" guard, the fake bot never records a send, and the loop never ends. The test then
failed only because `pytest.ini` sets a 60 s timeout, not because of an assertion.

### R-05 — inaccurate delivery record
`docs/reviews/OHB2-FRESH-FULL-BOT-DEFECT-AUDIT-AND-REMEDIATION.md` §10 said "no commit", which
reads as "no commit exists". The historical reviewed snapshot is an existing public commit
`f465ed9`; the later remediation target is `7c4f798`.

## 4. Changes made

| File | Change | Rationale |
|---|---|---|
| `bot/outbox.py` | Added a `completion_claim_is_current` check immediately before the creation send (after the lease-value guard, before the notice text and the renewal task). | R-02: a stale, expired or superseded claim must not authorize delivery. There is no `await` between the check and `safe_send_checked`, so no time-of-check/time-of-use gap is introduced. |
| `tests/test_fresh_audit_remediation.py` | Added `test_completion_renewal_rejects_caller_own_expired_lease` (+ exact-boundary case). | R-01: exercises the expiry predicate with the caller's own stored, expired lease value. |
| same | Added `test_creation_delivery_allowed_for_current_claim`, `test_creation_delivery_rejected_for_expired_claim`, `test_creation_delivery_rejected_for_superseded_claim`, `test_creation_delivery_rejected_when_claim_disappears_before_send`, `test_unclaimed_creation_caller_still_claims_and_delivers`. | R-02: positive, negative and preserved-behavior coverage. |
| same | Rewrote `test_concurrent_creation_completion_sends_one_notice` with bounded waits (2 s) and an explicit diagnostic assertion; added `on_send_start` to the test-local `RecordingBot`. | R-03: fail promptly and diagnostically; cleanup runs from `finally`; no reliance on `pytest-timeout`. |
| `docs/reviews/OHB2-FRESH-FULL-BOT-DEFECT-AUDIT-AND-REMEDIATION.md` | Corrected §10 and §11 wording. | R-05: separate the snapshot commit, the remediation-session commit (none) and the review-session commit (none). |
| `.agent/PROGRESS.md` | New task section at the top with baseline, acceptance criteria and pointers. | AGENTS.md §2.2/§9: keep progress and the contract current. |

No production module other than `bot/outbox.py` was touched. No schema, migration, workflow,
dependency or documentation outside the two named files was changed. `bot/db.py` needed no edit:
the predicate under test already exists and is correct; only its test was missing.

## 5. Tests added or changed

New (6):
1. `test_completion_renewal_rejects_caller_own_expired_lease` — R-01.
2. `test_creation_delivery_allowed_for_current_claim` — R-02 positive.
3. `test_creation_delivery_rejected_for_expired_claim` — R-02 negative.
4. `test_creation_delivery_rejected_for_superseded_claim` — R-02 takeover.
5. `test_creation_delivery_rejected_when_claim_disappears_before_send` — R-02 vanished claim.
6. `test_unclaimed_creation_caller_still_claims_and_delivers` — R-02 preserved behavior.

Changed (1): `test_concurrent_creation_completion_sends_one_notice` (R-03).

The file went from 6 to 12 tests; the assertion `bot.sent == [(OWNER, "بدأ الشات")]` and the
persisted-state assertion (`completion_pending` row is gone) are unchanged in the concurrency test.

## 6. Verification commands and results

All commands ran from the repository root with
`PYTHONDONTWRITEBYTECODE=1` and the task venv.

| # | Check | Command | Result |
|---|---|---|---|
| 1 | New/changed focused file | `python -m pytest -q -p no:cacheprovider tests/test_fresh_audit_remediation.py` | **12 passed** in 0.92s, exit 0 |
| 2 | Related completion/outbox subsystem | `python -m pytest -q -p no:cacheprovider tests/test_fresh_audit_remediation.py tests/test_prompt_cleanup.py tests/test_telegram_prompt_cleanup_durable.py tests/test_r3_prompt_batch_lifecycle.py tests/test_stabilization_f02_f06.py tests/test_audit_remediation_f01_f07.py tests/test_resurrection_fix.py tests/test_outbox.py tests/test_conversation_deletion.py` | **208 passed** in 12.04s, exit 0 (was 202 before; +6 new) |
| 3 | Full suite | `python -m pytest -q -p no:cacheprovider` | **3637 passed, 60 subtests passed** in 224.52s, exit 0 (baseline at `f465ed9`: 3631 + 60; +6) |
| 4 | Compile | `python -m compileall -q bot automation tools main.py tests` | exit 0 |
| 5 | Lint | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | exit 0, no output |
| 6 | SAST | `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613 -q` | exit 0, no high-severity findings |
| 7 | Diff hygiene | `git diff --check` | exit 0 |
| 8 | Quality gates | `python tools/check_quality_gates.py` | G1–G7 PASS, `quality gates: OK`, exit 0 |

Not run, and why: CI (prohibited), `pip-audit` (no dependency changed; needs live advisory DB),
coverage ratchet (no coverage claim made), Node/frontend tests (no frontend change).

## 7. Mutation-test results

Each mutation was applied to a **disposable copy** (`mut-r01r02r03/<name>`) of the edited tree
with an exact-text patch that asserts exactly one occurrence matched. The working tree was never
mutated, and the historical review artifacts were not touched.

| Mutation | Target | Detector | Exit | Result |
|---|---|---|---|---|
| Remove `AND next_attempt_at > ?` from `renew_completion_claim` | `bot/db.py` | `test_completion_renewal_rejects_caller_own_expired_lease` | 1 | **CAUGHT** — `AssertionError: assert True is False` on renew with the caller's own expired lease |
| Remove the R-02 pre-send ownership guard | `bot/outbox.py` | `-k creation_delivery` | 1 | **CAUGHT** — `test_creation_delivery_rejected_for_expired_claim` and `..._superseded_claim` failed with `assert [(4242, 'بدأ الشات')] == []`; 2 passed (positive case and the vanished-claim case, which is caught earlier by the row-presence guard) |
| Remove the creation claim mechanism | `bot/outbox.py` | `test_concurrent_creation_completion_sends_one_notice` | 1 | **CAUGHT in 2.58s** — `AssertionError: creation completion did not claim the row before sending (first_done=True, send_calls=[])`. Not a timeout. |

The R-03 mutation confirms the acceptance requirement: failure is fast and diagnostic, and the
global 60 s `pytest-timeout` is not the assertion mechanism.

## 8. Remaining risks and limitations

- **No exactly-once Telegram delivery.** The crash window after Telegram accepts a message and
  before the local row is cleared still exists. The R-02 guard narrows who may send; it cannot
  make delivery exactly-once.
- **R-02 guard scope.** The guard proves the local claim is current immediately before the call.
  Telegram acceptance and local persistence remain two separate events.
- **`clear_completion_pending` lease form** still does not require an unexpired lease
  (`bot/db.py:7568`). Callers check ownership first. R-04 from the review remains OPEN by design;
  it was out of scope for this task.
- **Single-process assumption.** Ownership safety relies on SQLite conditional writes inside one
  process; multi-process writers were not exercised here. Multi-process concurrency has not
  been established by the available tests.
- **R-02 slow/stalled send.** Lease renewal is best-effort every 10 seconds against a 30-second
  lease. If the send is slow or stalled and renewal fails or is delayed, another worker can
  claim the row after expiry. The pre-send guard does not close this window; a duplicate
  confirmation remains possible. No exactly-once Telegram guarantee is claimed.
- **R-03 timeout diagnostics.** All three relevant bounded waits in
  `test_concurrent_creation_completion_sends_one_notice` use `_wait_with_diagnostics`: the
  pre-send event wait, the second completion task, and the first completion task after release.
  The helper wraps the awaitable in `asyncio.wait_for(..., timeout=2.0)`; on timeout it raises
  `AssertionError` with the path label, timeout value, task done/cancelled state (when a task is
  supplied), and the observed `send_calls`. The test's `finally` block releases the send gate,
  cancels any still-pending task, and gathers it, so cleanup remains bounded. The helper is
  test-only; it does not change production timeout behavior, and its diagnostic is textual
  state captured after `wait_for` cancellation rather than a preserved coroutine stack trace.
- **B-03 test-name overstatement.**
  `test_creation_delivery_rejected_when_claim_disappears_before_send` removes the row before
  invoking `_complete_creation`; it exercises the initial row-presence check, not a
  disappearance between the pre-send guard and the send. The expired and superseded tests cover
  the pre-send guard.
- **Environment:** Python 3.12.3 only. CI (Python 3.11/3.13) was not run.
- **Not done here:** independent review (E6), owner acceptance (E7), publication (E8).

## 9. Notion update status

The OpenHandBot tracker page «قائمة» was searched for the exact Task ID
`OHB2-FRESH-AUDIT-R01-R02-R03-TARGETED-REMEDIATION` before writing. No matching entry existed, so
one tracker section was appended with the status, changed files, test evidence, mutation results
and limitations. Notion was updated through the existing integration in the `notion_dao-pyroid`
account (workspace «مساحة عمل TY TY»). This is a tracker record only, not independent acceptance.

**Current status (2026-12-21):** `NOT UPDATED — NOTION_UNAVAILABLE`. No usable Notion
token, client, or CLI is available in this runtime; the historical update above is not a
current update and is not claimed as one.

## 10. Git status after implementation

**Session vs containing commit (F-03):** the "no staging/commit/push" statements in this
report describe the remediation session that authored it. They do not mean this report is
uncommitted: the full audit report was first committed in
`f465ed9d3f0b70089231b78a33306f0eb001a8e6`, and this targeted report was added in
`7c4f798b1cae356ccbf1ffce6c493bc225c0d58d`; later commits amended the documentation. The
remediation session itself did not stage, commit, or push.

```
$ git status --porcelain
 M .agent/PROGRESS.md
 M bot/outbox.py
 M docs/reviews/OHB2-FRESH-FULL-BOT-DEFECT-AUDIT-AND-REMEDIATION.md
 M tests/test_fresh_audit_remediation.py
?? docs/reviews/OHB2-FRESH-AUDIT-R01-R02-R03-TARGETED-REMEDIATION.md

$ git diff --shortstat
 4 files changed, 266 insertions(+), 21 deletions(-)

$ git diff --check
(no output, exit 0)
```

Staged / deleted / ignored: 0 / 0 / 0. One untracked file: this report.

No file was staged, committed, pushed, merged, or deployed. No `git add .` / `git add -A`,
`git reset`, `git clean`, force operation or broad deletion was used. The untracked file is this
report.

## 11. Safety statement

No commit, push, merge, pull request, deployment, CI invocation, production Telegram or
OpenHands call, production database access, or secret access occurred. Mutation testing used
disposable copies only. The historical review evidence directory was read-only for this task
and was not modified. No independent PASS is claimed.

## 12. Addendum — 2026-12-21 verification of `7c4f798`

- Re-verified the committed implementation at `7c4f798b1cae356ccbf1ffce6c493bc225c0d58d`
  (parent `f465ed9`) with the actual source and tests, not this report.
- R-01: `renew_completion_claim` retains `AND next_attempt_at > ?` and `exhausted=0`; the
  expired-lease and exact-boundary tests pass. Removing the expiry predicate in a
  disposable copy fails the focused test with `AssertionError: assert True is False`.
- R-02: `_complete_creation` checks `completion_claim_is_current` before
  `safe_send_checked`, with no intervening await. Current, expired, superseded, vanished,
  and unclaimed paths pass. Removing the guard in a disposable copy causes unauthorized
  sends and fails both expired and superseded tests.
- R-03: the concurrency test uses bounded waits and explicit diagnostics. Disabling the
  creation claim in a disposable copy fails in about 2.5s with a diagnostic `AssertionError`,
  not the 60-second pytest timeout.
- Verification: 12 focused tests passed; 208 related tests passed; full suite 3637 passed
  with 60 subtests; compileall, pyflakes, Bandit, quality gates, doc parity, and
  `git diff --check` passed.
- R-05: corrected the historical report additively to state that the later independent-review
  attempt was blocked before source inspection, produced no review session/findings/commit,
  and therefore is not evidence of acceptance. The target commit itself still contains the
  pre-correction wording; this correction is in the working tree only.
- **Verdict of the `7c4f798` review:** `INDEPENDENT_REVIEW_PARTIAL`. R-01/R-02/R-03 were
  accepted locally; R-05 failed in the target commit. The review used a disposable archive
  copy but was not independently isolated by identity or infrastructure.
- **Acceptance/closure:** owner acceptance has not been granted; project closure has not been
  granted.
- No source or test change was required by this verification. No commit, push, CI, or
  deployment occurred. Notion was not updated during this verification because no Notion
  integration is available.
