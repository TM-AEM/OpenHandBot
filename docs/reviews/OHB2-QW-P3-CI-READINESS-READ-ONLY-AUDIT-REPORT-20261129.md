# OHB2-QW-P3 — CI Readiness Read-Only Audit Report (2026-11-29)

**Task ID:** `OHB2-QW-P3-CI-READINESS-READ-ONLY-AUDIT`
**Type:** read-only audit. No configuration change, no baseline change, no publication.
**Verdict:** **READY_WITH_NOTES_FOR_OWNER_CI_AUTHORIZATION**
(READY is **not** permission to publish or trigger CI.)

---

## 1. Baseline and Git state

| Item | Value |
|---|---|
| Repo root | `/workspace/project/OpenHandBot` |
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| HEAD | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Tree | `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Upstream | **none configured** (`fatal: no upstream configured for branch …`) |
| HEAD commit | `dbe95e1 2026-11-28 07:32:50 +0000 openhands feat: harden automatic refresh lease cleanup and invalidation classification` |
| Working tree | **DIRTY** |
| Staged | none |
| Deleted | none |
| Unstaged tracked | 14 files |
| Untracked | 11 paths |

Unstaged tracked (`git status --porcelain=v1 -uall`):

```
 M .github/workflows/ci.yml          M pytest.ini
 M .github/workflows/verify.yml      M requirements-dev.txt
 M .gitignore                        M tests/test_app.py
 M README.md                         M tests/test_bootstrap.py
 M docs/OPERATIONS_RUNBOOK.md        M tests/test_config.py
 M docs/REGRESSION_GATE.md           M tests/test_db_maintenance.py
                                     M tests/test_outbox.py
                                     M tests/test_verify_workflow_security.py
