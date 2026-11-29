# OHB2-QW-P3-WP02 — Thread-Affinity Guard Implementation Report (2026-11-29)

**Task ID:** `OHB2-QW-P3-WP02-THREAD-AFFINITY-REBASELINE-IMPLEMENTATION`
**Scope:** tests-only WP-2 delivery on a clean `origin/main` clone.
**Repository:** `TM-AEM/OpenHandBot`
**Verdict:** **DONE_WITH_NOTES**

---

## 1. Provenance and base state

| Item | Value |
|---|---|
| Branch | `openhands-workspace-3q9EHQwMRqJjE9dsuXFqus` |
| Base HEAD | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Base tree | `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Head HEAD (end) | unchanged — `dbe95e1a74f03cc2065f1b7394cdeb0662911905` |
| Head tree (end) | unchanged — `4260d54c229e4802cb171c3be3482016a0e8be78` |
| Start working tree | clean (no staged/unstaged/untracked/deleted) |
| Python / pytest / pytest-asyncio / pyflakes / Node | 3.13.15 / 9.0.3 / 1.3.0 / 4.0.3 / v24.22.2 |

No application code, dependency, CI workflow, `AGENTS.md`, `.agent/PROGRESS.md`, or
Mini App file was modified. Nothing was staged, committed, pushed, merged, released,
or deployed.

---

## 2. Quality workflow applied (six stages)

1. **Preflight / requirements contract** — read `AGENTS.md`, `docs/REGRESSION_GATE.md`,
   `bot/db.py`, `bot/attachments.py` (`AttachmentReaper`, `StagingStore`),
   `bot/web/download.py`, and the existing offload tests; audited the working tree.
2. **Design / impact mapping** — enumerated every production thread-offload site and
   classified each target as repo code or external primitive (see §3).
3. **Test-first** — the guard and behavioural tests were written against the current
   source; a mutation run then proved they fail when the invariant breaks (§6).
4. **Risk-based verification** — focused, affected, full suite, static, security, and
   mutation checks; the pre-existing manifest failure was investigated, not masked.
5. **Bounded simplification** — one small static analyzer and one behavioural module;
   helpers mirror the existing `tests/test_f01_reaper_fs_offload.py` pattern.
6. **Evidence-based delivery gate** — this report; no routine independent review was
   claimed (same-runtime self-check is not independent review).

---

## 3. Audit of actual offload sites (production runtime)

Scanned `bot/**/*.py` and `main.py` with the AST (docstrings/comments are not calls, so
they are naturally ignored). Six real offload sites exist:

| File | Enclosing function | Offload target | Class | DB? |
|---|---|---|---|---|
| `bot/attachments.py` | `cancellation_guard` | `self._sync_lock.acquire` | external (threading.Lock) | no |
| `bot/attachments.py` | `store_async` | `_worker` (nested) | repo | no (FS write only) |
| `bot/attachments.py` | `store_async` | `_done.wait` | external (threading.Event) | no |
| `bot/attachments.py` | `sweep_async` | `functools.partial(self._sweep_fs_tail, …)` | repo | no |
| `bot/handlers.py` | `_download_attachment_chunks` | `functools.partial(_read_local_capped, …)` | repo | no |
| `bot/web/download.py` | `iter_file_chunks` | `_read_chunk` | repo | no |

Conclusion: every offload target is filesystem-only or a stdlib threading primitive.
The DB-bearing methods (`_store_prepare`, `_store_finalize`, `_sweep_db_phase`,
`_finalize`) run on the event-loop thread, never inside an offload target. This is the
invariant the new guard locks in.

---

## 4. Changed files (new, untracked — nothing staged)

1. `tests/test_db_thread_affinity.py` — static AST guard.
   - Recognises `to_thread.run_sync`, `anyio.to_thread.run_sync`,
     `run_in_threadpool`, `asyncio.to_thread`, and bare `to_thread(...)`.
   - Resolves `functools.partial`, `self.method`, uniquely named functions, and lambdas;
     follows resolved repo calls transitively (depth ≤ 12, cycle-safe).
   - Detects DB holders by attribute/name (`self._db`, `db`, `_conn`, …) and `sqlite3`.
   - Tests: exact offload inventory (drift detection), no DB on any offload target,
     exact external allowlist, no unresolved targets, reaper FS tail resolved+DB-free,
     and negative/positive controls.
2. `tests/test_reaper_thread_affinity.py` — behavioural runtime proof.
   - `sweep_async`: all `Database` calls on the event-loop thread; `_remove_file` on a
     worker thread.
   - `sweep` (sync): DB and FS both on the calling thread (historical behaviour).
   - `_sweep_fs_tail` + `_finalize` never touch `self._db` (tripwire).
   - Real permission-error path (`chmod 0o500`): honest retry, bytes remain, DB decision
     committed on the loop thread, deferred deletion succeeds after permissions restore.
3. `docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-REPORT-20261129.md` — assessment.
4. `docs/reviews/OHB2-QW-P3-WP02-THREAD-AFFINITY-IMPLEMENTATION-REPORT-20261129.md`
   — this report.

No existing file was edited. `git diff --stat` is empty.

---

## 5. Verification (exact commands and results)

| Check | Command | Result |
|---|---|---|
| Static guard | `python -m pytest -q tests/test_db_thread_affinity.py` | **17 passed** (2.39s) |
| Behavioural | `python -m pytest -q tests/test_reaper_thread_affinity.py` | **4 passed** (0.51s) |
| Focused + related | `pytest -q tests/test_db_thread_affinity.py tests/test_reaper_thread_affinity.py tests/test_f01_reaper_fs_offload.py tests/test_def011_fs_offload.py` | **79 passed** (9.41s) |
| Full Python suite | `python -m pytest -q` | **4,445 collected → 4,444 passed, 1 failed, 77 warnings, 0 ResourceWarning** (352.79s) |
| Static | `python -m pyflakes bot/ automation/ tools/ main.py tests/` | 0 findings |
| SAST | `python -m bandit -r bot/ automation/ tools/ main.py -lll -s B613` | **0 High severity** (1 Low / 28 Medium pre-existing) |
| SCA | `python -m pip_audit -r requirements-dev.txt` | No known vulnerabilities found |
| Whitespace | `git diff --check` | clean |

**Baseline → after:**
- Baseline: 4,424 collected / 4,423 passed / 1 failed / 77 warnings / 0 ResourceWarning.
- After: 4,445 collected / 4,444 passed / 1 failed / 77 warnings / 0 ResourceWarning.
- Delta: +21 tests (17 + 4), +21 passed. Error count unchanged at 1 (same pre-existing,
  environment-dependent failure).

**Pre-existing failure (investigated, not masked):**
`tests/test_deploy_manifest.py::test_documented_manifest_is_import_sufficient` fails
because it forces `HOME` to a temp dir, which drops the user-site where dependencies are
installed in this sandbox (`ModuleNotFoundError: No module named 'telegram'`). Re-running
the same isolated `import main` with the user-site on `PYTHONPATH` returns `0`, proving
the manifest is import-sufficient. This test is expected to pass in CI and was neither
modified nor skipped.

---

## 6. Mutation evidence (guard is not vacuous)

All mutations were applied to a throwaway copy under `/tmp` (deleted afterwards); the
real working tree was never mutated.

1. Inserted `self._db.list_all_attachment_items()` into `_sweep_fs_tail` (DB work moved
   onto the worker thread):
   - `test_no_offload_target_touches_database` — FAILED
   - `test_reaper_filesystem_tail_is_resolved_and_db_free` — FAILED
   - `test_async_sweep_keeps_db_on_event_loop_and_offloads_fs` — FAILED
   - `test_filesystem_tail_and_finalize_never_touch_db` — FAILED
   - `test_permission_error_is_retryable_and_keeps_db_on_loop` — FAILED
   - Result: **5 failed, 16 passed**.
2. Added a brand-new DB-free offload site in `bot/handlers.py`:
   - `test_audit_covers_every_runtime_offload_site` — FAILED (reported the unexpected
     site `('bot/handlers.py', '_wp2_mutation_probe', 'repo', '<lambda>')`).
   - Result: **1 failed**.

Both layers (static inventory + runtime thread observation) detect regressions.

---

## 7. Limitations (honest)

- The static guard is **code-shape** analysis, not runtime enforcement. It does not
  follow: runtime aliases (`fn = self._db.method`), `getattr` dispatch, decorator
  wrappers, callables imported from other modules, `loop.run_in_executor`, or
  `ThreadPoolExecutor.submit`. Such a target is reported as *unresolved* and fails the
  guard (forcing manual review) rather than passing silently.
- DB detection keys on holder names (`_db`, `db`, `_conn`, …). A database reached via an
  unexpected attribute name would not be detected.
- The behavioural tests instrument `AttachmentReaper` only (the most safety-critical
  offload path). `StagingStore.store_async` and `iter_file_chunks` are covered by the
  static guard but not by a dedicated runtime thread test in this task.
- The permission-error test skips under root (`geteuid() == 0`), where directory bits do
  not produce `EACCES`; this sandbox runs as uid 10001, so it executed.
- Node/frontend tests were not run: no frontend file changed. CI (Python 3.11/3.13) was
  not run: no push was performed.
- No live Telegram/OpenHands/provider call, no production DB, no secrets touched.

---

## 8. Final working-tree state

| Category | State |
|---|---|
| Staged | none |
| Unstaged (tracked modifications) | none |
| Untracked | `tests/test_db_thread_affinity.py`, `tests/test_reaper_thread_affinity.py`, `docs/reviews/OHB2-QW-P3-SCOPE-AND-GAP-ASSESSMENT-REPORT-20261129.md`, `docs/reviews/OHB2-QW-P3-WP02-THREAD-AFFINITY-IMPLEMENTATION-REPORT-20261129.md` |
| Deleted | none |
| HEAD / tree | `dbe95e1a74f03cc2065f1b7394cdeb0662911905` / `4260d54c229e4802cb171c3be3482016a0e8be78` (unchanged) |

Pre-existing files were preserved; no reset/clean/switch/stash was used.

---

## 9. Verdict

**DONE_WITH_NOTES.**
The WP-2 thread-affinity guard is delivered as tests-only, the audit found six real
offload sites and all are DB-free, both guard layers were mutation-verified, and the full
suite is green except the known environment-dependent manifest failure (1 failed,
unchanged). Notes: static-analysis limitations are documented; runtime coverage of
`StagingStore.store_async`/`iter_file_chunks` is static-only; CI was not run.

Implementation completion is **not** publication permission. Stop after this task.
