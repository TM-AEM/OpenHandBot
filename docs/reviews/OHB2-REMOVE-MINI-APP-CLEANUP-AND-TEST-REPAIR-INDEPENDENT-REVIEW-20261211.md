# OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR — Independent Review

**Task ID:** `OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-INDEPENDENT-REVIEW`
**Date:** 2026-12-11
**Verdict:** **`PARTIAL`**
**E6 independence:** **ESTABLISHED (technical evidence; see §2)**

> **Supersession note.** A previous review report occupied this exact path in commit
> `f8bf89a3bbb8de35311d0371af8b5554a1b1a095` (SHA-256
> `d99b931bf9182c2709f978d0aa63b8af5c69669445998f7a5dfdf3d62c0b4dce`). That document
> reported `BLOCKED` because it was produced in the implementation runtime. It remains
> recoverable verbatim with
> `git show f8bf89a:docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-INDEPENDENT-REVIEW-20261211.md`.
> This document is a new, independent review performed in a separate runtime (§2).

**Why `PARTIAL` and not `PASS`:** the Mini App removal and the test repair are technically
sound — no ACTIVE Mini App code remains and I independently reproduced **4160 passed / 0
failed** on Python 3.13. But the reviewed commit **fails the shipped CI coverage ratchet**:
the coverage baseline was not re-baselined after 9 modules were deleted, and the real gate
exits `1` (finding **F-01**, HIGH). Four operational/quality documents also still contain
stale commands or false policy statements (F-02…F-05). These are fixable without touching
production code, but the published commit is not CI-green and is not deliverable as-is.

---

## 1. Review target and identity

| Field | Value |
|---|---|
| Repository | `TM-AEM/OpenHandBot` — `origin https://github.com/TM-AEM/OpenHandBot.git` |
| Workspace | `/workspace/project/OpenHandBot` |
| Branch checked out | `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc` (tracks `origin/main`) |
| Published `main` / HEAD | `f8bf89a3bbb8de35311d0371af8b5554a1b1a095` |
| HEAD tree | `1fc1a795b087a92fb2fce6aa92ea048552481dbb` |
| **Required target commit** | `55d05fa98c650d7b118188ccb25d9aef8321da5c` |
| Target tree | `81b10cf030e7a1ce7abd519a8497015d7666ab13` |
| Target commit message | `chore: finalize Mini App removal cleanup and test repair` |
| Relationship | `55d05fa…` is the **parent** of `f8bf89a…` (1 commit) |
| Delta target → published `main` | **1 file only**: this review report (297 lines) |
| Working tree at start | clean (`git status --porcelain` = 0 entries) |
| Implementation report | `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-REPORT-20261211.md` — present, 566 lines, no placeholders |
| Previous review report | present at the required path; superseded by this document (§ above) |

**Identity conclusion:** the current workspace **is** the required repository, and the
published `main` contains the exact required implementation tree (`55d05fa…`) plus one
review-only commit. The only difference between the required target and the reviewed HEAD is
the superseded review report; no implementation file differs. I reviewed the implementation
tree at `55d05fa…` (identical to HEAD for every non-review file). No other clone, branch or
snapshot was substituted.

---

## 2. Independence assessment — E6 ESTABLISHED (technical)

| Criterion (`AGENTS.md`, independence rule) | Evidence | Met? |
|---|---|---|
| Separate identity | This reviewer: OS user `openhands`, git identity `openhands <openhands@all-hands.dev>`. Implementation (report §1): OS user `root`, git identity `TM-AEM <t4289326@gmail.com>`, `.venv` Python 3.11.1 | **YES** |
| Separate session | New conversation; implementation session artifacts are not in this runtime | **YES** |
| Separate workspace | This review: `/workspace/project/OpenHandBot`. Implementation: `/workspace/OpenHandBot` | **YES** |
| Separate runtime | `RUNTIME_ID=ksbesvhdjwlypxau`, Python 3.13.15, isolated venv `/tmp/review-venv`; implementation used Python 3.11.1 and artifact dir `/root/.codebuddy/artifact/2f8a7d30-…` (not present here) | **YES** |
| Read-only scope | No source/test/doc/dependency/implementation-report edit; only this report written | **YES** |
| Pinned target | `55d05fa…` / tree `81b10cf…` verified by hash | **YES** |
| Findings with severity + file:line | §8 | **YES** |
| Disposition | §9 | **YES** |

**Limitation (stated honestly):** organizational separation (a different human/team) cannot
be proven from inside a runtime. What *is* proven is that this review ran under a different OS
identity, git identity, workspace path, Python runtime and conversation than the implementation
described in the implementation report, which is the strongest available E6 evidence and is
materially different from the superseded review (which shared the implementation identity).

---

## 3. Scope and files inspected

