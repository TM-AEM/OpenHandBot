# OHB2-MAKE-WATCHER-COVERAGE-DETERMINISTIC — Independent Review

- **Task ID:** `OHB2-MAKE-WATCHER-COVERAGE-DETERMINISTIC-INDEPENDENT-REVIEW`
- **Date:** 2026-12-12
- **Overall verdict:** **`PASS_WITH_NOTES`** — the root cause is real, the test-only correction
  is sound, and the key repeated coverage gates were reproduced independently (3.11 **10/10**,
  3.13 **5/5**). No material defect was found. Non-blocking notes and scope limitations are
  listed in §9.
- **Repository:** `TM-AEM/OpenHandBot` (`https://github.com/TM-AEM/OpenHandBot.git`)
- **Branch:** `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc` (same commit as `main`)
- **HEAD:** `f8bf89a3bbb8de35311d0371af8b5554a1b1a095`
- **Tree:** `1fc1a795b087a92fb2fce6aa92ea048552481dbb`
- **Executor report:** `docs/reviews/OHB2-MAKE-WATCHER-COVERAGE-DETERMINISTIC-REPORT-20261211.md`
  — SHA-256 `67528eecf86e491765b5c90b2610530e05c0f456551f30a83fd69e376e9418f0` (**matches expected**)

---

## 1. Reviewer runtime and independence

- **Runtime:** Linux x86_64, host Python 3.13.15.
- **Reviewer environments:** fresh, independent virtualenvs created for this review —
  `/tmp/rv-venv311` (Python 3.11.18) and `/tmp/rv-venv313` (Python 3.13.15), each installed from
  `requirements-dev.txt` and verified to contain pytest 9.0.3, pytest-cov 7.1.0,
  **coverage 7.17.5**.
- **Independence classification: technically isolated only — NOT organizationally independent.**
  The reviewer is the same agent identity, in the same runtime and workspace, as the executor.
  Independence here means fresh environments, independently executed commands, and an
  independent reproduction of the original defect from HEAD; it does not mean a separate
  organization, person, or review authority.
- No project file was modified by this review; only this report was added.

---

## 2. Workspace identity and reviewed scope

| Item | Value |
|---|---|
| Remote | `https://github.com/TM-AEM/OpenHandBot.git` |
| Branch | `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc` |
| HEAD / tree | `f8bf89a3…` / `1fc1a795…` |
| Staged | 0 |
| Modified tracked files | 15 |
| Untracked reports | 4 |
| `git diff` fingerprint | `8e0ed700d9b177c1cefe0f38efd384b52dab40422ad1dda52fc691ebffedf533` |

**Task-owned change:** `tests/test_app.py` only, **+33 / −0**. The other 14 modified files are
from the earlier cleanup and N-01 tasks and were not touched by this task. `bot/`, `main.py`,
`automation/`, `tools/`, `pytest.ini`, `.github/`, `requirements-dev.txt`, and
`docs/quality/COVERAGE-BASELINE.md` have no diff attributable to this task.

Verified prior artifacts (unchanged):

| Artifact | SHA-256 |
|---|---|
| N-01 report | `f16eba6c…ee74fba` |
| Cleanup report | `1757013c…c73937ea` |
| Cleanup independent review | `89dcf12d…9fb0ac2` |
| Baseline | `e64ab54d…06ff9926` |

---

## 3. Root-cause verification (independently reproduced)

### 3.1 Code path

- `bot/app.py:361` — `post_init` calls `watcher.start()`.
- `bot/watcher.py:163-164` — `start()` does `asyncio.create_task(self._run())`: the task is
  scheduled but has not run.
- `bot/app.py:402-404` — `post_shutdown` calls `await watcher.stop()`.
- `bot/watcher.py:173-179` — `stop()` calls `task.cancel()` immediately and awaits it.
- `bot/watcher.py:181-190` — `_run` awaits `_wait_for_initial_check()`, then loops
  `tick()` → `await asyncio.sleep(self._next_delay)` (line 190).

If no `await` between `start()` and `stop()` suspends, the watcher task is cancelled before its
first scheduling turn and line 190 is never executed. If an internal `await` does suspend, the
task runs and the line is covered. This is a test-orchestration race, not a production defect.

### 3.2 Independent reproduction (no repository modification)

