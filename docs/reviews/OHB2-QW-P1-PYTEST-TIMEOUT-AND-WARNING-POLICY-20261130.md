# OHB2-QW-P1 — pytest Timeout and Warning Policy (2026-11-30)

**Task ID:** `OHB2-QW-P1-PYTEST-TIMEOUT-AND-WARNING-POLICY`
**Verdict:** **`DONE`** (local implementation + local verification)
**Evidence classes:** `E1` (quality-gate checker, pyflakes), `E2` (isolated policy probes), `E3` (focused pytest), `E4` (full pytest)
**Not claimed:** CI (`E5`), independent review (`E6`), owner acceptance (`E7`), publication (`E8`).

---

## 1. Baseline

| Item | Value |
|---|---|
| Repo / branch | `/workspace/project/OpenHandBot` / `main` |
| `HEAD` / tree | `1296e15399d077aa355b0a23ad87a263c847996a` / `04f793b76f12284f75e2296429955074d1fed440` |
| Python / pytest | 3.13.15 / 9.0.3 (`.venv`) |
| Staged / modified / untracked / deleted / ignored | 0 / 23 / 20 / 0 / 9 |
| `git diff --shortstat` | `1623 insertions(+), 97 deletions(-)` |
| `pytest.ini` before | `asyncio_mode`, `testpaths`, `pythonpath`, `markers` only — **no** `timeout`, **no** `filterwarnings` |
| `pytest-timeout` before | **not installed** (`pip show` → not found); not declared in any manifest |

Pre-task state preserved: `.coverage` sha256 `7fc8c08df561c7259c21acb692b1de4d9c9ebe88fdd734e1fcbf10b7f855977a` (identical before and after), `.pytest_cache` mtime `1795966070` (unchanged), `.venv/`, `.openhands/`, and all pre-existing modified/untracked items untouched.

---

## 2. Evidence used to choose the policy

Per-test durations were measured with `--durations=25` on the full suite (pre-change, 4643 tests):

| Rank | Test | Duration |
|---|---|---|
| 1 | `test_duplicate_update_dispatch.py::test_existing_conversation_repository_and_sandbox_preserved` | 3.13s |
| 2 | `test_existing_conversation_repository_context.py::test_repository_and_sandbox_context_preserved_on_resume` | 3.11s |
| 3 | `test_smoke_marker.py::test_smoke_selection_matches_expected_set` | 3.07s |
| 4 | `test_duplicate_update_dispatch.py::test_guard_db_error_fails_closed_stops_handlers_and_logs` | 1.88s |
| 5–25 | everything else | ≤ 1.13s |

Full-suite wall time: 342.16s, 365.58s, 353.85s (three pre-change runs). Warning inventory: 77 warnings in exactly three categories, all third-party:

| Category | Count | Origin |
|---|---|---|
| `PTBDeprecationWarning` (`retry_after` → `timedelta`) | 75 | `telegram/error.py:243` |
| `StarletteDeprecationWarning` (`httpx` vs `testclient`) | 1 | `starlette/testclient.py:47`, raised at `tests/test_a2_conversation_authz.py:24` |
| `DeprecationWarning` (`anyio.abc.BlockingPortal` alias) | 1 | `starlette/testclient.py:53` |

---

## 3. Policy chosen

| Setting | Value | Rationale |
|---|---|---|
| `timeout` | **60** | 19× the slowest measured test (3.13s) and ~1/6 of the whole suite; a hang is caught without penalising a legitimately slow test |
| `timeout_method` | **thread** | no `SIGALRM` dependency; works with async tests and on Termux/Android as well as Linux CI |
| Scope | setup + call + teardown (plugin default) | a fixture hang is a hang |
| Per-test overrides | **none** | no test comes near the limit (worst case is 5% of it); the marker `@pytest.mark.timeout(N)` is documented as the only allowed exception mechanism |
| `filterwarnings` | `error` + three message-scoped `ignore:` entries | any new warning fails the suite; the three exceptions are third-party deprecations, each pinned by exact message prefix and category |

`filterwarnings` as configured:

```
error
ignore:Using `httpx` with `starlette.testclient` is deprecated:starlette.exceptions.StarletteDeprecationWarning
ignore:The anyio.abc.BlockingPortal alias is deprecated:DeprecationWarning
ignore:Deprecated since version v22.2:DeprecationWarning
```

The category of the first entry is written as a full path because `StarletteDeprecationWarning` inherits from **`UserWarning`**, not `DeprecationWarning` (verified: `__mro__` → `StarletteDeprecationWarning, UserWarning, Warning, ...`). This was discovered by the policy itself: the first `filterwarnings = error` attempt made `tests/test_a2_conversation_authz.py` fail at collection, which is direct evidence that the policy is live. `PTBDeprecationWarning` inherits `DeprecationWarning` (`telegram/warnings.py:51`), so the base category suffices there.

---

## 4. Dependency