- `AGENTS.md` (full), the complete implementation report (§1–§15), the superseded review.
- Commit delta `e331581..55d05fa` (140 files: 997 insertions, 23 190 deletions), including the
  production removal committed here (`bot/web/` 9 modules + static assets, `bot/app.py`,
  `bot/config.py`, `bot/db.py`, `bot/handlers.py`, `bot/keyboards.py`, `bot/deletion.py`, …).
- Runtime paths: `bot/app.py` (`BOT_COMMANDS`, handler registration, `build_application`),
  `bot/config.py`, `bot/db.py::_init_schema`, `bot/handlers.py`, `bot/keyboards.py`,
  `bot/deletion.py`, `bot/files.py`, `bot/file_browser.py`, `bot/outbox.py`, `bot/watcher.py`,
  `bot/refresh.py`, `main.py`, `start.sh`.
- Tooling/CI: `requirements.txt`, `requirements-dev.txt`, `pytest.ini`,
  `tools/check_quality_gates.py`, `.github/workflows/{ci,verify,f02-review}.yml`.
- Tests: deleted modules (via `git show e331581:…`), rewritten modules, ported invariants,
  fixture cleanup, `tests/_mutation_harness.py`, plus a dead-definition scan over `tests/`.
- Docs: `README.md`, `docs/OPERATIONS_RUNBOOK.md`, `docs/ZERO_TOUCH_STARTUP.md`,
  `docs/REGRESSION_GATE.md`, `docs/quality/COVERAGE-BASELINE.md`, `docs/quality/QUALITY-WORKFLOW.md`,
  `docs/DEPLOY_KATABUMP.md`, `docs/DEPLOY_ENZONIC.md`, `docs/NOTIFICATIONS.md`, `docs/API_NOTES.md`.

---

## 4. Removal completeness (A)

### 4.1 Executable checks

| Check | Command | Result | Classification |
|---|---|---|---|
| `MINI_APP_*` reads in `bot/`, `main.py`, `automation/`, `tools/`, `src/` | `grep -rn "MINI_APP" …` | **0** | — |
| `bot.web` / `from .web` imports anywhere | `grep -rn "bot\.web\|from \.web" …` | **0** | — |
| `WebAppInfo` / `web_app` buttons in runtime | `grep -rn …` | **0** | — |
| `import starlette` / `import uvicorn` in runtime | `grep -rn …` | **0** (one comment in `tools/check_quality_gates.py:450`) | FALSE_POSITIVE |
| `web_sessions` SQL in `bot/` | `grep -rn web_sessions bot/` | **0** (one analogy comment, `bot/db.py:1804`) | FALSE_POSITIVE |
| `/app` command / `app:open` callback | `bot/app.py` `BOT_COMMANDS` + handlers | **absent** | — |
| Mini App fields on `Config` | `bot/config.py` | **none** | — |
| ASGI app / `TestClient` / lifespan server | `grep -rn "build_web_app\|TestClient\|ASGI"` | **0** real uses (`make_client` in `test_files_bounded.py` is an `httpx` stream helper for the OpenHands client, not ASGI) | — |
| `bot/web/` directory, `tests/frontend/`, `docs/MINI_APP.md` | filesystem | **absent** | — |
| `DROP TABLE` / `DELETE FROM` added | `git diff e331581 55d05fa -- bot/db.py` | none added; the only `DROP TABLE` (`conversation_views_legacy`) exists at the parent (`e331581:bot/db.py:1889`) | — |

**ACTIVE executable Mini App count = 0.** The dependency removal is independently confirmed:
I installed **only** `requirements-dev.txt` into a clean venv (no `starlette`, no `uvicorn`)
and the full suite passed (§7).

### 4.2 Residual references and classification

