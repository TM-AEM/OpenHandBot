# OHB2-MAKE-WATCHER-COVERAGE-DETERMINISTIC — Report

- **Task ID:** `OHB2-MAKE-WATCHER-COVERAGE-DETERMINISTIC`
- **Date:** 2026-12-11
- **Verdict:** **`PASS`** — root cause established, corrected test-only, and the exact gate now
  passes **10/10** on Python 3.11 and **5/5** on Python 3.13, with the baseline and the
  `coverage==7.17.5` pin unchanged.
- **Repository:** `TM-AEM/OpenHandBot` (`https://github.com/TM-AEM/OpenHandBot.git`)
- **Branch:** `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc` (same commit as `main`)
- **HEAD:** `f8bf89a3bbb8de35311d0371af8b5554a1b1a095`
- **Tree:** `1fc1a795b087a92fb2fce6aa92ea048552481dbb`
- **Input N-01 report:** SHA-256 `f16eba6cf515eb1204f5091aba8c2622bb1b5392a34bfc0e2d2575521ee74fba` — verified.

---

## 1. Before / after workspace state

| Item | Before | After |
|---|---|---|
| HEAD / tree | `f8bf89a3…` / `1fc1a795…` | unchanged |
| Staged files | 0 | 0 |
| Modified tracked files | 14 | 15 (`tests/test_app.py` added) |
| Untracked files | 3 reports | 4 (this report added) |
| Total diff stat | 560 insertions / 644 deletions | 593 / 644 |
| `requirements-dev.txt` | `coverage==7.17.5` at line 10 | unchanged |
| `docs/quality/COVERAGE-BASELINE.md` | SHA-256 `e64ab54d…9926`, 12905/12891 | unchanged |
| Prior reports | 3 present | preserved byte-for-byte |

All pre-existing modifications and untracked reports were preserved. Nothing was staged,
committed, reverted, or deleted.

---

## 2. Original nondeterminism (reproduced)

Before any change, on the pinned Python 3.11.18 / coverage 7.17.5 environment:

- `tests/test_app.py` alone: line 190 missing in **3 of 6** runs (identical command each time).
- Per-test isolation (6 runs each):

| Test | `bot/watcher.py:190` covered |
|---|---|
| `test_post_init_prunes_only_at_or_below_boundary` | **2 / 6** |
| `test_post_init_does_not_prune_without_boundary` | **3 / 6** |
| all other 10 tests in the file | 0 / 6 |

This matches the N-01 evidence: full-suite 3.11 produced 12890 (FAIL) or 12891 (PASS) depending
on whether `bot/watcher.py:190` was covered.

---

## 3. Confirmed root cause

**Exact mechanism — a startup/shutdown scheduling race in two pruning tests:**

1. `bot/app.py:361` — `post_init` calls `watcher.start()`.
2. `bot/watcher.py:163-164` — `start()` does `asyncio.create_task(self._run())`; the task is
   only *scheduled*, it has not run yet.
3. `tests/test_app.py` (the two pruning tests) calls `await app.post_init(app)`, then only
   synchronous DB reads, then `await app.post_shutdown(app)`.
4. `bot/app.py:402-404` — `post_shutdown` calls `await watcher.stop()`.
5. `bot/watcher.py:173-179` — `stop()` calls `task.cancel()` immediately.

If no `await` between steps 2 and 5 suspends, the watcher task is cancelled **before its first
scheduling turn**, so `_run` never reaches `bot/watcher.py:190`
(`await asyncio.sleep(self._next_delay)`). If some internal `await` in `post_init`/`post_shutdown`
does suspend, the watcher runs and the line is covered. Which branch happens is not specified by
the tests — hence the intermittent result.

The production implementation is correct: `start()` creates the task, `_run` is the real polling
loop, and `stop()` cancels and awaits it. The defect was in the tests that started a background
watcher they never intended to exercise and then shut it down without a deterministic handshake.

Other hypotheses were checked and rejected:
- The watcher task is not leaked or double-started (the app guards with
  `bot_data.get("watcher") is None`).
- No wall-clock sleep or arbitrary delay is used in the failing tests.
- Coverage collection/ordering is not the cause; the same tests flip on repeated identical runs.
- `tick()` with an empty DB returns without awaiting, so once the task gets one turn it reaches
  line 190 deterministically.

---

