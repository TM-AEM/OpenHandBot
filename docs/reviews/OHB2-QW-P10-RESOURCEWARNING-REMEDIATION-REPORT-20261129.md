# OHB2-QW-P10 — ResourceWarning Remediation Report (2026-11-29)

**Task ID:** `OHB2-QW-P10-RESOURCEWARNING-REMEDIATION`
**Type:** test-only remediation + validation. One new report written.
**Verdict:** **DONE**

> No publication. No production/runtime code, configuration, coverage baseline or warning filter changed.

---

## 1. Preflight (before changes)

| Item | Value |
|---|---|
| Repo root | `/workspace/project/OpenHandBot` |
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| HEAD / tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Modified / untracked / staged / deleted | **15 / 20 / 0 / 0** |
| Diffstat | `15 files changed, 343 insertions(+), 33 deletions(-)` |
| `git diff --check` | exit 0 |
| Environment | `/tmp/qw-p6/venv` — Python **3.13.15**, pytest **9.0.3** (nothing installed) |

Matches the QW-P9 reported final state exactly → proceeded.

---

## 2. Changes

| Path | Lines (vs HEAD) | Purpose |
|---|---|---|
| `tests/conftest.py` | +53 / −0 | cleanup fixture now owns a dedicated `pytest.MonkeyPatch()` |
| `tests/test_test_database_cleanup.py` | +11 / −0 (new test) | regression: `monkeypatch.undo()` must not disarm tracking |
| `tests/test_attachment_staging_a1.py` | +2 / −1 | `Path(...).read_text(...)` for `.gitignore` |
| `tests/test_def011_fs_offload.py` | +3 / −2 | `Path(...).read_text(...)` ×2 + import |
| `tests/test_repair_plan_02_life01_opportunistic_cleanup.py` | +2 / −1 | `Path(...).read_text(...)` + import |
| `tests/test_repair_plan_02_life02_crash_recovery.py` | +4 / −2 | `Path(...).read_text(...)` (wrapped) + import |

`bot/`, `main.py`, schemas, `pytest.ini`, workflows, coverage config and baselines are **untouched**.

### 2.1 Fixture isolation

```python
patcher = pytest.MonkeyPatch()          # own instance, not the shared fixture
patcher.setattr(Database, "__init__", tracked_init)
patcher.setattr(sqlite3, "connect", tracked_connect)
yield created
...
finally:
    patcher.undo()
```

Preserved: function scope, `Database` + raw `sqlite3.connect` tracking, constructor-failure
handling (track before delegating), idempotent close, per-handle error collection and a single
`RuntimeError` on cleanup failure. Only handles created during the current test are closed.

### 2.2 File handles

All five QW-P9 sites now read through a context manager with the same path expression and
`encoding="utf-8"`, so content, assertions and semantics are unchanged:

| Site | New code |
|---|---|
| `test_attachment_staging_a1.py:425` | `Path(os.path.join(repo_root, ".gitignore")).read_text(encoding="utf-8")` |
| `test_def011_fs_offload.py:433` | `Path(att.__file__).read_text(encoding="utf-8")` |
| `test_def011_fs_offload.py:442` | `Path(dbmod.__file__).read_text(encoding="utf-8")` |
| `test_repair_plan_02_life01_opportunistic_cleanup.py:380` | `Path(attachments.__file__).read_text(encoding="utf-8")` |
| `test_repair_plan_02_life02_crash_recovery.py:506` | `Path(os.path.join(os.path.dirname(__file__), "..", "bot", "attachments.py")).read_text(encoding="utf-8")` |

---

## 3. Regression-first evidence

The new test was written and executed **before** the fixture refactor:

```
pytest tests/test_test_database_cleanup.py
→ 1 failed, 3 passed

FAILED tests/test_test_database_cleanup.py::test_tracking_survives_a_test_level_monkeypatch_undo
E   assert <bot.db.Database object at 0x7c2edb9eed70> in [<bot.db.Database ...>, <sqlite3.Connection ...>]
```

The database created after `monkeypatch.undo()` is absent from the tracking list — the QW-P9 defect
reproduced. After the refactor:

```
pytest tests/test_test_database_cleanup.py
→ 4 passed
```

---

## 4. Validation

### 4.1 The exact QW-P9 SQLite reproducer

```
PYTHONTRACEMALLOC=25 pytest -q -W always::ResourceWarning \
  tests/test_repair_plan_01_review_findings.py::test_reaper_sweep_records_errors_on_unsafe_scan_and_orphan_mark_failure
→ 1 passed; unclosed database warnings: 0   (was 1 in QW-P9)
```

### 4.2 The four files containing the five file-handle sites

