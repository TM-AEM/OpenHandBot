# OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR — Final Report

**Task ID:** `OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR`
**Date:** 2026-12-11
**Verdict:** **`PARTIAL`** — all local criteria are satisfied and verified (§9–§12), but the
explicit Notion update/read-back is **BLOCKED** (§13), and E5–E8 remain unperformed (§14).

> This report closes the work left open by `OHB2-REMOVE-MINI-APP-COMPLETELY`
> (`/workspace/MINI-APP-REMOVAL-REPORT-20261209.md`, verdict `PARTIAL`): 197 failing tests,
> eight operational/quality documents still describing the removed feature, and two dependencies that
> were no longer used.

---

## 1. Repository identity and Git state

| Field | Value |
|---|---|
| Repository | `TM-AEM/OpenHandBot` — verified via `git remote -v` → `https://github.com/TM-AEM/OpenHandBot.git` |
| Workspace | `/workspace/OpenHandBot` (the repository root; `/workspace` itself is **not** a Git repo) |
| Branch | `main` |
| HEAD | `e3315814932a32b0746939ea4373f6983d1ac464` (**unchanged**, no commit made) |
| Upstream | `origin/main` |
| Python used | `.venv/bin/python` (3.11.1) — the pinned environment (`pytest 9.0.3`, `starlette 1.3.1`, `uvicorn 0.34.0`, `python-telegram-bot 22.8`) |
| System Python | `python3` (3.11.1, **no** `telegram`, no `pytest-asyncio`/`pytest-timeout`) — **not** usable for this suite |

### 1.1 Git inventory — baseline (before this task)

| Bucket | Count |
|---|---|
| Staged | 0 |
| Deleted | 64 |
| Modified | 38 |
| Untracked | 0 |
| Ignored | 11 |

### 1.2 Git inventory — final (after this task)

| Bucket | Count |
|---|---|
| Staged | **0** (nothing staged; no `git add`) |
| Deleted | 69 (+5 test modules, §5.2) |
| Modified | 69 (+31 files edited here) |
| Untracked | 1 — this report only |
| Ignored | 14,731 (baseline 11; the delta is `node_modules/`, materialised by `npm ci` for the frontend verification in §9.3 — it is git-ignored and was never tracked) |
| `git diff --stat` | 138 files changed, 400 insertions(+), 23190 deletions(-) |

HEAD is still `e3315814932a32b0746939ea4373f6983d1ac464` on `main`; no commit, amend, rebase or
branch change was made.

Ownership of the pre-existing diff: all 64 deletions and the 38 modifications present at
baseline belong to `OHB2-REMOVE-MINI-APP-COMPLETELY` (production Mini App removal). They were
preserved, not reverted. Nothing in this task touched `.openhands/`, the top-level reports,
`banner-backup-*`, `sync-backup-*`, `reviews/`, or any file outside the repository.

### 1.3 Verification of the previous report's claims

| Claim (2026-12-09 report) | Verified? | Evidence |
|---|---|---|
| Production Mini App removed | ✅ | `bot/` has no `mini_app` symbol, no `bot/web/`, no `/app` command (`BOT_COMMANDS`, `HELP_TEXT`) |
| 4,096 passed / 197 failed / 1 skipped | ✅ **exactly reproduced** | §9.1 baseline run: `197 failed, 4096 passed, 1 skipped in 842.73s` |
| 4,377 collected | ❌ **stale** | Current collection is **4,294** before this task and **4,160** after; the 4,377 figure predates the 83 deleted Mini App tests |
| `starlette`/`uvicorn` still in `requirements.txt` | ✅ | `requirements.txt:4-5` at baseline |
| Six docs still list `MINI_APP_*` | ✅ | §7 |
| Notion not updated | ✅ (still true) | §13 |

---

## 2. Baseline reproduction (Phase 2)

Command (exactly as run):

```bash
.venv/bin/python -m pytest -q --tb=line -rf
```

Result: **197 failed, 4096 passed, 1 skipped in 842.73s (0:14:02)**, exit code 1.

> Environment note: at baseline the suite **had** to run under `.venv/bin/python`. The system
> interpreter's `starlette 0.50.0` lacks `StarletteDeprecationWarning`, so the QW-P1 warning
> filter aborted config parsing before collection. That exception was removed from `pytest.ini`
> here (§5.4), together with the `starlette` dependency (§8). The venv interpreter remains the
> one used for every run in this report, so results are directly comparable.

Every failure was reproduced individually; the classification is in §3.

---

## 3. Failure classification and resolution (all 197)

