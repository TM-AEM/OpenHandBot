# OHB2-PHASE1 — Isolated pytest Environment and 128-Test Verification (2026-11-30)

**Task ID:** `OHB2-PHASE1-ISOLATED-PYTEST-ENV-AND-128-TEST-VERIFICATION`
**Verdict:** **`DONE`** — environment created, 128 test functions (166 node IDs) executed, all results recorded
**Outcome:** the targeted groups are **not green**: 1 failed / 1 erroring group’s 3 teardown errors, and the full suite shows **9 failed, 4634 passed, 3 errors**. Everything below is reported as measured.

> This report is not CI, not an independent review, not owner acceptance and not publication.
> Nothing was fixed to make a test pass.

---

## 1. Baseline and final Git state

| Item | Baseline | Final |
|---|---|---|
| Branch / `HEAD` / tree | `main` / `1296e15399d077aa355b0a23ad87a263c847996a` / `04f793b76f12284f75e2296429955074d1fed440` | unchanged |
| `HEAD@{0}` | same commit | unchanged |
| Refs / backup refs | 19 / 3 | unchanged |
| Staged / deleted | 0 / 0 | 0 / 0 |
| Modified / untracked | 20 / 18 | 20 / 19 (this report) |
| Ignored | 8 | 9 (`.venv/` added) |
| `git diff --shortstat` | `1582 insertions(+), 87 deletions(-)` | `1594 insertions(+), 87 deletions(-)` (+12: the append-only tracker block only) |

Pre-existing untracked manifest was captured before any work (`/tmp/qw_p0c_baseline_untracked.txt`, 16 entries); `comm -13` at the end reported **no lost entries**.

---

## 2. Environment

| Item | Value |
|---|---|
| Python | **3.13.15** (`main, Sep 19 2026`) — the interpreter already available in this container, host Python untouched |
| Venv path | `/workspace/project/OpenHandBot/.venv` (98 MB) |
| Ignored by Git | yes — `.gitignore:11: .venv/`; `git check-ignore -v .venv` → `.gitignore:11:.venv/` |
| Appears in `git status` | **no** |
| Install command | `.venv/bin/python -m pip install --disable-pip-version-check --no-input -r requirements-dev.txt` (exit 0) |
| Source manifests | `requirements-dev.txt` (which includes `-r requirements.txt`) — **not modified** |
| Index | the standard configured index only; no extra URLs, no Git installs, no secrets |
| `pytest-timeout` / QW-P1 | **not declared and not installed** (see §7) |

### 2.1 Direct declarations, installed at the pinned version

| Manifest | Package | Installed |
|---|---|---|
| `requirements-dev.txt` | `pytest` | 9.0.3 |
| `requirements-dev.txt` | `pytest-asyncio` | 1.3.0 |
| `requirements-dev.txt` | `pytest-cov` | 7.1.0 |
| `requirements-dev.txt` | `pyflakes` | 4.0.3 |
| `requirements-dev.txt` | `pip-audit` | 2.10.1 |
| `requirements-dev.txt` | `bandit` | 1.9.4 |
| `requirements.txt` | `python-telegram-bot[all]` | 22.8 |
| `requirements.txt` | `httpx` | 0.28.1 |
| `requirements.txt` | `python-dotenv` | 1.2.4 |
| `requirements.txt` | `starlette` | 1.3.1 |
| `requirements.txt` | `uvicorn` | 0.34.0 |
| `requirements.txt` | `anyio` | 4.16.0 |

### 2.2 Complete installed set (59 distributions)

```text
aiolimiter==1.2.1          anyio==4.16.0              APScheduler==3.11.3
bandit==1.9.4              boolean.py==5.0            CacheControl==0.15.0
cachetools==7.3.5          certifi==2026.11.20        cffi==2.1.1
charset-normalizer==3.5.3  click==8.5.1               coverage==7.18.0
cryptography==50.0.2       cyclonedx-python-lib==11.14.0  defusedxml==0.7.1
filelock==4.3.2            h11==0.16.0                h2==4.4.1
hpack==4.2.0               httpcore==1.0.9            httpx==0.28.1
hyperframe==6.1.0          idna==3.20                 iniconfig==2.3.1
license-expression==30.4.4 markdown-it-py==4.3.0      mdurl==0.1.2
msgpack==1.2.4             packageurl-python==0.17.6  packaging==26.4
pip-requirements-parser==32.0.1  pip_api==0.0.35      pip_audit==2.10.1
platformdirs==4.14.9        pluggy==1.7.0              py-serializable==2.2.0
pycparser==3.12            pyflakes==4.0.3            Pygments==2.21.0
pyparsing==3.3.3           pytest==9.0.3              pytest-asyncio==1.3.0
pytest-cov==7.1.0          python-dotenv==1.2.4       python-telegram-bot==22.8
PyYAML==6.0.4              requests==2.34.2           rich==15.0.0
socksio==1.0.0             sortedcontainers==2.4.0    starlette==1.3.1
stevedore==5.10.0          tomli==2.5.0               tomli_w==1.2.0
tornado==6.6.1             typing_extensions==4.16.0  tzlocal==5.4.5
urllib3==2.8.0             uvicorn==0.34.0
```