| Residual | Location | Classification |
|---|---|---|
| `OHB2-MINIAPP` task tag on the live remote-deletion feature | `bot/app.py:278`, `bot/keyboards.py:339`, `bot/handlers.py:2091,2128`, `bot/deletion.py:1`, `bot/db.py:2149,3930,4284`, and several tests | FALSE_POSITIVE — names the task that added remote deletion, which is bot functionality |
| `web_sessions` epoch analogy | `bot/db.py:1804` | FALSE_POSITIVE — the table may still exist inert in old operator DBs |
| Inert `http_status` on `DeletionResult` | `bot/deletion.py:78` (populated at 104, 151, 157, 176, 197, 207, 256) | FALSE_POSITIVE — no reader exists (F-09, INFO) |
| `run_in_threadpool` snippet inside a fixture **string** | `tests/test_db_thread_affinity.py:364` | FALSE_POSITIVE — not an import; no Starlette needed |
| `https://app.all-hands.dev` / `/app-conversations` | `bot/config.py:16`, `bot/openhands_client.py` | FALSE_POSITIVE — OpenHands upstream API |
| Removal notes written by this work | `requirements.txt`, `pytest.ini`, `tools/check_quality_gates.py`, `ci.yml`, `verify.yml` | FALSE_POSITIVE — intentional explanation |
| Historical records | `docs/reviews/**`, `docs/audits/**`, `docs/decisions/**`, `docs/proposals/**`, `docs/design/**`, `docs/OHB2_*`, `.agent/PROGRESS.md` | HISTORICAL — dated evidence, clearly outside operational docs |
| Pinned historical workflow | `.github/workflows/f02-review.yml:166` (`bot/web/` in a `grep` pattern) | HISTORICAL — can no longer match; inert |
| **Deleted frontend test command still presented as runnable** | `README.md:106`, `docs/REGRESSION_GATE.md:17,56`, `docs/quality/QUALITY-WORKFLOW.md:281` | **ACTIVE documentation instruction** (not functionality) — see F-02, F-03, F-05 |
| **Deleted static-asset path in runtime manifest** | `docs/ZERO_TOUCH_STARTUP.md:287` (`bot/ (all *.py + bot/web/static/)`) | **ACTIVE documentation instruction** — see F-04 |

No reference is classified `UNRESOLVED`. No `ACTIVE` *executable* reference remains.

---

## 5. Preservation of unrelated bot functionality (B)

Verified by source inspection plus the focused and full runs in §7:

| Area | Evidence |
|---|---|
| Telegram polling / ordinary commands | `bot/app.py` still registers `chat`, `start`, `help`, `notifications`, `attachments*`, `outbox*`, `updates*` and all callbacks (`list:`, `open:`, `copy:`, `full:`, `txt:`, `status:`, `newchat`, `delete:`, `repos:`, `pickrepo:`, `watched:`, `watch:`, `cost:`, `fbo:`…). `bot/polling.py` is untouched by the commit. |
| Conversations / repositories | `tests/test_creation.py`, `tests/test_existing_conversation_repository_context.py`, `tests/test_duplicate_update_dispatch.py` (asserts `selected_repository`) all pass. |
| OpenHands integration / job lifecycle | `tests/test_openhands_client.py`, `test_openhands_http_28d.py`, `test_wp05_worker_correctness.py` pass. |
| Status updates / cancellation | `tests/test_outbox_commands.py`, `test_new01_cancel_prompt_atomicity.py`, `test_manual_polling_handler_outcome_coverage.py` pass. |
| Authorization / access control | `test_f1_tombstone_enforcement.py`, `test_sw04_sw05_authz_upstream_and_delivery.py`, `test_security_invariants.py`, `test_a2_owner_cache.py` pass; new ownership tests exist at `tests/test_handlers.py:830,845`. |
| SQLite ownership / transactions / persistence | `test_db.py`, `test_db_thread_affinity.py`, `test_def011_fs_offload.py`, `test_outbox_concurrency_28c.py` pass; 28 tables created, `web_sessions` absent. |
| Outbox / workers / notifications | `test_outbox_concurrency_28c.py`, `test_notifier.py`, `test_notifications_*.py`, `test_f02_notifier_return.py` pass. |
| Arabic / RTL | `test_messages.py`, `test_sender.py`, `test_f03_status_label_end_to_end.py` pass. |

`main_menu()` (`bot/keyboards.py:159`) no longer takes a URL and contains no `web_app` button;
all callers were updated (grep shows no stale argument). `long_id_fallback_text()` lost its
`mini_app_available` parameter and all callers were updated.

**No functional regression found.**

---

## 6. Failure-by-failure audit of the 197 baseline failures (C)

### 6.1 Arithmetic and module inventory

The report's table (§3) sums correctly: 48+41+32+21+17+13+6+4+3+3+2 + **7** single-failure
modules = **197**. (Note: there are **seven** single-failure rows — `test_export_removal`,
`test_deploy_manifest`, `test_def011_fs_offload`, `test_def011_a_option_b_limits`,
`test_db_thread_affinity`, `test_chat_command_last_accessed`, `test_autopush_security` — not
nine; 190 + 7 = 197.)

### 6.2 Independent plausibility check

For every module in the table I compared the parent (`e331581`) content with the removed
surface. All the multi-failure modules depended on deleted code or on the deleted `/app`
surface: `bot.web`/`build_web_app`/`make_app`/`TestClient`/`MiniApp`/`mini_app_*` kwargs,
`/app` help text, schema count 29, or the container's global git helper. The three modules with
no textual marker (`test_def011_fs_offload`, `test_def011_a_option_b_limits`,
`test_autopush_security`) fail for exactly the reasons the report gives (29 vs 28 tables;
`bot/web/download.py` in the offload inventory; global `credential.helper`). The classification
is consistent with the evidence.