| # | Test module | Failing cases | Root cause | Class | Resolution |
|---|---|---|---|---|---|
| 1 | `tests/test_a2_conversation_authz.py` | 48 | Module builds a `TestClient` over `build_web_app`; `make_client` and the whole web layer are gone → `NameError` on every case | Obsolete Mini App-only expectation | **Module deleted.** The invariants it guarded are authz-before-fetch on conversation reads, watch scoping and prompt scoping; all still exist and are covered at the bot layer (§3.1) |
| 2 | `tests/test_audit_remediation_f01_f07.py` | 41 | F-01 used `MiniApp._read_body`; F-05 read `config.mini_app_enabled`; F-07 used `bot/web/clientip.py`; `BOT_TOKEN` was imported from the deleted helper | Obsolete Mini App-only expectation + test fixture coupled to Mini App | **F-01 and F-07 sections removed** (their subject is the deleted ASGI request path). **F-05 retargeted** to the surviving strict-boolean parser via `ATTACHMENT_DOCUMENT_INTAKE_ENABLED`. **F-02/F-03/F-06 kept** (bot completion worker, bounded file read, SQLite integrity) |
| 3 | `tests/test_a2_cost_numeric.py` | 32 | Imported `bot.web.services._as_number` / `_cost_dto`; route-level NaN/Inf tests hit deleted endpoints | Obsolete Mini App-only expectation | **Rewritten** against the surviving `bot/messages._finite_number` + `format_cost` (§3.2) |
| 4 | `tests/test_batch_c_integration.py` | 21 | 22-test web-route integration suite; `make_app` deleted | Obsolete Mini App-only expectation | **Module deleted**; invariant map in §3.1 |
| 5 | `tests/test_aud02_aud03_input_bounds.py` | 17 | HTTP request-body validation (`400` on non-int ids, wrong types, malformed JSON) for deleted routes | Obsolete Mini App-only expectation | **Module deleted**; DB-layer pagination bounds remain covered (§3.3) |
| 6 | `tests/test_aud04_pagination_bounds.py` | 13 | Route-level `page` parsing / `400` mapping; `bot.web.services._page_offset` | Obsolete Mini App-only expectation | **13 route tests removed, 4 DB-layer guards kept** (§3.3) |
| 7 | `tests/test_batch_b_integration.py` | 6 | Web routes + assertions on the deleted `bot/web/static/files.js` | Obsolete Mini App-only expectation | **Module deleted** |
| 8 | `tests/test_f02_f03_f05_f06_remediation.py` | 4 | Called `long_id_fallback_text(..., mini_app_available=…)` and `_long_id_note(..., mini_app_available=…)`, parameters removed from production | Obsolete Mini App API | Signatures fixed; the availability test replaced by a stronger bot-only guard: no fallback text may reference the removed `/app` (§3.4) |
| 9 | `tests/test_doc_code_parity.py` | 3 | Runbook still documented 12 `MINI_APP_*` variables, listed `web_sessions`, and claimed 29 tables | Documentation parity | Runbook corrected (§7) |
| 10 | `tests/test_automatic_conversation_refresh.py` | 3 | `mini_app_url=""` / `mini_app_available=False` kwargs on surviving builders | Obsolete Mini App API | Kwargs removed; fingerprint assertions unchanged |
| 11 | `tests/test_a2_gate.py` | 2 | Service-layer gate over the deleted `MiniAppService` | Obsolete Mini App-only expectation | **Module deleted**; both assertions are duplicated by `tests/test_files_service.py` and `tests/test_stage4_f1_status_cost_operational_ack.py` |
| 12 | `tests/test_export_removal.py` | 1 | `test_frontend_has_no_export_surface` read the deleted `bot/web/static/` | Obsolete Mini App-only expectation | Test removed (subject deleted); the three bot-surface export guards kept |
| 13 | `tests/test_deploy_manifest.py` | 1 | `test_static_assets_are_documented` asserted `bot/web/static/index.html` exists | Obsolete Mini App-only expectation | Test removed; the import-closure and env/entrypoint guards kept |
| 14 | `tests/test_def011_fs_offload.py` | 1 | Asserted 29 schema tables | Schema parity | Updated to 28 + explicit `web_sessions not in tables` |
| 15 | `tests/test_def011_a_option_b_limits.py` | 1 | Asserted 29 schema tables | Schema parity | Updated to 28 + explicit `web_sessions not in tables` |
| 16 | `tests/test_db_thread_affinity.py` | 1 | Offload-site inventory still expected `bot/web/download.py::iter_file_chunks` | Audit inventory | Entry removed; the "no DB work offloaded" guard untouched |
| 17 | `tests/test_chat_command_last_accessed.py` | 1 | Help-text guard still required `/app` | Obsolete Mini App expectation | `/app` removed from the expected command list |
| 18 | `tests/test_autopush_security.py` | 1 | `git config --get credential.helper` returned the **container's global** helper (`/usr/local/system/bin/git-credential-helper`) | **Genuine unrelated defect (environment)** | Scoped to `git config --local --get` — the guard is about what the module writes into the *repository* config, so the local scope is the correct one. Assertion strength unchanged |

**Total: 197 / 197 explained and resolved.** No blanket skip, xfail, mock or bypass was added.

### 3.1 Why deleting the web-route suites does not lose bot coverage