```
pytest -q -W always::ResourceWarning test_attachment_staging_a1.py test_def011_fs_offload.py \
       test_repair_plan_02_life01_opportunistic_cleanup.py test_repair_plan_02_life02_crash_recovery.py
→ 116 passed; unclosed file: 0, unclosed database: 0
```

### 4.3 Focused, smoke, lint

| Check | Result |
|---|---|
| QW focused set + cleanup tests | **109 passed** |
| `-m smoke` | **6 passed**, 4477 deselected |
| `pyflakes` on all changed files | clean (exit 0) |

### 4.4 Full suite (coverage, `-W always::ResourceWarning`)

```
pytest -q -p no:cacheprovider --cov=bot --cov=main --cov-report=term --cov-report=json:… \
       -W always::ResourceWarning
→ 4483 passed, 0 failed, 0 skipped, 77 warnings in 375.14s   (exit 0)
```

| Metric | QW-P8 / P9 | QW-P10 |
|---|---|---|
| Tests passed | 4482 | **4483** (+1 regression test) |
| `ResourceWarning: unclosed database` | 1 | **0** |
| `ResourceWarning: unclosed file` | 5 (P9, `-W always`) | **0** |
| Total warnings | 83 (P9) / 78 (P8) | **77** |
| `covered_lines` / `num_statements` | 14237 / 15980 | **14237 / 15980** |
| Coverage | 89.0926 % | **89.0926 %** |
| `excluded_lines` | 15 | **15** |

**Warning accounting:** QW-P9 `83 = 1 SQLite + 5 file + 77 other` → QW-P10 `77 = 0 + 0 + 77`.
The 77 remaining warnings are the pre-existing non-Resource warnings (PTB/Starlette deprecations and
similar); nothing was suppressed and the count did not drop by filtering.

---

## 5. One observed flake (not caused by this change)

`tests/test_def011_fs_offload.py::test_f02_M1_anyio_fail_after_during_write` timed out
(`anyio` `TimeoutError`) in a four-file batch **run under `PYTHONTRACEMALLOC=25`**.

- Passes **3/3** alone, and the same four-file batch passes **116/116 without tracemalloc**.
- Fails with `PYTHONTRACEMALLOC=25` alone as well → the trigger is tracemalloc overhead, not the change.
- `git diff` for that file contains only the `pathlib` import and the two `read_text` lines in
  `test_T11b_*` / `test_T12_*`; the failing test's body is unmodified.

Consequence: the full-suite verification was run **without** tracemalloc (same warning visibility via
`-W always`). QW-P9's 83-warning figure was produced with tracemalloc; the comparison is made on
warning *visibility*, not on timing overhead.

---

## 6. Not run / not validated

- **Python 3.11: NOT VALIDATED** (interpreter absent; provisioning not authorized).
- Frontend / Mini App tests: out of scope.
- No network, provider, or production calls; all runs used loopback-blackholed proxies, unset
  credentials and `/tmp` databases only.

---

## 7. Risks

- The cleanup fixture still monkeypatches `Database.__init__` and `sqlite3.connect` per test (restored
  by its own patcher). Any code that captures a reference to either before the test starts remains
  untracked — no such path exists in the current tree (QW-P9 §2 static scan).
- Teardown closes connections earlier than GC would; a test leaving a live background task using a
  connection could surface an error at teardown. The full suite passes 4483/4483 with 0 failures.
- Cleanup failures are reported as `RuntimeError`, never swallowed, and cannot mask a test failure.
- `pytest.MonkeyPatch()` is public API in pytest 9.0.3 (verified by the passing suite).

---

## 8. Final Git state

| Item | Preflight | Final |
|---|---|---|
| Modified | 15 | **19** (conftest + 4 test files) |
| Untracked | 20 | **21** (this report) |
| Staged / deleted | 0 / 0 | **0 / 0** |
| Diffstat | 343+/33− | **360+/39−** |
| HEAD / tree | `dbe95e1…` / `4260d54…` | **unchanged** |
| `git diff --check` | clean | **clean** |

No commit, push, PR, merge, deploy, release or CI dispatch. All pre-existing modified, untracked and
ignored state was preserved; `/tmp/qw-p6` … `/tmp/qw-p10` were left in place.

---

## 9. Verdict

**DONE** — the QW-P9 root causes are remediated with test-only changes:

- the cleanup fixture now owns a dedicated `pytest.MonkeyPatch()`, so a test's `monkeypatch.undo()`
  can no longer disarm tracking (regression test failed before, passes after; the exact P9 reproducer
  went from 1 warning to 0);
- the five file reads now use `Path.read_text(encoding="utf-8")` (0 unclosed-file warnings);
- full suite: **4483 passed**, 77 warnings (0 database, 0 file), coverage unchanged at
  **14237/15980 (89.0926 %)**.