### 6.3 What could and could not be reproduced

- **Not reproducible exactly:** the 197-failure *baseline* was an **uncommitted working-tree
  state** (production removed, tests not yet repaired). It is not a commit, so the per-module
  failure counts cannot be recomputed from `55d05fa…` or `e331581` alone. I therefore verified
  the final state, the classification logic, the arithmetic, and the absence of suppression —
  not the 197 individual error messages. This is a stated limitation, not a defect.
- **Reproduced:** the final state. See §7.

### 6.4 Suppression check

- Skip/xfail markers: **4 → 3** between parent and target. **Zero added.** One removed
  (`@pytest.mark.skipif(shutil.which("node") is None, …)` from a deleted frontend test).
- No new `pytest.skip`, `xfail`, `continue-on-error`, or broad warning ignore was added.
- No fake compatibility layer or shim was added for the removed feature.

### 6.5 The six `test_batch_c_integration` cases

- The module at the parent defines **25** test functions, not 22. The report's "22" (§3 row 4,
  §5.2) is inaccurate (F-08).
- 24 of the 25 drive the deleted ASGI app through `make_app`/`login`; only
  `test_telegram_open_denied_sets_no_destination_and_no_upstream` is bot-level.
- The "six" figure comes from a predecessor report that is **not in this repository**, so the
  exact six identifiers cannot be verified from the pinned commit. I verified instead that the
  six DB/bot-level invariants that module encoded are guarded on the surviving layer:
  non-owner prompt creates no outbox row (`tests/test_handlers.py:1110`), watch add/remove
  (`tests/test_handlers.py:820,856`), foreign-owner watch refusal
  (`tests/test_handlers.py:830`), outbox discard terminality and CAS
  (`tests/test_outbox_concurrency_28c.py:47,158`), mark-sent only from `unknown`
  (`tests/test_outbox_commands.py:287`), and outbox idempotency
  (`tests/test_handlers.py:1052`).
- **One bot-level assertion was lost:** the deleted test asserted
  `client.list_calls == 0 and client.read_calls == 0` (no protected fetch before the refusal).
  The surviving `tests/test_automatic_prompt_routing.py:130` asserts only “no destination” and
  “no outbox row” (F-07, LOW).

### 6.6 Tests that pass without testing their claim

- `tests/test_a2_cost_numeric.py` genuinely exercises `bot/messages._finite_number` and
  `format_cost` (16 + 7 parametrized cases, int-preservation, NaN/Inf rejection).
- `tests/test_aud04_pagination_bounds.py` genuinely exercises the DB layer with real
  `Database` objects and asserts `ValueError` before binding.
- The F-05 tests genuinely exercise `load_config` through the surviving
  `ATTACHMENT_DOCUMENT_INTAKE_ENABLED` flag.
- The only empty-looking coverage is **dead scaffolding**, not a passing test: see F-06.

---

## 7. Independent verification performed (E)

All commands run from `/workspace/project/OpenHandBot` on the reviewed tree, with
`PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider` (and `COVERAGE_FILE` outside the repo)
so nothing was written into the repository. Venv: `/tmp/review-venv`, Python **3.13.15**,
`pip install -r requirements-dev.txt` (`pytest 9.0.3`, `python-telegram-bot 22.8`,
`httpx 0.28.1`, `anyio 4.16.0`, **no starlette, no uvicorn**).

| # | Command | Result | Exit |
|---|---|---|---|
| 1 | `python3 tools/check_quality_gates.py` | `quality gates: OK` — G1–G7 PASS | 0 |
| 2 | `git diff --check` | no output | 0 |
| 3 | `/tmp/review-venv/bin/python -m pyflakes bot/ automation/ tools/ main.py tests/` | no output | 0 |
| 4 | `pytest -p no:cacheprovider --co -q` | **4160 tests collected** | 0 |
| 5 | Focused bot regression (39 modules listed in report §10) | **1082 passed in 94.18s** | 0 |
| 6 | Full suite `pytest -p no:cacheprovider -q --tb=line -rf` | **4160 passed in 380.68s**, 0 failed, 0 skipped | 0 |
| 7 | Full suite with `--cov=bot --cov=main` | **4160 passed in 392.13s**; `TOTAL 14570 statements, 1665 missed, 89%` (exact: 12905/14570 = 88.57%) | 0 |
| 8 | Shipped coverage-ratchet snippet from `ci.yml` against the measured JSON and `docs/quality/COVERAGE-BASELINE.md` | `baseline=14237/15980 (8909 bp) current=12905/14570 (8857 bp)` → **FAIL regression below baseline** | **1** |
| 9 | `git status --porcelain` after all runs | 0 entries (before writing this report) | 0 |

**Interpretation of the reported numbers:**