| Invariant guarded by the deleted suites | Surviving guard |
|---|---|
| Foreign-owner conversation is refused by the file service | `tests/test_files_service.py::test_list_files_denies_other_owner`, `::test_read_preview_denies_other_owner_before_any_read` (both assert `UNAUTHORIZED` and never return file content). The deleted web suite additionally asserted no upstream call; that assertion had no bot-layer equivalent, so it is **not** claimed here |
| Unknown identity / missing `created_by_user_id` fails closed | `tests/test_files_service.py::test_list_files_denies_when_identity_unknown`, `::test_list_files_denies_when_created_by_missing`, `::test_list_files_denies_when_identity_missing_is_unauthorized` |
| Missing conversation → not found; invalid id → rejected | `tests/test_files_service.py::test_list_files_not_found_for_unknown_conversation`, `::test_list_files_rejects_bad_conversation_id`, `::test_invalid_conversation_ids` |
| Foreign-owner conversation is refused before it becomes a destination | `tests/test_automatic_prompt_routing.py::test_foreign_owner_open_does_not_set_destination` |
| Watch is ownership-scoped | **ported** → `tests/test_handlers.py::test_watch_foreign_conversation_is_not_added`, `::test_watch_null_owner_conversation_fails_closed` (new, see §3.5) |
| Status/cost reject a foreign owner and a confirmed rejection is acknowledged | `tests/test_stage4_f1_status_cost_operational_ack.py` (403/404 parameters) |
| Prompt from a non-owner creates no outbox row | `tests/test_handlers.py::test_non_owner_text_does_not_create_outbox_row` |
| Outbox compare-and-set cannot resurrect a discarded row | `tests/test_outbox_concurrency_28c.py::test_set_outbox_status_if_in_cannot_resurrect_discarded` |
| Cost numbers are finite and int-preserving | `tests/test_messages.py::test_format_cost_no_currency_and_rejects_non_finite`, `::test_format_cost_huge_int_does_not_crash`, and the rewritten `tests/test_a2_cost_numeric.py` |

The deleted suites asserted **HTTP status codes and JSON error codes** produced by the removed
routes. Those codes have no producer left in the codebase, so no bot-layer test can assert
them; the underlying authorization and data rules they exercised are all still guarded above.

### 3.2 `tests/test_a2_cost_numeric.py` rewrite

The file previously tested the deleted Mini App service (`_as_number`, `_cost_dto`) and the
deleted `GET /conversations/{id}/cost` route. It now tests the **only surviving implementation**
of the same contract:

- `_finite_number` — 16 parametrized cases (None, 0, 0.0, 2.5, 7, −3, −0.5, 10³⁰, True, False,
  NaN, +Inf, −Inf, `"1.5"`, `{}`, `[]`) → same expected values as before, plus the
  "accepted values must be finite" assertion.
- `_finite_number` int-preservation (10³⁰+1 stays `int`).
- `format_cost` — 7 bad values print no number and never emit `nan`/`inf`; 0 and −1.25 are
  preserved; `None`/`{}`/non-dict produce the honest empty state.

Net: 26 passing cases, same numeric contract, no dependency on the removed layer.

### 3.3 `tests/test_aud04_pagination_bounds.py`

Kept (4, all passing): `test_db_layer_defence_in_depth_rejects_bad_offset`,
`test_overflow_boundary_arithmetic_documented`, `test_oversized_page_size_rejected_at_db_layer`,
`test_multiplication_overflow_boundary`.

Removed (13): every test that asserted `400` from the deleted HTTP layer, including the two
`bot.web.services._page_offset` unit tests (the helper no longer exists).

`test_aud02_aud03_input_bounds.py` was removed for the same reason: all 17 cases asserted
`400`/`422` responses from request parsers that no longer exist. Residual risk recorded in §11:
the DB layer bounds `limit`/`offset`/`page`/`page_size` (lines 6660, 6663, 7994 of `bot/db.py`)
but does **not** bound row ids; with no HTTP surface, no untrusted path can supply one.

### 3.4 `/app` expectations

`tests/test_chat_command_last_accessed.py` no longer requires `/app` in `HELP_TEXT`, and
`tests/test_f02_f03_f05_f06_remediation.py` now asserts the opposite where it matters: no
fallback text may reference `/app`, and the `/chat` command it does reference must exist in
`BOT_COMMANDS`.

### 3.5 New bot-level tests (ported invariants)

Added to `tests/test_handlers.py`:

- `test_watch_foreign_conversation_is_not_added` — a conversation owned by another user is not
  added to the watch list and the user gets a visible refusal.
- `test_watch_null_owner_conversation_fails_closed` — a missing `created_by_user_id` fails
  closed (no watch row).

Both replace the deleted `test_watch_other_owner_forbidden` /
`test_watch_null_owner_fails_closed` from the web suite, at the layer where the rule now lives.

> **Rejected during the work (recorded for honesty):** a ported test asserting that a prompt
> sent to a foreign-owned conversation creates no outbox row **failed**, because `handle_text`
> deliberately does not re-authorize: the destination was already authorized when the
> conversation was opened (`tests/test_automatic_prompt_routing.py`). The test asserted an
> invariant the bot never had, so it was removed instead of weakening production behaviour.

---

## 4. Test-fixture cleanup (residual Mini App coupling)

Removed dead `mini_app_cookie_secure=` / `mini_app_allowed_origins=` keyword arguments from
`Config(...)` constructions and `self.mini_app_enabled` / `self.mini_app_url` attributes from
duck-typed fake configs in 13 test modules. These were inert (never executed or never read) but
were the exact "fixture still coupled to Mini App" class, and five dead `make_config`/`_cfg`/
`_mini_config` helpers were left **broken** (undefined `BOT_TOKEN`) by the previous task. Those
helpers were unused, so they were deleted rather than repaired.

`tests/_mutation_harness.py` (manual tool, not collected) was updated: M2 retargeted to
`bot/files.is_valid_conversation_id`, M3 to `bot/messages._finite_number`, M12 to the surviving
outbox-CAS tests; M4 (duplicate of M5 after retargeting), M7-A/M7-B (frontend assets) and M9
(Mini App `/prompt` route) were dropped. All 8 remaining mutations resolve to real collected
node IDs (verified programmatically).

