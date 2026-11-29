# OHB2-QW-P2-WP03 — Smoke Marker Implementation Report (2026-11-29)

**Task ID:** `OHB2-QW-P2-WP03-SMOKE-MARKER-IMPLEMENTATION`
**Type:** test classification only (pytest marker registry + decorators + one guard test).
**Verdict:** **DONE**

---

## 1. Requirement contract (acceptance criteria)

1. Exactly one documented marker named `smoke` registered in the existing pytest config,
   with a scope description that forbids live/production operations.
2. `@pytest.mark.smoke` applied **only** to existing tests proven deterministic, local/offline
   and side-effect-safe — never on name similarity.
3. No new smoke tests (classification preferred); no CI/workflow/trigger changes; no
   coverage-baseline/ratchet changes; no dependency, Mini App or production-code changes.
4. `pytest -m smoke --collect-only` selects exactly the intended tests without executing them.
5. The selected tests run green, and are proven offline; full suite, pyflakes, Bandit,
   pip-audit and `git diff --check` stay clean.
6. All WP-1/WP-2/WP-4/WP-5 artifacts preserved byte-for-byte.
7. No Git publication of any kind.

All criteria met (evidence in §5–§8).

---

## 2. Baseline Git state (preflight, before any edit)

| Item | Value |
|---|---|
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| HEAD | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Tree | `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Staged | none |
| Unstaged tracked | `.github/workflows/ci.yml`, `.github/workflows/verify.yml`, `.gitignore`, `README.md`, `docs/OPERATIONS_RUNBOOK.md`, `docs/REGRESSION_GATE.md`, `requirements-dev.txt`, `tests/test_verify_workflow_security.py` |
| Untracked | `docs/quality/`, 5 QW-P3 reports, `tests/test_coverage_ratchet.py`, `tests/test_db_thread_affinity.py`, `tests/test_reaper_thread_affinity.py` |
| Deleted | none |

Same workspace; no reclone, branch switch, reset, clean, stash or broad staging.

**Preflight test baseline:** 4476 passed (WP-1 final), 77 warnings.

---

## 3. Preflight findings

- `pytest.ini` had only `asyncio_mode`, `testpaths`, `pythonpath` — **no `markers` section**.
- No `pyproject.toml` / `setup.cfg` / `tox.ini`.
- Repository-wide markers in use: only `parametrize` (165) and `skipif` (2). No custom markers.
- **No test file or test function contains “smoke”** (`find`/`grep` returned nothing).
  Therefore nothing could be marked by name; every candidate was evaluated on behaviour.
- **No in-repo QW-P2 WP-3 specification exists.** The `D6` references inside this tree belong
  to a different item (DEF-011 repeated raw cancellation, `docs/audits/…`). The WP-3 scope and
  the D6-deferral supersession come from the task brief, not from a repository file. Recorded
  as a limitation rather than invented as a source.

---

## 4. Candidate analysis (impact mapping)

### 4.1 Selected (6 existing tests, 5 files)

| Test | Why it is a safe smoke check | Side-effect evidence |
|---|---|---|
| `tests/test_config.py::test_loads_required_values` | Core config parsing / defaults / owner-id policy | Pure function on a dict; no I/O |
| `tests/test_bootstrap.py::test_check_python_accepts_supported` | Runtime version gate | Pure function calls only |
| `tests/test_bootstrap.py::test_prepare_runtime_first_run_creates_dirs` | First-run bootstrap readiness | `tmp_path` only; module docstring states no network/service; asserts DB is **not** opened |
| `tests/test_db_maintenance.py::test_quick_and_full_check_pass_on_fresh_db` | SQLite opens and passes `quick_check`/`integrity_check` | `tmp_path` sqlite file; closed in-test |
| `tests/test_app.py::test_build_application_wires_lifecycle_and_state` | Application builds and wires `config`/`client`/`db` | `build_application` uses `updater(None)` (no polling); module has an **autouse fixture** monkeypatching `set_my_commands`/`set_chat_menu_button`; DB in `tmp_path` |
| `tests/test_outbox.py::test_oldest_pending_id` | Outbox ordering state machine on a real SQLite DB | `tmp_path` DB; no worker tick, no sleeps, no client |

Coverage of the smoke path: config → bootstrap → DB integrity → app wiring → outbox state.

### 4.2 Considered and rejected

| Candidate | Reason for rejection |
|---|---|
| `tests/test_miniapp_integration.py` | Mini App scope is excluded by the task; binds real sockets (`socket.socket()` at lines 23/71/81/232) |
| `tests/_real_http.py` | Test helper that binds a **real TCP socket** on 127.0.0.1 — transport-level integration, not smoke |
| `tests/test_autopush_security.py` | Autopush/network-surface security tests (monkeypatched `urlopen` at 113/320); outside smoke scope and Autopush must stay inactive |
| `tests/test_review_canary_linkage.py` | GitHub-PR linkage surface, not core wiring |
| `tests/test_deploy_manifest.py` | Spawns a subprocess that imports the app; environment-sensitive (documented earlier as HOME/PYTHONPATH-dependent) ⇒ poor smoke determinism |
| `tests/test_app.py::test_post_init_*`, `tests/test_outbox.py::test_single_tick_*` | Worker lifecycle/timers/monkeypatching — correct, but too much machinery for a smoke signal |
| `tests/test_bootstrap.py::test_prepare_runtime_db_parent_not_writable` | Permission-dependent (can be bypassed as root) ⇒ non-deterministic across environments |

No test was marked because of its name; nothing named “smoke” existed.

---

## 5. Changes (exact)

`git diff --stat`: **6 files changed, 10 insertions(+), 0 deletions**.

### 5.1 `pytest.ini` (+2)
```diff
+markers =
+    smoke: fast, deterministic, local/offline sanity checks of core wiring; never live, network, provider, or production operations
```

### 5.2 Decorators (+1 each)
```diff
 tests/test_app.py:            +@pytest.mark.smoke  (before test_build_application_wires_lifecycle_and_state)
 tests/test_bootstrap.py:      +@pytest.mark.smoke  (test_check_python_accepts_supported)
                               +@pytest.mark.smoke  (test_prepare_runtime_first_run_creates_dirs)
 tests/test_config.py:         +@pytest.mark.smoke  (test_loads_required_values)
 tests/test_db_maintenance.py: +@pytest.mark.smoke  (test_quick_and_full_check_pass_on_fresh_db)
                               +import pytest        (file had no pytest import)
 tests/test_outbox.py:         +@pytest.mark.smoke  (test_oldest_pending_id)