Every version above came from the manifests; nothing was upgraded beyond them.

---

## 3. Inventory reconciliation — 128 functions vs 166 node IDs

The "55 + 41 + 32 = 128" figure was a **function count** (AST `def test_*`). pytest collects **166 node IDs**, all unique, because 8 functions are parametrized.

| File | Test functions | Collected node IDs | Parametrized functions (expansion) |
|---|---|---|---|
| `tests/test_f01_l2_legacy_null_recovery.py` | 55 | **65** | `test_parse_legacy_args_invalid` → 10; `test_collect_outcomes_preserves_genuine_failure` → 2 |
| `tests/test_f01_operator_recovery.py` | 41 | **64** | `test_parse_skip_args_rejects` → 12; `test_failure_classes_remain_ineligible` → 6; `test_updates_skip_bad_syntax` → 5; `test_updates_skip_partial_unknown_requires_confirm_and_reason` → 4 |
| `tests/test_f02_f03_f05_f06_remediation.py` | 32 | **37** | `test_f02_enabled_rejected_with_clear_message` → 4; `test_f05_longest_shape_decides_fit` → 3 |
| **total** | **128** | **166** | 8 functions |

No duplicates: `sort -u` of all 166 lines returned 166. The counts were **not** forced to 128.

---

## 4. Targeted runs (venv interpreter, exact commands)

All runs used `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider` so that the pre-existing ignored `.pytest_cache/` and `__pycache__/` artefacts were not modified, and no coverage run touched the pre-existing `.coverage`.

| # | Command | Exit | Result |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_f01_l2_legacy_null_recovery.py` | **1** | **64 passed, 1 failed** in 5.52s |
| 2 | `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_f01_operator_recovery.py` | **0** | **64 passed** in 4.52s |
| 3 | `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_f02_f03_f05_f06_remediation.py` | **1** | **37 passed, 3 errors** in 0.88s |

Targeted totals: **165 passed, 1 failed, 3 errors** across 166 node IDs. Zero skipped.

---

## 5. Full suite (reported separately)

```
.venv/bin/python -m pytest -q -p no:cacheprovider
9 failed, 4634 passed, 77 warnings, 3 errors in 351.66s (0:05:51)      exit 1
```

The 77 warnings are `PTBDeprecationWarning` from `telegram/error.py` (python-telegram-bot 22.8, `retry_after` → `timedelta`) raised by `tests/test_notifier.py` (36) and `tests/test_watcher.py` (28).

Full suite = 4643 collected items; the targeted 166 are a subset, so the 128-test verification and the suite are not interchangeable: **9 failures are the full picture**, and 8 of them are outside the three target files.

---

## 6. Findings

### F1 — `test_handler_non_legacy_points_to_skip` fails (targeted group 1) — **test defect**

```
FAILED tests/test_f01_l2_legacy_null_recovery.py::test_handler_non_legacy_points_to_skip
tests/test_f01_l2_legacy_null_recovery.py:418: AssertionError
assert '/updates_skip' in 'مفيش تحديث مسجّل بالمعرّف 13. راجع /updates_status.'
```

The test seeds `db.mark_update_outcome(13, NOW, uo.FAILED_PERMANENT)` and expects the handler's `LEGACY_SKIP_NOT_LEGACY` branch. But `mark_update_outcome` documents (`bot/db.py:5155-5161`) that **non-ack-eligible** outcomes (`failed_*`, `partial_or_unknown`) are written **only** to `update_failures`, never to `processed_updates`. `record_legacy_null_resolution` reads `processed_updates` (`bot/db.py:5400-5405`), finds no row, and returns `SKIP_UNKNOWN_UPDATE`.

The production code behaves exactly as documented (fail-closed); the **seed uses the wrong outcome class** for the scenario it describes. A fix would require an ack-eligible outcome (e.g. `durable_completed`) — not applied here.

### F2 — 3 teardown errors in group 3 — **test defect**

```
RuntimeError: test database cleanup failed for 1 instance(s):
AttributeError: '_FlakyConn' object has no attribute 'close'
tests/conftest.py:56
```

The three `test_f03_*` tests replace `db._conn` with `_FlakyConn` (`tests/test_f02_f03_f05_f06_remediation.py:85`), a delegating fake that implements `execute` but **not** `close`. The autouse fixture `_close_test_databases` (`tests/conftest.py:44-59`) calls `Database.close()` → `self._conn.close()` (`bot/db.py:6963`) → `AttributeError`, converted into a `RuntimeError`.

All three test **bodies passed** (`37 passed`); only teardown failed.