---

## 5. Files changed

### 5.1 Production code (comments/docstrings only)

| File | Change |
|---|---|
| `bot/db.py` | 13 comment/docstring rewrites that described the Mini App as a live consumer; **no executable line changed** |
| `bot/handlers.py` | 5 comment rewrites; no executable line changed |
| `bot/files.py` | module docstring + 4 comments; no executable line changed |
| `bot/deletion.py` | module docstring + 1 field comment; no executable line changed |
| `bot/outbox.py`, `bot/watcher.py`, `bot/file_browser.py`, `bot/config.py`, `bot/features.py` | 1–2 comment rewrites each; no executable line changed |

The only user-visible string that mentioned the Mini App
(`deletion.py` "راجع الـ Mini App للتحقق") had already been corrected by the previous task.

### 5.2 Test modules deleted (5)

`tests/test_a2_conversation_authz.py` (20 defs / 48 cases), `tests/test_a2_gate.py` (2),
`tests/test_batch_b_integration.py` (6), `tests/test_batch_c_integration.py` (22),
`tests/test_aud02_aud03_input_bounds.py` (17) — all exclusively drive the deleted HTTP layer.

### 5.3 Test modules edited (21)

`test_a2_cost_numeric.py` (rewritten), `test_aud04_pagination_bounds.py` (rewritten),
`test_audit_remediation_f01_f07.py`, `test_handlers.py` (+2 tests), `test_chat_command_last_accessed.py`,
`test_def011_fs_offload.py`, `test_def011_a_option_b_limits.py`, `test_db_thread_affinity.py`,
`test_export_removal.py`, `test_deploy_manifest.py`, `test_f02_f03_f05_f06_remediation.py`,
`test_automatic_conversation_refresh.py`, `test_autopush_security.py`, `test_quality_gates_g7.py`,
`test_ci_workflow_security.py`, `_mutation_harness.py`, plus 13 fixture-cleanup files
(`test_bot_file_browser`, `test_conversation_deletion`, `test_deleted_conversation_metadata_exposure`,
`test_existing_conversation_repository_context`, `test_f01_l2_legacy_null_recovery`,
`test_f01_operator_recovery`, `test_f1_tombstone_enforcement`, `test_reply_txt_file_button`,
`test_stabilization_f02_f06`, `test_sw04_sw05_authz_upstream_and_delivery`,
`test_callback_ref_retraction_handlers`, `test_handlers`, `test_automatic_conversation_refresh`).

### 5.4 Configuration and tooling (7)

| File | Reason |
|---|---|
| `pytest.ini` | Removed the `starlette.testclient` warning exception (its category no longer exists once starlette is uninstalled — it aborted config parsing) |
| `tools/check_quality_gates.py` | Same exception removed from `QW_P1_ALLOWED_IGNORES` (gate G7 enforces the list) |
| `requirements.txt` | Dropped `starlette==1.3.1`, `uvicorn==0.34.0`; corrected the `anyio` justification |
| `start.sh` | Runtime module check no longer requires `starlette`/`uvicorn` |
| `.github/workflows/ci.yml`, `verify.yml` | Removed the `node --test tests/frontend/*.test.js` step (directory deleted); job renamed to `Frontend scaffold (build & typecheck)`; `npm ci`/`build`/`lint` kept and verified locally |
| `.github/workflows/f02-review.yml` | **Untouched** — a pinned historical review workflow whose `bot/web/` guard can no longer match; classified HISTORICAL |

### 5.5 Follow-ups found by the residual audit (§12.4)

Four comment-only leftovers plus three whitespace defects, all corrected after the main body of
work was finished:

| File | Change |
|---|---|
| `tests/test_config.py` | Dead `MINI_APP_URL` section header (no tests under it) replaced with a removal note; trailing blank lines trimmed |
| `tests/test_handlers.py` | Dangling `web_app`-button comment in `FakeConfig` deleted |
| `tests/test_f1_tombstone_enforcement.py` | Module docstring corrected: no Starlette route / HTTP 404 any more, bot handler only |
| `docs/OPERATIONS_RUNBOOK.md` | "`web_sessions` اتشال" → "no longer part of the schema", so it cannot be read as "the table was dropped" |
| `bot/app.py`, `tests/test_a2_owner_cache.py`, `tests/test_conversation_deletion.py` | Trailing blank lines removed (`git diff --check` now rc=0) |

---

## 6. Verification (exact commands)

| # | Command | Result |
|---|---|---|
| 1 | `.venv/bin/python -m pytest -q --tb=line -rf` (baseline, before changes) | `197 failed, 4096 passed, 1 skipped` — 842.73s, rc=1 |
| 2 | `.venv/bin/python -m pytest --co -q` (after changes) | see §9 |
| 3 | `.venv/bin/python -m pytest -q --cov=bot --cov=main …` (final full suite) | see §9 |
| 4 | `.venv/bin/python -m pyflakes bot/ automation/ tools/ main.py tests/` | see §9 |
| 5 | `.venv/bin/python tools/check_quality_gates.py` | `quality gates: OK` (G1–G7) |
| 6 | `git diff --check` | see §9 |
| 7 | `npm run build` / `npm run lint` | both rc=0 |
| 8 | Workflow YAML parse (`yaml.safe_load`) | `ci.yml` jobs `[test, frontend]`, `verify.yml` jobs `[validate, python, frontend]` |
| 9 | Mutation-harness detector resolution | 8/8 mutations point at collected node IDs |