```

### 5.3 `tests/test_smoke_marker.py` — new guard (3 tests, not smoke-marked)
- asserts the `smoke` marker is registered and its description still contains
  `local`, `offline`, `never`, `production`;
- asserts `pytest -m smoke --collect-only -q` yields **exactly** the six expected node IDs;
- asserts the marker is absent from `test_miniapp_integration.py`, `test_autopush_security.py`,
  `test_review_canary_linkage.py`, `_real_http.py`.

This locks the classification against silent drift. It is a meta-test, not a smoke test.

No production code, dependency, Mini App file/test, workflow, trigger, or coverage file was touched.

---

## 6. Verification

### 6.1 Marker recognition and selection (no execution)

```
$ python -m pytest -m smoke --collect-only -q -p no:cacheprovider
tests/test_app.py::test_build_application_wires_lifecycle_and_state
tests/test_bootstrap.py::test_check_python_accepts_supported
tests/test_bootstrap.py::test_prepare_runtime_first_run_creates_dirs
tests/test_config.py::test_loads_required_values
tests/test_db_maintenance.py::test_quick_and_full_check_pass_on_fresh_db
tests/test_outbox.py::test_oldest_pending_id
6/4479 tests collected (4473 deselected) in 1.37s
```

Strict registration check (`-W error::pytest.PytestUnknownMarkWarning`) → no error,
`6/4479 tests collected`. The marker is registered, not merely tolerated.

### 6.2 Smoke execution (Python 3.13.15)

```
$ python -m pytest -m smoke -q -p no:cacheprovider
6 passed, 4473 deselected, 4 warnings in 1.61s
```

### 6.3 Offline proof — sockets hard-blocked

Same six tests, with `socket.socket.connect`, `connect_ex` and `socket.create_connection`
replaced by raisers before `pytest.main`:

```
6 passed, 4473 deselected, 4 warnings in 1.54s
```

No test attempted a network connection.

### 6.4 Cross-version check (Python 3.11.18)

```
$ python -m pytest -m smoke -q -p no:cacheprovider
6 passed, 4473 deselected, 4 warnings in 1.68s
```

### 6.5 Guard tests

```
$ python -m pytest -q tests/test_smoke_marker.py
3 passed in 2.23s
```
Test-first evidence: before implementation the guard reported `2 failed, 1 passed`
(marker missing + wrong selection), and passes after.

### 6.6 Directly affected files

```
$ python -m pytest -q tests/test_app.py tests/test_bootstrap.py tests/test_config.py \
    tests/test_db_maintenance.py tests/test_outbox.py tests/test_smoke_marker.py