- **4160 passed / 0 failed** independently reproduced on Python 3.13. The report's
  `4159 passed / 1 skipped` was on Python 3.11 as `root`; the one skip is
  `tests/test_reaper_thread_affinity.py:183` (`os.geteuid() == 0`), which **ran and passed** in
  this non-root environment. This is environment-dependent, not a defect.
- **Focused 1082 passed** reproduced **exactly**.
- **Collection 4160** reproduced.
- **Coverage 88%** is consistent: the report's 3.11 run measured 12890/14570 (88.47%); my 3.13
  run measured 12905/14570 (88.57%). Both round to “88–89%” depending on the display rounding.
- **`pyflakes`, quality gates and `git diff --check`** reproduced clean.
- **CI (E5) was not run** (prohibited by the task). The coverage gate result in row 8 is a
  local execution of the *shipped* gate script, not a CI run.

---

## 8. Findings

### F-01 — Coverage ratchet fails on the reviewed commit (CI red)

- **Severity:** `HIGH`
- **Location:** `docs/quality/COVERAGE-BASELINE.md:58-59`; gate at
  `.github/workflows/ci.yml:59-128` and `.github/workflows/verify.yml:94-163`; report claim at
  `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-REPORT-20261211.md:294`.
- **Observed:** the baseline markers were **not** updated when the 9 `bot/web/*.py` modules
  were deleted. They still read `python=3.13 covered=14237 total=15980` and
  `python=3.11 covered=14226 total=15980` (pre-removal, 89.09%/89.02%). Measured coverage on the
  reviewed tree is `12905/14570` (88.57%). Running the **shipped** gate snippet produces:
  `coverage-ratchet: python=3.13 baseline=14237/15980 (8909 bp) current=12905/14570 (8857 bp)`
  → `FAIL regression below baseline (8857 bp < 8909 bp)`, exit **1**. The 3.11 row is stale in
  the same way, so both CI legs fail.
- **Why it matters:** `ci.yml` runs on `push`/`pull_request` to `main` and `verify.yml` on
  `agent/**`; the published commit is therefore CI-red. It also means the quality contract's
  “coverage must not decrease” gate is being violated, and the report's statement that the
  numbers were “re-baselined in §8” is false — the document has no §8 and no new numbers.
  (Report §14 item 3 admits the 3.13 row is stale, but understates it: the 3.11 row is equally
  stale and §7 contradicts §14.)
- **Why this is not just “the ratchet doing its job”:** deleting well-covered modules
  legitimately lowers the percentage; the correct action is a conscious, documented
  re-baseline with provenance, not shipping a red gate.
- **Exact correction:** re-measure on both matrix versions with the documented command, then
  replace the two markers, e.g.
  `<!-- coverage-ratchet: python=3.13 covered=12905 total=14570 -->` and the measured 3.11
  values, update the “الأرقام المقاسة” table, the `Commit`/`Tree`/date provenance rows, and
  the §7 sentence to match reality. Do **not** change the gate logic or add `continue-on-error`.
- **Affected files:** `docs/quality/COVERAGE-BASELINE.md` (markers + table + provenance), the
  implementation report §7/§14 (documentation accuracy).
- **Verification required:** the shipped snippet must exit `0` on both 3.11 and 3.13, and a real
  CI run on the branch must be green (E5).
- **Type:** documentation/quality-data change; **no production or test code change**.

### F-02 — `README.md` still documents removed commands and false test policy

- **Severity:** `MEDIUM`
- **Location:** `README.md:106`, `README.md:112`, `README.md:119`
- **Observed:**
  - `:106` `node --test tests/frontend/*.test.js` — `tests/frontend/` was deleted with the
    feature, so the command fails.
  - `:112` “مفيش مهلة لكل اختبار (`pytest-timeout` مش مثبَّت و`pytest.ini` مافيهوش `timeout`) …
    والتحذيرات بتُسجَّل ولا تفشّل البوابة” — false: `pytest.ini` has `timeout = 60`,
    `timeout_method = thread`, and `filterwarnings = error`; `requirements-dev.txt` pins
    `pytest-timeout==2.4.0`.
  - `:119` says CI includes “وظيفة اختبارات الواجهة على Node” — the job was renamed
    `Frontend scaffold (build & typecheck)` and the `node --test` step was removed.
- **Why it matters:** README is the primary setup/verification document. A contributor or agent
  following it runs a failing command and is told the opposite of the real timeout/warning
  policy, which can lead to wrong diagnosis of hangs/warnings.
- **Exact correction:** delete the `node --test` line; replace the timeout paragraph with
  “`pytest-timeout==2.4.0` مفعّل بـ`timeout = 60`/`timeout_method = thread`، وأي تحذير غير
  مستثنى يفشل الحزمة (`filterwarnings = error`)”; change the CI sentence to say the frontend
  job only builds/type-checks the remaining scaffold.