> **Not run / not available:** GitHub Actions (E5), independent review (E6), owner acceptance
> (E7), publication (E8). Python 3.13 is not installed in this container, so the 3.13 half of
> the CI matrix is **UNVERIFIED** here.

---

## 7. Operational documentation (eight documents updated)

| Document | Obsolete material found | Action | Verified against code |
|---|---|---|---|
| `docs/OPERATIONS_RUNBOOK.md` | 12 `MINI_APP_*` env rows; `web_sessions` in the §4 table list; table count 29; `/health` `/ready` `/status` monitoring section; stale "no per-test timeout / warnings do not fail" claims | Removed the env rows; table count → **28** with a note that `web_sessions` is no longer created and no `DROP TABLE` was run; replaced the HTTP monitoring section with log/`health()`/SQLite guidance; corrected the timeout/warning statements to match `pytest.ini` and `requirements-dev.txt` | `bot/config.py` (env names), `bot/db.py::_init_schema` (28 tables), `bot/app.py::BOT_COMMANDS`, `pytest.ini` |
| `docs/ZERO_TOUCH_STARTUP.md` | Startup table "Mini App wire"; `/health` `/ready` `/status` paragraph; 9 `MINI_APP_*` rows in §2.3; §3.6 "Mini App stays in-process"; §5.1/§5.3 dependency and port bullets; §5b.3 "both interfaces" requirement; Node-test claim | Rewrote §1 row 6, health paragraph, §2.3 (kept the surviving feature flags), §3.6 (no web server), §5.1/§5.3 (deps = PTB/httpx/dotenv/anyio, no port); marked §5b.3 **superseded** and kept the original text as the alignment record | `bot/app.py::build_application`, `requirements.txt` |
| `docs/API_NOTES.md` | Section title tagged `OHB2-MINIAPP` implying a Mini App API | Retitled to "remote delete"; content was already about `bot/openhands_client.delete_conversation` + `bot/deletion.py`, which still exist | `bot/deletion.py`, `bot/openhands_client.py` |
| `docs/REGRESSION_GATE.md` | Coverage scope "`bot/` including `bot/web/*.py`" and a Mini App UI exclusion | Scope is now `bot/` + `main.py` (44 files); Mini App exclusions removed | `docs/quality/COVERAGE-BASELINE.md` |
| `docs/quality/COVERAGE-BASELINE.md` | Scope of 52 files including 9 web modules; Mini App UI exclusion | Scope corrected to 44 files; measured numbers re-baselined in §8 | `bot/` file inventory |
| `docs/DEPLOY_KATABUMP.md` | Upload list required `bot/web/static/`; directory tree showed `bot/web/`; `/health` sentence; "deletion in both interfaces"; link to the deleted `docs/MINI_APP.md` | Upload list/tree/health sentence corrected; deletion described as bot-only; dead link replaced | `start.sh`, `requirements.txt`, `bot/app.py` |
| `docs/DEPLOY_ENZONIC.md` | `HOST-02` gate described as an active `BLOCKED` Mini App activation; constraint `MINI_APP_ENABLED=False`; safety rule 7 "activate the Mini App" | `HOST-02` marked **`N/A` — feature removed** with the historical reference kept; constraint rewritten as "the Mini App is gone from the code"; rule 7 clarified | `bot/config.py`, `bot/app.py` |
| `docs/NOTIFICATIONS.md` **(7th, beyond the six)** | Architecture diagram box for the ASGI backend + frontend; `GET /notifications` read path; §2.4 Mini App connection ownership; §2.7 frontend lifecycle; §5 API contract; §6 frontend behaviour; §7.5 API errors; §8 frontend test counts | Diagram box replaced by a removal note; read path → bot UI; §2.4/§2.7 corrected; §5/§6/§7.5/§8 marked **HISTORICAL — surface removed** with banners; test lists split into "still present" vs "removed with the feature" | `bot/db.py` inbox APIs, `bot/app.py` wiring |

`docs/quality/QUALITY-WORKFLOW.md` §11.2 was also updated (three warning exceptions → two) because
gate G7 enforces that table.

**Historical material deliberately preserved:** `docs/reviews/**`, `docs/audits/**`,
`docs/decisions/**`, `docs/proposals/**`, `docs/design/**`, `docs/OHB2_*` planning/preflight
records, `docs/PLAN2_BASELINE.md`, `docs/plan-openhandBot-2.md`, and the two top-level reports.
They are dated evidence of past state and cannot activate the feature.

---

## 8. Dependency audit

| Dependency | Production imports | Test imports | Other references | Decision |
|---|---|---|---|---|
| `starlette==1.3.1` | **none** (`grep -rn starlette bot/ main.py automation/ tools/` → 0) | **none** after this task (the 5 remaining `from starlette.testclient import TestClient` lines were unused and removed) | `pytest.ini` warning filter (removed), `tools/check_quality_gates.py` allow-list (removed), `start.sh` module check (removed), `test_db_thread_affinity.py` scanner **pattern** (`run_in_threadpool` is detected as an offload target — a string, not an import) | **REMOVED** |
| `uvicorn==0.34.0` | **none** | **none** | `start.sh` module check (removed) | **REMOVED** |
| `anyio==4.16.0` | **yes** — `bot/attachments.py` (`import anyio`, `from anyio import to_thread`, `anyio.Lock`, `anyio.CancelScope`) and `bot/handlers.py` (`from anyio import to_thread`) | used indirectly by pytest-asyncio | — | **RETAINED**, comment corrected (it was justified via `starlette.concurrency`) |

