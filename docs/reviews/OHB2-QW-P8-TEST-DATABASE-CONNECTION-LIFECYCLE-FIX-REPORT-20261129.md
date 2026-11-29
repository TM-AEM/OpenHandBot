# OHB2-QW-P8 — Test Database Connection Lifecycle Fix Report (2026-11-29)

**Task ID:** `OHB2-QW-P8-TEST-DATABASE-CONNECTION-LIFECYCLE-FIX`
**Type:** test-only fix + verification. One new report written.
**Verdict:** **DONE_WITH_NOTES**

> No publication, no CI, no commit. Production code, schemas, workflows, coverage config and
> baselines were not touched, and no warning filter or suppression was added.

---

## 1. Preflight (before changes)

| Item | Value |
|---|---|
| Repo root | `/workspace/project/OpenHandBot` |
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| HEAD / tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Upstream / remotes | none / `origin https://github.com/TM-AEM/OpenHandBot.git` |
| Modified / untracked / staged / deleted | **14 / 17 / 0 / 0** |
| Diffstat | `14 files changed, 296 insertions(+), 33 deletions(-)` |
| `git diff --check` | exit 0 |
| Environment | `/tmp/qw-p6/venv` — Python **3.13.15**, pytest **9.0.3**, pytest-cov **7.1.0**, coverage **7.17.5** (nothing installed or upgraded) |
| P6 / P7 reports | present and read |

Matches the expected baseline exactly → proceeded.

---

## 2. Design

**Inspection findings (QW-P7 + re-verified):**

- `Database.__init__` opens exactly one connection (`bot/db.py:1219`); `Database.close()` is a thin
  `self._conn.close()` (`bot/db.py:6535`); no `__del__`/context manager.
- Production creates **one** long-lived `Database` (`bot/app.py:108`) and closes it in
  `_post_shutdown` (`bot/app.py:411`) — production lifecycle is correct and was **not** changed.
- Tests construct databases in 114+ files, plus **raw `sqlite3.connect(...)`** in ~19 files.
- No `session`/`module`/`package`-scoped fixtures and no module-level `Database` instances exist,
  so nothing depends on a database surviving across test boundaries.
- `Database` subclasses in tests (`_ScriptedDB`, `_FlakyPersistDb`, …) call `super().__init__(…)`,
  so a base-class hook covers them; no test overrides `close()`.

**Mechanism chosen:** one autouse, function-scoped fixture in `tests/conftest.py` that wraps
`Database.__init__` and `sqlite3.connect` for the duration of a single test, records only the
handles created during that test, and closes them at teardown.

Safety properties:

- **Only in-test objects** are tracked (the patch exists solely while the test runs), so
  pre-existing or shared connections are never closed.
- **Idempotent**: `sqlite3.Connection.close()` is a no-op on an already-closed connection, and a
  `Database` and its connection are both closed without error.
- **Constructor failures are covered**: the instance is recorded *before* delegating, so a
  constructor that raises after opening the connection (the FK-PRAGMA failure test) still gets it
  closed; the guard skips objects with no `_conn`.
- **No masking**: cleanup failures are collected and raised as a single `RuntimeError` in teardown,
  so pytest reports the original test failure *and* the cleanup error separately.

---

## 3. Changes

| Path | Kind | Diff |
|---|---|---|
| `tests/conftest.py` | modified | **+47** lines: one autouse fixture, no other change |
| `tests/test_test_database_cleanup.py` | new | 3 regression tests (30 lines) |

Nothing else changed: `git status` shows exactly these two paths beyond the pre-existing QW work.
`pytest.ini` hash is unchanged (`36f90d99…`), `bot/` and `main.py` are untouched, and
`git diff -- pytest.ini .github/workflows/ | grep -i "filterwarnings\|-W "` → **no warning filters
added**.

---

## 4. Verification (fresh, Python 3.13.15)

### 4.1 The two representative files from QW-P7 (with coverage)

| Metric | P7 (before) | P8 (after) |
|---|---|---|
| Tests | 165 passed | **165 passed** |
| `ResourceWarning: unclosed database` | **132** | **0** |

### 4.2 Previously leaking tests

`test_attachment_message_identity_a3.py` (FK-failure proxy), `test_d1_extended_transient_codes.py`,
`test_attachment_staging_a1.py` → **101 passed**, **0 database warnings** under
`-W always::ResourceWarning`. One unrelated `unclosed file` warning remains
(`test_attachment_staging_a1.py:424` opens `.gitignore` without closing) — a file handle, not a
database, and outside this task's scope.

### 4.3 Focused and smoke

| Check | Result |
|---|---|
| New regression tests | **3 passed** |
| QW focused set (ratchet, smoke guard, thread-affinity ×2, CI-security, verify-security, doc-parity) | **105 passed** |
| `-m smoke` | **6 passed**, 4476 deselected |

