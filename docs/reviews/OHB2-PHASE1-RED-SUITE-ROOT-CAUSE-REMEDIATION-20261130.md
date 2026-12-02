# OHB2-PHASE1 — Red Suite Root-Cause Remediation (2026-11-30)

**Task ID:** `OHB2-PHASE1-RED-SUITE-ROOT-CAUSE-REMEDIATION`
**Verdict:** **`DONE`** — four root-cause classes resolved locally; full suite green
**Evidence class:** `E3` (local test execution) only. Not CI (`E4`), not an independent review (`E6`), not owner acceptance (`E7`), not publication (`E8`).

---

## 1. Baseline and final Git state

| Item | Baseline | Final |
|---|---|---|
| Branch / `HEAD` / tree | `main` / `1296e15399d077aa355b0a23ad87a263c847996a` / `04f793b76f12284f75e2296429955074d1fed440` | unchanged |
| Staged / deleted | 0 / 0 | 0 / 0 |
| Modified / untracked | 20 / 19 | 23 / 20 |
| Ignored | 9 | 9 |
| `git diff --shortstat` | `1594 insertions(+), 87 deletions(-)` | `1623 insertions(+), 97 deletions(-)` (+10 = tracker block) |
| Python / pytest | 3.13.15 / 9.0.3 (`.venv`) | unchanged |

Protected artefacts verified byte-identical / untouched: `.coverage` sha256 `7fc8c08df561c7259c21acb692b1de4d9c9ebe88fdd734e1fcbf10b7f855977a` (same before and after), `.pytest_cache` mtime `1795966070` (unchanged). Every run used `-p no:cacheprovider` and `PYTHONDONTWRITEBYTECODE=1`, so neither was rewritten.

Pre-existing untracked manifest: `comm -13` at the end reported **no lost entries**. `tests/test_handlers.py` was already modified at baseline and was **not** touched by this task.

---

## 2. Root causes and remediation

### F1 — `tests/test_f01_l2_legacy_null_recovery.py::test_handler_non_legacy_points_to_skip`

| Item | Value |
|---|---|
| Class | **invalid test fixture** (production code correct) |
| Evidence | `bot/db.py::mark_update_outcome` documents that non-ack-eligible outcomes (`failed_*`, `partial_or_unknown`) are written **only** to `update_failures`, never to `processed_updates` (`bot/db.py:5155-5161`; `_ACK_ELIGIBLE` in `bot/update_outcomes.py:49-59`). `record_legacy_null_resolution` reads `processed_updates` (`bot/db.py:5400-5405`). The test seeded `uo.FAILED_PERMANENT`, so the row never reached the table the handler reads and the handler correctly answered `SKIP_UNKNOWN_UPDATE`. |
| Fix | Seed an **ack-eligible** outcome: `uo.FAILED_PERMANENT` → `uo.DURABLE_COMPLETED`. Assertion unchanged (`"/updates_skip" in reply`), production semantics untouched. |

### F2 — `tests/test_f02_f03_f05_f06_remediation.py::test_f03_*` (3 teardown errors)

| Item | Value |
|---|---|
| Class | **incomplete test double** |
| Evidence | `Database.close()` calls `self._conn.close()` (`bot/db.py:6963`). `_FlakyConn` implements `execute` only. The autouse fixture `_close_test_databases` (`tests/conftest.py:44-59`) closes every `Database` created during the test, so teardown raised `AttributeError: '_FlakyConn' object has no attribute 'close'` → `RuntimeError`. All three bodies passed. |
| Fix | `_FlakyConn.close()` delegates to `self._real.close()`. No production change; cleanup is now deterministic and the real connection is still closed exactly once. |

### F3 — six failures around `deleted_conversation_ids` (regression of test doubles against an intended source change)