Removal was only done after confirming the suite still collects and passes without them
(§9). `python-telegram-bot[all]` still pulls `httpx`/`anyio` transitively, so the explicit
`anyio` pin stays meaningful.

---

## 9. Final verification results

### 9.1 Baseline (reproduced)

```
197 failed, 4096 passed, 1 skipped in 842.73s (0:14:02)
```

### 9.2 Final full suite

Command (run once against the **final tree**, after every repair and cleanup edit):

```bash
.venv/bin/python -m pytest -q --tb=line -rf \
  --cov=bot --cov=main --cov-report=term \
  --cov-report=json:/root/.codebuddy/artifact/2f8a7d30-9c21-4f0b-1d8a-32f09d295000/coverage.json
```

**Result: `4159 passed, 1 skipped in 1216.37s (0:20:16)`, `EXITCODE=0` — 0 failures.**

- Collection: 4,160 tests (4,159 passed + 1 skipped); the skipped test is the pre-existing
  conditional skip, unchanged by this task.
- Coverage: `TOTAL 14570 statements, 1680 missed, 88%` on `bot/` + `main.py`.
- The first final attempt (`full_final.log`) was terminated externally at ~47% with no exit
  code and no coverage JSON; it is **not** used as evidence. The suite was rerun once on the
  current tree (`full_final_rerun.log`) and that completed run is cited here.
- Delta vs baseline: **197 failed → 0 failed**, 4,096 passed → 4,159 passed, same 1 skip.

### 9.3 Static checks

| Check | Command | Result |
|---|---|---|
| Lint (undefined names, unused imports) | `.venv/bin/python -m pyflakes bot/ automation/ tools/ main.py tests/` | **rc=0**, no output |
| Repository quality gates G1–G7 | `.venv/bin/python tools/check_quality_gates.py` | **`quality gates: OK`** — G1–G7 all `PASS` |
| Whitespace / conflict markers | `git diff --check` | **rc=0** (clean) |
| Collection sanity | `.venv/bin/python -m pytest --co -q` | **4,160 tests collected** in 1.50s, 0 errors |
| Workflow YAML parses | `python3 -c "import yaml; …"` | OK — `ci.yml`: `test`, `frontend`; `verify.yml`: `validate`, `python`, `frontend` |
| Frontend scaffold | `npm run build` / `npm run lint` | rc=0 / rc=0 |
| Bytecode compile | `.venv/bin/python -m compileall -q bot automation tools main.py tests` | rc=0 |
| Import/startup surface | import every `bot/*.py` module + `main` | 26/26 modules OK, 0 failures |
| SAST (high severity) | `.venv/bin/python -m bandit -q -r bot/ automation/ tools/ main.py -lll -s B613` | rc=0, no findings |
| Dependency SCA | `.venv/bin/python -m pip_audit -r requirements-dev.txt` | rc=0, `No known vulnerabilities found` |

The G7 gate is the one that guards this task's `pytest.ini` edit: it asserts the timeout value,
the `timeout_method` and the exact set of `filterwarnings` entries. It now reports
*3 filterwarnings entries checked* (`error` + two third-party `DeprecationWarning` ignores) and
passes, confirming the removed `starlette.testclient` exception left no dangling policy.

`git diff --check` initially reported three *"new blank line at EOF"* defects
(`bot/app.py`, `tests/test_a2_owner_cache.py`, `tests/test_conversation_deletion.py`). They were
trailing blank lines introduced while deleting code; all three files were trimmed back to a
single terminating newline, after which the check is clean.

---

## 10. Bot-only regression verification

A focused bot-only regression run was executed after the full suite, covering the areas the
task explicitly calls out:

```bash
.venv/bin/python -m pytest -q --tb=line -rf  # 40 modules, listed in bot_regression.log
```

**Result: `1082 passed in 302.90s (0:05:02)`, `EXITCODE=0` — 0 failures.**

| Area | Representative modules in the run |
|---|---|
| Telegram commands / keyboards | `test_outbox_commands.py`, `test_chat_command_last_accessed.py`, `test_app.py`, `test_handlers.py`, `test_keyboards.py` |
| Conversations / repositories / SQLite | `test_creation.py`, `test_conversation_deletion.py`, `test_existing_conversation_repository_context.py`, `test_db.py`, `test_db_thread_affinity.py`, `test_def011_fs_offload.py`, `test_db_maintenance.py` |
| OpenHands integration | `test_openhands_client.py`, `test_openhands_http_28d.py`, `test_openhands_wait_until_terminal.py` |
| Jobs / workers | `test_automatic_prompt_routing.py`, `test_manual_polling_outcome_and_ack.py`, `test_watcher.py`, `test_u01_watcher.py`, `test_wp05_worker_correctness.py`, `test_review_worker_integration.py` |
| Authorization | `test_f1_tombstone_enforcement.py`, `test_features_hidden.py`, `test_a2_owner_cache.py`, `test_sw04_sw05_authz_upstream_and_delivery.py`, `test_security_invariants.py` |
| Notifications | `test_notifier.py`, `test_notifications_controls.py`, `test_notifications_pref.py`, `test_autopush_security.py`, `test_f02_notifier_return.py` |
| Arabic / RTL strings | `test_messages.py`, `test_f03_status_label_end_to_end.py`, `test_plan05_status_cost_failure_visibility.py`, `test_sender.py` |
| Repaired modules | `test_a2_cost_numeric.py`, `test_aud04_pagination_bounds.py`, `test_audit_remediation_f01_f07.py`, `test_f02_f03_f05_f06_remediation.py` |