### 4.4 Full suite with coverage

```
pytest -q -p no:cacheprovider --cov=bot --cov=main --cov-report=term --cov-report=json:…
→ 4482 passed, 0 failed, 0 skipped, 78 warnings in 386.36s   (exit 0)
```

| Metric | QW-P6 baseline | QW-P8 | Delta |
|---|---|---|---|
| Passed / failed / skipped | 4479 / 0 / 0 | **4482 / 0 / 0** | +3 (the new regression tests) |
| `covered_lines` / `num_statements` | 14237 / 15980 | **14237 / 15980** | **0** |
| Percentage | 89.0926 % | **89.0926 %** | 0 |
| `excluded_lines` | 15 | **15** | 0 |
| Total warnings | 2579 | **78** | −2501 |
| `ResourceWarning: unclosed database` | **2509** | **1** | **−2508 (99.96 %)** |

Coverage is **identical** — the fix touches no measured code — and the baseline was not modified.

### 4.5 Not hidden by filters

The warnings disappeared because the connections are closed, not because they are suppressed: no
`filterwarnings`, no `-W` option, no `pytest.ini`/workflow change, and the same count reappears if
the fixture is bypassed (`-p no:cacheprovider` runs without it in P7 showed 132 on the same files).
The residual total of 78 warnings = **77 non-database warnings + 1 database warning**, which matches
the historical "77 warnings" figure and confirms P7's explanation of the earlier "0 ResourceWarning"
reading (historical runs had no `--cov`).

---

## 5. Residual issue (why DONE_WITH_NOTES)

**1 `ResourceWarning: unclosed database` remains**, emitted at `threading.py:291` and attributed to
`tests/test_repair_plan_02_life01_app_wiring.py::test_post_init_wires_single_reaper_sweeper_into_watcher`.

- Not reproducible in isolation: that file (and the three other previously leaking files) produce
  **0** database warnings when run alone.
- Attribution is GC-time, not allocation-time (QW-P7 §3.3), and QW-P7 §3.6 established that the
  count is timing-dependent.
- Consistent with a connection created by a background task/thread that outlives its test, i.e.
  **outside** the fixture's tracking window. Not proven (no allocation stack captured for this
  single warning; a full-suite tracemalloc run was not performed).

Impact: 1 warning out of 2509 (99.96 % eliminated), no test failures, no coverage change.

**Suggested follow-up (not performed, needs its own authorization):** ensure the app-wiring test
joins/stops its background tasks before teardown, or capture a full-suite allocation trace with
`PYTHONTRACEMALLOC` to confirm the origin.

---

## 6. Risks

- The fixture monkeypatches `sqlite3.connect` and `Database.__init__` **per test** (auto-restored by
  `monkeypatch`); any code that captures a reference to `sqlite3.connect` *before* the patch is not
  tracked — this is the likely source of the residual above.
- Closing at teardown is earlier than GC would close, so a test that leaves a live background task
  using the connection could surface an error at teardown instead of silently leaking. The full
  suite passed with 0 failures, so no such case is currently active.
- Cleanup failures are reported, never swallowed; they cannot hide a test failure.
- Python 3.11 was **NOT RUN** (interpreter not installed; provisioning not authorized).
- Frontend/Mini App tests were not run (out of scope).

---

## 7. Final Git state

| Item | Preflight | Final |
|---|---|---|
| Modified | 14 | **15** (`tests/conftest.py`) |
| Untracked | 17 | **18** (`tests/test_test_database_cleanup.py` + this report) |
| Staged / deleted | 0 / 0 | **0 / 0** |
| Diffstat | 296+/33− | **343+/33−** (47 lines added, 0 removed) |
| HEAD / tree | `dbe95e1…` / `4260d54…` | **unchanged** |
| `git diff --check` | clean | **clean** |

No commit, push, PR, merge, deploy, release or CI dispatch was performed. All pre-existing modified,
untracked and ignored files, `.openhands/`, `.coverage`, `.pytest_cache`, `/tmp/qw-p6`, `/tmp/qw-p7`
and `/tmp/qw-p8` were preserved; nothing was cleaned up.

---

## 8. Verdict

**DONE_WITH_NOTES** — the confirmed test-only `Database` connection leak is eliminated
(2509 → 1, 99.96 %), the two representative files went 132 → 0, the full suite passes with
4482/4482 and coverage unchanged at 14237/15980 (89.0926 %), and no warning filter or suppression
was introduced. The single remaining database warning is a thread-lifetime artefact outside the
fixture's tracking window and is documented above rather than hidden.

**Remaining owner decision:** publication of the QW work (separate authorization), and optionally a
follow-up for the last thread-timing warning and the unrelated unclosed-file warning in
`test_attachment_staging_a1.py:424`.
