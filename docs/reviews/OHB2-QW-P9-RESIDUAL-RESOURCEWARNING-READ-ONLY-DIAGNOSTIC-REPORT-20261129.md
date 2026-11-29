# OHB2-QW-P9 — Residual ResourceWarning Diagnostic (Read-Only) Report

**Task ID:** `OHB2-QW-P9-RESIDUAL-RESOURCEWARNING-READ-ONLY-DIAGNOSTIC`
**Date:** 2026-11-29
**Type:** read-only diagnosis. One file written (this report). No code, test, fixture or config change.
**Verdict:** **ROOT_CAUSE_IDENTIFIED**

---

## 1. Preflight

| Item | Value |
|---|---|
| Repo root | `/workspace/project/OpenHandBot` |
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| HEAD / tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Upstream | none |
| Modified / untracked / staged / deleted | **15 / 19 / 0 / 0** |
| Diffstat | `15 files changed, 343 insertions(+), 33 deletions(-)` |
| `git diff --check` | exit 0 |
| Environment | `/tmp/qw-p6/venv` — Python **3.13.15**, pytest **9.0.3** (nothing installed) |

Matches the QW-P8 reported final state exactly → no drift, diagnosis is safe.

---

## 2. Method

1. Static scan (AST) of `tests/` for connection creation at **module scope** (executed at import,
   before any fixture): **none**. No `from sqlite3 import connect` alias anywhere. `bot/` has exactly
   one connection-creation site (`bot/db.py:1219`), and `bot/app.py` creates exactly one `Database`.
2. Inspected the P8 warning context: emitted at `threading.py:291`, which in Python 3.13 is inside
   `Condition.__init__` — i.e. a **generic GC point**, not an allocation site.
3. Definitive trace: full suite with `PYTHONTRACEMALLOC=25` and `-W always::ResourceWarning`
   (no source/config change; options only):

   ```
   4482 passed, 83 warnings in 660.14s   (exit 0)
   ```

   Warning arithmetic: **83 = 1 unclosed database + 5 unclosed files + 77 other warnings**.
4. Deterministic single-test reproduction of the database warning.
5. Isolated mechanism proof in `/tmp` (outside the repo).

---

## 3. Phase 2 — The single remaining database warning

### 3.1 Allocation site (tracemalloc, from the full run)

```
tests/test_repair_plan_02_life01_app_wiring.py::test_post_init_wires_single_reaper_sweeper_into_watcher
  /usr/local/lib/python3.13/threading.py:291: ResourceWarning: unclosed database in <sqlite3.Connection ...>
  Object allocated at:
    ...
    tests/test_repair_plan_01_review_findings.py, lineno 957
      db2, store2 = make_store(case2_dir)
    tests/test_repair_plan_01_resource_staging.py, lineno 58
      db = Database(db_path)
    bot/db.py, lineno 1219
      self._conn = sqlite3.connect(path, check_same_thread=False)
```

**Allocation ≠ emission.** The connection was allocated in
`test_reaper_sweep_records_errors_on_unsafe_scan_and_orphan_mark_failure`
(`tests/test_repair_plan_01_review_findings.py:928`) at line 957, and was only *collected* later,
while a different test (`test_repair_plan_02_life01_app_wiring.py`) happened to construct a
`Condition`. The reported test name is therefore an artefact of GC timing, exactly as QW-P7
established.

### 3.2 Why the QW-P8 fixture did not close it

Lines 950-957 of that test:

```python
    monkeypatch.setattr(db, "mark_attachment_item_reaped", boom_mark)
    ...
    monkeypatch.undo()                      # line 954
    case2_dir = tmp_path / "case2"
    case2_dir.mkdir()
    db2, store2 = make_store(case2_dir)     # line 957  <-- untracked connection
```

`monkeypatch` is a **function-scoped fixture**, and pytest injects the *same instance* into both the
test function and the QW-P8 `_close_test_databases` fixture. Calling `monkeypatch.undo()` inside the
test body therefore undoes **every** patch recorded on that instance — including the fixture's
`Database.__init__` and `sqlite3.connect` hooks. The `Database` created at line 957 is invisible to
the cleanup list and is never closed.

**Mechanism proof** (isolated, `/tmp/qw-p9/proof`, not in the repo):

```python
# conftest.py
@pytest.fixture(autouse=True)
def cleanup_patch(monkeypatch):
    monkeypatch.setattr(json, "dumps", lambda *a, **k: "PATCHED")
    yield

# test_undo_sharing.py
def test_undo_in_test_body_removes_fixture_patch(cleanup_patch, monkeypatch):
    assert json.dumps({}) == "PATCHED"    # fixture patch active
    monkeypatch.undo()                     # shared instance
    assert json.dumps({}) != "PATCHED"    # fixture instrumentation removed
```

Result: **1 passed** — confirming that a test-body `undo()` disables a fixture's patches.

### 3.3 Deterministic reproduction

```
PYTHONTRACEMALLOC=25 pytest -q -W always::ResourceWarning \
  tests/test_repair_plan_01_review_findings.py::test_reaper_sweep_records_errors_on_unsafe_scan_and_orphan_mark_failure
→ 1 passed; exactly 1 ResourceWarning: unclosed database
  Object allocated at … test_repair_plan_01_review_findings.py:957 → resource_staging.py:58 → bot/db.py:1219
```

Same allocation chain as the full run → **root cause proven**, not inferred from timing.

### 3.4 Why exactly one leak

There are 9 `monkeypatch.undo()` calls in `tests/`. Only the site above creates a database after the
undo and leaves it unclosed. `tests/test_stage2_custom_polling.py:386` also undoes and then creates
databases, but it explicitly calls `db.close()` and the later `Database(...)` belongs to a separate
test function whose fixture window is intact.

