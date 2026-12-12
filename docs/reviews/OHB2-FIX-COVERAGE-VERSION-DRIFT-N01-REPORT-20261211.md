# OHB2-FIX-COVERAGE-VERSION-DRIFT-N01 — Remediation Report

- **Task ID:** `OHB2-FIX-COVERAGE-VERSION-DRIFT-N01`
- **Date:** 2026-12-11
- **Verdict:** **`PARTIAL`** — the owner-approved pin is implemented and verified (both
  environments resolve `coverage==7.17.5`), and the 3.13 gate passes, but the 3.11 gate is
  **not reproducible**: with the pinned version, one run measured `12891/14570` (PASS) and
  another measured `12890/14570` (FAIL). The remaining cause is a timing-dependent coverage
  point (`bot/watcher.py:190`), outside the approved dependency-only scope.
- **Repository:** `TM-AEM/OpenHandBot` (`https://github.com/TM-AEM/OpenHandBot.git`)
- **Branch:** `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc` (expected `main`; same commit)
- **HEAD:** `f8bf89a3bbb8de35311d0371af8b5554a1b1a095` (unchanged)
- **Tree:** `1fc1a795b087a92fb2fce6aa92ea048552481dbb`
- **Input review:** `docs/reviews/OHB2-MINI-APP-COVERAGE-BASELINE-AND-RESIDUAL-CLEANUP-INDEPENDENT-REVIEW-20261211.md`
  (SHA-256 `89dcf12d11658793943291f5168679ed7a2b1f92927cee4d8fb78afe99fb0ac2` — verified)
- **Owner decision:** N-01 Option 1 — pin `coverage==7.17.5` explicitly.

---

## 1. Before / after workspace state

| Item | Before | After |
|---|---|---|
| HEAD | `f8bf89a3…` | `f8bf89a3…` (unchanged) |
| Branch | `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc` | same |
| Staged files | 0 | 0 |
| Modified tracked files | 13 | 14 (`requirements-dev.txt` added) |
| Untracked files | 2 reports | 3 (this report added) |
| `git diff` fingerprint | `40982c8c486b190c9392d3c5352a5a1a10d401a0a203d0d313ed9cf86ebb99a4` | changed by the pin only |
| Total diff stat | 556 insertions / 644 deletions | 560 / 644 |
| `docs/quality/COVERAGE-BASELINE.md` SHA-256 | `e64ab54d5d6a7d645041c4778912ee7db27d9cb5a2ff19a040ee5b2106ff9926` | **unchanged** |

All pre-existing modifications and untracked reports were preserved; nothing was staged,
committed, discarded, or reverted.

---

## 2. Dependency change

`requirements-dev.txt` — exactly one dependency line plus a three-line rationale comment:

```diff
 # OHB2-QW-P3-WP01: قياس تغطية الأسطر (line coverage) + بوابة عدم التراجع.
 pytest-cov==7.1.0
+# OHB2-FIX-COVERAGE-VERSION-DRIFT-N01: تثبيت نسخة coverage التي قِيست عليها خطوط الأساس
+# (3.11: 12891/14570، 3.13: 12905/14570). بدون التثبيت، pytest-cov 7.1.0 يسحب أحدث نسخة،
+# و7.18.0 تغيّر تتبّع bot/watcher.py:190 على 3.11 فتفشل بوابة الـratchet بسطر واحد.
+coverage==7.17.5
 # OHB2-QW-P1: مهلة لكل اختبار (حماية من التعليق) + سياسة تحذيرات قابلة للفرض.
 pytest-timeout==2.4.0
```

Rationale: `pytest-cov==7.1.0` declares `coverage[toml]>=7.10.6` with no upper bound, so a
fresh install resolved `coverage 7.18.0`. The pin forces the version under which the recorded
baseline was measured. `pip check` reports `No broken requirements found` in both environments,
and `pip-audit -r requirements-dev.txt` reports `No known vulnerabilities found` (rc=0).

Install path confirmed: both workflows install the file verbatim —
`.github/workflows/ci.yml:34` and `.github/workflows/verify.yml:85` (`pip install -r
requirements-dev.txt`); the README documents the same command. No CI redesign was needed.

---

## 3. Resolution proof (both Python versions)

Fresh isolated environments, created for this task:

```bash
uv venv --python 3.13.15 /tmp/n01-venv313
uv venv --python 3.11.18 /tmp/n01-venv311
uv pip install --python /tmp/n01-venv313/bin/python -r requirements-dev.txt   # rc=0
uv pip install --python /tmp/n01-venv311/bin/python -r requirements-dev.txt   # rc=0
```

