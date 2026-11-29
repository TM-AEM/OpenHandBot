# OHB2-QW-P3-WP01 — Coverage Baseline & Ratchet Rebaseline Report (2026-11-29)

**Task ID:** `OHB2-QW-P3-WP01-COVERAGE-BASELINE-RATCHET-REBASELINE` (D1–D3)
**Type:** dev-dependency pin + coverage baseline doc + workflow wiring + focused tests.
**Environment:** the same OpenHands workspace that holds WP-2/WP-4/WP-5 work.
**Verdict:** **DONE_WITH_NOTES**

---

## 1. Baseline Git state (before any edit)

| Item | Value |
|---|---|
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| Base HEAD | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Base tree | `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Staged | none |
| Unstaged (tracked) | `.github/workflows/verify.yml`, `README.md`, `docs/OPERATIONS_RUNBOOK.md`, `docs/REGRESSION_GATE.md`, `tests/test_verify_workflow_security.py` (WP-4 + WP-5) |
| Untracked | four WP-2 files + WP-2/WP-4/WP-5 reports |
| Deleted | none |

No reclone, branch switch, reset, clean or stash was used.

---

## 2. Environment finding (important)

At preflight the sandbox had **no pytest at all**:

- `python -m pytest --version` → `No module named pytest`
- `USER_SITE: /home/openhands/.local/lib/python3.13/site-packages (doesn't exist)`
- system site-packages contained only `pip`.

The earlier WP-5 session used a user-site install that no longer exists (container reset).
Measurement on that state is not trustworthy, so the environment was rebuilt **outside the
repository** and **without touching `HOME`/`PYTHONPATH`**:

- `/tmp/wp1venv` — Python 3.13.15, `pip install -r requirements-dev.txt` + `pytest-cov==7.1.0`
- `/tmp/wp1venv311` — Python 3.11.18 (installed via `uv python install 3.11`), same pins

Consequence, reported honestly: `tests/test_deploy_manifest.py::test_documented_manifest_is_import_sufficient`
**passes** in these venvs (4450 passed, 0 failed). Its earlier failure was caused by the wiped
user-site combined with the test's `HOME=<tmp>` isolation — not by repository code. The test's
`HOME`/`PYTHONPATH` handling was **not** modified.

---

## 3. Source / exclusion map

| Bucket | Files | In measurement? |
|---|---|---|
| `bot/**/*.py` | 51 (incl. 9 under `bot/web/`) | **Yes** |
| `main.py` | 1 | **Yes** |
| `tests/` | — | No (not in `--cov` source) |
| Mini App frontend (`bot/web/static`, `tests/frontend`) | JS/assets | No (not Python) |
| `automation/`, `tools/` | 2 `.py` | No (out of gate scope) |

Total measured: **52 files**. `coverage.json` reports `tests/`, `automation/`, `tools/` as absent.

**Exclusions:** none added. Only coverage.py defaults apply (`pragma: no cover`,
`if __name__ == .__main__.:`, `raise NotImplementedError`, `@abstractmethod`, ...).
Evidence they matter: `main.py:73-74` is the `__main__` guard; `bot/outbox.py:1174/1177/1181`
are abstract `raise NotImplementedError` stubs. Measured `excluded_lines` = **15**.

**Subprocess visibility:** single-process only. `tests/test_deploy_manifest.py` spawns
`sys.executable -c "import main"`; that subprocess is **not** measured (no
`coverage.process_startup()`), so the 11 uncovered lines of `main.py` partly reflect that.

---

## 4. Measured baseline (fresh, this tree)

Command (identical in both venvs):

```bash
pip install -r requirements-dev.txt
python -m pytest -q --cov=bot --cov=main \
  --cov-report=term --cov-report=json:coverage.json
```

| Python | covered_lines | num_statements | percent | bp (floor) | suite result | duration |
|---|---|---|---|---|---|---|
| 3.13.15 | **14237** | **15980** | **89.0926%** | 8909 | 4450 passed, 0 failed | 391.52 s |
| 3.11.18 | **14226** | **15980** | **89.0238%** | 8902 | 4450 passed, 0 failed | 409.31 s |

Versions: pytest 9.0.3, pytest-asyncio 1.3.0, pytest-cov 7.1.0, coverage.py 7.17.5.

The 11-line gap between interpreters is real and measured, not estimated:

| File | 3.13 covered | 3.11 covered | delta |
|---|---|---|---|
| `bot/app.py` | 221 | 210 | +11 |
| `bot/handlers.py` | 1851 | 1850 | +1 |
| `bot/watcher.py` | 420 | 421 | −1 |

Therefore the baseline is **keyed by Python minor version**; a single cross-version number
would produce false failures.

The historical 89.37% was **not** reused and is not cited as evidence anywhere.

---

## 5. Changes (exact)

### 5.1 `requirements-dev.txt` (D1) — +2
```
+# OHB2-QW-P3-WP01: قياس تغطية الأسطر (line coverage) + بوابة عدم التراجع.
+pytest-cov==7.1.0
```
`pytest-cov==7.1.0` was chosen after checking available versions and installing it:
`pip check` → “No broken requirements found”; pytest 9.0.3 / pytest-asyncio 1.3.0 unchanged;
coverage.py 7.17.5 supports Python 3.11 and 3.13. No unrelated package was upgraded.

### 5.2 `docs/quality/COVERAGE-BASELINE.md` (D2) — new
Provenance (commit/tree/date/OS/tool versions), scope, exact command, both measured rows,
machine-readable markers, ratchet semantics, and limitations.

Machine-readable source of truth:
```
<!-- coverage-ratchet: python=3.13 covered=14237 total=15980 -->
<!-- coverage-ratchet: python=3.11 covered=14226 total=15980 -->
```

### 5.3 `.gitignore` — +2
```
+.coverage
+coverage.json
```

### 5.4 `.github/workflows/ci.yml` (D3) — one anchored hunk (+73/−2)
- `Tests (pytest)` → `Tests (pytest, line coverage)` with
  `--cov=bot --cov=main --cov-report=term --cov-report=json:coverage.json`
  (the substring `python -m pytest -q` is preserved, so existing guards still match).
- New mandatory step `Coverage ratchet (fail-closed, integer)` running the inline snippet.
- Everything else is byte-identical to `HEAD` (proved in §8).

### 5.5 `.github/workflows/verify.yml` (D3) — one anchored hunk (+74/−2)
Same two-step change inside the `python` matrix job. Triggers, `permissions`,
`concurrency`, `workflow_dispatch`/`head_sha`, `validate`/`frontend` jobs and the WP-4
`openhands-workspace-*` trigger are untouched (proved in §8).

### 5.6 Ratchet implementation (inline, no standalone gate script)

Both workflows carry a **byte-identical** snippet between
`# --- coverage-ratchet-begin ---` / `# --- coverage-ratchet-end ---`:

- selects the baseline row for `f"{sys.version_info.major}.{sys.version_info.minor}"`;
- exact integer comparison `current_covered * baseline_total >= baseline_covered * current_total`
  — **no floating point**;
- equality passes; **any decrease fails** (including −1 basis point);
- fail-closed `exit 2` for: missing baseline file, unreadable/non-UTF-8 baseline, no markers,
  missing row for the running Python, `total <= 0`, `covered > total`, missing/invalid JSON,
  missing `totals`, non-integer or boolean fields, missing `coverage.json`;
- no `if:`, no `continue-on-error`, no `|| true`.

### 5.7 `docs/REGRESSION_GATE.md` (only doc updated) — +39/−3
- pytest command in the gate now includes the coverage flags.
- New section **«بوابة التغطية (line coverage ratchet)»** (scope, exclusions, baseline,
  integer semantics, no-bypass rule).
- Replaced the now-stale WP-5 claim “no pytest-cov ⇒ no coverage gate” and added
  `pytest-cov==7.1.0` to the pinned-tools list.
- Acceptance criterion 2 now requires non-decreasing line coverage.

`README.md` and `docs/OPERATIONS_RUNBOOK.md` were **not** modified by WP-1.

### 5.8 `tests/test_coverage_ratchet.py` — new, 26 tests
Extracts the shipped snippet from the YAML and runs it as a real subprocess (no mocks):
pass, equality, −1 bp failure, equal ratio with different totals, missing/malformed JSON,
six invalid-total shapes (incl. bool), missing baseline, marker-less baseline,
missing version row, zero-total baseline, non-UTF-8 baseline bytes, both-workflow coverage
wiring, exactly one unconditional ratchet step per workflow, no failure suppression,
`.gitignore` entries, and baseline coverage of every matrix Python version.

---

## 6. Verification

| Check | Command | Result |
|---|---|---|
| Focused tests | `pytest -q tests/test_coverage_ratchet.py` | **26 passed** |
| Focused + workflow + doc-parity | `pytest -q tests/test_coverage_ratchet.py tests/test_ci_workflow_security.py tests/test_verify_workflow_security.py tests/test_doc_code_parity.py` | **81 passed** |
| Full suite (no coverage) | `python -m pytest -q` | **4476 passed, 0 failed, 77 warnings**, 326.43 s |
| Full suite 3.13 + coverage | `python -m pytest -q --cov=bot --cov=main ...` | **4450 passed**, 391.52 s |
| Full suite 3.11 + coverage | same, 3.11 venv | **4450 passed**, 409.31 s |
| Real ratchet 3.13 | shipped snippet vs `/tmp/coverage_wp1.json` | `PASS`, exit 0 |
| Real ratchet 3.11 | shipped snippet vs `/tmp/coverage_wp1_311.json` | `PASS`, exit 0 |
| Control −1 line | `covered_lines -= 1` | `FAIL regression (8908 bp < 8909 bp)`, exit 1 |
| Control missing JSON | `COVERAGE_JSON=/tmp/nope.json` | exit 2 |
| Control non-UTF-8 baseline | raw `\xff\xfe\x00` bytes | `ERROR: baseline unreadable`, exit 2 |
| YAML parse | `yaml.safe_load` on both workflows | OK; new steps have no `if`, no `continue-on-error` |
| Static | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | exit 0 |
| SAST | `bandit -r bot/ automation/ tools/ main.py -lll -s B613` | **High: 0** (Low 7, Medium 28 — pre-existing) |
| SCA | `pip_audit -r requirements-dev.txt` | No known vulnerabilities found |
| Whitespace | `git diff --check` | clean |

**Baseline → final test count:** 4450 (pre-WP-1) → 4476 (+26 new ratchet tests). No test removed.

---

## 7. Preservation of WP-2 / WP-4 / WP-5

Unchanged files (SHA-256 equal to the WP-5 state):

```
d5d5b5d772de20f9b502539b36de502cf7b2cb38cf68c12f7f8502bdd593ce37  README.md
8676a2adc74c01ac6a6f9b4b3d1e76d24a763c729bd79d86e6201bdb2ceb42dd  docs/OPERATIONS_RUNBOOK.md
e4807a07e7e3e4b3a262a5a9494a6f14886740d3b547649863d6730afee5d567  tests/test_verify_workflow_security.py
4c38bbc4bd63a1a58b8624fc4ee0948b0fde161bec2b846eb5fe75a8164efb1d  tests/test_db_thread_affinity.py
85a6167fc4a487d0d920097a1a2237c6782015ba752667010e749c9358ec4c8b  tests/test_reaper_thread_affinity.py
0265c2d85ac7ee9edd92cd3b09413161c4f422651a7b0959008ba5cba5a80f51  docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-REPORT-20261129.md
64f4b834c28900bdef56b92711f9d2e80ffaa886df8841d6fcd545954b11e6af  docs/reviews/OHB2-QW-P3-WP02-THREAD-AFFINITY-IMPLEMENTATION-REPORT-20261129.md
5c14a3386eb636c747a48117220d84abf5640c05fe6df93d284e5ec6ff54b554  docs/reviews/OHB2-QW-P3-WP04-CI-BRANCH-TRIGGER-IMPLEMENTATION-REPORT-20261129.md
7c9c9c8d13064b96f6e25de00fb0dbe23f7b2d21948963c332fcbd90f61134fb  docs/reviews/OHB2-QW-P3-WP05-QUALITY-DOCUMENTATION-IMPLEMENTATION-REPORT-20261129.md
```

Files WP-1 had to touch were verified by **reverse reconstruction**: removing exactly the
WP-1 hunk and restoring the original two-line pytest step reproduces the prior bytes.

| File | Reconstructed SHA-256 | Expected |
|---|---|---|
| `.github/workflows/ci.yml` | `f030d01a…bdeda79` | equals `git show HEAD:.github/workflows/ci.yml` ✅ |
| `.github/workflows/verify.yml` | `06460db5…d01985b` | equals WP-5 state ✅ |
| `docs/REGRESSION_GATE.md` | `beabcde1…ecac996a` | equals WP-5 state ✅ |

Final WP-1 file hashes: `ci.yml 13b33d21…`, `verify.yml 837568db…`,
`requirements-dev.txt 649739f0…`, `.gitignore b669a783…`,
`docs/REGRESSION_GATE.md a84f66d8…`, `docs/quality/COVERAGE-BASELINE.md 615072b4…`,
`tests/test_coverage_ratchet.py c0764805…`.

---

## 8. Package changes

| Package | Version | Reason |
|---|---|---|
| `pytest-cov` | `7.1.0` (new, exact pin) | D1 — measurement + gate |
| `coverage` | `7.17.5` (transitive) | pytest-cov dependency; Python 3.11/3.13 compatible |

No other package was added, removed, or upgraded.

---

## 9. Limitations / not verified

- **GitHub Actions was not run** (no push authorized). Workflow correctness is verified by
  YAML parsing, structural tests, and execution of the exact shipped snippet — not by a live run.
- **Patch-level drift risk:** baselines are keyed by minor version and measured on 3.13.15 /
  3.11.18. CI resolves its own patch release. If a patch release changes executed lines, the
  gate fails closed (by design); the remedy is to re-measure with the documented command and
  update the baseline doc. No `sys.version_info` patch branches exist in the measured code
  (only `bot/bootstrap.py`, which is parameterized in tests), so the risk is low.
- **Subprocess coverage** is not collected (documented above).
- **Line coverage only**; no branch coverage is claimed.
- **Warnings differ by run** and are recorded without interpretation: 2577 under coverage on
  3.13, 78 under coverage on 3.11, 77 on the plain full run. Warnings are non-fatal and
  outside this task's scope.
- The historical 89.37% figure was neither reused nor verified.
- No production/external calls, no secrets, no Telegram/OpenHands/provider access.

---

## 10. Final Git state

| Category | State |
|---|---|
| Staged | none |
| Unstaged (tracked) | `.github/workflows/ci.yml`, `.github/workflows/verify.yml`, `.gitignore`, `README.md`, `docs/OPERATIONS_RUNBOOK.md`, `docs/REGRESSION_GATE.md`, `requirements-dev.txt`, `tests/test_verify_workflow_security.py` |
| Untracked | `docs/quality/`, `docs/reviews/` (4 prior reports + this one), `tests/test_coverage_ratchet.py`, `tests/test_db_thread_affinity.py`, `tests/test_reaper_thread_affinity.py` |
| Deleted | none |
| HEAD / tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` (unchanged) |

`README.md` / `docs/OPERATIONS_RUNBOOK.md` appear modified only because of WP-5; WP-1 did not
touch them (hash proof above). `.coverage` exists locally but is ignored and absent from
`git status`.

No staging, commit, push, PR, merge, deploy, release, or Autopush. WP-1 stops here.

---

## 11. Verdict

**DONE_WITH_NOTES.**

D1 (exact `pytest-cov==7.1.0` pin), D2 (freshly measured, per-version line-coverage baseline
with provenance), and D3 (identical mandatory integer ratchet wired into both existing
workflows, no bypass) are implemented and verified locally. The real measured report passes,
a −1 basis-point control fails, and malformed/missing inputs exit 2. The full suite is green
(4476 passed). Notes: the sandbox environment had to be rebuilt (venv), CI was not run,
patch-level baseline drift is possible and fails closed, and subprocess coverage is not
collected. Local completion is not publication permission.
