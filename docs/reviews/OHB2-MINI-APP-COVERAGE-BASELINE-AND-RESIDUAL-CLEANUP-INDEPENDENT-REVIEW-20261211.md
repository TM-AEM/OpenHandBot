# OHB2-MINI-APP-COVERAGE-BASELINE-AND-RESIDUAL-CLEANUP — Independent Review

- **Task ID:** `OHB2-MINI-APP-COVERAGE-BASELINE-AND-RESIDUAL-CLEANUP-INDEPENDENT-REVIEW`
- **Date:** 2026-12-11
- **Overall verdict:** **`FAIL`** — one material defect is confirmed (N-01): the Python 3.11
  coverage ratchet fails with the dependency set that the documented install command resolves
  today, so CI's 3.11 leg would be red. F-02 … F-06 are resolved; F-01 is only
  partially resolved.
- **Reviewed HEAD:** `f8bf89a3bbb8de35311d0371af8b5554a1b1a095`
- **Reviewed tree:** `1fc1a795b087a92fb2fce6aa92ea048552481dbb`
- **Branch checked out:** `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc` (expected `main`; both
  point to the same commit — see N-02)
- **Working-tree diff fingerprint (`git diff | sha256sum`):**
  `40982c8c486b190c9392d3c5352a5a1a10d401a0a203d0d313ed9cf86ebb99a4`
- **Cleanup report SHA-256:** `1757013cbd96b1ef3e8c48831961abe9507b8393df9226d5e8a0a989c73937ea`
  — **matches the expected value**; no discrepancy.

---

## 1. Executive summary

| Item | Result |
|---|---|
| Cleanup changes present in the workspace | Yes — 13 modified tracked files + 1 untracked report; HEAD unchanged |
| F-01 (coverage baseline / ratchet) | **PARTIALLY_RESOLVED** — 3.13 correct; 3.11 baseline is reproducible only under `coverage==7.17.5`, and fails under the currently resolvable `7.18.0` |
| F-02 (README) | **RESOLVED** |
| F-03 (`docs/REGRESSION_GATE.md`) | **RESOLVED** |
| F-04 (`docs/ZERO_TOUCH_STARTUP.md`) | **RESOLVED** |
| F-05 (`docs/quality/QUALITY-WORKFLOW.md`) | **RESOLVED** |
| F-06 (dead test scaffolding) | **RESOLVED** — no test function removed; restored test byte-identical to HEAD |
| F-07 … F-11 | Out of the remediation scope; not re-opened |
| New findings | N-01 (HIGH, confirmed), N-02 … N-05 (INFO) |
| Hosted CI (E5) | **NOT RUN** — no push was authorized; results are `UNVERIFIED` |
| Independence | Methodologically independent re-verification; **not organizationally independent** (same agent identity and runtime as the implementer) |

The central defect is narrow but material. With `coverage 7.18.0` (what
`pip install -r requirements-dev.txt` resolves today, because `coverage` is not pinned and
`pytest-cov==7.1.0` only requires `coverage[toml]>=7.10.6`), the Python 3.11 measurement is
**12890/14570**, not the recorded **12891/14570**. The shipped gate then exits **1**:

```
coverage-ratchet: python=3.11 baseline=12891/14570 (8847 bp) current=12890/14570 (8846 bp)
coverage-ratchet: FAIL regression below baseline (8846 bp < 8847 bp)
rc=1
```

Under the recorded toolchain (`coverage 7.17.5`) the same tree reproduces **12891/14570** and
the gate passes. The difference is exactly one line: `bot/watcher.py:190`
(`await asyncio.sleep(self._next_delay)`), which 7.17.5 traces as covered on 3.11 and 7.18.0
does not.

---

## 2. Workspace identity and inventory

- **Repository:** `TM-AEM/OpenHandBot` (remote `https://github.com/TM-AEM/OpenHandBot.git`)
- **HEAD:** `f8bf89a3bbb8de35311d0371af8b5554a1b1a095`
  (`docs(review): add independent review report for Mini App removal cleanup`)