| Environment | Python | pytest | pytest-cov | pytest-asyncio | coverage | `pip check` |
|---|---|---|---|---|---|---|
| `/tmp/n01-venv313` | 3.13.15 | 9.0.3 | 7.1.0 | 1.3.0 | **7.17.5** | clean |
| `/tmp/n01-venv311` | 3.11.18 | 9.0.3 | 7.1.0 | 1.3.0 | **7.17.5** | clean |

Version read back from the installed metadata (`importlib.metadata.version("coverage")`), not
inferred from the requirements file.

---

## 4. Coverage measurements and exact ratchet

Command (mirrors CI; JSON written outside the repo):

```bash
COVERAGE_FILE=/tmp/n01/.coverage_X python -m pytest -q \
  --cov=bot --cov=main --cov-report=term [--cov-report=term-missing for 3.11] \
  --cov-report=json:/tmp/n01/coverage_X.json
```

Gate: the snippet extracted verbatim from `.github/workflows/ci.yml` between the
`coverage-ratchet-begin/end` markers; the `verify.yml` snippet was verified byte-identical.

| Run | Python | coverage | covered | total | % | suite | ratchet |
|---|---|---|---|---|---|---|---|
| 1 | 3.13.15 | 7.17.5 | **12906** | 14570 | 88.5793% | 4162 passed (393.82 s) | **PASS** rc=0 (12906 ≥ 12905) |
| 2 | 3.11.18 | 7.17.5 | **12890** | 14570 | 88.4695% | 4162 passed (411.23 s) | **FAIL** rc=1 (8846 bp < 8847 bp) |
| 3 | 3.11.18 | 7.17.5 | **12891** | 14570 | 88.4763% | 4162 passed (426.32 s) | **PASS** rc=0 (12891 = 12891) |

Gate outputs:

```
# 3.13 (run 1)
coverage-ratchet: python=3.13 baseline=12905/14570 (8857 bp) current=12906/14570 (8857 bp)
coverage-ratchet: PASS (non-decreasing)                       rc=0

# 3.11 (run 2)
coverage-ratchet: python=3.11 baseline=12891/14570 (8847 bp) current=12890/14570 (8846 bp)
coverage-ratchet: FAIL regression below baseline (8846 bp < 8847 bp)   rc=1

# 3.11 (run 3)
coverage-ratchet: python=3.11 baseline=12891/14570 (8847 bp) current=12891/14570 (8847 bp)
coverage-ratchet: PASS (non-decreasing)                       rc=0
```

### 4.1 The 3.11 result is nondeterministic (new evidence)

Runs 2 and 3 used the **same venv, same tree, same command, minutes apart** and differed by one
covered line. The differing line is again `bot/watcher.py:190`
(`await asyncio.sleep(self._next_delay)`): covered in run 3, missing in run 2.

This is reproducible outside the full suite. A 15-second batch of app-lifecycle modules covered
line 190 in **2 of 3** runs:

```bash
pytest -q tests/test_stage2_custom_polling.py tests/test_wp07_f1_notification_failure.py \
  tests/test_app.py tests/test_repair_plan_02_life04_lifecycle_e2e.py \
  tests/test_repair_plan_02_life01_app_wiring.py tests/test_repair_plan_02_life01_f2_race.py \
  tests/test_repair_plan_02_life01_f1_retry.py tests/test_repair_plan_02_life01_opportunistic_cleanup.py
# 105 passed each time; line 190 covered in 2/3 runs
```

Narrowing by module: `tests/test_app.py` alone covered line 190 in **2 of 3** runs; the other
seven modules covered it 0/3. No single test function reproduced it in isolation (0/5 for the
four app-lifecycle tests tried), so the effect depends on intra-module test ordering/timing.

**Conclusion:** the coverage version is one factor (7.18.0 missed the line in the prior review’s
runs), but the underlying cause is a timing race in the app/watcher lifecycle tests. Pinning
7.17.5 reduces the failure probability but does not make the 3.11 measurement deterministic.

### 4.2 The 3.13 reference differs by +1