## 4. Correction (test-only, no production change)

`tests/test_app.py`, +33 / −0:

1. **`test_post_init_prunes_only_at_or_below_boundary`** and
   **`test_post_init_does_not_prune_without_boundary`** now install
   `monkeypatch.setattr("bot.watcher.Watcher.start", lambda self: None)`. These tests are about
   pruning, not the watcher; no real background task is created, so the cancellation race is
   removed at its source. `Watcher.stop()` already tolerates `_task is None`.
2. **New `test_post_init_watcher_reaches_polling_sleep_and_stops_cleanly`** exercises the real
   lifecycle deterministically:
   - `Watcher.tick` is replaced with a fake that sets an `asyncio.Event` and returns immediately;
   - the app is started via `post_init`;
   - the test waits on the event (no wall-clock sleep; `wait_for` timeout is only a safety bound);
   - because `Event.set()` is synchronous and the fake `tick` has no further `await`, `_run`
     executes `bot/watcher.py:190` **before** the test coroutine resumes;
   - the test then shuts the app down and asserts the watcher task is finished.

This covers the real `_run` loop, the real `sleep` point, and the real `stop()` cancellation. It
does not assert tick internals (covered by the watcher test modules), and it adds no
`pragma: no cover`, exclusion, skip, xfail, threshold change, or baseline change.

---

## 5. Python 3.11 — 10 consecutive full coverage runs

Environment: Python 3.11.18, pytest 9.0.3, pytest-cov 7.1.0, coverage 7.17.5.
Command per run: the exact CI measurement, then the exact CI ratchet snippet extracted from
`.github/workflows/ci.yml`.

| Run | Statements | Missed | Coverage | `watcher.py:190` | Ratchet rc | Suite |
|---|---|---|---|---|---|---|
| 1 | 14570 | 1679 | 88.4763% (12891) | covered | 0 | 4163 passed, 447.36 s |
| 2 | 14570 | 1679 | 88.4763% (12891) | covered | 0 | 4163 passed, 429.61 s |
| 3 | 14570 | 1679 | 88.4763% (12891) | covered | 0 | 4163 passed, 430.68 s |
| 4 | 14570 | 1679 | 88.4763% (12891) | covered | 0 | 4163 passed, 424.68 s |
| 5 | 14570 | 1679 | 88.4763% (12891) | covered | 0 | 4163 passed, 404.95 s |
| 6 | 14570 | 1679 | 88.4763% (12891) | covered | 0 | 4163 passed, 404.80 s |
| 7 | 14570 | 1679 | 88.4763% (12891) | covered | 0 | 4163 passed, 417.66 s |
| 8 | 14570 | 1679 | 88.4763% (12891) | covered | 0 | 4163 passed, 388.73 s |
| 9 | 14570 | 1679 | 88.4763% (12891) | covered | 0 | 4163 passed, 386.82 s |
| 10 | 14570 | 1679 | 88.4763% (12891) | covered | 0 | 4163 passed, 386.16 s |

**Result: 10/10 PASS**, every run at the baseline `12891/14570` or higher.

---

## 6. Python 3.13 — 5 consecutive full coverage runs

Environment: Python 3.13.15, pytest 9.0.3, pytest-cov 7.1.0, coverage 7.17.5.

| Run | Statements | Missed | Coverage | `watcher.py:190` | Ratchet rc | Suite |
|---|---|---|---|---|---|---|
| 1 | 14570 | 1664 | 88.5793% (12906) | covered | 0 | 4163 passed, 390.83 s |
| 2 | 14570 | 1664 | 88.5793% (12906) | covered | 0 | 4163 passed, 390.02 s |
| 3 | 14570 | 1664 | 88.5793% (12906) | covered | 0 | 4163 passed, 392.97 s |
| 4 | 14570 | 1664 | 88.5793% (12906) | covered | 0 | 4163 passed, 388.98 s |
| 5 | 14570 | 1664 | 88.5793% (12906) | covered | 0 | 4163 passed, 400.43 s |

**Result: 5/5 PASS**, every run at the baseline `12905/14570` or higher. The measured 12906 is
one line above the recorded baseline because `bot/watcher.py:190` is now deterministically
covered (the baseline remains a conservative lower bound and is unchanged).

---

## 7. Focused repeated tests

Command (10 consecutive runs, Python 3.11.18):

