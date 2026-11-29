# OHB2-QW-P7 — ResourceWarning Root-Cause (Read-Only) Report

**Task ID:** `OHB2-QW-P7-RESOURCEWARNING-ROOT-CAUSE-READ-ONLY-ANALYSIS`
**Date:** 2026-11-29
**Type:** read-only diagnosis. One file written (this report). No remediation performed.
**Verdict:** **ROOT_CAUSE_IDENTIFIED**

> Advisory only. No fix, no publication, no CI. Nothing in the repository was modified.

---

## 1. Preflight

| Item | Value |
|---|---|
| Repo root | `/workspace/project/OpenHandBot` |
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| HEAD / tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Upstream / remotes | none / `origin https://github.com/TM-AEM/OpenHandBot.git` |
| Modified / untracked / staged / deleted | **14 / 16 / 0 / 0** |
| Diffstat | `14 files changed, 296 insertions(+), 33 deletions(-)` |
| `git diff --check` | exit 0 |
| Ignored artifacts | `.coverage` (16:48), `.pytest_cache/` (15:27), `__pycache__/` trees — untouched |

**Matches the QW-P6 baseline exactly** (14 modified, 16 untracked, 0 staged/deleted, same HEAD/tree,
same diffstat). No drift. The P6 artifacts under `/tmp/qw-p6` (logs, `coverage.json`, venv) were
present and read only.

---

## 2. Method

1. Parsed the QW-P6 log `/tmp/qw-p6/full-suite2.log` (15 022 lines) — the log contains **no**
   allocation tracebacks (`grep -c "Object allocated at"` → 0), so the reported sites are
   emission points only.
2. Traced the mechanism with a controlled two-case experiment using `/tmp` databases.
3. Captured real allocation stacks with `PYTHONTRACEMALLOC=25` on a single test.
4. Reproduced the visibility regime with narrow two-file runs (no full-suite re-run).
5. Inspected connection creation, ownership and close paths in `bot/db.py`, `bot/app.py` and the
   test helpers.

All runs used the existing `/tmp/qw-p6/venv` (Python 3.13.15), `PYTHONDONTWRITEBYTECODE=1`,
`-p no:cacheprovider`, and coverage files under `/tmp/qw-p7/`. No application DB, no network, no
credentials, no full-suite re-run.

---

## 3. Evidence

### 3.1 Mechanism — confirmed by controlled experiment

```
PYTHONTRACEMALLOC=10 python - <<'PY'
warnings.simplefilter("always", ResourceWarning)
db = Database(<tmp>/a.sqlite3); db.close(); del db; gc.collect()   # A
db = Database(<tmp>/b.sqlite3);             del db; gc.collect()   # B
PY
```

| Case | Result |
|---|---|
| A — explicit `close()` | **no warning** |
| B — no `close()` | `ResourceWarning: unclosed database in <sqlite3.Connection …>` with `Object allocated at … bot/db.py, lineno 1219: self._conn = sqlite3.connect(path, check_same_thread=False)` |

CPython's `sqlite3` emits the warning when a `Connection` is deallocated without `close()`.
`Database` exposes `close()` (`bot/db.py:6535-6536`) but has **no** `__del__`, `__enter__` or
`__exit__` (`grep` → none), so any unclosed instance warns at GC time.

### 3.2 Allocation site in the real suite — captured

```
PYTHONTRACEMALLOC=25 pytest -q tests/test_4b.py::test_state_within_ttl_still_works
→ ResourceWarning: unclosed database …
  Object allocated at (most recent call last):
    tests/test_4b.py, lineno 388      ctx = make_context(1, tmp_path)
    tests/test_handlers.py, lineno 64  "db": Database(str(tmp_path / "t.sqlite3")),
    bot/db.py, lineno 1219             self._conn = sqlite3.connect(...)
```

The allocation is a **test helper** (`tests/test_handlers.py:60-66`, `make_context`), which builds
a `Database` per call and never closes it. `tests/test_4b.py` contains no `db.close()`
(`grep "close()"` → only `client.aclose()`).

