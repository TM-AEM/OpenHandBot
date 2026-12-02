# OHB2-QWP18 — Owner Classification and Phase 1 Tracker Reconciliation (2026-11-30)

**Task ID:** `OHB2-QWP18-OWNER-CLASSIFICATION-AND-PHASE1-TRACKER-RECONCILIATION`
**Verdict:** **`DONE`** — classification recorded additively, test-count delta dispositioned, next Phase 1 package identified
**Authorization used:** QW-P18 classification and its local tracking record only. No commit, push, PR, merge, deploy, CI rerun, dependency or environment change, and no other finding closed.

---

## 1. Baseline Git state

| Item | Value |
|---|---|
| Repo / branch | `/workspace/project/OpenHandBot` / `main` |
| `HEAD` / tree / `HEAD@{0}` | `1296e15399d077aa355b0a23ad87a263c847996a` / `04f793b76f12284f75e2296429955074d1fed440` / same |
| Refs / backup refs | 19 / 3 |
| Staged / deleted / ignored | 0 / 0 / 8 |
| Modified / untracked | 20 / 15 |
| `git diff --shortstat` | `1560 insertions(+), 87 deletions(-)` |

Sources read: `.agent/PROGRESS.md` (tail and QW-P18 lines), `docs/reviews/OHB2-QW-P18-PUBLISH-P17-CI-DIAGNOSTICS-REPORT-20261130.md`, `docs/reviews/OHB2-QWP18-CI-RUN-46346818540-READONLY-VERIFICATION-20261130.md`, `docs/reviews/OHB2-F04-OWNER-CLOSURE-AND-CI-RESIDUAL-INVESTIGATION-20261130.md`, `docs/reviews/OHB2-PHASE1-BACKLOG-RECONCILIATION-AND-NEXT-WORKPACKAGE-20261130.md`, `docs/quality/QUALITY-WORKFLOW.md`, `AGENTS.md`, `pytest.ini`, `requirements-dev.txt`.

Nothing was reset, cleaned, normalized or overwritten; `.openhands/` untouched.

---

## 2. Authoritative record: before and after

### 2.1 Before

| Location | State |
|---|---|
| `.agent/PROGRESS.md` | **no dedicated QW-P18 block.** The only mention was line `6861`, inside the F-04 closure block, stating that `738f167` "لا يُوسم CI-VERIFIED" |
| `docs/reviews/OHB2-QW-P18-PUBLISH-P17-CI-DIAGNOSTICS-REPORT-20261130.md` | dated publication report, status `CI_PENDING` (written before the run finished) |

No ambiguity about *where* to record it: `AGENTS.md` §9 makes `.agent/PROGRESS.md` the tracking record, and the publication report is a dated historical artefact that must not be rewritten.

### 2.2 After

| Item | Value |
|---|---|
| Location | `.agent/PROGRESS.md:6866-6875` (append-only block) |
| Heading | `OHB2-QWP18-OWNER-CLASSIFICATION-AND-PHASE1-TRACKER-RECONCILIATION (2026-11-30) — QW-P18 = PUBLISHED — NOT CI-VERIFIED AT ORIGINAL COMMIT` |
| Status string | `PUBLISHED — NOT CI-VERIFIED AT ORIGINAL COMMIT; SUPERSEDED/FIXED BY c0f4579` |
| History | the `CI_PENDING` report and all earlier lines are unchanged |

Recorded facts, verbatim from the block:

| Fact | Value |
|---|---|
| Published commit | `738f167c2f1eac047816e6aaa68f172b7167f61f` |
| Original run | `46346818540` = **failure** — `2 failed, 4481 passed` (3.13); 3.11 cancelled (fail-fast); ratchet skipped on both legs; **0 artifacts** |
| Failure cause | `continue-on-error: true` at `ci.yml:139` violated `test_workflow_does_not_suppress_ratchet_failures` |
| Superseding commit | `c0f4579` — run `46351932697` = **success** |
| Later HEAD run | `46358191391` at `1296e15` = **success**, applies to `1296e15` only |
| Retroactive attribution | explicitly refused in the block |

---

## 3. Test-count delta disposition

| Item | Value |
|---|---|
| Observation | `4483` items at `738f167` → `4474` at `1296e15` (delta **−9**) |
| Explanation | fully accounted for by the AST/`parametrize` analysis in `docs/reviews/OHB2-F04-OWNER-CLOSURE-AND-CI-RESIDUAL-INVESTIGATION-20261130.md` (SHA-256 `6c9dc82340a15df492543fd34fdbdead279cd2ee1ffa95eba795a3013682235b`) |
| Composition | `+14` new `tests/test_automatic_prompt_routing.py`; `−5` `test_b06_file_routing.py`; `−5` `test_f1_tombstone_enforcement.py` (`BOT_READ_HANDLERS` lost the `reply` row: −4 tombstone states, −1 not-deleted); `−7` `test_wp03_handler_outcome_and_send_guards.py` (`_DISPLAY_SITES`: −4 `exc`, −3 status codes); `−3` `test_sw04_sw05_authz_upstream_and_delivery.py`; `−1` each in `test_chat_command_last_accessed.py`, `test_manual_polling_handler_outcome_coverage.py`, `test_wp07_f1_notification_failure.py`; two pure renames (`test_batch_c_integration.py`, `test_wp07_atomic_state_outcome.py`) net `0` |
| Static estimate | `4480` vs observed `4483`, and `4471` vs observed `4474` → constant **+3** offset at **both** commits, therefore it cannot affect the delta |
| Disposition | **EXPLAINED** — recorded as such, not as an open blocker |

No test code was modified.

---

## 4. Next Phase 1 work package

### `OHB2-QW-P0C-QUALITY-GATE-CHECKER`