- **Affected files:** `README.md`.
- **Verification:** `grep -n "node --test" README.md` → 0; `grep -n "pytest-timeout" README.md`
  matches `pytest.ini`/`requirements-dev.txt`.
- **Type:** documentation-only.

### F-03 — `docs/REGRESSION_GATE.md` “actual state” section is false and lists a removed command

- **Severity:** `MEDIUM`
- **Location:** `docs/REGRESSION_GATE.md:17`, `:22-33`, `:56`
- **Observed:** the section titled “مهلة الاختبارات وسياسة التحذيرات (الحالة الفعلية)” states
  there is no `timeout`, no `filterwarnings`, no `addopts`, that `requirements-dev.txt` has no
  `pytest-timeout`, that warnings do not fail the gate, and that the QW-P1 target
  (`timeout = 120`, `timeout_method = signal`) is “not implemented”. Every one of these is
  false against the current tree (`pytest.ini` has `timeout = 60`, `timeout_method = thread`,
  `filterwarnings = error`; `pytest-timeout==2.4.0` is pinned; gate G7 passes). Line 17 and
  the acceptance criterion at line 56 still require `node --test tests/frontend/*.test.js`.
- **Why it matters:** this is the canonical regression-gate document; it now contradicts
  `AGENTS.md` §1, `pytest.ini` and `tools/check_quality_gates.py`. An agent trusting it would
  mis-handle warnings/timeouts and run a failing frontend command.
- **Exact correction:** rewrite §“مهلة الاختبارات وسياسة التحذيرات” to the real policy
  (`timeout = 60`, `timeout_method = thread`, bare `error` + two documented third-party
  ignores; `pytest-timeout==2.4.0` pinned); delete the `node --test` command and the
  `node --test` half of acceptance criterion 2; keep the frontend scaffold build/lint step.
- **Affected files:** `docs/REGRESSION_GATE.md`.
- **Verification:** the doc's statements must match `pytest.ini`/`requirements-dev.txt`;
  `grep -n "node --test" docs/REGRESSION_GATE.md` → 0.
- **Type:** documentation-only.

### F-04 — Zero-touch runtime manifest still lists the deleted `bot/web/static/`

- **Severity:** `MEDIUM`
- **Location:** `docs/ZERO_TOUCH_STARTUP.md:287`
- **Observed:** the deployment manifest block still reads
  `bot/            (all *.py + bot/web/static/)`. The directory does not exist, and the same
  document elsewhere (`:137-139`) correctly states there is no `bot/web/` package. The report
  (§7) says this document was rewritten, but this line was missed.
- **Why it matters:** this is the upload/startup manifest; an operator following it looks for a
  nonexistent directory and may conclude the checkout is incomplete. It also contradicts
  `docs/DEPLOY_KATABUMP.md:13`, which correctly says there are no static assets.
- **Exact correction:** change the line to `bot/            (all *.py)`.
- **Affected files:** `docs/ZERO_TOUCH_STARTUP.md`.
- **Verification:** `grep -rn "bot/web/static" docs/ZERO_TOUCH_STARTUP.md` → 0.
- **Type:** documentation-only.

### F-05 — Quality-workflow command table lists the removed frontend test command

- **Severity:** `LOW`
- **Location:** `docs/quality/QUALITY-WORKFLOW.md:281`
- **Observed:** the “Current reality” table lists
  `node --test tests/frontend/*.test.js` as available (Node v24.22.2 present), but the
  directory was deleted.
- **Why it matters:** the contract says every listed command must be executable; this row is
  not.
- **Exact correction:** replace the row with `npm run build` / `npm run lint` (the remaining
  scaffold checks) or mark it `N/A — tests/frontend removed with OHB2-REMOVE-MINI-APP`.
- **Affected files:** `docs/quality/QUALITY-WORKFLOW.md`.
- **Verification:** the table contains no reference to a nonexistent path.
- **Type:** documentation-only.

### F-06 — Dead Mini App test scaffolding and orphan `parametrize` decorators

- **Severity:** `LOW`
- **Location / observed:**
  - `tests/test_f1_tombstone_enforcement.py:63` `MockAPI` (unused), `:55` `_Body` (only used by
    the unused `MockAPI`), `:142` `READ_ROUTES`, `:150` `ROUTE_IDS` (used only by the orphan
    decorators), and **two orphan `@pytest.mark.parametrize` decorators at `:174-175` and
    `:178`** that attach to `class CountingClient` (`:195`) instead of a test.
  - `tests/test_conversation_deletion.py:39` `_Body`, `:47` `MockAPI`, `:477`
    `_PagedListClient`, `:492` `_conv`, `:508` `_RealEntitiesApp` — all defined, never used.
  - `tests/test_handlers.py:1623` `_web_app_urls` — unused (its only caller was deleted).
  - `tests/test_sw04_sw05_authz_upstream_and_delivery.py:241` `_Body`, `:249` `MiniApi` —
    unused; the section header “SW-04 — Mini App API” has no test.
