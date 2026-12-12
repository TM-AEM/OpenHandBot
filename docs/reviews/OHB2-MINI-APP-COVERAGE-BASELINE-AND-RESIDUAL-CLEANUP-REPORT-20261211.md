# OHB2-MINI-APP-COVERAGE-BASELINE-AND-RESIDUAL-CLEANUP — Remediation Report

- **Date:** 2026-12-11
- **Repository:** `TM-AEM/OpenHandBot`
- **Branch:** `main`
- **Starting HEAD:** `f8bf89a3bbb8de35311d0371af8b5554a1b1a095`
- **Starting tree:** `1fc1a795b087a92fb2fce6aa92ea048552481dbb`
- **Final HEAD:** unchanged — no commit was created (not authorized)
- **Input review:** `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-INDEPENDENT-REVIEW-20261211.md`
- **Task:** remediate the actionable findings **F-01 through F-06** of that review.
- **Verdict:** **`DONE`** at the local evidence classes declared for this task (E0–E4).
  `E5` (CI), `E6` (independent review of this remediation), `E7` (owner acceptance) and
  `E8` (publication) are **not** claimed and remain pending.

---

## 0. Scope and hard constraints

| Constraint | Status |
|---|---|
| Do not change bot behaviour or Mini App removal state | Honoured — zero changes under `bot/`, `main.py`, `automation/`, `tools/`, `requirements*.txt`, `pytest.ini`, `.github/` |
| Do not lower coverage thresholds to force a pass | Honoured — both rows are fresh measurements on the current tree, recorded with a re-baseline log |
| Do not silently rewrite the independent review report | Honoured — that file is a pre-existing modification and was left untouched |
| No commit, push, PR, CI run, deploy | Honoured |
| Report in English | Honoured |

---

## 1. Initial inventory

`git status --porcelain --untracked-files=all` at task start:

- **Staged:** 0
- **Modified:** 1 — `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-INDEPENDENT-REVIEW-20261211.md`
  (pre-existing, authored by the prior review task; **not** this task's work)
- **Untracked:** 0

The working tree was otherwise clean at `f8bf89a3…` / `1fc1a795…`.

---

## 2. Final inventory

Task-owned diff (excluding the pre-existing review report):
`12 files changed, 89 insertions(+), 427 deletions(-)`.

| File | Reason |
|---|---|
| `docs/quality/COVERAGE-BASELINE.md` | F-01: fresh 3.11/3.13 measurements, new markers, re-baseline log, limitations |
| `README.md` | F-02: remove deleted `node --test` command, correct timeout/warnings policy, describe the remaining frontend job |
| `docs/REGRESSION_GATE.md` | F-03: same corrections plus the frontend command and acceptance criterion 2 |
| `docs/ZERO_TOUCH_STARTUP.md` | F-04: drop the deleted `bot/web/static/` path |
| `docs/quality/QUALITY-WORKFLOW.md` | F-05: replace the deleted frontend test command with the scaffold build/typecheck |
| `tests/test_conversation_deletion.py` | F-06: remove dead Mini-App scaffolding (4 blocks) |
| `tests/test_f1_tombstone_enforcement.py` | F-06: remove dead Mini-App scaffolding, constants and orphan parametrization |
| `tests/test_sw04_sw05_authz_upstream_and_delivery.py` | F-06: remove dead `MiniApi` section |
| `tests/test_handlers.py` | F-06: remove dead `_web_app_urls`, retitle the section |
| `tests/test_stabilization_f02_f06.py` | F-06: remove dead `OWNER` and web-only `_app_ctx` |
| `tests/test_deleted_conversation_metadata_exposure.py` | F-06: remove dead web `ORIGIN` |
| `tests/test_coverage_ratchet.py` | F-01: two deterministic baseline-consistency guards (+2 tests) |

Plus (not authored by this task):

- `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-INDEPENDENT-REVIEW-20261211.md`
  — pre-existing modification, preserved.
- `docs/reviews/OHB2-MINI-APP-COVERAGE-BASELINE-AND-RESIDUAL-CLEANUP-REPORT-20261211.md`
  — this report (untracked).

No runtime source file, dependency file, `pytest.ini` or workflow file was modified.

---

## 3. Findings disposition (F-01 … F-11)

| ID | Severity | Disposition | Evidence |
|---|---|---|---|
| F-01 | MEDIUM | **Remediated** | Both rows re-measured; exact CI ratchet `PASS` on 3.13 and 3.11 (§4) |
| F-02 | MEDIUM | **Remediated** | `README.md:105,111-114,119-121` (§5) |
| F-03 | MEDIUM | **Remediated** | `docs/REGRESSION_GATE.md:17,20-37,56-58` (§5) |
| F-04 | LOW | **Remediated** | `docs/ZERO_TOUCH_STARTUP.md:287` (§5) |
| F-05 | LOW | **Remediated** | `docs/quality/QUALITY-WORKFLOW.md:281` (§5) |
| F-06 | LOW | **Remediated** | All listed symbols removed; AST scan clean; `pyflakes` rc=0 (§6) |
| F-07 | LOW | Not in this task's scope | Restoring the lost “no protected fetch” assertion is a separate test-only change; recommended as the next step. No production bug exists. |
| F-08 | LOW | Not in this task's scope | Correcting the historical implementation report's “22” → “25” is documentation-only and touches an artifact of the prior task. Requires owner approval before editing that historical record. |
| F-09 | INFO | Not in this task's scope | Inert `http_status` on `DeletionResult` is harmless residue; changing `bot/deletion.py` is outside a test/docs remediation task and needs owner approval. |
| F-10 | INFO | Out of scope | Deleting the empty frontend scaffold and its npm dependencies is a separate decision; the current change correctly only stops running the deleted tests. |
| F-11 | INFO | Not in this task's scope | “0” → “2 removal-note hits” in the historical implementation report; documentation-only, owner approval required for that artifact. |

No MEDIUM, LOW or INFO finding was silently omitted.

---

## 4. F-01 — Coverage baseline and exact ratchet

### 4.1 Fresh measurements (current tree)

Command (identical to the documented gate command; JSON redirected outside the repo):

```bash
COVERAGE_FILE=/tmp/.coverage_313 python -m pytest -q \
  --cov=bot --cov=main --cov-report=term --cov-report=json:/tmp/coverage_313.json
# and the same with the 3.11 interpreter and /tmp/coverage_311.json
```

| Python | covered_lines | num_statements | exact % | suite result | duration |
|---|---|---|---|---|---|
| 3.13.15 | **12905** | **14570** | **88.5724%** | `4162 passed` | 389.63 s |
| 3.11.18 | **12891** | **14570** | **88.4763%** | `4162 passed` | 382.70 s |

Per-file difference (measured, not estimated): `bot/app.py` +14, `bot/handlers.py` +1,
`bot/watcher.py` −1 → 14 lines net. This is why the baseline stays keyed by Python version.

### 4.2 Why the numbers dropped versus the previous baseline

The previous rows were `14237/15980` and `14226/15980`, measured **before** the 9
`bot/web/*.py` modules were deleted. The denominator fell from **15980** to **14570**
(−1410 statements), so the percentage fell from ~89.09% to ~88.57% even though the remaining
`bot/` + `main.py` code lost no coverage. The change is a **re-baseline after a deletion**,
not a threshold reduction to force a pass: the gate still fails on any new deficit against the
new numbers.

### 4.3 Baseline document changes

`docs/quality/COVERAGE-BASELINE.md`:

- header now states the 2026-12-11 re-baseline and the reason (lines 3–6);
- provenance updated to commit `f8bf89a3…`, tree `1fc1a795…`, date 2026-12-11 (lines 11–20);
- measurement note added: `bot/` + `main.py` are byte-identical to that commit/tree; the
  task's changes are docs/tests only (lines 35–37);
- measured table and difference paragraph updated (lines 48–53);
- machine-readable markers updated (lines 63–64);
- new “re-baseline log” section with old and new values (lines 69–75);
- limitation added: local standalone builds vs `actions/setup-python`, fail-closed on any
  patch-level coverage drift (last bullets of §القيود).

### 4.4 Exact CI ratchet (not a reimplementation)

The snippet was extracted verbatim from `.github/workflows/ci.yml` (between the
`coverage-ratchet-begin/end` markers) and executed with `COVERAGE_BASELINE` and
`COVERAGE_JSON` pointing at the real files:

```
=== 3.13 ===
coverage-ratchet: python=3.13 baseline=12905/14570 (8857 bp) current=12905/14570 (8857 bp)
coverage-ratchet: PASS (non-decreasing)                      rc=0
=== 3.11 ===
coverage-ratchet: python=3.11 baseline=12891/14570 (8847 bp) current=12891/14570 (8847 bp)
coverage-ratchet: PASS (non-decreasing)                      rc=0
```

Both supported CI versions are therefore **verified locally** at equality (equality is a pass
by contract). Neither row is `BLOCKED` or `UNVERIFIED`.

### 4.5 Regression guards added

`tests/test_coverage_ratchet.py` gained two deterministic tests (no network, no coverage run):

- `test_baseline_has_exactly_one_row_per_ci_matrix_version` — the marker rows must match the
  `python-version` matrix of `ci.yml` ∪ `verify.yml` exactly, with no duplicates and
  `0 <= covered <= total`;
- `test_baseline_markers_match_measured_table` — each marker must equal the corresponding row
  of the human-readable measured table (matching `major.minor.patch`).

These prevent the exact drift F-01 described (stale markers vs. table vs. CI matrix).

### 4.6 Residual risk

CI was not run (not authorized). Coverage was measured on local standalone CPython builds
(3.13.15, 3.11.18). If a GitHub runner's patch release executes a different line, the gate
fails closed (exit 2 / deficit) and requires a documented re-measurement — it cannot silently
pass. This is recorded in the baseline's limitations.

---

## 5. F-02 … F-05 — Documentation corrections

| ID | File | Before | After |
|---|---|---|---|
| F-02 | `README.md` | `node --test tests/frontend/*.test.js` listed as a working command; “no per-test timeout, warnings do not fail the gate”; CI described as running Node frontend tests | command removed; `pytest-timeout==2.4.0` / `timeout = 60` / `filterwarnings = error` documented; CI frontend job described as `npm ci` + `npm run build` + `npm run lint` |
| F-03 | `docs/REGRESSION_GATE.md` | same stale command; section claimed `pytest.ini` had no `timeout`/`filterwarnings` and `requirements-dev.txt` had no `pytest-timeout`; acceptance criterion 2 required `node --test` | frontend command replaced by the scaffold build/typecheck; section now matches `pytest.ini` and `requirements-dev.txt`; criterion 2 requires `pytest` + `npm run build` + `npm run lint` |
| F-04 | `docs/ZERO_TOUCH_STARTUP.md` | `bot/  (all *.py + bot/web/static/)` | `bot/  (all *.py)` |
| F-05 | `docs/quality/QUALITY-WORKFLOW.md` | `node --test tests/frontend/*.test.js` row | `npm run build` / `npm run lint` (frontend scaffold) row |

Verification: `grep -rn "node --test"` and `grep -rn "bot/web/static"` over the active docs
return no hits; `python3 tools/check_quality_gates.py` exits 0 with G1–G7 `PASS`.

---

## 6. F-06 — Residual test scaffolding

Removed only definitions with **zero load references** in their module (AST scan) and no
Mini-App-independent purpose. No test function was removed.

| File | Removed |
|---|---|
| `tests/test_conversation_deletion.py` | `ORIGIN`, `_Body`, `MockAPI`, `_client_with`, `_ListClient`, `_FakeApp`, `_PagedListClient`, `_conv`, `_DummyBot`, `_RealEntitiesApp`, `_RaisingWorker`, `_RaisingWakeApp`; imports `httpx`, `OpenHandsClient`; four dead section blocks |
| `tests/test_f1_tombstone_enforcement.py` | `OWNER`, `OTHER`, `CID2`, `ORIGIN`, `_Body`, `MockAPI`, `READ_ROUTES`, `ROUTE_IDS`; imports `json`, `httpx`; orphan parametrization decorators and empty section headers |
| `tests/test_sw04_sw05_authz_upstream_and_delivery.py` | `OWNER`, `OWNER_UUID`, `CID`, `_Body`, `MiniApi`; import `httpx`; dead “SW-04 Mini App API” section |
| `tests/test_handlers.py` | `_web_app_urls`; section title `أوامر /help و /app وزر فتح التطبيق` → `أمر /help` |
| `tests/test_stabilization_f02_f06.py` | `OWNER`, `_app_ctx` (web-only context helper) |
| `tests/test_deleted_conversation_metadata_exposure.py` | `ORIGIN` |

Deliberately kept: `TOMBSTONE_STATES` (live in `test_f1_tombstone_enforcement.py`),
`OWNER`/`OTHER`/`OWNER_UUID`/`CID` in `test_conversation_deletion.py` (live), and every test
function.

Evidence:

- AST dead-definition scan over the six files → `clean`;
- `python -m pyflakes … tests/` → rc=0, no output;
- focused 39-module regression run → **1082 passed** (identical to the pre-cleanup count);
- full collection → **4162** (4160 baseline + 2 new baseline guards).

Collection count was checked after every cleanup. One over-broad deletion during the cleanup
dropped the count to 4161; the missing test (`test_migration_adds_completion_scheduling_columns`)
was restored from `HEAD` before verification. The final tree contains it and collects 4162.

---

## 7. Verification evidence

| Check | Command | Result |
|---|---|---|
| Full suite, 3.13 (final code/test tree) | `python -m pytest -q` | **4162 passed** in 353.19 s, rc=0 |
| Full suite, 3.11 (final code/test tree) | `python -m pytest -q` | **4162 passed** in 359.88 s, rc=0 |
| Coverage + suite, 3.13 | `… --cov=bot --cov=main --cov-report=json:…` | 4162 passed; 12905/14570 |
| Coverage + suite, 3.11 | same | 4162 passed; 12891/14570 |
| Exact CI ratchet, 3.13 | extracted `ci.yml` snippet | `PASS`, rc=0 |
| Exact CI ratchet, 3.11 | same | `PASS`, rc=0 |
| Focused 39-module regression | `pytest -q <39 modules>` | **1082 passed** in 87.88 s |
| Ratchet test module | `pytest -q tests/test_coverage_ratchet.py` | **28 passed** (2 new guards) |
| Collection | `pytest --co -q` | **4162 tests collected**, 0 errors |
| Lint | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | rc=0, no output |
| Quality gates | `python3 tools/check_quality_gates.py` | `quality gates: OK` (G1–G7 `PASS`) |
| Whitespace | `git diff --check` | rc=0 |

Before → after test counts: **4160 → 4162** (+2 baseline guards). No test was lost; the focused
1082-module count is unchanged. The only change after the full-suite runs is this report
(documentation-only; no test enumerates `docs/reviews`).

---

## 8. Preserved behaviour and Mini App state

- `bot/`, `main.py`, `automation/`, `tools/`, `requirements*.txt`, `pytest.ini` and
  `.github/` are unchanged (`git diff --stat` empty for those paths).
- Mini App executable surface remains absent: `grep -rn "MINI_APP" bot/ main.py automation/ tools/`
  → 0 hits; `bot.web` / `WebAppInfo` / `starlette` / `uvicorn` / `/app` command / `web_sessions`
  → no runtime hits. The only `web_sessions` occurrence is an analogy in a `bot/db.py` comment
  (pre-existing, classified `FALSE_POSITIVE` by the review).
- Removed paths (`bot/web/`, `tests/frontend/`, `docs/MINI_APP.md`) still do not exist.
- Full suites on both versions are green, so unrelated bot functionality is intact.
- `BOT_API_KEY` remains intentionally out of scope (review finding F-03 of the review's §2).

---

## 9. Not verified / limitations

- **CI (E5):** not run — no authorization to push. Both supported Python versions were verified
  locally with the exact gate, but GitHub-runner results are `UNVERIFIED`.
- **Independent review of this remediation (E6):** not performed. Per the task, no independent
  re-review was requested; `INDEPENDENT_REVIEW_BLOCKED` applies to this report.
- **Owner acceptance (E7) / publication (E8):** not granted / not performed.
- **F-07 … F-11:** see the disposition table; none is a blocker.
- **Notion / external documentation:** not updated (not requested).
- Coverage was measured on local standalone builds; patch-level runner variance is a
  fail-closed risk, documented in the baseline.

---

## 10. Explicit statements

- No commit, no push, no branch, no pull request, no CI run, no deploy and no release was
  created or triggered.
- No owner acceptance is claimed.
- No independent re-review is claimed.
- This report is a local artifact; it has not been published.

---

## 11. Suggested next step

After owner authorization, push an `agent/*` branch and open a PR so CI confirms both
`3.11` and `3.13` baselines on the GitHub runners (E5); F-07 can then be handled as a separate
small test-only change.