**Why this one is next.**

- Every other open item is blocked: the six "locally complete awaiting tests" items (`F-01 L2`, `F-02`, `F-03`, `F-05`, `F-06`, series-A `F-07`/`F-08`) and `QW-P1` all need pytest, and there is **no venv and no pytest** in this environment (`python3 -c "import pytest"` → `ModuleNotFoundError`), so they require an install that is not authorized.
- `DEF-001`, `DEF-006`, `DEF-010`, `NEW-DEF-06`, `PR #7` wait on owner decisions; `D-05`, `FIND-02`, `DEF-015/016`, `WP-10`, Stage B, HOST/SFTP/H1 wait on external provenance.
- QW-P0B wrote the policy but nothing enforces it. The two defect classes it was created to fix — a "QW-P0 accepted" claim with no files, and `AGENTS.md` §1 documenting tools that are not declared — were both found **manually**, twice. A checker turns them into a failing exit code.

**Scope (4 files max, no code under `bot/`, no test changes, no config change).**

| Phase | Work |
|---|---|
| 1 | `tools/check_quality_gates.py` — stdlib only, read-only, exits non-zero on violation. Gates: G1 contract exists and names all six stages; G2 exactly four templates, each linked from the contract; G3 `AGENTS.md` links the contract, carries the evidence-class summary and the independence rule; G4 every command/tool named in `AGENTS.md` §1 is declared in `requirements-dev.txt` / `requirements.txt` (blocks re-introducing `pytest-timeout` without the dependency); G5 relative links under `docs/quality/**` resolve; G6 status vocabulary `DONE/PARTIAL/BLOCKED/UNVERIFIED` present in the contract. |
| 2 | Wire the gate into documentation: one line in `AGENTS.md` §1 and a short §11 note in the contract. |
| 3 | Verification: run the checker (expect exit 0) plus a **negative self-test** against a temporary copy with an injected violation (no repo mutation), recorded as `E1` evidence. |
| 4 | Report + `.agent/PROGRESS.md` entry. |

**Acceptance criteria**

1. `python3 tools/check_quality_gates.py` exits `0` on the current tree.
2. It exits non-zero on an injected violation (missing template link, undeclared §1 command).
3. It performs no writes, no network access, no imports outside the standard library.
4. Task-owned diff limited to `tools/check_quality_gates.py`, `AGENTS.md` (one line), `docs/quality/QUALITY-WORKFLOW.md` (§11 note), the report and `PROGRESS.md`.

**Dependencies:** none. **Blockers:** none. **Explicitly out of scope:** pytest, QW-P1, any `bot/` change, any Mini App work.

**Runner-up (blocked):** the pending verification bundle — running the 128 unexecuted tests (`test_f01_l2_legacy_null_recovery.py` 55, `test_f01_operator_recovery.py` 41, `test_f02_f03_f05_f06_remediation.py` 32) plus `QW-P1`. Static checks already pass (all three files parse and compile; zero unresolved `h.`/`dbm.`/`kb.`/`svc.` module attributes), so the remaining risk is purely runtime and needs an authorized install.

---

## 5. Checks performed

| Check | Command | Result |
|---|---|---|
| Baseline | `git rev-parse`, `git status --porcelain --ignored`, `git diff --shortstat` | §1 |
| QW-P18 record inventory | `grep -n "QW-P18\|QWP18" .agent/PROGRESS.md`, `grep -rln QW-P18 docs/` | one line before the edit (6861); report carries `CI_PENDING` |
| Test-count disposition | cross-read of the F-04 report SHA-256 | `6c9dc823…` matches |
| Environment capability | `python3 -c "import pytest"`, `ls -d .venv` | both absent |
| Pending-test static sanity | AST parse + `compile()` (no bytecode written) | 3 files, 128 test functions, all compile |
| Pending-test symbol check | AST attribute resolution against `bot/handlers.py`, `bot/db.py`, `bot/keyboards.py`, `bot/web/services.py` | 0 unresolved |

Not performed: pytest, install, venv, network beyond nothing (no API calls in this task), CI rerun, commit, push, staging, branch/reflog mutation, DB access.

---

## 6. Changed-file manifest

| Path | Type | Purpose |
|---|---|---|
| `.agent/PROGRESS.md:6866-6875` | append-only block | QW-P18 classification + test-count disposition |
| `docs/reviews/OHB2-QWP18-OWNER-CLASSIFICATION-AND-PHASE1-TRACKER-RECONCILIATION-20261130.md` | new | this report |

No source, test, workflow, config, schema or Mini App file was touched.

---

## 7. Final Git state

| Item | Baseline | Final |
|---|---|---|
| Branch / `HEAD` / tree | `main` / `1296e153…` / `04f793b…` | unchanged |
| Refs / backup refs | 19 / 3 | unchanged |
| Staged / deleted / ignored | 0 / 0 / 8 | 0 / 0 / 8 |
| Modified / untracked | 20 / 15 | 20 / 16 (this report) |
| `git diff --shortstat` | `1560 insertions(+), 87 deletions(-)` | `1571 insertions(+), 87 deletions(-)` (+11 = appended block plus its leading blank line) |

---

## 8. Unresolved

| # | Item | Note |
|---|---|---|
| 1 | QW-P18 publication report still says `CI_PENDING` | deliberate: dated artefact, superseded by the tracker block, not rewritten |
| 2 | Pending pytest verification (128 tests) | blocked on authorized installation |
| 3 | `QW-P1` | same blocker |
| 4 | Owner decisions OD-01/02/03/04/05, O-5..O-7, PR #7 | unchanged |

`DEF-011`, `D-05`, `FIND-02` and every other open finding remain untouched.