The HEAD version of the test file (`git show HEAD:tests/test_app.py`, 12 tests) was copied to
`/tmp/rv/tests/` together with `tests/conftest.py` and run against the current (unmodified)
`bot/` source:

| Experiment | Result |
|---|---|
| HEAD `test_app.py`, 8 identical runs | `bot/watcher.py:190` **missing in 3/8** |
| `test_post_init_prunes_only_at_or_below_boundary`, 8 runs | line 190 covered **3/8** |
| `test_post_init_does_not_prune_without_boundary`, 8 runs | line 190 covered **2/8** |

This independently confirms the executor's claim: the nondeterminism is real and localized to
the two pruning tests, and the production code is unchanged.

### 3.3 Rejected alternative explanations

- Not a leaked/double-started task: the app guards watcher creation with
  `bot_data.get("watcher") is None`.
- Not wall-clock sleeps in the failing tests: they use only synchronous DB reads between
  `post_init` and `post_shutdown`.
- Not coverage ordering: identical commands flip on repeated runs.
- Not a `tick()` defect: with an empty DB, `tick()` returns without awaiting, so once the task
  runs it reaches line 190 deterministically.

---

## 4. Implementation assessment (claim by claim)

| Executor claim | Independent result |
|---|---|
| Two pruning tests disable watcher startup via monkeypatch | **Confirmed.** `monkeypatch.setattr("bot.watcher.Watcher.start", lambda self: None)` in both; scoped to each test and reverted by monkeypatch. |
| New test named `test_post_init_watcher_reaches_polling_sleep_and_stops_cleanly` | **Confirmed**, `tests/test_app.py:118-144`. |
| Fake `tick` + `asyncio.Event` establish deterministic synchronization | **Confirmed.** See ordering proof below. |
| Test proves the watcher reaches the polling sleep statement | **Confirmed.** The task stack is at line 190 when the event fires; coverage of line 190 is 30/30 in isolation. |
| Shutdown completes and the task does not leak | **Confirmed.** `task.done()` is asserted after `post_shutdown`; the probe shows `done_after_stop=True`. |
| No production-code change | **Confirmed.** `git diff --name-only` contains no `bot/` file for this task. |
| No baseline/threshold change | **Confirmed.** Baseline hash unchanged; pin unchanged; gate snippet unchanged. |

**Ordering proof (the critical claim).** A standalone probe (in `/tmp`, not the repo) builds the
real app, patches `Watcher.tick` to set an Event, and inspects the watcher task's stack at the
moment `event.wait()` returns:

```
done_after_event= False stack_lines= [190] func= _run
done_after_stop= True
```

5/5 runs showed the task suspended exactly at line 190 (`_run`) before the test coroutine
resumed. This is the claimed ordering, and it follows from asyncio semantics: `Event.set()` is
synchronous, the fake `tick` has no further `await`, so `_run` continues into
`await asyncio.sleep(...)` before the waiter callback runs. No hidden timing assumption remains.

**Determinism evidence (reviewer runs):**

| Check | Result |
|---|---|
| New test alone, 30 runs | 30 passed, line 190 covered **30/30** |
| Two pruning tests alone, 10 runs each | line 190 covered **0/10** (watcher not started — the race source is gone) |
| Current `tests/test_app.py`, 10 runs | 10 passed, line 190 covered **10/10** |
| Focused lifecycle suite, 10 runs | **144 passed** each time, 0 failures |

**No weakening.** The task diff contains only additions; no `skip`, `xfail`, `# pragma: no
cover`, coverage exclusion, or assertion removal. `pytest.ini`, the workflows, the ratchet
implementation, and the baseline are untouched.

**Test-quality notes (non-blocking, §9):** the new test reads `watcher._task` (private) to assert
completion, and it fakes `tick` (the real tick remains covered by the watcher modules and the
full suite). Neither affects the validity of the result.

---

## 5. Coverage integrity

- `requirements-dev.txt:10` — `coverage==7.17.5` (unchanged).
- `docs/quality/COVERAGE-BASELINE.md` — SHA-256 `e64ab54d…9926`, markers 12905/12891 (unchanged).
- Gate snippet extracted from `.github/workflows/ci.yml` is byte-identical to the `verify.yml`
  snippet; `.github/` has no diff.
- Line 190 is covered because the intended lifecycle path executes: the new test alone covers it
  30/30, the two pruning tests alone cover it 0/10, and the stack probe shows the task at line
  190. It is not incidental coverage from unrelated tests.