```bash
pytest -q tests/test_app.py tests/test_watcher.py tests/test_u01_watcher.py \
  tests/test_wp07_watch_unwatch_atomicity.py tests/test_repair_plan_02_life04_lifecycle_e2e.py
```

**144 passed** in every run (durations 17.3–19.6 s), **10/10, zero failures**.

---

## 8. Full suite, collection, and quality checks

| Check | Command | Result | rc |
|---|---|---|---|
| Full suite, 3.11 | 10 coverage runs above | 4163 passed ×10 | 0 |
| Full suite, 3.13 | 5 coverage runs above | 4163 passed ×5 | 0 |
| Collection | `pytest --co -q` | 4163 tests collected | 0 |
| Ratchet unit tests | `pytest -q tests/test_coverage_ratchet.py` | 28 passed | 0 |
| Lint | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | no output | 0 |
| Quality gates | `python3 tools/check_quality_gates.py` | `quality gates: OK` (G1–G7) | 0 |
| Whitespace | `git diff --check` | no output | 0 |
| Dependency audit | `python -m pip_audit -r requirements-dev.txt` | `No known vulnerabilities found` | 0 |

Test count moved from 4162 to 4163 because of the one new regression test. No test was removed,
skipped, xfailed, or weakened.

---

## 9. Baseline and pin unchanged

- `requirements-dev.txt:10` — `coverage==7.17.5` (unchanged by this task).
- `docs/quality/COVERAGE-BASELINE.md` — SHA-256 `e64ab54d5d6a7d645041c4778912ee7db27d9cb5a2ff19a040ee5b2106ff9926`,
  markers `python=3.13 covered=12905 total=14570` and `python=3.11 covered=12891 total=14570`
  (unchanged).
- No `# pragma: no cover`, no coverage exclusion, no threshold change, no production change.

---

## 10. Files changed

| File | Change |
|---|---|
| `tests/test_app.py` | +33 / −0: two no-op watcher-start monkeypatches + one deterministic lifecycle test |
| `docs/reviews/OHB2-MAKE-WATCHER-COVERAGE-DETERMINISTIC-REPORT-20261211.md` | new report (this file) |

No other file was modified.

---

## 11. Remaining limitations and risks

1. **CI not run (E5).** No push was authorized; the 10/5 repeated runs are local evidence, not CI.
2. **Independent review not performed (E6).** This is the implementer's self-report.
3. **The new test uses `watcher._task`** (a private attribute) to assert the task finished.
   It is the only handle to the background task; an alternative would be a public lifecycle
   property, which would be a production change not justified here.
4. **The new test patches `Watcher.tick`** to obtain a deterministic handshake. It therefore
   verifies the `_run` loop, the polling sleep point, and `stop()`; the real `tick` behavior
   remains covered by the watcher test modules (144 focused tests).
5. **3.13 measures 12906, one above the recorded 12905 baseline.** The ratchet passes and the
   baseline is unchanged; the baseline remains conservative.
6. **Notion unavailable.** No Notion tool, token, or configuration exists in this environment;
   the “قائمة” page was not updated.

---

## 12. E0–E8 status

| Class | Status | Evidence |
|---|---|---|
| E0 — workspace identity | **DONE** | Repo, branch, HEAD, tree, status, diff fingerprint recorded |
| E1 — baseline audit | **DONE** | N-01 report SHA verified; pin and baseline hashes unchanged; prior reports preserved |
| E2 — root-cause investigation and implementation | **DONE** | Race localized to two pruning tests; test-only correction applied |
| E3 — focused regression verification | **DONE** | New test 20/20; test_app.py 10/10; focused suite 144 passed ×10 |
| E4 — full local verification | **DONE** | 4163 passed ×10 on 3.11 and ×5 on 3.13; collection, pyflakes, gates, diff-check |
| E5 — GitHub CI | **NOT RUN** | No push/CI authorization |
| E6 — independent review | **NOT PERFORMED** | No separate reviewer |
| E7 — owner acceptance | **NOT GRANTED** | — |
| E8 — deployment | **NOT PERFORMED** | — |

---

## 13. Recommendation

Keep the test-only correction and the `coverage==7.17.5` pin. When a push is authorized, run the
`CI` workflow on an `agent/*` branch to confirm both matrix legs (E5); only then treat the
remediation as externally verified.