### 3.3 Emission sites in the P6 log are arbitrary GC points

Of the 2509 `ResourceWarning: unclosed database` lines, the reported `file:line` is where the
interpreter happened to be executing when GC ran:

| Emission site | Count |
|---|---|
| `bot/db.py` (many distinct lines: 2155, 2027, 1951, 2100, 2022, 2165, 2007, 2196, 2118, 3830, 2094, 1962, 1898, 2114, 2107, 8919, …) | 943 |
| `inspect.py` | 142 |
| `threading.py` | 102 |
| `asyncio/events.py` | 87 |
| `re/__init__.py` | 78 |
| `socket.py` | 76 |
| `weakref.py` | 74 |
| `asyncio/base_events.py` | 63 |

Because the locations are scattered across unrelated modules, they are **not** distinct defects —
they are the points where the collector happened to run. Counting lines would overstate the
problem; the real unit is the unclosed instance.

### 3.4 Distribution

- 2509 warnings across **126 distinct test files** and **287 distinct test nodes**.
- Highest emitters: `test_handlers.py` (90), `test_f1_tombstone_enforcement.py` (88),
  `test_remote_deletion.py` (75), `test_wp03_handler_outcome_and_send_guards.py` (62),
  `test_db.py` (62), `test_conversation_deletion.py` (52).
- Test-side construction vs close (static, across `tests/`): **797** `Database(` occurrences in
  **114 files**, **424** `db.close()` calls, and only **52 of 205** test files call `db.close()`.
- Runtime instances exceed static sites because helpers are called inside parametrised tests and
  loops (e.g. the two-file experiment: 97 static sites → 165 tests → 132 warnings).

### 3.5 Production lifecycle — clean

| Fact | Evidence |
|---|---|
| Exactly one production `Database` | `bot/app.py:108` `db = Database(config.db_path)`; `grep -rn "Database(" bot/` shows no other construction (the `bot/db.py:2151` hit is a comment) |
| It is closed on shutdown | `bot/app.py:411` `db.close()` inside `_post_shutdown`, after `db.checkpoint()` with a guarded warning |
| Long-lived ownership is intentional | one connection per process, `check_same_thread=False`, owned by the event-loop thread |

No production path creates per-request databases, so the leak is **not** a runtime defect.

### 3.6 Why the historical runs reported 0 — reproduced

Historical reports state, verbatim: *"77 warnings, 0 ResourceWarning"* with the command
`python -m pytest -q` (QW-P3 scope assessment §, WP-02, WP-04, WP-05 reports). That command has
**no coverage**.

Controlled matrix on the **same tree**, two files (`test_handlers.py` + `test_4b.py`, 165 tests):

| # | Invocation | ResourceWarnings displayed |
|---|---|---|
| A | `pytest -q` (no `--cov`) | **0** |
| B | `pytest -q --cov=bot --cov=main` | **132** |
| C | `pytest -q -W always::ResourceWarning` (no `--cov`) | **132** |
| D | `--cov` + `-W ignore::ResourceWarning` | 8 |
| E | `--cov` + `-W default::ResourceWarning` | 132 |

The identical 0 → 132 flip on unchanged code shows the warnings are **emitted in both regimes**
but only **displayed** in the coverage/`-W always` regime. P6's run used `--cov`; the historical
runs did not. **The historical 0 is therefore consistent with the absence of `--cov`, not with a
different tree.** This is a reproduced measurement effect, not an invented cause.

What cannot be concluded: the exact internal mechanism inside pytest/pytest-cov that widens the
capture window (not determined), and whether Python 3.11 behaves identically (not installed,
3.11 NOT VALIDATED).

---

## 4. Classification