| Item | Value |
|---|---|
| Class | **stale test doubles / fault-injection points** — production change is intended |
| Provenance | `deleted_conversation_ids` **does not exist at `HEAD`** (`git show HEAD:bot/db.py \| grep -c` → `0`) and exists in the working tree (`1`). The change is documented as intended work in `.agent/PROGRESS.md` (`OHB2-F02-F03-F05-F06-CONSOLIDATED-IMPLEMENTATION` → “F-03: `Database.deleted_conversation_ids()` — قراءة واحدة + ميزانية إعادة واحدة”) and in the docstrings of both filters. The tests were never updated because pytest was unavailable at the time. |
| Evidence | `bot/handlers.py:1226-1232` (`_without_deleted`) and `bot/web/services.py:634-642` now call `db.deleted_conversation_ids()` instead of per-item `is_deleted_with_retry`. Fakes that only implement the old method raise `AttributeError`; fakes patching `db.is_deleted` become inert, so the handler never records a failure. |
| Fix (tests only, interface-compatible) | `tests/test_sw03_filter_semantics.py`: `_NoCallDB`, `_Boom` now implement `deleted_conversation_ids()`; `_LateFail` counts **batch reads** (fails on the second read) and the test now asserts the first read returns the full list and the failing read propagates with **no partial list** (`calls["n"] == 2` retained). `tests/test_manual_polling_outcome_and_ack.py:289-292` and `tests/test_wp07_nav01_nav03_nav04_atomic.py:300-303` now patch `deleted_conversation_ids` (no-arg) instead of `is_deleted`. Assertions unchanged. |

### F4 — `tests/test_bot_file_browser.py::test_long_cid_*` (2 failures)

| Item | Value |
|---|---|
| Class | **production regression introduced by F-05 integration** |
| Evidence | `_conversation_actions_or_files` (`bot/handlers.py:310`) relied on `kb.conversation_actions` raising `ValueError` to fall back to `files_only_menu`. F-05 changed `conversation_actions` to **return** `long_id_fallback_menu()` (`bot/keyboards.py:225-226`) instead of raising, so the `except ValueError` path became dead and the file-browser path lost its `fbo:<token>` button (the token is short and fits 64 bytes). The handler docstring still specifies “لوحة ملفات مختصرة” for long IDs. |
| Fix (source) | Guard on `kb.conversation_callbacks_fit(conversation_id)` first and return `kb.files_only_menu(files_cb)`; keep the `try/except ValueError` for any residual over-long `files_cb`. 7 added lines, no behaviour change for fitting IDs. |

### 2.1 Remediation matrix

| Class | Root cause | Fix | Tests | Residual | Evidence |
|---|---|---|---|---|---|
| F1 | test seeded a non-ack-eligible outcome | seed `DURABLE_COMPLETED` | 1 | none | `E3` |
| F2 | fake connection lacked `close()` | delegate `close()` | 3 | none | `E3` |
| F3 | test doubles target the removed per-item API | doubles updated to `deleted_conversation_ids` | 6 | none | `E3` |
| F4 | dead `ValueError` fallback after F-05 | explicit fit check in `_conversation_actions_or_files` | 2 | none | `E3` |

---

## 3. Verification

### 3.1 Previously failing node IDs (12)

```
.venv/bin/python -m pytest -q -p no:cacheprovider -rA <the 12 node ids>
12 passed in 1.32s        exit 0
```

| # | Node ID | Before | After |
|---|---|---|---|
| 1 | `test_bot_file_browser.py::test_long_cid_browse_back_uses_short_fallback` | FAILED | **PASSED** |
| 2 | `test_bot_file_browser.py::test_long_cid_empty_root_uses_short_fallback` | FAILED | **PASSED** |
| 3 | `test_f01_l2_legacy_null_recovery.py::test_handler_non_legacy_points_to_skip` | FAILED | **PASSED** |
| 4 | `test_manual_polling_outcome_and_ack.py::test_list_conversations_db_failure_records_failure` | FAILED | **PASSED** |
| 5 | `test_sw03_filter_semantics.py::test_error_on_first_item_propagates[bot-_bot_filter]` | FAILED | **PASSED** |
| 6 | `test_sw03_filter_semantics.py::test_error_on_first_item_propagates[miniapp-_mini_filter]` | FAILED | **PASSED** |
| 7 | `test_sw03_filter_semantics.py::test_error_after_successful_lookups_no_partial_list[bot-_bot_filter]` | FAILED | **PASSED** |
| 8 | `test_sw03_filter_semantics.py::test_error_after_successful_lookups_no_partial_list[miniapp-_mini_filter]` | FAILED | **PASSED** |
| 9 | `test_wp07_nav01_nav03_nav04_atomic.py::test_nav03_exit_db_filter_failure_records_failure_not_ignored` | FAILED | **PASSED** |
| 10 | `test_f02_f03_f05_f06_remediation.py::test_f03_retry_budget_is_spent_once_not_per_conversation` | ERROR (teardown) | **PASSED** |
| 11 | `test_f02_f03_f05_f06_remediation.py::test_f03_exhausted_budget_raises_original_error` | ERROR (teardown) | **PASSED** |
| 12 | `test_f02_f03_f05_f06_remediation.py::test_f03_permanent_error_not_retried` | ERROR (teardown) | **PASSED** |

