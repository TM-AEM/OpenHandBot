# OHB2-QWP18 — CI Run 46346818540 Read-Only Verification (2026-11-30)

**Task ID:** `OHB2-QWP18-CI-RUN-46346818540-READONLY-VERIFICATION`
**Mode:** read-only CI evidence inspection (GitHub CLI/API reads only)
**Verdict:** **`DONE`** — run identity and all available results established; F-04 mapping explicit
**Outcome:** run `46346818540` **FAILED**; QW-P18 is **not** CI-verified on its own commit; F-04's CI
evidence gate is met by a **later** green run at current `main`

> No rerun, dispatch, configuration change, Git mutation, remediation or status closure was performed.
> No owner acceptance is claimed.

---

## 1. Baseline Git state

| Item | Value |
|---|---|
| Repo / branch | `/workspace/project/OpenHandBot` / `main` |
| `HEAD` / tree / `HEAD@{0}` | `1296e15399d077aa355b0a23ad87a263c847996a` / `04f793b76f12284f75e2296429955074d1fed440` / same |
| Local `origin/main` ref | `1296e153…` |
| Refs / backup refs | 19 / 3 |
| Staged / deleted / ignored | 0 / 0 / 8 |
| Modified / untracked | 20 / 13 |
| `git diff --shortstat` | `1546 insertions(+), 87 deletions(-)` |
| QW-P18 commit present locally | `738f167c2f1eac047816e6aaa68f172b7167f61f` — `2026-11-30 03:23:48 +0000` — `ci: add Python 3.11 coverage diagnostics` |

---

## 2. Run identity (verified)

| Field | Value | Check |
|---|---|---|
| Run ID | `46346818540` | requested |
| Repository | `TM-AEM/OpenHandBot` | matches |
| Workflow | `CI` (`.github/workflows/ci.yml`) | matches |
| Event | `push` | expected for a direct publish |
| Head branch | `main` | matches |
| Head SHA | `738f167c2f1eac047816e6aaa68f172b7167f61f` | **equals the QW-P18 commit** |
| Display title | `ci: add Python 3.11 coverage diagnostics` | matches |
| Created / updated | `2026-11-30T03:23:55Z` / `2026-11-30T03:27:49Z` | completed |
| **Overall conclusion** | **`failure`** | — |
| Artifacts | **0** (`total_count = 0`) | — |

Identity is consistent; no mismatch.

---

## 3. Per-job results

| Job | ID | Conclusion | Detail |
|---|---|---|---|
| `Tests & lint (3.13)` | `141610920724` | **failure** | pyflakes ✓, pip-audit ✓, bandit ✓; **pytest ✗**; coverage ratchet **skipped**; upload **skipped** |
| `Tests & lint (3.11)` | `141610921050` | **cancelled** | pyflakes ✓, pip-audit ✓, bandit ✓; **pytest cancelled** (matrix fail-fast) at 03:27:47; ratchet **skipped**; upload step reported success but produced no artifact |
| `Frontend tests (Node)` | `141610921107` | **success** | `npm ci`, `node --test`, `npm run build`, `npm run lint` all ✓ |

### 3.1 Test outcome on the 3.13 leg

```text
FAILED tests/test_coverage_ratchet.py::test_workflow_does_not_suppress_ratchet_failures[path0]
FAILED tests/test_def011_fs_offload.py::test_f02_M1_anyio_fail_after_during_write - TimeoutError
2 failed, 4481 passed, 77 warnings in 186.08s (0:03:06)
```

### 3.2 Coverage measured but never gated (3.13 leg)

```text
TOTAL                          15980   1743    89%
Coverage JSON written to file coverage.json
```

The ratchet step was `skipped` because the pytest step failed, and no `coverage.json`
artifact exists for this run.

### 3.3 Root cause of the primary failure (source-verified)

`tests/test_coverage_ratchet.py::test_workflow_does_not_suppress_ratchet_failures` asserts
that `continue-on-error` does **not** appear in `.github/workflows/ci.yml`. The QW-P18
commit introduced exactly that key on the new upload step:

```text
git show 9b6b2ff:.github/workflows/ci.yml | grep -n continue-on-error   → (none)
git show 738f167:.github/workflows/ci.yml | grep -n continue-on-error   → 139: continue-on-error: true
git show c0f4579:.github/workflows/ci.yml | grep -n continue-on-error   → (none)
git show 1296e15:.github/workflows/ci.yml | grep -n continue-on-error   → (none)
```

So the published QW-P18 change itself tripped the repository's ratchet-guard test. It was
removed again in `c0f4579` (`fix(ci): repair QW-P18 diagnostics without weakening the ratchet guard`).

The second failure (`test_f02_M1_anyio_fail_after_during_write`, `TimeoutError`) is
unrelated to the workflow change and is not investigated here.

---

## 4. F-04 evidence mapping

**Definition used** (series C, current Phase-1 backlog): *"F-04 — Python 3.11/3.13 CI matrix
and coverage-ratchet evidence"*, recorded as `BLOCKED_EVIDENCE` in
`docs/reviews/OHB2-PHASE1-BACKLOG-RECONCILIATION-AND-NEXT-WORKPACKAGE-20261130.md:65` and
`.agent/PROGRESS.md:6837`. Other `F-04` identifiers in other series (series A: sandbox-resume
404; series D: download navigation) are **not** in scope.

### 4.1 Against run `46346818540` (the assigned run)