- **Why it matters:** the report (§4) claims dead fixtures were cleaned; these remain. The
  orphan decorators are inert today only because `CountingClient` is not a `Test*` class — if
  it is ever renamed for collection it will fail or silently parametrize an unrelated class.
  The empty “Mini App enforcement” sections also mislead a reader into thinking coverage exists.
- **Exact correction:** delete the unused classes/helpers and the orphan decorators; delete or
  rewrite the now-empty section headers. Do not add tests for the removed surface.
- **Affected files:** the four test modules above.
- **Verification:** a module-level unused-definition scan reports none of these names; full
  suite stays at 0 failures; collection count unchanged except for the removal of dead code.
- **Type:** test-only cleanup.

### F-07 — One bot-layer “no protected fetch” assertion was lost

- **Severity:** `LOW`
- **Location:** surviving `tests/test_automatic_prompt_routing.py:130`
  (`test_foreign_owner_open_does_not_set_destination`); deleted
  `tests/test_batch_c_integration.py:496` at parent.
- **Observed:** the deleted bot-level test asserted no destination **and**
  `client.list_calls == 0 and client.read_calls == 0` on a foreign-owner `open_conversation`.
  The surviving test asserts only no destination / no outbox row. No surviving test asserts
  zero protected fetches on this path.
- **Why it matters:** a meaningful fail-closed invariant (no protected read before the refusal)
  is no longer explicitly guarded. No current bug: production code is unchanged and the full
  suite passes.
- **Exact correction:** add a bot-level test using `FileFlowClient(conv_owner="someone-else")`
  that calls `h.open_conversation` and asserts no destination, the refusal message, and
  `client.list_calls == 0 and client.read_calls == 0`.
- **Affected files:** `tests/test_automatic_prompt_routing.py` or
  `tests/test_f1_tombstone_enforcement.py`.
- **Verification:** new test passes on the reviewed tree; full suite stays 0 failures.
- **Type:** test-only.

### F-08 — Implementation report misstates the `test_batch_c_integration` size and the “six” cases

- **Severity:** `LOW`
- **Location:** `docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-REPORT-20261211.md:96`
  and `:223`
- **Observed:** the report says “22-test” / “(22)”; the parent module defines **25** test
  functions. The “six previously identified” cases come from a predecessor report that is not
  in this repository, so that number is not verifiable from the pinned commit.
- **Why it matters:** the failure inventory is the core audit artifact; an inaccurate module
  size weakens traceability and makes the “six” claim unfalsifiable.
- **Exact correction:** change “22” to “25” and state explicitly which six invariants were
  identified and where each is now guarded (or mark the predecessor reference `UNVERIFIED`).
- **Affected files:** the implementation report only.
- **Verification:** `git show e331581:tests/test_batch_c_integration.py | grep -c '^def test_'`
  → 25.
- **Type:** documentation-only.

### F-09 — Inert `http_status` retained on `DeletionResult`

- **Severity:** `INFO`
- **Location:** `bot/deletion.py:78` (written at 104, 151, 157, 176, 197, 207, 256; only the test
  at `tests/test_wp03_handler_outcome_and_send_guards.py:453` reads/constructs it)
- **Observed:** the field's comment says it was used in the deleted Mini App responses; no
  production reader exists.
- **Why it matters:** harmless residue that could be mistaken for a live web contract. Not a
  removal blocker.
- **Exact correction (optional):** either drop the field and its assignments (update the one
  test), or reword the comment to “kept for internal classification; not exposed by any
  interface”. Do not add a compatibility shim.
- **Verification:** `grep -rn '\.http_status' bot/ main.py` → 0 reads; suite green.
- **Type:** code/comment change; not required for removal completeness.

### F-10 — Empty frontend scaffold with unrelated dependencies

- **Severity:** `INFO` (out of scope)
- **Location:** `src/App.tsx:7-9` (returns an empty `<div>`), `package.json` (React, Vite,
  `@google/genai`, `express`, `lucide-react`, `motion`)
- **Observed:** the remaining frontend is an empty scaffold that nothing in the bot serves. CI
  now only builds/type-checks it.
- **Why it matters:** it is dead weight, but removing it is a separate decision and was not
  requested; the current change correctly stopped running the deleted tests.
- **Exact correction:** none required here. If desired, a separate task can delete the scaffold
  and its npm dependencies.
- **Type:** out of scope; no action in this review.