### 3.2 Targeted groups (re-collected, not forced)

| File | Collected | Result |
|---|---|---|
| `tests/test_f01_l2_legacy_null_recovery.py` | 65 | **65 passed** (5.10s) |
| `tests/test_f01_operator_recovery.py` | 64 | **64 passed** (4.12s) |
| `tests/test_f02_f03_f05_f06_remediation.py` | 37 | **37 passed** (0.83s) |
| **total** | **166** | **166 passed** |

Collection is unchanged (166 node IDs from 128 functions, 8 parametrized), so the inventory still reconciles with the earlier report.

### 3.3 Full suite

| Run | Result |
|---|---|
| Before (prior report) | `9 failed, 4634 passed, 77 warnings, 3 errors in 351.66s` |
| **After** | **`4643 passed, 77 warnings in 342.16s`** — exit **0**, 0 failed, 0 errors, 0 skipped |

The 77 warnings are the same `PTBDeprecationWarning` (`telegram/error.py:243`, `retry_after` → `timedelta`) from `tests/test_notifier.py` (36) and `tests/test_watcher.py` (28); they are pre-existing and unrelated.

### 3.4 Static check

```
.venv/bin/python -m pyflakes bot/ automation/ tools/ main.py tests/   → exit 0, 0 findings
```

Coverage/ratchet was deliberately **not** run (it would rewrite the pre-existing `.coverage`). `bandit` and `pip-audit` were not run.

---

## 4. Changed files

| Path | Tracked? | Change |
|---|---|---|
| `bot/handlers.py` | tracked, already modified pre-task | +7/−1: explicit `conversation_callbacks_fit` guard in `_conversation_actions_or_files` (F4) |
| `tests/test_sw03_filter_semantics.py` | tracked, **newly modified by this task** | +9/−6: three fakes moved to `deleted_conversation_ids` (F3) |
| `tests/test_manual_polling_outcome_and_ack.py` | tracked, **newly modified by this task** | +2/−2: patch `deleted_conversation_ids` (F3) |
| `tests/test_wp07_nav01_nav03_nav04_atomic.py` | tracked, **newly modified by this task** | +2/−2: patch `deleted_conversation_ids` (F3) |
| `tests/test_f01_l2_legacy_null_recovery.py` | untracked (pre-existing new file) | seed outcome + 2 comment lines (F1) |
| `tests/test_f02_f03_f05_f06_remediation.py` | untracked (pre-existing new file) | `_FlakyConn.close()` (F2) |
| `.agent/PROGRESS.md` | tracked, already modified | additive tracker block |
| `docs/reviews/OHB2-PHASE1-RED-SUITE-ROOT-CAUSE-REMEDIATION-20261130.md` | new | this report |

No other file was touched. `tests/test_handlers.py` shows as modified only because it was already modified at baseline.

---

## 5. Limitations

1. **Local only.** All changes are uncommitted and unpushed; no CI run exists for them, so the 3.11 leg is `UNVERIFIED`.
2. Single Python version (3.13.15) exercised.
3. Coverage/ratchet not re-measured (protected `.coverage`).
4. F3 was resolved at the **test-double** layer because the production change is documented as intended; if the F-03 batching is later rejected, these doubles must revert with it.
5. `test_error_on_first_item_propagates` and `test_error_after_successful_lookups_no_partial_list` retain their historical names, which describe the pre-F-03 per-item design; the bodies now assert the batch semantics. Renaming was avoided to keep the diff minimal.

---

## 6. Status boundaries

| Statement | Status |
|---|---|
| Local implementation + local test verification | **done** (`E3`) |
| CI on 3.11 and 3.13 | **not run** — no push authorized |
| Independent review | **not performed** — no separate reviewer |
| Owner acceptance | **not granted** |
| Publication | **none** |