### F3 — 6 failures caused by the uncommitted F-03 batch-read refactor — **working-tree regression, not from these tests**

Affected (all test files **unmodified** in Git):

| Test | Error |
|---|---|
| `test_sw03_filter_semantics.py::test_error_on_first_item_propagates[bot/_bot_filter]` | `AttributeError: '_Boom' object has no attribute 'deleted_conversation_ids'` at `bot/handlers.py:1232` |
| same, `[miniapp/_mini_filter]` | same at `bot/web/services.py:642` |
| `test_sw03_filter_semantics.py::test_error_after_successful_lookups_no_partial_list[bot]`, `[miniapp]` | `AttributeError: '_LateFail' object has no attribute 'deleted_conversation_ids'` |
| `test_manual_polling_outcome_and_ack.py::test_list_conversations_db_failure_records_failure` | `assert None == 'failed_permanent'` |
| `test_wp07_nav01_nav03_nav04_atomic.py::test_nav03_exit_db_filter_failure_records_failure_not_ignored` | `assert None == 'failed_permanent'` |

Root cause (verified): `deleted_conversation_ids` **does not exist at `HEAD`** (`git show HEAD:bot/db.py | grep -c` → `0`) and **does exist in the working tree** (`1`). The two call sites (`bot/handlers.py:1232`, `bot/web/services.py:642`) are new working-tree code. The old tests fault-inject by patching `db.is_deleted` or by passing duck-typed fakes that only implement the old per-item interface — those injections are now inert, so either the fake raises `AttributeError` (4) or no failure is recorded at all (2).

### F4 — 2 failures caused by the uncommitted F-05 long-id fallback — **working-tree regression**

| Test | Error |
|---|---|
| `test_bot_file_browser.py::test_long_cid_browse_back_uses_short_fallback` | `assert token in cbs` — callbacks are `['list:0', 'menu']`, the `fbo:<token>` button is gone |
| `test_bot_file_browser.py::test_long_cid_empty_root_uses_short_fallback` | same |

Both test files are unmodified. The F-05 callback-length guarding now drops an item that the existing (HEAD-era) tests require.

### F5 — net effect

**8 of the 9 suite failures come from the uncommitted F-02/F-03/F-05 working-tree work that was previously reported "DONE (local), pytest UNVERIFIED".** That claim is now falsified: the changes break existing, unmodified tests. This is the single most important result of this task.

---

## 7. QW-P1 status

`pytest-timeout` is **not declared** in any manifest and **not configured** in `pytest.ini`; it was therefore **not installed** and no timeout policy was applied. Taking QW-P1 forward needs its own repository change: add the pinned dependency to `requirements-dev.txt`, add `timeout` / `timeout_method` to `pytest.ini`, record the policy in the contract, and re-verify. That is a separate, unstarted work package.

---

## 8. Static checks actually run

| Check | Command | Result |
|---|---|---|
| pyflakes (declared in `AGENTS.md` §1) | `.venv/bin/python -m pyflakes bot/ automation/ tools/ main.py tests/` | **exit 0, 0 findings** (includes the new `tools/check_quality_gates.py`) |

`bandit` and `pip-audit` were installed but **not run** — outside this task's scope.

---

## 9. Skipped / blocked

| Item | Status |
|---|---|
| Skipped tests | **0** (no `skipped` in any run) |
| External services / live Telegram / production data | not used; the suite is offline |
| Mini App / frontend (`node --test tests/frontend/*.test.js`) | **not run** — out of scope and no Mini App change was made |
| Python 3.11 leg (CI matrix) | **UNVERIFIED** — only 3.13.15 executed locally |
| Coverage / ratchet | **not run** — a `--cov` run would overwrite the pre-existing ignored `.coverage`; not needed for this verification |

---

## 10. Limitations

1. The suite ran against the **working tree** (20 modified + 19 untracked files), not against `HEAD`; the 8 regressions in F3/F4 therefore describe the working tree, and proving they pass at `HEAD` would need a separate clean checkout (not authorized).
2. One Python version (3.13.15) was exercised; CI covers 3.11 and 3.13.
3. No coverage measurement, so the ratchet is not re-validated.
4. Two labelled diagnostic reruns were used to capture tracebacks (`--tb=line`); the first results above are unchanged and are the authoritative ones.
5. `pyflakes` is the only linter run; `bandit`/`pip-audit` were installed but not executed.

---

## 11. Changed files

| Path | Type | Note |
|---|---|---|
| `.venv/` | environment | inside the verified ignored directory; **not** part of the repo content |
| `docs/reviews/OHB2-PHASE1-ISOLATED-PYTEST-ENV-AND-128-TEST-VERIFICATION-20261130.md` | new | this report |
| `.agent/PROGRESS.md` | append-only block | tracker entry |

No tracked file changed: `git diff --shortstat` is identical to baseline, and no application, test, workflow, configuration or dependency file was edited.