- In the full run, the normal lifecycle path remains covered: `start` 163-164, `stop` 173-178,
  `_run` 181-187 and 190 (checked against the coverage JSON). Lines 188-189 are the
  `tick()`-exception handler and were already uncovered before this task; the change neither
  covers nor uncovers them.

---

## 6. Independent repeated coverage results

### 6.1 Python 3.11.18 — 10 consecutive runs

Fresh `/tmp/rv-venv311`, coverage 7.17.5. Each run: exact CI measurement, then the exact CI
ratchet snippet.

| Run | Covered / total | % | `watcher.py:190` | Ratchet rc | Suite |
|---|---|---|---|---|---|
| 1 | 12891 / 14570 | 88.4763 | covered | 0 | 4163 passed, 413.31 s |
| 2 | 12891 / 14570 | 88.4763 | covered | 0 | 4163 passed, 408.25 s |
| 3 | 12891 / 14570 | 88.4763 | covered | 0 | 4163 passed, 394.47 s |
| 4 | 12891 / 14570 | 88.4763 | covered | 0 | 4163 passed, 398.73 s |
| 5 | 12891 / 14570 | 88.4763 | covered | 0 | 4163 passed, 401.49 s |
| 6 | 12891 / 14570 | 88.4763 | covered | 0 | 4163 passed, 385.82 s |
| 7 | 12891 / 14570 | 88.4763 | covered | 0 | 4163 passed, 382.92 s |
| 8 | 12891 / 14570 | 88.4763 | covered | 0 | 4163 passed, 378.69 s |
| 9 | 12891 / 14570 | 88.4763 | covered | 0 | 4163 passed, 379.37 s |
| 10 | 12891 / 14570 | 88.4763 | covered | 0 | 4163 passed, 408.50 s |

**10/10 PASS**, every run at the `12891/14570` baseline.

### 6.2 Python 3.13.15 — 5 consecutive runs

Fresh `/tmp/rv-venv313`, coverage 7.17.5.

| Run | Covered / total | % | `watcher.py:190` | Ratchet rc | Suite |
|---|---|---|---|---|---|
| 1 | 12906 / 14570 | 88.5793 | covered | 0 | 4163 passed, 383.63 s |
| 2 | 12906 / 14570 | 88.5793 | covered | 0 | 4163 passed, 369.92 s |
| 3 | 12906 / 14570 | 88.5793 | covered | 0 | 4163 passed, 393.43 s |
| 4 | 12906 / 14570 | 88.5793 | covered | 0 | 4163 passed, 379.48 s |
| 5 | 12906 / 14570 | 88.5793 | covered | 0 | 4163 passed, 386.18 s |

**5/5 PASS**, every run at or above the `12905/14570` baseline. The measured 12906 is one line
above the recorded baseline (line 190 now deterministically covered); the baseline is unchanged
and remains a conservative lower bound.

---

## 7. Full suite and quality checks (reviewer-executed)

| Check | Result | rc |
|---|---|---|
| Full suite 3.11 | 4163 passed ×10 | 0 |
| Full suite 3.13 | 4163 passed ×5 | 0 |
| Collection | 4163 tests collected | 0 |
| Ratchet unit tests | 28 passed | 0 |
| `pyflakes bot/ automation/ tools/ main.py tests/` | no output | 0 |
| `tools/check_quality_gates.py` | `quality gates: OK` (G1–G7) | 0 |
| `git diff --check` | no output | 0 |

No warnings summaries appeared in any full run.

---

## 8. Findings

### F-01 — New test asserts on `watcher._task` (INFO, non-blocking)

- **File/line:** `tests/test_app.py:135`, `142`.
- **Observed:** the test captures and asserts the private `_task` attribute.
- **Why it matters:** it couples the test to an internal name; a future refactor could rename
  it without a behavioral change.
- **Evidence:** reading the diff; the test passes and is deterministic.
- **Recommendation:** optionally expose a small public lifecycle accessor (e.g.,
  `is_running`), or accept the private handle as the only current way to assert task
  completion.
- **Blocks acceptance:** No. **Type:** test-quality concern, not a defect.

### F-02 — New test fakes `tick` (INFO, non-blocking)

- **File/line:** `tests/test_app.py:126-129`.
- **Observed:** `Watcher.tick` is replaced for the duration of the test.
- **Why it matters:** the test verifies the `_run` loop, the sleep point, and `stop()`, not the
  real `tick` logic.