---

## 4. Phase 3 — The unclosed-file warnings (independent of Phase 2)

`-W always` reveals **five** instances (QW-P8 saw one because of default "once per location" display).
All share one pattern — reading a source file without a context manager:

| # | Site | Code |
|---|---|---|
| 1 | `tests/test_attachment_staging_a1.py:424` | `text = open(os.path.join(repo_root, ".gitignore"), encoding="utf-8").read()` |
| 2 | `tests/test_def011_fs_offload.py:432` | `src = open(att.__file__, encoding="utf-8").read()` |
| 3 | `tests/test_def011_fs_offload.py:441` | `src = open(dbmod.__file__, encoding="utf-8").read()` |
| 4 | `tests/test_repair_plan_02_life01_opportunistic_cleanup.py:379` | `src = open(attachments.__file__, encoding="utf-8").read()` |
| 5 | `tests/test_repair_plan_02_life02_crash_recovery.py:504` | `src = open(<bot/attachments.py>, encoding="utf-8").read()` |

**Controlled reproduction** (in `/tmp`, exact pattern from site 1):

```
open(p, encoding="utf-8").read(); gc.collect()
→ ResourceWarning: unclosed file <_io.TextIOWrapper …>
  Object allocated at … <stdin>, lineno 7
```

Cause: the `TextIOWrapper` is deallocated without an explicit `close()`; CPython warns at deallocation.
These are **static source-scanning tests** reading `.gitignore` / `bot/*.py`, not database code, and
are **not** related to the Phase 2 leak or to the QW-P8 fixture.

---

## 5. Proven vs hypothetical

| Claim | Status |
|---|---|
| The residual database warning was allocated at `test_repair_plan_01_review_findings.py:957` | **Proven** (tracemalloc stack, full run + deterministic single-test run) |
| The test-body `monkeypatch.undo()` at line 954 disables the QW-P8 cleanup fixture | **Proven** (shared-instance proof in `/tmp`; allocation immediately after the undo) |
| The emitting test name in the warning summary is a GC-timing artefact | **Proven** (allocation and emission are in different tests) |
| Five unclosed-file warnings come from `open(...).read()` without a context manager | **Proven** (exact lines + controlled reproduction) |
| Python 3.11 behaves identically | **Unverified** (interpreter not available; not installed by design) |
| Whether any *other* test would leak after a future `undo()` addition | **Not assessed** (only the current tree) |

---

## 6. Recommended follow-ups (recommendations only — not implemented)

Ordered by scope:

1. **Preserve fixture instrumentation across `undo()`** — have the conftest fixture use its own
   `pytest.MonkeyPatch()` context instead of the shared `monkeypatch` fixture, so a test-body
   `undo()` cannot disable cleanup. Smallest single change with the broadest effect.
2. **Localise the undo in the leaking test** — in
   `test_reaper_sweep_records_errors_on_unsafe_scan_and_orphan_mark_failure`, use
   `with pytest.MonkeyPatch.context() as mp:` for the patches that must be reverted, or close `db2`
   explicitly, instead of calling `monkeypatch.undo()`.
3. **Close the five file handles** — replace `open(p, encoding="utf-8").read()` with
   `Path(p).read_text(encoding="utf-8")` at the five sites listed in §4.
4. **Optional guard** — a test that asserts no `monkeypatch.undo()` call precedes a database
   creation would be brittle; prefer option 1.

None of these were applied: this task is diagnosis only.

---

## 7. Unrun / unverified

- Python 3.11: **NOT RUN** (not installed; provisioning not authorized).
- Frontend / Mini App tests: out of scope.
- No production/provider/network calls were made; the diagnostic runs used loopback-blackholed
  proxies and unset credentials, with `/tmp` databases only.

---

## 8. Commands used (key ones)

```bash
# definitive trace (options only, no source/config change)
PYTHONTRACEMALLOC=25 pytest -q -p no:cacheprovider --cov=bot --cov=main --cov-report= \
  -W always::ResourceWarning            # 4482 passed, 83 warnings, 660.14s

# deterministic single-test reproduction
PYTHONTRACEMALLOC=25 pytest -q -W always::ResourceWarning \
  "tests/test_repair_plan_01_review_findings.py::test_reaper_sweep_records_errors_on_unsafe_scan_and_orphan_mark_failure"

# isolated mechanism proof (outside the repo)
cd /tmp/qw-p9/proof && pytest -q test_undo_sharing.py    # 1 passed
```

---

## 9. Final Git state

| Item | Preflight | Final |
|---|---|---|
| Modified / untracked / staged / deleted | 15 / 19 / 0 / 0 | **15 / 20 / 0 / 0** (only this report added) |
| Diffstat | 343+/33− | **343+/33−** |
| HEAD / tree | `dbe95e1…` / `4260d54…` | **unchanged** |

No commit, push, PR, merge, deploy, release or CI dispatch. All pre-existing modified, untracked and
ignored state was preserved; `/tmp/qw-p6`, `/tmp/qw-p7`, `/tmp/qw-p8` and the new `/tmp/qw-p9`
diagnostics were left in place. No repository file was modified.

---

## 10. Verdict

**ROOT_CAUSE_IDENTIFIED** — both residuals are explained with allocation-level evidence:

- **Database warning (1):** a `Database` created at `tests/test_repair_plan_01_review_findings.py:957`
  escapes the QW-P8 cleanup because the same test calls `monkeypatch.undo()` at line 954, which
  removes the fixture's `Database.__init__`/`sqlite3.connect` hooks from the shared `monkeypatch`
  instance. The warning's reported test is a GC-timing artefact.
- **File warnings (5):** `open(...).read()` without a context manager in five source-scanning tests;
  independent of the database leak and of the cleanup fixture.