The task’s reference expected `12905`; the pinned run measured `12906`. This is the same
`bot/watcher.py:190` line (covered under 7.17.5, missing under 7.18.0). The baseline’s 3.13 row
(`12905`) is a conservative lower bound under the pinned tool; the ratchet passes and the
baseline was **not** changed. This also shows that the baseline’s provenance row (`coverage.py
7.17.5` for both versions) is not exact for 3.13: the recorded 3.13 value matches the 7.18.0
measurement. That is a documentation-accuracy note, not a gate failure, and changing the
baseline is outside this task’s authorization.

---

## 5. Regression and quality checks

| Check | Command | Result | rc |
|---|---|---|---|
| Full suite + coverage, 3.13 | `/tmp/n01-venv313/bin/python -m pytest -q --cov=bot --cov=main …` | 4162 passed | 0 |
| Full suite + coverage, 3.11 (run 2) | same with `/tmp/n01-venv311` | 4162 passed | 0 |
| Full suite + coverage, 3.11 (run 3) | same | 4162 passed | 0 |
| Ratchet unit tests | `pytest -q tests/test_coverage_ratchet.py` | 28 passed | 0 |
| Collection | `pytest --co -q` | 4162 tests collected | 0 |
| Lint | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | no output | 0 |
| Quality gates | `python3 tools/check_quality_gates.py` | `quality gates: OK` (G1–G7) | 0 |
| Whitespace | `git diff --check` | no output | 0 |
| Dependency audit | `python -m pip_audit -r requirements-dev.txt` | `No known vulnerabilities found` | 0 |

No test was skipped, xfailed, deleted, or weakened. No coverage exclusion or baseline change
was made.

---

## 6. Files changed

| File | Change |
|---|---|
| `requirements-dev.txt` | +4 / −0: three-line rationale comment + `coverage==7.17.5` |
| `docs/reviews/OHB2-FIX-COVERAGE-VERSION-DRIFT-N01-REPORT-20261211.md` | new report (this file) |

Nothing else was touched. `docs/quality/COVERAGE-BASELINE.md` is byte-identical
(`e64ab54d…`). No workflow, source, test, or other dependency changed.

---

## 7. Blockers and deviations

1. **3.11 gate is flaky (blocker for a PASS verdict).** With the pin in place, the exact gate
   failed in one run (`12890`) and passed in another (`12891`). The root cause is the
   timing-dependent coverage of `bot/watcher.py:190` in the app/watcher lifecycle tests. This
   is outside the owner-approved dependency-only scope. A separate, narrowly scoped task is
   needed — for example, a deterministic test that awaits one watcher loop iteration with a
   fake sleep and asserts the sleep call, so line 190 is covered on every run. Only then can
   the 3.11 baseline be relied on.
2. **3.13 reference is +1.** Expected `12905`, measured `12906`; the ratchet passes and the
   baseline is unchanged. The baseline provenance for the 3.13 row is not exact (it matches
   the 7.18.0 measurement). Documentation-only; no action taken.
3. **CI not run (E5).** No push was authorized; local results are not CI results.
4. **Notion unavailable.** No Notion tool, token, or configuration exists in this environment;
   the “قائمة” page was not updated. Reported here for the caller to update.

---

## 8. E0–E8 status

| Class | Status | Evidence |
|---|---|---|
| E0 — workspace identity | **DONE** | Repo, branch, HEAD, tree, status, diff fingerprint, hashes recorded |
| E1 — baseline audit | **DONE** | Review SHA-256 verified; baseline hash unchanged; install path confirmed |
| E2 — implementation | **DONE** | Exact pin added; `pip check` clean; `pip-audit` clean |
| E3 — targeted verification | **DONE** | Both envs resolve 7.17.5; exact ratchet run on both versions; ratchet tests 28 passed |
| E4 — full local verification | **DONE** | 4162 passed on 3.13 and on 3.11 (two runs); collection 4162; pyflakes/gates/diff-check clean |
| E5 — GitHub CI | **NOT RUN** | No push/CI authorization |
| E6 — independent review | **NOT PERFORMED** | This is the implementer’s self-report; no separate reviewer |
| E7 — owner acceptance | **PARTIAL** | The pin option is owner-approved; acceptance of this PARTIAL result is not granted |
| E8 — deployment | **NOT PERFORMED** | — |

---

## 9. Recommendation

Keep the pin — it is correct, necessary, and safe. Do **not** change the baseline and do not
lower the threshold. Open a separate small task to make `bot/watcher.py:190` coverage
deterministic (the likely target is the app/watcher lifecycle tests in `tests/test_app.py`),
then re-run the 3.11 gate several times and only then treat the 3.11 baseline as reliable.