| Item | Value |
|---|---|
| Package | `pytest-timeout==2.4.0` (latest available on the standard index; `pip index versions` lists 2.4.0 as newest) |
| Declared in | `requirements-dev.txt`, pinned `==` per repository convention, with a comment naming QW-P1 |
| Installed into | `/workspace/project/OpenHandBot/.venv` only — `pip install --disable-pip-version-check --no-input pytest-timeout==2.4.0`, exit 0 |
| Confinement proof | `.venv/bin/python -c "import pytest_timeout"` → `.../.venv/lib/python3.13/site-packages/pytest_timeout.py`; host interpreter `python3 -c "import pytest_timeout"` → `ModuleNotFoundError` |
| Plugin loaded | `.venv/bin/python -m pytest --help` lists `--timeout=TIMEOUT` |

No other package was installed, upgraded or removed.

---

## 5. Configuration diff

### 5.1 `pytest.ini` (+17 lines, existing keys untouched)

```ini
timeout = 60
timeout_method = thread
filterwarnings =
    error
    ignore:Using `httpx` with `starlette.testclient` is deprecated:starlette.exceptions.StarletteDeprecationWarning
    ignore:The anyio.abc.BlockingPortal alias is deprecated:DeprecationWarning
    ignore:Deprecated since version v22.2:DeprecationWarning
```

`asyncio_mode`, `testpaths`, `pythonpath` and the `smoke` marker declaration are unchanged.

### 5.2 `requirements-dev.txt` (+2 lines)

```
# OHB2-QW-P1: مهلة لكل اختبار (حماية من التعليق) + سياسة تحذيرات قابلة للفرض.
pytest-timeout==2.4.0
```

### 5.3 `AGENTS.md` (1 line, section 1)

Test command now records that the 60s timeout and the `error` warning policy come from `pytest.ini`, so no extra flag is required.

### 5.4 `docs/quality/QUALITY-WORKFLOW.md`

* §11 environment table: the `pytest-timeout` row changed from “not declared / not available” to “declared in `requirements-dev.txt`, installed in `.venv`, configured in `pytest.ini`”.
* New **§11.2 Timeout and warning policy (QW-P1)**: the rules table above plus the exception process (exact message prefix, narrowest category, library named in a comment, report line) and the explicit ban on blanket `ignore::DeprecationWarning`.

---

## 6. Validation

### 6.1 Effective configuration (isolated probe, `E2`)

Probe directory `/tmp/qw_p1_probe` (outside the repository), run with `-c /workspace/project/OpenHandBot/pytest.ini`:

```
PROBE timeout = 60
PROBE timeout_method = thread
PROBE filterwarnings = ['error', 'ignore:Using `httpx` with `starlette.testclient` is deprecated:DeprecationWarning', ...]
```

### 6.2 Warning policy is narrow (`E2`)

| Probe test | Expected | Observed |
|---|---|---|
| emits `UserWarning("QW-P1 probe: unexpected new warning")` | error | **failed** (`UserWarning: QW-P1 probe: unexpected new warning`) |
| emits `DeprecationWarning("Deprecated since version v22.2: probe")` | filtered | **passed** |
| emits `DeprecationWarning("Some unrelated deprecation")` | error | **failed** (`DeprecationWarning: Some unrelated deprecation`) |

Result `2 failed, 1 passed`. The third case proves the ignores are message-scoped, not a blanket `DeprecationWarning` suppression.

### 6.3 Timeout enforcement (`E2`)

```
.venv/bin/python -m pytest -q -p no:cacheprovider -c pytest.ini -o timeout=1 test_timeout_probe.py
→ "+++++++++++++++++++ Timeout +++++++++++++++++++", exit 1
```

The probe test sleeps 5s; the 1s override aborted it and dumped the stack. No hanging process and no effect on the repository suite.

### 6.4 Focused tests (`E3`)

| Command target | Result |
|---|---|
| `tests/test_a2_conversation_authz.py` | 52 passed |
| slowest files + F-series files + `test_notifier.py` + `test_watcher.py` | 354 passed |
| `test_miniapp_integration.py` + `test_notifications_controls.py` + `test_openhands_wait_until_terminal.py` | 67 passed |

### 6.5 Full suite (`E4`)

```
.venv/bin/python -m pytest -q -p no:cacheprovider
4643 passed in 353.22s (0:05:53)     exit 0     warnings summary: 0
```

Before the policy the same suite reported **77 warnings**; now the three documented third-party warnings are filtered and **no warning is emitted**, i.e. the warning budget is zero and any new warning fails the run.

### 6.6 Static checks (`E1`)

| Check | Result |
|---|---|
| `python -m pyflakes bot/ automation/ tools/ main.py tests/` | exit 0, 0 findings |
| `python3 tools/check_quality_gates.py` | G1–G6 **PASS**, `quality gates: OK`, exit 0 (G4 now checks 5 `python -m` invocations against 13 declared distributions) |

---

## 7. Defect surfaced by the policy (fixed at its source, not suppressed)