Additional startup/import evidence: all **25** `bot/*.py` modules import successfully with the
venv interpreter (`0` failures); `main.py` imports cleanly and its entry point is unchanged.
No Telegram, OpenHands, production database or live service was contacted — all tests use fakes
and `tmp_path` SQLite files.

---

## 11. Database and data preservation

- **No `DROP TABLE`, no `DELETE`, no migration was executed.** `git diff bot/db.py` contains
  only *removals* of Mini App statements (`DELETE FROM web_sessions …` appear as deleted lines)
  and comment edits; no destructive statement was added.
- `bot/db.py::_init_schema` now creates **28** tables; `web_sessions` is no longer created, read
  or written. Existing operator databases may still contain the **inert** `web_sessions` table
  and its rows — untouched, by design (dropping it is a destructive operation that requires a
  separate authorisation and migration-safety review).
- No production database was opened during this task; every test uses a temporary SQLite file
  under `tmp_path`.
- `web_sessions` removal is asserted negatively in `tests/test_def011_fs_offload.py` and
  `tests/test_def011_a_option_b_limits.py`, so it cannot silently come back.

---

## 12. Residual Mini App audit

Every remaining occurrence of `mini_app` / `MINI_APP` / `miniapp` / `bot/web` / `web_sessions`
/ `starlette` / `uvicorn` in the tree was enumerated and classified into three buckets:
**ACTIVE** (executable code that could still reach Mini App behaviour), **HISTORICAL** (records
that must not be rewritten), and **FALSE POSITIVE** (text that matches the search but is not the
feature).

### 12.1 Executable checks — all zero

These are the checks that matter; each must be `0` for the removal to be real:

| Check | Result |
|---|---|
| `MINI_APP_*` environment reads in `bot/`, `main.py`, `automation/`, `tools/` | **0** |
| `from bot.web …` / `import bot.web` anywhere | **0** |
| `WebAppInfo` / `web_app` button usage in `bot/`, `main.py` | **0** |
| `import starlette` / `import uvicorn` in `bot/`, `main.py`, `automation/`, `tools/` | **0** |
| `import starlette` / `import uvicorn` in `tests/` | **0** real imports (1 textual occurrence — see §12.3) |
| `web_sessions` SQL statements in `bot/` | **0** |
| `TestClient` references in `tests/` | **0** |

**ACTIVE count = 0.**

### 12.2 HISTORICAL (intentionally preserved)

| Location | Files / hits | Why it stays |
|---|---|---|
| `docs/reviews/` | 104 files | Immutable review records; rewriting them would falsify history |
| `docs/audits/` | 15 files | Same |
| `docs/decisions/` | 3 files | ADR-style records |
| `docs/proposals/` | 2 files | Superseded proposals |
| `docs/design/` | 1 file | Design record |
| `docs/OHB2_*.md` (6 root files) | 6 files | Phase-2 planning/qualification records |
| `.agent/PROGRESS.md` | 106 hits | Append-only progress log; this task appends, never rewrites |
| `.github/workflows/f02-review.yml` | 1 hit (`bot/web/` in a `grep -Eq` pattern) | Pinned historical review workflow; its guard can no longer match, so it is inert |
| `.env` (gitignored) | 12 `MINI_APP_*` vars | Inert (nothing reads them); holds secrets, so it was **not** edited — operator cleanup |

### 12.3 FALSE POSITIVE (matches the search, is not the feature)

| Location | What it actually is |
|---|---|
| `bot/app.py`, `bot/keyboards.py`, `bot/deletion.py`, `bot/handlers.py`, `bot/db.py` — `OHB2-MINIAPP` | Task tag on the **remote-deletion** feature, which is bot functionality and stays. The tag names the task that introduced it, not the Mini App |
| `bot/db.py:1804` | Comment comparing `callback_refs.expires_at` storage to `web_sessions` (`REAL` epoch). The table still exists inert in old databases, so the analogy is still accurate |
| `bot/config.py:16` (`https://app.all-hands.dev`) | OpenHands **upstream** URL, not the Mini App |
| `bot/openhands_client.py` (`/app-conversations`) | OpenHands API path segment, not `bot/web/` |
| `tests/test_db_thread_affinity.py:364` | `from starlette.concurrency import run_in_threadpool` sits **inside a `"""…"""` fixture string** fed to the AST scanner — not an import, so the module does not need starlette installed. Kept deliberately: it proves the offload detector still recognises `run_in_threadpool` if the framework ever returns |
| `pytest.ini`, `requirements.txt`, `tools/check_quality_gates.py`, `.github/workflows/{ci,verify}.yml` | Removal notes written by this task, explaining *why* something was deleted |