### F-11 — Report §12.5 says `DEPLOY_KATABUMP.md` has “0” hits, but it has two removal notes

- **Severity:** `INFO`
- **Location:** implementation report `:495`; `docs/DEPLOY_KATABUMP.md:13,78`
- **Observed:** the two hits are removal notes (“after removing the Mini App”), not active
  instructions, so the classification is right but the count is wrong.
- **Exact correction:** say “2 removal-note hits, no active instruction”.
- **Type:** documentation-only.

---

## 9. Disposition

| Severity | Count | IDs |
|---|---|---|
| CRITICAL | 0 | — |
| HIGH | 1 | F-01 |
| MEDIUM | 3 | F-02, F-03, F-04 |
| LOW | 4 | F-05, F-06, F-07, F-08 |
| INFO | 3 | F-09, F-10, F-11 |

- **Removal completeness:** PASS at the executable level (ACTIVE = 0); documentation contains
  stale instructions (F-02…F-05).
- **Preservation:** PASS — 4160 passed / 0 failed; focused 1082 passed.
- **197-failure repair:** substantively sound; exact baseline counts not reproducible from git
  (uncommitted baseline), one coverage assertion lost (F-07), report count error (F-08).
- **Dependencies:** PASS — `starlette`/`uvicorn` correctly removed; full suite passes in a venv
  where they are absent; `anyio` correctly retained.
- **Quality gate:** FAIL — coverage ratchet (F-01).
- **E6:** ESTABLISHED (technical evidence, §2).
- **Owner acceptance (E7), CI (E5), deployment/publication (E8):** not granted and not claimed.

---

## 10. Limitations and unverified claims

1. **Baseline 197 failures:** the baseline was an uncommitted working-tree state; its per-module
   error messages and exact counts cannot be recomputed from the pinned commit. I verified the
   final state, the arithmetic, the classification logic, and the absence of suppression.
2. **CI (E5):** not run (prohibited). The F-01 result is a local execution of the **shipped**
   gate snippet, not a CI run.
3. **Python 3.11:** not available in this runtime; my runs are Python 3.13.15 only. The 3.11
   coverage row is stale by inspection, so the 3.11 gate would also fail, but I did not measure
   it.
4. **Coverage 88% vs 89% display:** my exact 3.13 value is 12905/14570 = 88.57% (pytest-cov
   displays “89%” after rounding); the report's 3.11 value 12890/14570 = 88.47% is consistent.
5. **Production diff “comments/docstrings only”:** this refers to the *uncommitted* baseline and
   cannot be verified from git; the committed delta `e331581..55d05fa` necessarily includes the
   previous task's production removal (ASTs differ). I verified the **final** production tree
   contains no Mini App functionality instead.
6. **`f02-review.yml`:** classified HISTORICAL by inspection; not executed.
7. **Frontend build:** `npm ci`/`npm run build`/`npm run lint` were not run here (no
   `node_modules`, and the task prohibits CI); the report's rc=0 results are not independently
   reproduced.
8. **Notion:** not accessed (no credentials, and the task prohibits secret use).

---

## 11. Git inventory and confirmation

| Field | At review start | At review end |
|---|---|---|
| Branch | `openhands-workspace-6cNc7PSeIkUAxiNiHgWRtc` | same |
| HEAD | `f8bf89a3bbb8de35311d0371af8b5554a1b1a095` | same (no commit) |
| Reviewed implementation tree | `55d05fa…` / `81b10cf…` | unchanged |
| `git status --porcelain` | 0 entries | **1 modified entry** — this review report (it previously held the superseded review at the same path) |
| Staged | 0 | 0 |
| Implementation files changed by this review | 0 | 0 |

This review **created/overwrote only**
`docs/reviews/OHB2-REMOVE-MINI-APP-CLEANUP-AND-TEST-REPAIR-INDEPENDENT-REVIEW-20261211.md`
(the designated output). The superseded review it replaces is preserved verbatim in git at
`f8bf89a` (SHA-256 `d99b931bf9182c2709f978d0aa63b8af5c69669445998f7a5dfdf3d62c0b4dce`). No source,
test, dependency, configuration, runbook or implementation report was edited. No stage, commit,
push, merge, rebase, PR, CI, deploy, branch switch, reset, clean, stash or force operation was
performed. No secret, production database or live Telegram/OpenHands service was used. All test
runs wrote only to `/tmp` (`COVERAGE_FILE`, `-p no:cacheprovider`, `PYTHONDONTWRITEBYTECODE=1`).

**Required next remediation task:** re-baseline the coverage ratchet (F-01) on both CI Python
versions, then fix the stale documentation (F-02…F-05) and the dead test scaffolding (F-06).
A successful technical review does **not** grant owner acceptance, CI approval, deployment
approval, or permission to close unrelated project work.