- **`main` and `origin/main`:** both at the same commit
- **Current branch:** `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc` at the same commit
- **Staged:** 0 · **Deleted:** 0 · **Untracked:** 1 (the cleanup report; this review adds one more)

Changed tracked files (`git diff --name-status`):

| File | Status | +/− |
|---|---|---|
| `README.md` | M | +6 / −5 |
| `docs/REGRESSION_GATE.md` | M | +14 / −13 |
| `docs/ZERO_TOUCH_STARTUP.md` | M | +1 / −1 |
| `docs/quality/COVERAGE-BASELINE.md` | M | +30 / −11 |
| `docs/quality/QUALITY-WORKFLOW.md` | M | +1 / −1 |
| `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-INDEPENDENT-REVIEW-20261211.md` | M | +467 / −217 (pre-existing, not this task's work) |
| `tests/test_conversation_deletion.py` | M | +0 / −176 |
| `tests/test_coverage_ratchet.py` | M | +36 / −0 |
| `tests/test_deleted_conversation_metadata_exposure.py` | M | +0 / −1 |
| `tests/test_f1_tombstone_enforcement.py` | M | +0 / −126 |
| `tests/test_handlers.py` | M | +1 / −12 |
| `tests/test_stabilization_f02_f06.py` | M | +0 / −31 |
| `tests/test_sw04_sw05_authz_upstream_and_delivery.py` | M | +0 / −50 |

Diff totals (all 13 files): **556 insertions / 644 deletions**. Excluding the pre-existing
review report: **89 / 427** across 12 files, matching the cleanup report's claim.

The cleanup changes are present; this is not a stale checkout.

---

## 3. Independence assessment

- **Technical separation:** this review ran in **fresh** virtual environments
  (`/tmp/rev-venv313`, `/tmp/rev-venv311`), re-installed dependencies from
  `requirements-dev.txt`, re-derived the arithmetic, re-extracted the gate snippet from the
  workflows, and re-ran the measurements. No result was copied from the cleanup report.
- **Organizational independence: NOT established.** The reviewer is the same agent identity,
  in the same runtime and workspace, that performed the cleanup. A different venv or a fresh
  `pip install` is technical separation, not an independent reviewer.
- Consequently, this document is **not** an E6 organizational review. It is an independent
  re-verification of the executor's claims and should be treated as such.

---

## 4. Evidence inventory and hashes

| Artifact | SHA-256 |
|---|---|
| `docs/reviews/OHB2-MINI-APP-COVERAGE-BASELINE-AND-RESIDUAL-CLEANUP-REPORT-20261211.md` | `1757013cbd96b1ef3e8c48831961abe9507b8393df9226d5e8a0a989c73937ea` |
| `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-INDEPENDENT-REVIEW-20261211.md` | `8e40d48f5bb4fe6f22434a513ab35f0eb19faab50115b77e8cf15ebfc59d49a6` |
| `docs/quality/COVERAGE-BASELINE.md` | `e64ab54d5d6a7d645041c4778912ee7db27d9cb5a2ff19a040ee5b2106ff9926` |
| `tests/test_coverage_ratchet.py` | `fb59c2ab7171cd535df8e9dbb24f13e527080f4b90bfa50bee7079f46df73c07` |
| `tests/test_stabilization_f02_f06.py` | `cf04e0c448143c540c0f4ab35a32881c5e86131e2a29caff496512cb2e11ff36` |
| `tests/test_f1_tombstone_enforcement.py` | `9677b03050b872f81e4ef00b50e68bda8400cec3eab189d0bebe8d19e0b36ba0` |
| `tests/test_conversation_deletion.py` | `1e66ba82dd8c1b8f2a8ea6a5ec000916e4f1578159b95ab16b2558e371fc1ffc` |
| `tests/test_sw04_sw05_authz_upstream_and_delivery.py` | `1ac3765ba01d87f8610309cf09bd90f22e99f8af9e2765af1d90d2d90a281fe0` |
| `tests/test_handlers.py` | `57017527f9b257167f977c9e51b441fb757de26000c8046c292bacaba94d307e` |
| `tests/test_deleted_conversation_metadata_exposure.py` | `81b4c29dd1710db3865181020d29932f2dde15a1c6c32ececbbf8a6459125f2e` |
| `README.md` | `2f9519ad8c4e06cda58021e043c6490a35905fdcc140cdf4ce400177de29ab46` |
| `docs/REGRESSION_GATE.md` | `53dbcfb883d8c5489f1bfe21f718e02540eb8540f53c596ec1e4b06c91db989d` |
| `docs/ZERO_TOUCH_STARTUP.md` | `e3efaa2c60f2ef3f6247bf8dbac7d310f19e174964d73d85607913194c33ef08` |
| `docs/quality/QUALITY-WORKFLOW.md` | `112379ee6153c21b15e7cdc7681801fcc161469633b3a32f881537b3d77a88d8` |

Environments (created for this review):

| Environment | Python | pytest | pytest-cov | pytest-asyncio | coverage (initial → used) | sqlite |
|---|---|---|---|---|---|---|
| `/tmp/rev-venv313` | 3.13.15 | 9.0.3 | 7.1.0 | 1.3.0 | 7.18.0 | 3.46.1 |
| `/tmp/rev-venv311` | 3.11.18 | 9.0.3 | 7.1.0 | 1.3.0 | 7.18.0 → 7.17.5 → 7.18.0 | 3.53.1 |

---

## 5. F-01 — Coverage baseline and CI ratchet

### 5.1 Claim under review

The cleanup report claims (`…-REPORT-20261211.md:107-108, 144-152, 226-227`) that both rows were
re-measured and that the shipped gate passes at equality on 3.13 and 3.11, and that “Neither
row is `BLOCKED` or `UNVERIFIED`”.

### 5.2 Independent measurements

Command (per environment; JSON and data file written outside the repo):

```bash
COVERAGE_FILE=/tmp/rev/.coverage_X python -m pytest -q \
  --cov=bot --cov=main --cov-report=term --cov-report=json:/tmp/rev/coverage_X.json
```

| # | Python | coverage.py | covered | total | excluded | % | suite | elapsed | exact ratchet vs current baseline |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 3.13.15 | 7.18.0 | **12905** | **14570** | 15 | 88.5724% | 4162 passed | 412.52 s | **PASS**, rc=0 |
| 2 | 3.11.18 | 7.18.0 | **12890** | **14570** | 15 | 88.4695% | 4162 passed | 401.37 s | **FAIL**, rc=1 |
| 3 | 3.11.18 | 7.17.5 | **12891** | **14570** | 15 | 88.4763% | 4162 passed | 393.85 s | **PASS**, rc=0 |
| 4 | 3.11.18 | 7.18.0 | **12890** | **14570** | 15 | 88.4695% | 4162 passed | 414.27 s | **FAIL**, rc=1 |

Runs 2 and 4 are the same environment and the same tree, executed minutes apart: the 3.11
result under coverage 7.18.0 is deterministic at **12890**.

### 5.3 Controlled A/B and root cause

Between runs 2 and 3 the only change was `coverage 7.18.0 → 7.17.5` in the same venv (same
Python 3.11.18, same sqlite 3.53.1, same tests, same tree). The measured count moved
12890 → 12891. Reverting to 7.18.0 (run 4) moved it back to 12890.

Per-file comparison of runs 2 and 3 isolates the difference to one line:

```
7.17.5 missing 57 | 7.18.0 missing 58
covered only by 7.17.5 (missing only in 7.18.0): [190]
line 190 => '            await asyncio.sleep(self._next_delay)'
```

`bot/watcher.py:190` is traced as covered by coverage 7.17.5 on 3.11 and as missing by 7.18.0.
The 3.13 run is unaffected (12905 under 7.18.0). The 14-line 3.13/3.11 difference recorded in
the baseline (`bot/app.py +14`, `bot/handlers.py +1`, `bot/watcher.py −1`) is therefore correct
**only** under coverage 7.17.5; under 7.18.0 the watcher difference is 0 and the net is 15.

Root cause of the exposure: `requirements-dev.txt` does not pin `coverage`.
`pytest-cov==7.1.0` declares `coverage[toml]>=7.10.6` with no upper bound, so a fresh
`pip install -r requirements-dev.txt` (what CI does at `.github/workflows/ci.yml:31-34`)
resolves **7.18.0**. The documented reproduction command therefore no longer reproduces the
3.11 baseline.

### 5.4 What is correct

- **Arithmetic:** `12905/14570 = 88.5724%` (bp 8857) and `12891/14570 = 88.4763%` (bp 8847)
  are exact; missed lines 1665 / 1679; totals 14570; excluded 15.
- **Scope:** 43 files under `bot/` + `main.py` = 44, as documented.
- **Old rows:** `14237/15980 = 89.0926%` and `14226/15980 = 89.0238%` are exact; the
  denominator drop is 1410, matching the 9 deleted `bot/web/*.py` modules.
- **Matrix consistency:** `ci.yml:23` and `verify.yml` use `["3.11", "3.13"]`; the markers cover
  exactly those two versions.
- **Gate integrity:** the snippet is byte-identical in `ci.yml` (lines 62-128) and `verify.yml`
  (lines 97-163); `.github/` is unchanged from HEAD; the only `if:` is on the diagnostic
  artifact-upload step (`ci.yml:132`), not on measurement or gate; there is no
  `continue-on-error`.
- **Negative probes (independent):**
  - stale baseline (`14237/15980`) + current JSON → `FAIL`, rc=1 (reproduces the original F-01);
  - missing JSON → `ERROR … not found`, rc=2 (fail-closed);
  - one-line deficit (12904) → `FAIL`, rc=1.
- **New guards are meaningful:** `tests/test_coverage_ratchet.py:97-130` fails when a marker is
  changed (table mismatch) and when the marker set differs from the workflow matrix, and passes
  on the real files.

### 5.5 Disposition

**F-01 = PARTIALLY_RESOLVED.** The stale-row defect is fixed and the 3.13 leg is correct and
reproducible, but the 3.11 leg is not reproducible under the dependency set the documented
install command produces, and the exact gate exits 1. This is a material defect (N-01).

---

## 6. F-02 … F-05 — Documentation review

| ID | File / lines | Verified against | Result |
|---|---|---|---|
| F-02 | `README.md:105, 111-114, 119-121` | `pytest.ini` (`timeout = 60`, `timeout_method = thread`, `filterwarnings = error` + 2 documented ignores), `requirements-dev.txt` (`pytest-timeout==2.4.0`), `ci.yml` (3.11/3.13 matrix; pyflakes + pip-audit + bandit + pytest; frontend `npm ci`/build/lint), `verify.yml` (triggers `agent/**`, `openhands-workspace-*`, `workflow_dispatch.head_sha`) | **RESOLVED** — no `node --test`; policy and CI description match reality |
| F-03 | `docs/REGRESSION_GATE.md:17, 20-37, 56-58` | `pytest.ini`, `requirements-dev.txt`, `ci.yml`/`verify.yml` timeouts (10/10 and 5/15/15), gate semantics (integer cross-multiplication, equality passes, any deficit fails, exit 2 fail-closed) | **RESOLVED** — command block and acceptance criterion 2 now match; no stale `node --test` |
| F-04 | `docs/ZERO_TOUCH_STARTUP.md:287` | `find bot -name '*.py'` = 43; `bot/web/` absent | **RESOLVED** — `bot/  (all *.py)` is accurate |
| F-05 | `docs/quality/QUALITY-WORKFLOW.md:281` | `package.json` scripts, `package-lock.json`, CI frontend job | **RESOLVED** — row now says `npm run build` / `npm run lint` |

Remaining, non-blocking observations:

- `.agent/PROGRESS.md` still contains historical `node --test` and `bot/web/static` lines
  (e.g., lines 471, 887, 1381, 1045). This is a progress log, not active documentation; the
  task explicitly allows historical context. No action required (N-03).
- `QUALITY-WORKFLOW.md:281` keeps the dated note “Node v24.22.2 present”; this environment has
  Node v24.22.3. Pre-existing dated observation, not introduced by F-05 (N-04).
- The `pytest.ini`/`REGRESSION_GATE.md` claim “slowest test 3.13 s, margin ~19×” was not
  re-measured in this review (inherited claim, N-05).

---

## 7. F-06 — Dead test scaffolding

Independent checks:

1. **No test function removed.** AST comparison of every changed test file between HEAD and the
   working tree: removed = `[]` for all seven files; added = the two new guards in
   `tests/test_coverage_ratchet.py` (18 → 20).
2. **Removed symbols were unused by any test.** For each removed module-level definition, the
   number of references inside HEAD `test_*` functions is **0** (all 29 symbols across the six
   files). The working tree has **no** dead module-level definitions in those files.
3. **Restored test is identical.** `test_migration_adds_completion_scheduling_columns` in
   `tests/test_stabilization_f02_f06.py` is byte-identical (AST source segment) to the HEAD
   version — the reported over-deletion/restoration left no behavioural difference.
4. **No weakening.** No `skip`, `xfail`, or deleted assertion was introduced; the diff is
   deletions of unused helpers/imports plus two additive guards.
5. **Guards are meaningful.** Mutation probes (marker changed; matrix changed) fail as expected;
   real files pass.
6. **Static evidence reproduced.** `pyflakes bot/ automation/ tools/ main.py tests/` → rc=0,
   no output. Focused 39-module suite → **1082 passed** (85.84 s), same count as claimed.

**F-06 = RESOLVED.**

---

## 8. F-07 … F-11 — Scope disposition

| ID | Severity | Disposition |
|---|---|---|
| F-07 | LOW | **Out of scope** — restoring the “no protected fetch” assertion is a separate test-only change. Not remediated here; no production bug exists. |
| F-08 | LOW | **Out of scope** — historical implementation report count (“22” vs 25); documentation-only, requires owner approval to edit that record. |
| F-09 | INFO | **Out of scope** — inert `http_status` on `DeletionResult`; changing `bot/deletion.py` is outside this remediation. |
| F-10 | INFO | **Out of scope** — deleting the empty frontend scaffold and its npm dependencies is a separate decision. |
| F-11 | INFO | **Out of scope** — historical report count (“0” vs 2 removal-note hits); documentation-only. |

No evidence was found that any of these was silently changed by the cleanup.

---

## 9. Regression and scope review

- **No changes** under `bot/`, `main.py`, `automation/`, `tools/`, `requirements*.txt`,
  `pytest.ini`, or `.github/` (`git diff --stat` over those paths is empty).
- **Mini App executable surface remains absent:**
  - `MINI_APP` in `bot/ main.py automation/ tools/` → 0 hits;
  - `bot.web` / `starlette` / `uvicorn` / `WebAppInfo` / `web_app` → 0 hits;
  - `/app` command → 0 hits;
  - `web_sessions` → only an analogy in a `bot/db.py:1804` comment (pre-existing,
    `FALSE_POSITIVE` in the prior review);
  - `bot/web/`, `tests/frontend/`, `docs/MINI_APP.md` do not exist.
- **Full suite:** 4162 passed on 3.13 and 4162 passed on 3.11 (three independent 3.11 runs),
  zero failures, zero skips.
- **Collection:** 4162 tests, 0 errors.

---

## 10. Exact commands, outputs and exit codes

| Check | Command (abridged) | Result | rc |
|---|---|---|---|
| Full suite + coverage, 3.13 | `COVERAGE_FILE=/tmp/rev/.coverage_313 /tmp/rev-venv313/bin/python -m pytest -q --cov=bot --cov=main --cov-report=term --cov-report=json:/tmp/rev/coverage_313.json` | 4162 passed, 12905/14570 | 0 |
| Full suite + coverage, 3.11 (7.18.0) | same with `/tmp/rev-venv311` | 4162 passed, 12890/14570 | 0 |
| Full suite + coverage, 3.11 (7.17.5) | same after `uv pip install coverage==7.17.5` | 4162 passed, 12891/14570 | 0 |
| Exact CI ratchet, 3.13 | extracted `ci.yml` snippet, `COVERAGE_JSON=/tmp/rev/coverage_313.json` | PASS (8857 bp = 8857 bp) | 0 |
| Exact CI ratchet, 3.11 (7.18.0) | same with `coverage_311.json` | **FAIL** (8846 bp < 8847 bp) | **1** |
| Exact CI ratchet, 3.11 (7.17.5) | same with `coverage_311_3175.json` | PASS (8847 bp = 8847 bp) | 0 |
| Stale-baseline probe | old markers `14237/15980` | FAIL (8857 < 8909) | 1 |
| Missing-JSON probe | `COVERAGE_JSON=/tmp/rev/does-not-exist.json` | `ERROR: coverage json not found` | 2 |
| One-line-deficit probe | covered 12904 | FAIL (8856 < 8857) | 1 |
| Focused 39-module suite | `pytest -q <39 modules>` | 1082 passed in 85.84 s | 0 |
| Ratchet test module | `pytest -q tests/test_coverage_ratchet.py` | 28 passed | 0 |
| Collection | `pytest --co -q` | 4162 tests collected | 0 |
| Lint | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | no output | 0 |
| Quality gates | `python3 tools/check_quality_gates.py` | `quality gates: OK` (G1–G7) | 0 |
| Whitespace | `git diff --check` | no output | 0 |

---

## 11. CI workflow inspection and hosted CI

- `ci.yml` runs on `push`/`pull_request` to `main` with a `["3.11", "3.13"]` matrix; it installs
  `requirements-dev.txt` (line 34) and runs the ratchet as a mandatory step (lines 59-129).
- `verify.yml` runs on `agent/**` / `openhands-workspace-*` and on `workflow_dispatch` with a
  full `head_sha`; the ratchet snippet is identical to `ci.yml` (verified byte-for-byte).
- The gate is not conditional and not `continue-on-error`; the only `if:` is on the diagnostic
  artifact upload (`ci.yml:132`).
- **Hosted CI was not executed.** No branch was pushed and no workflow was triggered. E5 is
  `UNVERIFIED`. Given N-01, a 3.11 CI run would be expected to fail at the ratchet step with the
  currently resolvable `coverage 7.18.0`; this expectation is **not** a CI result and is not
  claimed as one.

---

## 12. New findings

### N-01 — 3.11 coverage baseline is not reproducible with the current dependency resolution (HIGH)

- **Location:** `docs/quality/COVERAGE-BASELINE.md:21, 54, 64`; `requirements-dev.txt:6`;
  `bot/watcher.py:190`.
- **Observed:** a fresh `pip install -r requirements-dev.txt` resolves `coverage 7.18.0`
  (`pytest-cov==7.1.0` requires `coverage[toml]>=7.10.6`, no upper bound). Under 7.18.0 the
  3.11 measurement is `12890/14570`, and the exact gate exits 1
  (`8846 bp < 8847 bp`). Under the recorded `7.17.5` the measurement is `12891/14570` and the
  gate exits 0. The only differing line is `bot/watcher.py:190`.
- **Why it matters:** the central acceptance criterion of the cleanup — both CI matrix legs
  green — does not hold for the environment the documented install command produces. This is
  the same failure class as the original F-01 (CI red on a coverage leg).
- **Exact correction (choose one, owner decision):**
  1. pin the measured tool: add `coverage==7.17.5` to `requirements-dev.txt` (and record it in
     the baseline provenance), then re-run both legs; or
  2. pin `coverage==7.18.0`, re-measure 3.11 (`12890/14570`), update the marker/table and add a
     one-line note that the drop is a tracer-version change, not a code regression.
  Option 1 is the smallest change that restores the documented numbers; option 2 avoids holding
  back a dependency but lowers the 3.11 baseline by one line and must be an explicit,
  documented decision.
- **Verification:** the shipped snippet must exit 0 on both 3.11 and 3.13 after the fix.
- **Type:** dependency pin + baseline data.

### N-02 — Workspace branch is not `main` (INFO)

- The checked-out branch is `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc`; `main` and
  `origin/main` point to the same commit `f8bf89a3…`. This is a workspace convention, not a
  content defect. No action.

### N-03 — Historical `node --test` lines remain in `.agent/PROGRESS.md` (INFO)

- Historical progress entries still mention the removed frontend tests. It is a log, not an
  active instruction; the task permits historical context. No action.

### N-04 — Dated Node version in the quality-workflow table (INFO)

- `QUALITY-WORKFLOW.md:281` says “Node v24.22.2 present”; this environment has v24.22.3. The
  note is dated (2026-11-30) and was not introduced by F-05. No action.

### N-05 — “Slowest test 3.13 s” not re-measured (INFO)

- The claim in `pytest.ini` and `REGRESSION_GATE.md` is inherited from earlier work and was not
  re-measured here. It does not affect the gate. No action.

---

## 13. Residual risks and limitations

- **CI (E5) unverified.** No push, no workflow run. The local gate result is the strongest
  available evidence, and it fails on 3.11 under the current resolution.
- **Patch-level drift.** The baseline is keyed to `3.13.15` / `3.11.18`; GitHub runners install
  the latest patch of `3.11`/`3.13`. Even with a pinned coverage version, a different Python
  patch can move a line. The baseline's limitations section acknowledges this; the fail-closed
  gate turns it into a red run, not a silent pass.
- **Tool-version sensitivity confirmed.** Coverage tracing can change between coverage.py
  releases (demonstrated at `bot/watcher.py:190`). An unpinned `coverage` makes the exact
  baseline inherently fragile.
- **Environment.** Measurements used uv standalone CPython builds (sqlite 3.46.1 on 3.13,
  3.53.1 on 3.11), non-root, Linux x86_64. GitHub runners may differ in sqlite and patch level.
- **Organizational independence** is not established (same identity/runtime as the implementer).

---

## 14. E0–E8 evidence status

| Class | Status | Evidence |
|---|---|---|
| E0 — source inspection | **DONE** | Code, docs, workflows, tests inspected; hashes recorded |
| E1 — static checks | **DONE** | `pyflakes` rc=0; quality gates rc=0; `git diff --check` rc=0 |
| E2 — stdlib probes | **DONE** | Arithmetic, AST dead-def scan, test-name diff, restored-test diff, guard mutation probes, gate negative probes |
| E3 — focused pytest | **DONE** | 39 modules → 1082 passed; ratchet module → 28 passed |
| E4 — full pytest | **DONE** | 4162 passed on 3.13 and on 3.11 (three runs) |
| E5 — CI | **NOT RUN** | No push; `UNVERIFIED` |
| E6 — independent review | **LIMITED** | Methodologically independent; same agent identity/runtime → not organizationally independent |
| E7 — owner acceptance | **NOT GRANTED** | — |
| E8 — publication | **NOT PERFORMED** | — |

---

## 15. Recommendation

1. **Fix N-01 before any further delivery claim:** pin the measured coverage version in
   `requirements-dev.txt` (recommended: `coverage==7.17.5`) **or** pin `7.18.0` and consciously
   re-baseline 3.11 to `12890/14570` with a documented tool-version note.
2. Re-run both ratchet legs locally (must be rc=0 on 3.11 and 3.13).
3. Then push an `agent/*` branch and let CI (E5) confirm both matrix legs; only then can the
   remediation be considered complete.
4. F-07 remains the next small test-only follow-up; F-08/F-11 require owner approval to edit the
   historical implementation report.