- **Evidence:** real `tick` remains covered by the watcher modules (144 focused tests) and the
  full suite; the normal `watcher.py` lifecycle path (163-164, 173-178, 181-187, 190) is covered.
- **Recommendation:** none required; the test double is the correct tool for a deterministic
  handshake.
- **Blocks acceptance:** No. **Type:** test-quality note.

### F-03 — Pruning tests no longer exercise watcher startup (INFO, non-blocking)

- **File/line:** `tests/test_app.py:69-70`, `102-103`.
- **Observed:** `Watcher.start` is a no-op in those two tests.
- **Why it matters:** startup wiring coverage moved elsewhere.
- **Evidence:** `start` (163-164), `stop` (173-178), and the normal `_run` path (181-187, 190)
  remain covered in the full run; startup is
  asserted by `test_post_init_single_worker_after_recovery_and_clean_shutdown`,
  `test_post_init_repeated_does_not_create_second_worker`, and the new test.
- **Recommendation:** none.
- **Blocks acceptance:** No. **Type:** test-quality note.

### F-04 — `wait_for(..., timeout=1)` safety bound (INFO, non-blocking)

- **File/line:** `tests/test_app.py:137`.
- **Observed:** a 1-second timeout guards the event wait.
- **Why it matters:** it is a failure bound, not synchronization; on an extremely slow runner a
  timeout would fail the test rather than hide a defect (fail-closed).
- **Evidence:** 30/30 isolated runs and 15 full-suite runs passed; the watcher runs at the first
  await after `post_init`.
- **Recommendation:** none; a longer bound would only delay failure reporting.
- **Blocks acceptance:** No. **Type:** test-quality note.

### F-05 — 3.13 measures 12906 vs the 12905 baseline (INFO, non-blocking)

- **Observed:** the recorded 3.13 baseline is 12905; the pinned run measures 12906.
- **Why it matters:** none for the gate — 12906 ≥ 12905 passes, and the baseline is unchanged
  and conservative. It reflects the now-deterministic coverage of line 190.
- **Recommendation:** do not change the baseline.
- **Blocks acceptance:** No. **Type:** informational.

### F-06 — Environment/scope limitations (INFO)

- **E5 GitHub CI: NOT RUN** (no push/CI authorization). Local repeated runs are not CI.
- **E6 independence: limited** — same agent identity/runtime/workspace; technically isolated
  only.
- **Notion: unavailable** — no tool, token, or configuration in this environment; the “قائمة”
  page was not updated.

No CRITICAL, HIGH, MEDIUM, or LOW defects were found. The two executor claims that mattered most
— the race and the deterministic fix — were reproduced independently.

---

## 9. E0–E8 status

| Class | Status | Evidence |
|---|---|---|
| E0 — workspace identity | **DONE** | Repo, branch, HEAD, tree, status, diff fingerprint recorded |
| E1 — review baseline | **DONE** | Executor report SHA verified; prior reports/baseline hashes verified |
| E2 — root-cause verification | **DONE** | HEAD-original reproduction 3/8; per-test 3/8 and 2/8; code path confirmed |
| E3 — implementation review | **DONE** | Full diff reviewed; ordering probe; determinism 30/30 and 10/10; pruning tests 0/10 |
| E4 — independent local verification | **DONE** | 3.11 10/10, 3.13 5/5, focused 144×10, collection, ratchet tests, pyflakes, gates, diff-check |
| E5 — GitHub CI | **NOT RUN** | No push/CI authorization |
| E6 — independent review | **LIMITED** | This review; same identity/runtime, technically isolated only |
| E7 — owner acceptance | **NOT GRANTED** | — |
| E8 — deployment | **NOT PERFORMED** | — |

---

## 10. Readiness for owner acceptance

The local remediation is **ready for owner acceptance**. The implementation is minimal,
test-only, and correct; the original nondeterminism is independently reproduced and eliminated;
the repeated gates pass on both supported Python versions; the baseline, pin, and gate logic are
unchanged. Before any claim of external verification, an authorized push must run the `CI`
workflow (E5); E6 remains limited by the same-identity reviewer.

---

## 11. Report SHA-256

This report is finalized before hashing; its SHA-256 is reported in the delivery message
(embedding the hash inside the file would change the hashed bytes).