81 passed in 7.08s
```

### 6.7 Full suite

```
$ python -m pytest -q
4479 passed, 77 warnings in 341.53s (0:05:41)
EXIT=0
```

4476 (WP-1 final) + 3 guard tests = 4479. No test removed or skipped. Warnings unchanged (77).

### 6.8 Static / security

| Check | Result |
|---|---|
| `python -m pyflakes bot/ automation/ tools/ main.py tests/` | exit 0 |
| `bandit -r bot/ automation/ tools/ main.py -lll -s B613` | High: **0** (Low 7, Medium 28 — identical to pre-WP-3) |
| `pip_audit -r requirements-dev.txt` | No known vulnerabilities found |
| `git diff --check` | clean |

---

## 7. Side-effect boundaries

- **No network/provider/production calls:** proven by the socket-blocked run (§6.3); no
  Telegram/OpenHands credentials were used; the only Telegram-touching smoke test has an
  autouse fixture that replaces the two network methods.
- **No live smoke workflows** were executed.
- **No workflow/trigger/coverage changes:** hashes of every WP-1-owned file are identical to
  the WP-1 final state:

```
13b33d21…df259c28  .github/workflows/ci.yml
837568db…9883b03  .github/workflows/verify.yml
649739f0…dad8413b  requirements-dev.txt
b669a783…5544916c4  .gitignore
615072b4…6fc9f2b9d6  docs/quality/COVERAGE-BASELINE.md
c0764805…4c74b2e2fb6  tests/test_coverage_ratchet.py
a84f66d8…610544ad7c97  docs/REGRESSION_GATE.md
```

- **No dependency change:** `requirements.txt` and `requirements-dev.txt` untouched.
- **No Mini App files/tests** and **no production code** touched.

---

## 8. Preserved prior artifacts

| File | SHA-256 |
|---|---|
| `README.md` | `d5d5b5d772de20f9b502539b36de502cf7b2cb38cf68c12f7f8502bdd593ce37` |
| `docs/OPERATIONS_RUNBOOK.md` | `8676a2adc74c01ac6a6f9b4b3d1e76d24a763c729bd79d86e6201bdb2ceb42dd` |
| `tests/test_verify_workflow_security.py` | `e4807a07e7e3e4b3a262a5a9494a6f14886740d3b547649863d6730afee5d567` |
| `tests/test_db_thread_affinity.py` | `4c38bbc4bd63a1a58b8624fc4ee0948b0fde161bec2b846eb5fe75a8164efb1d` |
| `tests/test_reaper_thread_affinity.py` | `85a6167fc4a487d0d920097a1a2237c6782015ba752667010e749c9358ec4c8b` |
| `docs/reviews/OHB2-QW-P3-WP01-…-REPORT-20261129.md` | `6607afd0ba1ee17f1cfbb7e7beebd65b9af7207c916e7143789500cea0734a00` |

WP-3 file hashes:

```
36f90d99…3e3f04d3  pytest.ini
377cf61b…db87232b  tests/test_app.py
3873c406…cf48f67b  tests/test_bootstrap.py
aa31f63d…4f30a90f  tests/test_config.py
36ebc986…c24106ec  tests/test_db_maintenance.py
1a05223d…002e0f54  tests/test_outbox.py
9f63fdcd…fab25b2  tests/test_smoke_marker.py
```

---

## 9. Limitations

- No in-repo QW-P2 WP-3 spec or D6 record exists for this item; the requirement is taken from
  the task brief (recorded, not fabricated).
- The smoke marker is a **classification**, not a runtime guarantee: it does not exercise
  polling, Telegram delivery, or provider calls (by design).
- `test_build_application_wires_lifecycle_and_state` leaves its `Database` open, as before this
  task; behaviour was not changed.
- Marker membership is intentionally locked by `tests/test_smoke_marker.py`; adding a future
  smoke test requires updating that expected set (deliberate friction).
- GitHub Actions was not run (no push). 3.11 was verified for the smoke subset only; the full
  suite ran on 3.13.15.
- Warnings remain 77 (unchanged); none were suppressed.

---

## 10. Final Git state

| Category | State |
|---|---|
| Staged | none |
| Unstaged tracked | the 8 pre-existing WP-1/WP-4/WP-5 files **plus** `pytest.ini`, `tests/test_app.py`, `tests/test_bootstrap.py`, `tests/test_config.py`, `tests/test_db_maintenance.py`, `tests/test_outbox.py` |
| Untracked | `docs/quality/`, 5 prior reports, this report, `tests/test_coverage_ratchet.py`, `tests/test_db_thread_affinity.py`, `tests/test_reaper_thread_affinity.py`, `tests/test_smoke_marker.py` |
| Deleted | none |
| HEAD / Tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` (unchanged) |

No staging, commit, push, PR, merge, deploy, release, Autopush, branch switch, reclone, reset,
clean, stash, or broad delete. WP-3 stops here.

---

## 11. Verdict

**DONE.** One documented `smoke` marker is registered with a scope that forbids live/network/
provider/production use; six existing, behaviour-verified tests carry it; the marker selects
exactly those six without executing them; the set runs green and passes with sockets blocked;
the full suite is green (4479 passed); static/security checks are unchanged; and no workflow,
coverage, dependency, Mini App or production-code change was introduced. Local completion is
not publication permission.