```

Untracked:

```
?? docs/quality/COVERAGE-BASELINE.md
?? docs/reviews/OHB2-QW-P2-WP03-SMOKE-MARKER-IMPLEMENTATION-REPORT-20261129.md
?? docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-REPORT-20261129.md
?? docs/reviews/OHB2-QW-P3-WP01-COVERAGE-BASELINE-RATCHET-IMPLEMENTATION-REPORT-20261129.md
?? docs/reviews/OHB2-QW-P3-WP02-THREAD-AFFINITY-IMPLEMENTATION-REPORT-20261129.md
?? docs/reviews/OHB2-QW-P3-WP04-CI-BRANCH-TRIGGER-IMPLEMENTATION-REPORT-20261129.md
?? docs/reviews/OHB2-QW-P3-WP05-QUALITY-DOCUMENTATION-IMPLEMENTATION-REPORT-20261129.md
?? tests/test_coverage_ratchet.py
?? tests/test_db_thread_affinity.py
?? tests/test_reaper_thread_affinity.py
?? tests/test_smoke_marker.py
```

`git diff --stat`: **14 files changed, 296 insertions(+), 33 deletions(-)** (unstaged); staged diff empty.

**No-modification statement:** this audit made no stage, stash, checkout, branch switch, fetch,
pull, reset, clean, commit, push, or file edit. The only file created is this report (§10).
`.openhands/` does not exist in this repository root, so there was nothing to preserve.

---

## 2. Artifact inspection (workspace evidence, not chat memory)

### 2.1 Present

| Artifact | Status |
|---|---|
| `docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-REPORT-20261129.md` | present |
| `docs/reviews/OHB2-QW-P3-WP01-…-REPORT-20261129.md` | present, verdict `DONE_WITH_NOTES` (line 6) |
| `docs/reviews/OHB2-QW-P3-WP02-…-REPORT-20261129.md` | present, verdict `DONE_WITH_NOTES` (line 6) |
| `docs/reviews/OHB2-QW-P3-WP04-…-REPORT-20261129.md` | present, verdict `DONE_WITH_NOTES` (line 8) |
| `docs/reviews/OHB2-QW-P3-WP05-…-REPORT-20261129.md` | present, verdict `DONE_WITH_NOTES` (line 7) |
| `docs/reviews/OHB2-QW-P2-WP03-SMOKE-MARKER-…-REPORT-20261129.md` | present, verdict `DONE` (line 5) |
| `docs/quality/COVERAGE-BASELINE.md` | present |
| `tests/test_coverage_ratchet.py`, `tests/test_smoke_marker.py`, `tests/test_db_thread_affinity.py`, `tests/test_reaper_thread_affinity.py` | present |

### 2.2 Absent — UNVERIFIED

**QW-P2 WP-1, WP-2, WP-4 and WP-5 reports/artifacts do not exist in this tree.** `docs/reviews/`
contains only the WP-03 item plus the QW-P3 set (`ls docs/reviews | grep -i QW`). The only
in-repo mention of `QW-P2` outside WP-03 is the QW-P3 scope assessment. Their content is therefore
**UNVERIFIED** here; nothing in this audit relies on them.

### 2.3 Hash integrity of recorded evidence

Every SHA-256 claim recorded in the WP-1 report was re-computed against the current files:
**9/9 verified, 0 mismatched, 0 missing** (README, RUNBOOK, `test_verify_workflow_security.py`,
both WP-2 tests, scope report, WP-02/WP-04/WP-05 reports). WP-1's own final hashes also match:

```
13b33d21…df259c28  .github/workflows/ci.yml
837568db…9883b03   .github/workflows/verify.yml
649739f0…dad8413b  requirements-dev.txt
b669a783…5544916c4 .gitignore
615072b4…6fc9f2b9d6 docs/quality/COVERAGE-BASELINE.md
c0764805…4c74b2e2fb6 tests/test_coverage_ratchet.py
a84f66d8…610544ad7c97 docs/REGRESSION_GATE.md
```

---

## 3. Per-workflow summary

Four workflows exist; two are QW-relevant.

| Workflow | Triggers | Runner / timeout | Python | Deps | Coverage | Gate | Artifacts |
|---|---|---|---|---|---|---|---|
| `ci.yml` | `push` + `pull_request` on **main only** (L5, L7) | `ubuntu-latest`; test 10 min (L20), frontend 10 min (L130) | `["3.11","3.13"]` (L23) | `setup-python@v5` + `cache: pip` (L27–30); `pip install -r requirements-dev.txt` (L34) | L54 `--cov=bot --cov=main --cov-report=term --cov-report=json:coverage.json` | L55–125 mandatory | none uploaded |
| `verify.yml` | `push` on `agent/**` and `openhands-workspace-*` (L5–7); `workflow_dispatch` + required `head_sha` (L8–13) | `ubuntu-latest`; validate 5 min (L26), python 15 min (L54), frontend 15 min (L170) | `["3.11","3.13"]` (L58) | `setup-python@v5` + `cache: pip` (L78–81); same install (L85) | L93 same command | L94–164 mandatory | none uploaded |
| `enzonic-sftp-readonly-check.yml` | `workflow_dispatch` only (L4) | — | — | — | — | — | — |
| `f02-review.yml` | `pull_request` on `main` / `review/ohb2-wp07-def011-f02-isolated` with path filter (L12–22); `workflow_dispatch` (L23) | — | — | — | — | — | `upload-artifact@v4` (L330) — unrelated to QW |

**Which workflow would a future push of this branch trigger?**
`openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` matches `openhands-workspace-*` → **`verify.yml` only**.
`ci.yml` cannot run (main-only). `enzonic-sftp-readonly-check.yml` and `f02-review.yml` cannot run
(dispatch / PR-path only). No workflow was triggered by this audit.

Both QW workflows: `permissions: contents: read` (ci L10, verify L16), `concurrency` present,
no `working-directory`, no `defaults:`, no `upload-artifact`, no `continue-on-error`,
no `|| true`, no `set +e`, and the gate step follows the pytest step.

---

## 4. Python / baseline compatibility

| Config source | Versions |
|---|---|
| `ci.yml:23`, `verify.yml:58` | `3.11`, `3.13` (minor-pinned; `setup-python@v5` resolves the latest patch) |
| `docs/quality/COVERAGE-BASELINE.md:15,45–46` | measured on `3.13.15` and `3.11.18` |
| Baseline machine markers (L55–56) | `3.13 → 14237/15980`, `3.11 → 14226/15980` |

| Python | Baseline covered/total | Percent | Baseline measured on | CI resolves | Drift risk |
|---|---|---|---|---|---|
| 3.11 | 14226 / 15980 | 89.0238% (8902 bp) | 3.11.18 | latest 3.11.x (local uv index lists 3.11.18) | **low** — patch matches |
| 3.13 | 14237 / 15980 | 89.0926% (8909 bp) | 3.13.15 | latest 3.13.x (local uv index lists **3.13.18**) | **medium** — ≥3 patch releases ahead |

Consequences:

- Baseline is keyed by **minor** version (`3.13`, `3.11`), and both configured matrix values have a
  row → `set(matrix) <= set(baseline keys)` holds for both workflows (verified programmatically).
- A 3.13 patch drift is the only plausible line-count mover. If executed lines change, the gate
  fails closed (exit 1) or the totals change; the remedy is to **re-measure and raise** the row,
  never to lower it. `docs/quality/COVERAGE-BASELINE.md:58–59` already forbids silent lowering.
- Measured-code stability: `git status` shows **no** change under `bot/` or `main.py` since the
  baseline was taken, so the denominator (15980) is locally stable; only tests/config changed
  (tests are not measured).

---

## 5. Coverage gate consistency and fail-closed assessment

### 5.1 Reconciliation across docs, tests, workflows

| Element | Docs | Workflows | Tests | Consistent |
|---|---|---|---|---|
| Source scope | `bot/` (incl. `bot/web/*.py`) + `main.py` (baseline L24) | `--cov=bot --cov=main` (ci L54, verify L93) | `--cov=bot`, `--cov=main` (ratchet test L227–228) | ✅ |
| Exclusions | coverage.py defaults only; no custom `exclude_lines` (L27–29) | no `--cov-config`, no `--cov-branch` | — | ✅ (no `.coveragerc`/`setup.cfg`/`pyproject.toml`/`tox.ini` exist) |
| JSON report | `coverage.json` (L39) | `--cov-report=json:coverage.json` | asserted at L229 | ✅ |
| JSON keys | `covered_lines`, `num_statements` (L43) | read at ci L103–104, verify L142–143 | fixtures use the same keys | ✅ |
| Ratchet math | exact integer cross-multiplication (L63–65) | `current_covered*baseline_total < baseline_covered*current_total` (ci L117) | equality/−1 bp/ratio cases (L101–132) | ✅ |
| Fail-closed codes | exit 2 on malformed/missing (L66–67) | `abort()` → `SystemExit(2)` (ci L73–75) | six malformed-input cases | ✅ |
| No bypass | — (REGRESSION_GATE L45) | no `if`, no `continue-on-error` | asserted at L242–244, L251 | ✅ |
| Subprocess coverage | limitation documented (L72–73) | single-process `pytest --cov` | — | ✅ (limitation stated, not hidden) |

The inline gate snippets in `ci.yml` (L58–124) and `verify.yml` (L97–163) are **byte-identical**
(2,727 bytes each; verified programmatically).

### 5.2 Executed fail-closed matrix (shipped snippet, stdlib-only, fixtures in `/tmp`)

| Case | Expected | Actual exit | Result |
|---|---|---|---|
| equal (9000/10000) | pass | 0 | ✅ `PASS (non-decreasing)` |
| +1 line | pass | 0 | ✅ PASS |
| −1 line (1 bp below) | fail | 1 | ✅ `FAIL regression below baseline (8999 bp < 9000 bp)` |
| missing `coverage.json` | fail closed | 2 | ✅ |
| malformed JSON | fail closed | 2 | ✅ |
| boolean field | fail closed | 2 | ✅ |
| zero total | fail closed | 2 | ✅ |
| missing baseline file | fail closed | 2 | ✅ |
| baseline without the running Python row | fail closed | 2 | ✅ |

The gate is genuinely mandatory and fail-closed **as written in the working tree**.

---

## 6. Smoke marker — collection versus execution

`pytest.ini:5–6` registers exactly one marker:

```
markers =
    smoke: fast, deterministic, local/offline sanity checks of core wiring; never live, network, provider, or production operations
```

**Collection-only result (pytest): UNVERIFIED.** No pytest installation exists in this container
(`python -m pytest --version` → `No module named pytest`), Python 3.11 is not installed
(`python3.11` absent; uv reports it as `<download available>`), and the package cache is empty
(36 KB, interpreters only). Installing would require a package registry, which this task forbids.
Therefore `pytest -m smoke --collect-only` was **not** run for either CI Python version.

**Static substitute (AST, stdlib):** exactly six `@pytest.mark.smoke` decorators exist, and they
equal the guard's `EXPECTED` literal (`tests/test_smoke_marker.py:18–25`) with **no diff**:

```
tests/test_app.py::test_build_application_wires_lifecycle_and_state
tests/test_bootstrap.py::test_check_python_accepts_supported
tests/test_bootstrap.py::test_prepare_runtime_first_run_creates_dirs
tests/test_config.py::test_loads_required_values
tests/test_db_maintenance.py::test_quick_and_full_check_pass_on_fresh_db
tests/test_outbox.py::test_oldest_pending_id
```

| Python in CI | `-m smoke --collect-only` | Execution |
|---|---|---|
| 3.11 | **UNVERIFIED** (interpreter absent) | not executed (no live/network tests run) |
| 3.13 | **UNVERIFIED** (pytest absent) | not executed |

The marker is **not** wired into CI (`grep smoke .github/workflows/*.yml` → none), which matches
the WP-3 scope: classification only, no CI job.

---

## 7. Safe verification performed (offline, no repository artifacts)

| Check | Command | Result |
|---|---|---|
| Smoke membership | stdlib AST walk over `tests/*.py` | 6 decorators, equals guard `EXPECTED` |
| Marker registration | text scan of `pytest.ini` | exactly 1 marker line |
| Baseline table vs markers | stdlib regex reconciliation | identical (`3.13` 14237/15980, `3.11` 14226/15980) |
| Matrix vs baseline keys | stdlib regex on both workflows | `{3.11,3.13} ⊆ {3.11,3.13}` ✅ |
| Snippet identity | extract + compare | identical, 2727 bytes |
| Gate behaviour | execute shipped snippet vs `/tmp` fixtures | 9/9 cases as specified (§5.2) |
| Workflow structure | 17 assertions × 2 workflows | all OK (§3) |
| CI-security assertions | importlib direct call, `tests/test_ci_workflow_security.py` | **11 passed, 0 failed, 1 skipped** (`tmp_path`/bandit probe) |
| Doc-code parity | importlib direct call, `tests/test_doc_code_parity.py` | **16 passed, 0 failed** |
| Hash integrity | recompute 9 recorded hashes | 9/9 verified |
| Production drift | `git status` filter for `bot/`/`main.py` | none |

Notes: `PYTHONDONTWRITEBYTECODE=1` was set and no pytest cache was created. The importlib runs
execute the real assertion functions, but they are **not** a pytest run and are not presented as
one. YAML parsing was **not** performed (PyYAML absent; installing is out of scope) — workflow
findings rely on structural text analysis, not a YAML parser.

**No external operations:** no network, provider, production, GitHub API, `gh`, or paid inference
calls; no `git fetch`/`ls-remote`; no CI dispatch; no workflow triggered.

---

## 8. Blockers, warnings, unverified items, owner decisions

### 8.1 Blocking prerequisite for a *meaningful* run (not a workflow defect)

**The QW work is entirely uncommitted.** `HEAD` (`dbe95e1`) contains none of it:

```
git show HEAD:.github/workflows/ci.yml      | grep -c "coverage\|pytest-cov"  → 0
git show HEAD:.github/workflows/verify.yml  | grep -c "coverage"             → 0
git show HEAD:pytest.ini                    → no markers section
git cat-file -e HEAD:docs/quality/COVERAGE-BASELINE.md   → absent from HEAD
git cat-file -e HEAD:tests/test_coverage_ratchet.py      → absent from HEAD
```

A push today would publish the **pre-QW** `verify.yml`; the run would neither install
`pytest-cov`, nor measure coverage, nor enforce the ratchet, nor expose the `smoke` marker.
Additionally, if a committed tree were missing `docs/quality/COVERAGE-BASELINE.md`, the gate
would correctly fail closed (exit 2). **Commit/push of the 14 modified + 11 untracked paths is a
prerequisite** and requires explicit owner authorization (out of scope here).

### 8.2 Warnings

1. **Patch drift (3.13).** Baseline measured on 3.13.15; CI resolves the latest 3.13 patch
   (local uv index lists 3.13.18). If executed lines change, the gate fails closed. Re-measure and
   raise the row; never lower it.
2. **No upstream configured**; whether `origin/openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` exists
   is **UNVERIFIED** (no fetch allowed). Local remote refs show a *different* workspace branch
   (`…-3fzjrag7N42ODiBGFSikHb`), so the first push may create the remote branch.
3. **Documentation drift (minor).** `AGENTS.md:11–14` still lists only `python -m pytest -q` and
   names only the `CI` workflow; it does not mention the coverage gate, the baseline, or the
   `smoke` marker, and this branch is covered by `verify.yml`, not `ci.yml`. `docs/REGRESSION_GATE.md`
   is consistent (L31–32, L45).
4. **QW-P2 WP-1/2/4/5 artifacts absent** from this tree (§2.2).

### 8.3 UNVERIFIED items

- `pytest -m smoke --collect-only` on 3.11 and 3.13 (no pytest / no 3.11).
- Focused pytest runs and the full suite (no pytest; not run by design).
- YAML parse of the workflows (no PyYAML).
- Dependency resolution/compatibility beyond exact pins (no registry; baseline doc records
  pytest 9.0.3 / pytest-asyncio 1.3.0 / pytest-cov 7.1.0 / coverage 7.17.5 working on 3.11.18
  and 3.13.15 — repo-recorded, not re-verified).
- Frontend job (`npm ci`, `node --test`, `npm run build`, `npm run lint`): `package-lock.json` and
  scripts exist (`build`, `lint`, `preview`), but `node_modules` is absent and installing needs
  network; not run.
- Whether a GitHub Actions run would pass end-to-end (no CI execution).

### 8.4 Owner decisions required

1. Authorize committing the 14 modified + 11 untracked paths and pushing
   `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` (or an `agent/**` branch) — prerequisite for any run.
2. Accept or schedule a 3.13 patch re-measurement if the first run reports different totals.
3. Decide whether `AGENTS.md` should be updated to document the coverage gate and `verify.yml`.

---

## 9. Verdict

**READY_WITH_NOTES_FOR_OWNER_CI_AUTHORIZATION**

The QW workflows, baseline, ratchet and smoke marker are internally consistent and fail-closed in
the working tree; no technical defect was found. The run is **not executable as-is** because all
QW work is uncommitted and `HEAD` predates it — committing is a prerequisite the owner must
authorize. Patch drift on 3.13 is the main residual risk. This verdict is **not** permission to
publish or trigger CI.

---

## 10. Report creation status

`docs/reviews/OHB2-QW-P3-CI-READINESS-READ-ONLY-AUDIT-REPORT-20261129.md` did **not** exist before
this audit (`ls` → `No such file or directory`), so it was created without overwriting anything.
This report is the only file written by this task.