### 12.4 Stale text found by the audit and fixed

The audit was not purely read-only; four leftovers were corrected:

- `tests/test_config.py` — dead `OHB2-03: MINI_APP_URL` section header with no tests under it
  (the field no longer exists on `Config`); replaced with a removal note and trailing blank
  lines trimmed.
- `tests/test_handlers.py` — dangling comment in `FakeConfig` about a `web_app` button that is
  no longer rendered; deleted.
- `tests/test_f1_tombstone_enforcement.py` — module docstring still claimed the tests hit a
  "Starlette route" and assert HTTP `404`; corrected to state that only the bot handler and
  DB-layer helpers are exercised now.
- `docs/OPERATIONS_RUNBOOK.md` — "`web_sessions` اتشال" reworded to "no longer part of the
  schema", so an operator cannot read it as "the table was dropped".

None of these changed executable behaviour (comments and docstrings only).

### 12.5 Operational docs — clean

The seven documents that an operator actually follows contain **only** removal notes, no live
Mini App instructions: `docs/OPERATIONS_RUNBOOK.md` (2 hits), `docs/ZERO_TOUCH_STARTUP.md` (4),
`docs/DEPLOY_ENZONIC.md` (2), `docs/NOTIFICATIONS.md` (8, all inside `HISTORICAL` banners),
`docs/REGRESSION_GATE.md` (1), `docs/quality/COVERAGE-BASELINE.md` (1),
`docs/quality/QUALITY-WORKFLOW.md` (1). `docs/DEPLOY_KATABUMP.md` is at **0**.

---

## 13. Notion

**BLOCKED — NOT UPDATED, therefore not read back.** The page «قائمة»
(`420024c0-325a-8151-bf27-e45109e203c6`) could not be reached.

Evidence gathered in this session:

| Probe | Result |
|---|---|
| Tool discovery for `notion` / `notion_update_page` / `notion_create_page` | **No Notion tool found** (only unrelated library/sheet tools) |
| MCP server readiness check | `ready: true`, but **no Notion server** is connected |
| Environment variable names beginning with `NOTION` | **none** (no credential present) |
| `notion` CLI on `PATH` | **none** |
| Notion references in local MCP/config files | **none** |

Writing to Notion would require credentials/access that the task explicitly prohibits inventing,
so no page write was attempted and no read-back is claimed. This is the **only** acceptance
criterion that could not be executed locally; it blocks a `DONE` verdict, hence `PARTIAL`.
The exact content to post is §1–§9 plus §12 and §14 of this report.

---

## 14. Remaining risks and follow-ups

1. **Notion record** — blocked on access (§13).
2. **CI (E5)** — not run; the workflow edits are validated only by YAML parsing and by
   `tests/test_ci_workflow_security.py` / `tests/test_coverage_ratchet.py`.
3. **Python 3.13** — not installed here; the 3.13 coverage row in
   `docs/quality/COVERAGE-BASELINE.md` could not be re-measured and still carries the
   pre-removal measurement. It must be re-baselined on a 3.13 runner before the ratchet is
   treated as authoritative again.
4. **Row-id bounds** — `bot/db.py` bounds `limit`/`offset`/`page`/`page_size` but not row ids;
   the only producer of unbounded ids was the removed HTTP layer. Revisit only if an inbound
   surface is ever reintroduced.
5. **`.env`** — the local, git-ignored `.env` still contains 12 `MINI_APP_*` variables. They are
   inert (`bot/config.py` ignores unknown variables) and the file holds secrets, so it was **not**
   edited. Operator-side cleanup is a one-line manual action.
6. **Independent review (E6), owner acceptance (E7), publication (E8)** — not performed.
7. **One detector fixture now covers a framework we no longer ship** —
   `tests/test_db_thread_affinity.py` keeps a `run_in_threadpool` snippet *inside a string* to
   prove the offload scanner still recognises Starlette's thread-pool helper. It needs no
   Starlette install and costs nothing, but it is coverage for a hypothetical reintroduction
   rather than for shipped code. Harmless; drop it only if the detector is also pruned.

---

## 15. Git / publication state

No commit, no push, no PR, no merge, no rebase, no CI run, no deploy. Nothing staged
(`git diff --cached` empty). No `git add`, `reset`, `clean`, `stash`, `restore` or branch switch
was used. Pre-existing deletions/modifications were preserved. No production secret or service
was touched.

Final inventory (measured after all edits):

| Bucket | Count |
|---|---|
| Repository | `TM-AEM/OpenHandBot` (`origin https://github.com/TM-AEM/OpenHandBot.git`) |
| Workspace | `/workspace/OpenHandBot` |
| Branch / HEAD | `main` / `e3315814932a32b0746939ea4373f6983d1ac464` (unchanged) |
| Staged / Deleted / Modified | 0 / 69 / 69 |
| Untracked | 1 — this report only |
| Ignored | 14,731 (baseline 11; `node_modules/` from `npm ci`, never tracked) |
| Diff | 138 files changed, 400 insertions(+), 23190 deletions(-) |

Deliberately untouched: `.openhands/`, top-level reports, `*-backup-*` directories, `.env`,
`.github/workflows/f02-review.yml`, and every historical `docs/reviews|audits|decisions|
proposals|design` record.