The first full run under the new policy failed one test:

```
FAILED tests/test_openhands_wait_until_terminal.py::test_uncertain_delivery_timeout_is_not_completed
ExceptionGroup: multiple unraisable exception warnings (2 sub-exceptions)
  ResourceWarning: unclosed <socket.socket ... raddr=('149.154.166.110', 443)>
  ResourceWarning: unclosed transport <_SelectorSocketTransport ...>
pytest.PytestUnraisableExceptionWarning: ... (raised as an error by filterwarnings=error)
```

**Diagnosis (instrumented, no repository change):** a `socket`-`connect` watcher plugin loaded from `/tmp` showed the connection being opened inside `tests/test_notifications_controls.py::test_repeated_post_init_starts_single_watcher_and_notifier`, and a session-end socket census confirmed the same socket still open. Chain:

1. that test calls `app.post_init(app)` directly, which runs the real `_register_commands` → `await bot.set_my_commands(...)`, i.e. a **live call to `api.telegram.org`** (the call fails, and the failure is deliberately swallowed by `_post_init`);
2. `PTB` `Bot.shutdown()` returns early when `self._requests_initialized` is `False` (`telegram/_bot.py:878-880`), and that flag is only set by `Application.initialize()`, which this test never calls — so the pooled socket is never closed;
3. the socket is garbage-collected during a later test, producing an unraisable `ResourceWarning`.

Earlier attempts `await app.bot.shutdown()` were measured and found **ineffective** (the leak persisted in a session-end census), so that change was reverted.

**Fix applied (test-only, 8 lines):** monkeypatch `bot.app._register_commands` to an async no-op inside that test. The test asserts watcher/notifier single-start behaviour only, so no assertion is weakened, and the suite regains the offline/deterministic property that the contract already requires. No warning is ignored, no filter widened, no production code touched.

**Residual, reported not fixed:** the same socket watcher observed three further real outbound connections to `34.44.63.36:443` (the configured OpenHands base URL) raised from `tests/test_miniapp_integration.py` (`test_build_application_wires_mini_app_lifecycle`, `test_post_init_repeated_does_not_start_second_web_server`, `test_single_database_owner`). They did not leak under the current run, but they mean those three tests are not offline. Recommended follow-up: `OHB2-TEST-NETWORK-ISOLATION` (stub the OpenHands client in `post_init` for those tests).

---

## 8. Changed files

| Path | Type | Change |
|---|---|---|
| `pytest.ini` | tracked, **newly modified** | +17: `timeout`, `timeout_method`, `filterwarnings` |
| `requirements-dev.txt` | tracked, **newly modified** | +2: `pytest-timeout==2.4.0` + comment |
| `AGENTS.md` | tracked, already modified pre-task | 1 line in section 1 |
| `tests/test_notifications_controls.py` | tracked, **newly modified** | +8: offline stub for `_register_commands` (§7) |
| `docs/quality/QUALITY-WORKFLOW.md` | untracked (pre-existing new file) | §11 table row + §11.2 |
| `.agent/PROGRESS.md` | tracked, already modified | additive QW-P1 block |
| `docs/reviews/OHB2-QW-P1-PYTEST-TIMEOUT-AND-WARNING-POLICY-20261130.md` | new | this report |

Final Git state: staged 0 · modified **26** · untracked **21** · deleted 0 · ignored **9** · `HEAD` and tree unchanged · `git diff --shortstat` = `1659 insertions(+), 98 deletions(-)`. `comm -13` against the pre-task untracked manifest reported no lost entries.

---

## 9. Acceptance matrix

| Criterion | Status | Evidence |
|---|---|---|
| Dependency declared and installed | **DONE** | §4 |
| Timeout configured and enforced | **DONE** | §3, §6.1, §6.3 |
| Warning policy configured and verified narrow | **DONE** | §3, §6.2, §6.5 (77 → 0 warnings) |
| Documentation aligned (contract + AGENTS + tracker) | **DONE** | §5.3, §5.4, §10 |
| Focused tests | **DONE** | §6.4 |
| Full suite | **DONE** | §6.5 (`4643 passed`, exit 0) |
| pyflakes | **DONE** | §6.6 |
| QW-P0C quality-gate checker | **DONE** | §6.6 (G1–G6 PASS) |

---

## 10. Limitations

1. Local only: nothing committed or pushed, so the CI leg (Python 3.11 and 3.13) is **UNVERIFIED**.
2. Single interpreter (3.13.15) exercised; the `thread` timeout method was not exercised on 3.11.
3. Coverage and the ratchet were deliberately **not** run, to keep the pre-existing `.coverage` byte-identical.
4. `bandit` and `pip-audit` were not run (unchanged scope).
5. The QW-P1 policy is enforced by configuration only; the checker (`tools/check_quality_gates.py`) does not assert the `pytest.ini` values.
6. Status boundaries: implementation and local verification **done**; CI, independent review, owner acceptance and publication are **not** claimed.