| # | Criterion | Evidence | Result |
|---|---|---|---|
| 1 | 3.13 leg executes the suite | job ran, `2 failed, 4481 passed` | **NOT PROVEN** (red) |
| 2 | 3.11 leg executes the suite | job cancelled at pytest by fail-fast | **NOT PROVEN** |
| 3 | pyflakes / pip-audit / bandit on 3.13 | steps 5-7 `success` | **PROVEN** |
| 4 | pyflakes / pip-audit / bandit on 3.11 | steps 5-7 `success` | **PROVEN** |
| 5 | Coverage is measured | `TOTAL 15980 1743 89%` | **PROVEN** (measurement only) |
| 6 | Coverage ratchet executes | step `skipped` in both legs | **NOT PROVEN** |
| 7 | Coverage ratchet passes | not executed | **NOT PROVEN** |
| 8 | Coverage artefact exists | `total_count = 0` | **NOT PROVEN** |
| 9 | Frontend suite | job `success` | **PROVEN** (outside F-04 scope) |

**Conclusion for the assigned run: F-04 is NOT satisfied.** A partially green run with a
skipped gate is not evidence of the gate.

### 4.2 Additional evidence found (read-only, outside the assigned run)

| Run | Commit | Conclusion | Relevance |
|---|---|---|---|
| `46351932697` | `c0f4579` | **success** | first green run after the QW-P18 repair; artifact `coverage-json-py3.11-attempt1` present |
| `46358191391` | `1296e153` (**current `main` HEAD**) | **success** | both matrix legs green, ratchet executed and passed |

Details of run `46358191391`:

| Leg | pytest | Ratchet |
|---|---|---|
| 3.11 | `4474 passed, 77 warnings in 115.38s` | `baseline=14226/15980 (8902 bp) current=14208/15958 (8903 bp)` → **PASS (non-decreasing)** |
| 3.13 | `4474 passed, 77 warnings in 154.64s` | `baseline=14237/15980 (8909 bp) current=14219/15958 (8910 bp)` → **PASS (non-decreasing)** |
| Frontend | — | job `success` |

Artefact: `coverage-json-py3.11-attempt1`, 101,652 bytes, not expired.

### 4.3 Answers

| Question | Answer | Basis |
|---|---|---|
| Can QW-P18 be marked **CI-VERIFIED**? | **No** — its own run `46346818540` concluded `failure`. QW-P18 is *published* (commit on `main`) but not CI-green at its own commit. | §2, §3 |
| Can **F-04** be closed? | **Evidence gate met**, but **not closed here**. The criteria in §4.1 rows 1, 2, 6, 7, 8 are all satisfied by run `46358191391` at `1296e15`. Closing is an owner/status action, which this task is forbidden to perform. | §4.2 |
| Does the green HEAD run retroactively validate QW-P18? | **No.** It validates the repaired workflow (`c0f4579`), not the published `738f167`. | §3.3 |

---

## 5. Checks actually performed

| Check | Command | Result |
|---|---|---|
| Auth identity | `gh auth status` | logged in as `TM-AEM` (token not printed) |
| Run identity | `gh run view 46346818540 --json …` | failure, `main`, `738f167` |
| Job/step detail | same `--json …jobs` | §3 table |
| Failure log | `gh run view 46346818540 --job 141610920724 --log-failed` | 2 failures + counts |
| Cancelled leg | `gh run view … --job 141610921050 --log` | `The operation was canceled.` |
| Artifacts | `gh api …/runs/46346818540/artifacts` | `total_count = 0` |
| Later runs | `gh run list --limit 6` | §4.2 |
| Green run detail | `gh run view 46358191391 --json …jobs` | all legs success |
| Ratchet output | `gh run view 46358191391 --job <id> --log \| grep` | PASS on both legs |
| Workflow history | `git show <commit>:.github/workflows/ci.yml \| grep continue-on-error` | introduced in `738f167`, removed in `c0f4579` |

No rerun, no dispatch, no configuration change, no fetch/pull/push, no staging/commit, no
remediation, no independent review, no application or DB access.

---

## 6. Changed-file manifest

| Path | Type |
|---|---|
| `docs/reviews/OHB2-QWP18-CI-RUN-46346818540-READONLY-VERIFICATION-20261130.md` | new (this report only) |

---

## 7. Final Git state

| Item | Baseline | Final |
|---|---|---|
| Branch / `HEAD` / tree | `main` / `1296e153…` / `04f793b…` | unchanged |
| Refs / backup refs | 19 / 3 | unchanged |
| Staged / deleted / ignored | 0 / 0 / 8 | 0 / 0 / 8 |
| Modified / untracked | 20 / 13 | 20 / 14 (this report) |
| `git diff --shortstat` | `1546 insertions(+), 87 deletions(-)` | unchanged |

---

## 8. Remaining blockers and next actions

| # | Item | Owner action |
|---|---|---|
| 1 | QW-P18 CI status is **red at its own commit** | Decide whether QW-P18 is recorded as "published, superseded by `c0f4579`" rather than "CI-verified". |
| 2 | F-04 closure | Separate owner/status decision based on run `46358191391` (evidence now exists). |
| 3 | `test_def011_fs_offload.py::test_f02_M1_anyio_fail_after_during_write` | Timeout in CI; not investigated here, still a potential flake. |
| 4 | Test-count drift | `738f167` collected 4,483 (4,481 passed + 2 failed); `1296e15` collects 4,474. Not investigated; recorded for traceability. |