| Origin | Class | Evidence |
|---|---|---|
| `make_context` / `make_db` / `_db` helpers and direct `Database(...)` in tests, never closed | **Test-only leak — CONFIRMED** | allocation traceback (§3.2); 797 sites vs 424 closes; 52/205 files close |
| `bot/app.py:108` single long-lived `Database`, closed at `bot/app.py:411` | **Intentional lifecycle — no defect** | §3.5 |
| CPython `sqlite3` emitting the warning | **Third-party, expected behaviour** | §3.1 |
| Production code creating unclosed connections | **Not present** | `grep -rn "Database(" bot/` → one site, closed |
| Exact count 2509 as a defect number | **Inconclusive as a metric** | count depends on when GC runs relative to pytest's capture window (§3.6) |

**No confirmed production defect.** The warnings are a test-hygiene signal surfaced by coverage
instrumentation.

---

## 5. Bounded remediation recommendation (NOT authorized here)

Ordered smallest first; none performed.

1. **Test-only, ~10 lines, lowest risk** — add an autouse fixture in `tests/conftest.py` that wraps
   `Database.__init__` for the duration of each test and closes every instance created during that
   test:

   ```python
   @pytest.fixture(autouse=True)
   def _close_databases(monkeypatch):
       created = []
       original = Database.__init__
       def tracked(self, path):
           original(self, path)
           created.append(self)
       monkeypatch.setattr(Database, "__init__", tracked)
       yield
       for db in created:
           db.close()
   ```

   Safe on this tree: there are **no** session/module/package-scoped fixtures
   (`grep scope=` → none) and **no** module-level `Database` instances, so nothing relies on a DB
   surviving across tests.
2. **Production contract (higher risk, needs review)** — add `__del__` and/or
   `__enter__`/`__exit__` to `Database` (`bot/db.py:1217`) so ownership is explicit and idempotent.
   Changes production semantics; must be reviewed for double-close and shutdown ordering.
3. **Do not** suppress the warnings (`-W ignore::ResourceWarning`, `filterwarnings`) or change the
   coverage baseline — that would hide a real test-hygiene signal.

Verification for whichever option is chosen: a coverage-enabled run of the same two-file subset
should drop from 132 to ~0, and the full suite should stay at 4479 passed / 14237 of 15980.

---

## 6. Limitations

- The exact 2509 figure is not reproducible deterministically; it depends on GC timing within the
  capture window (demonstrated by 0 vs 132 on identical code under different regimes).
- No allocation stacks existed in the P6 log; only one representative allocation site was captured
  with `PYTHONTRACEMALLOC`. Other helpers (`make_db`, `_db`) are shown by inspection, not by
  individual tracebacks.
- Python 3.11 behaviour unverified (interpreter absent; **NOT VALIDATED**).
- The internal pytest/pytest-cov mechanism behind the display difference was not determined.
- No full-suite re-run was performed (explicitly excluded by the task).

---

## 7. Verdict

**ROOT_CAUSE_IDENTIFIED**

The 2509 `ResourceWarning: unclosed database` messages are emitted by CPython's `sqlite3` when
`Database` instances created by **test helpers** are garbage-collected without `close()`
(`tests/test_handlers.py:64` → `bot/db.py:1219`, captured with an allocation traceback). Production
code is clean: a single long-lived `Database` is created at `bot/app.py:108` and closed at
`bot/app.py:411`. The historical "0 ResourceWarning" is explained and reproduced: the historical
commands had no `--cov`, and on this unchanged tree the same files show **0** without coverage and
**132** with it. No fix was applied and none is authorized by this task.

---

## 8. Final Git state and report creation

| Item | Preflight | Final |
|---|---|---|
| Modified / untracked / staged / deleted | 14 / 16 / 0 / 0 | **14 / 17 / 0 / 0** (only this report added) |
| Diffstat | 296+/33− | **296+/33−** |
| HEAD / tree | `dbe95e1…` / `4260d54…` | **unchanged** |
| `.coverage` / `.pytest_cache` mtime | 16:48 / 15:27 | **unchanged** |

`docs/reviews/OHB2-QW-P7-RESOURCEWARNING-ROOT-CAUSE-READ-ONLY-REPORT-20261129.md` did not exist at
preflight and was created without overwriting. It is the only file added. `/tmp/qw-p6` and
`/tmp/qw-p7` outputs were left in place; nothing was cleaned up.
